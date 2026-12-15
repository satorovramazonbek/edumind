import io
from datetime import timedelta

import pytest
from django.core.cache import cache
from django.core.files.uploadedfile import SimpleUploadedFile
from django.urls import reverse
from django.utils import timezone
from openpyxl import load_workbook
from rest_framework.test import APIClient
from rest_framework.throttling import ScopedRateThrottle

from apps.assessment import services as assessment
from apps.courses.models import Course, Topic
from quizkit.models import Attempt, Choice, Question, QuestionType, Quiz
from quizkit.services import set_manual_questions

pytestmark = pytest.mark.django_db

CSV = (
    "type,text,topic,difficulty,points,explanation,A,B,C,correct\n"
    "single,Poytaxt?,Geografiya,oson,1,,Samarqand,Toshkent,,B\n"
    "single,Xato qator,,,,,a,b,,D\n"
)


@pytest.fixture(autouse=True)
def clean_state(settings, tmp_path):
    settings.MEDIA_ROOT = tmp_path / "media"
    cache.clear()  # throttling hisoblagichlari


def client_for(user) -> APIClient:
    client = APIClient()
    client.force_authenticate(user)
    return client


@pytest.fixture
def teacher_api(teacher):
    return client_for(teacher)


@pytest.fixture
def enrolled(course, student):
    course.students.add(student)
    return student


@pytest.fixture
def student_api(enrolled):
    return client_for(enrolled)


def make_question(course, text, qtype, choices, **kwargs):
    q = Question.objects.create(owner=course.owner, context=course, type=qtype, text=text, **kwargs)
    for order, (ctext, correct) in enumerate(choices, 1):
        Choice.objects.create(question=q, text=ctext, is_correct=correct, order=order)
    return q


@pytest.fixture
def single(course):
    return make_question(
        course,
        "2 + 2 = ?",
        QuestionType.SINGLE,
        [("4", True), ("5", False)],
        explanation="MAXFIY-IZOH",
    )


@pytest.fixture
def short(course):
    return make_question(course, "Poytaxt?", QuestionType.SHORT, [("MAXFIY-JAVOB", True)])


@pytest.fixture
def quiz(course, single, short):
    q = Quiz.objects.create(
        owner=course.owner,
        context=course,
        title="Nazorat",
        time_limit_min=10,
        max_attempts=1,
        is_published=True,
    )
    set_manual_questions(q, [single.pk, short.pk])
    return q


@pytest.fixture
def attempt(quiz, enrolled):
    return assessment.start_attempt(quiz, enrolled)


def url(name, *args):
    return reverse(f"api:{name}", args=args)


def right(question):
    return question.choices.get(is_correct=True).pk


class TestAuth:
    def test_login_and_use_token(self, teacher, course):
        client = APIClient()
        response = client.post(url("token"), {"email": teacher.email, "password": "pass12345!"})
        assert response.status_code == 200
        client.credentials(HTTP_AUTHORIZATION=f"Bearer {response.json()['access']}")
        assert client.get(url("courses")).json()["count"] == 1
        refreshed = client.post(url("token_refresh"), {"refresh": response.json()["refresh"]})
        assert "access" in refreshed.json()

    def test_wrong_password(self, teacher):
        response = APIClient().post(url("token"), {"email": teacher.email, "password": "xato"})
        assert response.status_code == 401

    def test_login_throttled_even_with_spoofed_ip(self, teacher, monkeypatch):
        monkeypatch.setattr(ScopedRateThrottle, "THROTTLE_RATES", {"login": "2/min"})
        codes = [
            APIClient()
            .post(
                url("token"),
                {"email": teacher.email, "password": "xato"},
                HTTP_X_FORWARDED_FOR=f"10.0.0.{i}",
            )
            .status_code
            for i in range(3)
        ]
        assert codes == [401, 401, 429]

    @pytest.mark.parametrize(
        ("method", "name", "args"),
        [
            ("get", "courses", []),
            ("post", "course_join", []),
            ("get", "questions", [1]),
            ("post", "question_import", [1]),
            ("post", "question_import_confirm", [1, 1]),
            ("get", "question_export", [1]),
            ("get", "quizzes", [1]),
            ("post", "attempt_start", [1]),
            ("get", "quiz_report", [1]),
            ("patch", "answers", [1]),
            ("post", "submit", [1]),
            ("get", "result", [1]),
        ],
    )
    def test_anonymous_gets_401(self, method, name, args):
        assert getattr(APIClient(), method)(url(name, *args)).status_code == 401

    def test_session_post_requires_csrf(self, teacher):
        client = APIClient(enforce_csrf_checks=True)
        client.force_login(teacher)
        assert client.post(url("courses"), {"title": "Yangi"}).status_code == 403


class TestCourses:
    def test_teacher_creates(self, teacher_api, teacher):
        response = teacher_api.post(url("courses"), {"title": "Fizika"})
        assert response.status_code == 201
        course = Course.objects.get(title="Fizika")
        assert course.owner == teacher
        assert response.json()["invite_code"] == course.invite_code

    def test_student_cannot_create(self, student_api):
        assert student_api.post(url("courses"), {"title": "X"}).status_code == 403

    def test_list_only_own_and_code_hidden_from_student(self, student_api, course, other_teacher):
        Course.objects.create(owner=other_teacher, title="Begona")
        data = student_api.get(url("courses")).json()
        assert [c["title"] for c in data["results"]] == [course.title]
        assert data["results"][0]["invite_code"] is None
        assert data["results"][0]["student_count"] == 1

    def test_pagination(self, teacher_api, teacher):
        for i in range(3):
            Course.objects.create(owner=teacher, title=str(i))
        data = teacher_api.get(url("courses"), {"page_size": 2}).json()
        assert data["count"] == 3
        assert len(data["results"]) == 2

    def test_join(self, student, course):
        api = client_for(student)
        code = {"invite_code": course.invite_code.lower()}
        assert api.post(url("course_join"), code).status_code == 201
        assert api.post(url("course_join"), code).status_code == 200
        assert course.is_member(student)

    def test_join_errors(self, student, teacher_api, course):
        response = client_for(student).post(url("course_join"), {"invite_code": "YOQ"})
        assert response.status_code == 400
        assert "invite_code" in response.json()
        code = {"invite_code": course.invite_code}
        assert teacher_api.post(url("course_join"), code).status_code == 403


class TestQuestions:
    def payload(self, **extra):
        return {
            "type": "single",
            "text": "1 + 1 = ?",
            "choices": [{"text": "2", "is_correct": True}, {"text": "3"}],
            **extra,
        }

    def test_create(self, teacher_api, course):
        topic = Topic.objects.create(course=course, title="Arifmetika")
        response = teacher_api.post(
            url("questions", course.pk), self.payload(topic=topic.pk), format="json"
        )
        assert response.status_code == 201, response.json()
        assert response.json()["topic_title"] == "Arifmetika"
        question = Question.objects.for_context(course).get()
        assert question.topic == topic
        assert [c.text for c in question.correct_choices] == ["2"]

    def test_short_answers_are_always_correct(self, teacher_api, course):
        data = {"type": "short", "text": "Poytaxt?", "choices": [{"text": "Toshkent"}]}
        response = teacher_api.post(url("questions", course.pk), data, format="json")
        assert response.status_code == 201
        assert Question.objects.get().accepted_answers == ["Toshkent"]

    def test_invalid_choices(self, teacher_api, course):
        data = self.payload(choices=[{"text": "2"}, {"text": "3"}])
        response = teacher_api.post(url("questions", course.pk), data, format="json")
        assert response.status_code == 400
        assert "choices" in response.json()
        assert not Question.objects.exists()

    def test_foreign_topic_rejected(self, teacher_api, course, other_teacher):
        foreign = Topic.objects.create(
            course=Course.objects.create(owner=other_teacher, title="B"), title="T"
        )
        response = teacher_api.post(
            url("questions", course.pk), self.payload(topic=foreign.pk), format="json"
        )
        assert response.status_code == 400
        assert "topic" in response.json()

    def test_filter(self, teacher_api, course, single, short):
        data = teacher_api.get(url("questions", course.pk), {"type": "short"}).json()
        assert [q["id"] for q in data["results"]] == [short.pk]
        data = teacher_api.get(url("questions", course.pk), {"q": "2 + 2"}).json()
        assert [q["id"] for q in data["results"]] == [single.pk]
        bad = teacher_api.get(url("questions", course.pk), {"difficulty": "yoq"})
        assert bad.status_code == 400

    def test_list_has_no_n_plus_one(
        self, teacher_api, course, single, django_assert_max_num_queries
    ):
        topic = Topic.objects.create(course=course, title="T")
        for i in range(15):
            make_question(course, str(i), "single", [("a", True), ("b", False)], topic=topic)
        with django_assert_max_num_queries(12):
            data = teacher_api.get(url("questions", course.pk)).json()
        assert data["count"] == 16

    @pytest.mark.parametrize("name", ["questions", "question_export"])
    def test_only_course_owner(self, name, student_api, other_teacher, course):
        assert student_api.get(url(name, course.pk)).status_code == 403
        assert client_for(other_teacher).get(url(name, course.pk)).status_code == 403

    def test_export(self, teacher_api, course, single, short):
        response = teacher_api.get(
            url("question_export", course.pk), {"format": "xlsx", "type": "short"}
        )
        assert response.status_code == 200
        assert "attachment" in response["Content-Disposition"]
        rows = list(load_workbook(io.BytesIO(response.content)).active.values)
        assert len(rows) == 2  # sarlavha + bitta savol
        bad = teacher_api.get(url("question_export", course.pk), {"format": "pdf"})
        assert bad.status_code == 400


class TestImport:
    def upload(self, api, course, name="savollar.csv", content=CSV):
        file = SimpleUploadedFile(name, content.encode())
        return api.post(url("question_import", course.pk), {"file": file}, format="multipart")

    def test_preview_then_confirm(self, teacher_api, course):
        response = self.upload(teacher_api, course)
        assert response.status_code == 201, response.json()
        job = response.json()
        assert (job["total_rows"], job["valid_rows"], job["status"]) == (2, 1, "preview")
        assert len(job["error_rows"]) == 1
        assert job["new_topics"] == ["Geografiya"]
        assert not Question.objects.exists()

        confirm = url("question_import_confirm", course.pk, job["id"])
        assert teacher_api.post(confirm).json()["imported_count"] == 1
        assert Question.objects.for_context(course).count() == 1
        assert teacher_api.post(confirm).status_code == 409
        assert Question.objects.count() == 1

    def test_bad_extension(self, teacher_api, course):
        response = self.upload(teacher_api, course, name="virus.exe")
        assert response.status_code == 400
        assert "file" in response.json()

    def test_job_of_other_course_not_found(self, teacher_api, teacher, course):
        job = self.upload(teacher_api, course).json()
        other = Course.objects.create(owner=teacher, title="Boshqa")
        confirm = url("question_import_confirm", other.pk, job["id"])
        assert teacher_api.post(confirm).status_code == 404

    def test_permissions(self, student_api, other_teacher, course):
        assert self.upload(student_api, course).status_code == 403
        assert self.upload(client_for(other_teacher), course).status_code == 403

    def test_throttled(self, teacher_api, course, monkeypatch):
        monkeypatch.setattr(ScopedRateThrottle, "THROTTLE_RATES", {"import": "1/hour"})
        assert self.upload(teacher_api, course).status_code == 201
        assert self.upload(teacher_api, course).status_code == 429


class TestQuizzes:
    def test_create_with_questions(self, teacher_api, course, single, short):
        response = teacher_api.post(
            url("quizzes", course.pk),
            {"title": "Yangi", "question_ids": [short.pk, single.pk]},
            format="json",
        )
        assert response.status_code == 201, response.json()
        assert response.json()["question_count"] == 2
        assert response.json()["is_published"] is False
        quiz = Quiz.objects.get()
        assert quiz.context == course
        assert quiz.scoring
        ids = list(quiz.quiz_questions.values_list("question_id", flat=True))
        assert ids == [short.pk, single.pk]

    def test_create_with_rules(self, teacher_api, course):
        topic = Topic.objects.create(course=course, title="T")
        data = {
            "title": "Tasodifiy",
            "selection_mode": "random",
            "rules": [{"topic": topic.pk, "difficulty": "easy", "count": 3}, {"count": 2}],
        }
        response = teacher_api.post(url("quizzes", course.pk), data, format="json")
        assert response.status_code == 201, response.json()
        assert response.json()["question_count"] == 5
        assert Quiz.objects.get().rules.first().topic == topic

    def test_foreign_question_creates_nothing(self, teacher_api, course, other_teacher):
        other = Course.objects.create(owner=other_teacher, title="B")
        foreign = make_question(other, "Begona", "single", [("a", True), ("b", False)])
        data = {"title": "Y", "question_ids": [foreign.pk]}
        response = teacher_api.post(url("quizzes", course.pk), data, format="json")
        assert response.status_code == 400
        assert not Quiz.objects.exists()

    @pytest.mark.parametrize(
        ("extra", "field"),
        [
            (
                {"opens_at": "2026-12-20T10:00:00Z", "closes_at": "2026-12-19T10:00:00Z"},
                "closes_at",
            ),
            ({"scoring": "yoq"}, "scoring"),
            ({"rules": [{"count": 1}]}, "rules"),
            ({"selection_mode": "random", "question_ids": [1]}, "question_ids"),
            ({"time_limit_min": 0}, "time_limit_min"),
        ],
    )
    def test_validation(self, teacher_api, course, extra, field):
        response = teacher_api.post(
            url("quizzes", course.pk), {"title": "X", **extra}, format="json"
        )
        assert response.status_code == 400
        assert field in response.json()

    def test_student_sees_only_published(self, student_api, teacher_api, course, quiz):
        Quiz.objects.create(owner=course.owner, context=course, title="Qoralama")
        data = student_api.get(url("quizzes", course.pk)).json()
        assert [q["title"] for q in data["results"]] == ["Nazorat"]
        assert data["results"][0]["question_count"] == 2
        assert teacher_api.get(url("quizzes", course.pk)).json()["count"] == 2
        created = student_api.post(url("quizzes", course.pk), {"title": "X"})
        assert created.status_code == 403

    def test_outsiders_forbidden(self, student, other_teacher, course, quiz):
        for user in (student, other_teacher):
            assert client_for(user).get(url("quizzes", course.pk)).status_code == 403


class TestAttempt:
    def answer(self, api, attempt, *answers):
        return api.patch(url("answers", attempt.pk), {"answers": list(answers)}, format="json")

    def test_start_does_not_leak_answers(self, student_api, quiz, short):
        response = student_api.post(url("attempt_start", quiz.pk))
        assert response.status_code == 201
        body = response.content.decode()
        for secret in ("is_correct", "MAXFIY-JAVOB", "MAXFIY-IZOH"):
            assert secret not in body
        questions = {q["id"]: q for q in response.json()["questions"]}
        assert questions[short.pk]["choices"] == []
        assert 0 < response.json()["remaining_seconds"] <= 600

    def test_full_flow(self, student_api, quiz, single, short):
        started = student_api.post(url("attempt_start", quiz.pk)).json()
        attempt = Attempt.objects.get(pk=started["id"])
        first = self.answer(
            student_api, attempt, {"question": single.pk, "choices": [right(single)]}
        )
        assert first.status_code == 200, first.json()
        assert first.json()["changed"] == 1
        # Ikkinchi PATCH birinchi javobni o'chirmaydi
        self.answer(student_api, attempt, {"question": short.pk, "text": " maxfiy-javob "})
        resumed = student_api.post(url("attempt_start", quiz.pk)).json()
        assert resumed["id"] == attempt.pk
        selected = {q["id"]: q["selected_choices"] for q in resumed["questions"]}
        assert selected[single.pk] == [right(single)]

        done = student_api.post(url("submit", attempt.pk)).json()
        assert (done["status"], done["score"]) == ("submitted", "2.00")
        assert student_api.post(url("submit", attempt.pk)).status_code == 409
        assert student_api.post(url("attempt_start", quiz.pk)).status_code == 409  # limit 1

    def test_invalid_answers_save_nothing(self, student_api, attempt, single, short):
        good = {"question": single.pk, "choices": [right(single)]}
        bad_answers = [
            {"question": 999999, "choices": []},
            {"question": short.pk, "choices": [right(short)]},
        ]
        for bad in bad_answers:
            response = self.answer(student_api, attempt, good, bad)
            assert response.status_code == 400
            assert "answers" in response.json()
        both = [c.pk for c in single.choices.all()]
        wrong_single = [
            {"question": single.pk, "choices": both},
            {"question": single.pk, "choices": [right(short)]},
            {"question": single.pk, "text": "4"},
        ]
        for bad in wrong_single:
            assert self.answer(student_api, attempt, bad).status_code == 400
        assert self.answer(student_api, attempt, good, good).status_code == 400
        assert not attempt.answers.exists()

    def test_answer_after_deadline_auto_submits(self, student_api, attempt, single):
        Attempt.objects.filter(pk=attempt.pk).update(
            started_at=timezone.now() - timedelta(minutes=11)
        )
        answer = {"question": single.pk, "choices": [right(single)]}
        assert self.answer(student_api, attempt, answer).status_code == 409
        attempt.refresh_from_db()
        assert attempt.status == Attempt.Status.EXPIRED
        assert not attempt.answers.exists()

    def test_answer_after_quiz_closed(self, student_api, attempt, quiz, single):
        quiz.closes_at = timezone.now() - timedelta(minutes=1)
        quiz.save()
        answer = {"question": single.pk, "choices": [right(single)]}
        assert self.answer(student_api, attempt, answer).status_code == 409

    def test_unpublished_quiz_hidden(self, student_api, quiz):
        quiz.is_published = False
        quiz.save()
        assert student_api.post(url("attempt_start", quiz.pk)).status_code == 404

    def test_not_member_cannot_start(self, make_user, quiz):
        assert client_for(make_user()).post(url("attempt_start", quiz.pk)).status_code == 403

    def test_foreign_attempt(self, attempt, course, make_user, teacher_api):
        classmate = make_user()
        course.students.add(classmate)
        api = client_for(classmate)
        assert self.answer(api, attempt, {"question": 1}).status_code == 403
        assert api.post(url("submit", attempt.pk)).status_code == 403
        assert api.get(url("result", attempt.pk)).status_code == 403
        # O'qituvchi ham talaba o'rniga topshira olmaydi
        assert teacher_api.post(url("submit", attempt.pk)).status_code == 403


class TestResultAndReport:
    def test_result_key_only_when_allowed(
        self, student_api, teacher_api, other_teacher, attempt, quiz
    ):
        result = url("result", attempt.pk)
        assert student_api.get(result).status_code == 409  # hali yakunlanmagan
        assessment.submit_attempt(attempt)

        response = student_api.get(result)
        assert response.status_code == 200
        assert "MAXFIY" not in response.content.decode()
        assert response.json()["rows"][0]["correct_answers"] is None
        assert response.json()["unanswered_count"] == 2

        assert "MAXFIY-JAVOB" in teacher_api.get(result).content.decode()
        assert client_for(other_teacher).get(result).status_code == 403

        quiz.show_explanations = True
        quiz.save()
        assert "MAXFIY-IZOH" in student_api.get(result).content.decode()

    def test_report(self, teacher_api, student_api, other_teacher, course, attempt, quiz, single):
        idle = other_student = course.students.model.objects.create_user(
            email="idle@test.uz", password="x", full_name="Kechikkan"
        )
        course.students.add(other_student)
        assessment.update_answers(
            attempt, {single.pk: assessment.SubmittedAnswer(choice_ids=[right(single)])}
        )
        assessment.submit_attempt(attempt)

        response = teacher_api.get(url("quiz_report", quiz.pk))
        assert response.status_code == 200
        data = response.json()
        assert (data["student_count"], data["submitted_count"]) == (2, 1)
        assert (data["average_score"], data["average_percent"]) == ("1.00", 50)
        assert [q["error_rate"] for q in data["hardest_questions"]] == [100]
        students = {row["id"]: row for row in data["students"]}
        assert students[attempt.user_id]["best_attempt"]["score"] == "1.00"
        assert students[idle.pk]["status"] == "not_started"
        assert students[idle.pk]["best_attempt"] is None

        assert student_api.get(url("quiz_report", quiz.pk)).status_code == 403
        assert client_for(other_teacher).get(url("quiz_report", quiz.pk)).status_code == 403


class TestDocs:
    def test_swagger_and_schema(self, client):
        assert client.get("/api/docs/").status_code == 200
        response = client.get("/api/schema/", {"format": "json"})
        assert response.status_code == 200
        assert "/api/v1/attempts/{id}/answers/" in response.content.decode()
