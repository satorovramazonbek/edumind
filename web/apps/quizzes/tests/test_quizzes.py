from datetime import timedelta

import pytest
from django.urls import reverse
from django.utils import timezone

from apps.courses.models import Course, Topic
from quizkit.models import Choice, Difficulty, Question, QuestionType, Quiz, QuizRule

pytestmark = pytest.mark.django_db


@pytest.fixture
def topic(course):
    return Topic.objects.create(course=course, title="Saralash")


@pytest.fixture
def make_question(teacher, course):
    def _make(topic=None, difficulty=Difficulty.EASY, text="Savol?", context=None):
        q = Question(owner=teacher, type=QuestionType.SINGLE, text=text, difficulty=difficulty)
        q.context = context or course
        q.topic = topic
        q.save()
        Choice.objects.create(question=q, text="To'g'ri javob", is_correct=True)
        Choice.objects.create(question=q, text="Xato javob", is_correct=False)
        return q

    return _make


@pytest.fixture
def quiz(teacher, course):
    q = Quiz(owner=teacher, title="Oraliq", shuffle=False)
    q.context = course
    q.save()
    return q


def url(name, course, quiz=None, *extra):
    args = [course.pk] + ([quiz.pk] if quiz else []) + list(extra)
    return reverse(f"quizzes:{name}", args=args)


class TestCreateAndEdit:
    def test_teacher_creates_quiz(self, client, teacher, course):
        client.force_login(teacher)
        resp = client.post(
            url("create", course),
            {
                "title": "Yakuniy",
                "selection_mode": "random",
                "scoring": "negative",
                "time_limit_min": 30,
                "max_attempts": 2,
                "opens_at": "2026-12-20T09:00",
                "closes_at": "2026-12-20T18:00",
                "shuffle": "on",
            },
        )
        quiz = Quiz.objects.get(title="Yakuniy")
        assert resp.status_code == 302 and resp.url == url("detail", course, quiz)
        assert quiz.context == course and quiz.owner == teacher
        assert (quiz.scoring, quiz.time_limit_min, quiz.max_attempts) == ("negative", 30, 2)
        assert quiz.is_random and quiz.shuffle and not quiz.shuffle_choices
        assert not quiz.is_published

    def test_closes_before_opens_rejected(self, client, teacher, course):
        client.force_login(teacher)
        resp = client.post(
            url("create", course),
            {
                "title": "X",
                "selection_mode": "manual",
                "scoring": "partial",
                "max_attempts": 1,
                "opens_at": "2026-12-20T18:00",
                "closes_at": "2026-12-20T09:00",
            },
        )
        assert resp.status_code == 200 and not Quiz.objects.exists()

    def test_update_and_delete(self, client, teacher, course, quiz):
        client.force_login(teacher)
        client.post(
            url("update", course, quiz),
            {
                "title": "Yangi nom",
                "selection_mode": "manual",
                "scoring": "partial",
                "max_attempts": 3,
            },
        )
        quiz.refresh_from_db()
        assert (quiz.title, quiz.scoring, quiz.max_attempts) == ("Yangi nom", "partial", 3)
        client.post(url("delete", course, quiz))
        assert not Quiz.objects.exists()

    def test_student_and_other_teacher_forbidden(
        self, client, student, other_teacher, course, quiz
    ):
        course.enroll(student)
        for user in (student, other_teacher):
            client.force_login(user)
            assert client.get(url("create", course)).status_code == 403
            assert client.post(url("update", course, quiz), {"title": "X"}).status_code == 403
            assert client.post(url("delete", course, quiz)).status_code == 403
            assert client.post(url("publish", course, quiz)).status_code == 403
            assert client.get(url("preview", course, quiz)).status_code == 403
        assert Quiz.objects.filter(title="Oraliq").exists()

    def test_quiz_from_other_course_404(self, client, teacher, course, other_teacher):
        foreign_course = Course.objects.create(owner=other_teacher, title="F")
        foreign = Quiz(owner=other_teacher, title="Begona")
        foreign.context = foreign_course
        foreign.save()
        client.force_login(teacher)
        assert client.get(url("detail", course, foreign)).status_code == 404


class TestManualSelection:
    def test_select_questions_keeps_hidden_selection(
        self, client, teacher, course, quiz, topic, make_question
    ):
        q1 = make_question(topic=topic, text="Birinchi")
        q2 = make_question(text="Ikkinchi")
        q3 = make_question(topic=topic, text="Uchinchi")
        client.force_login(teacher)

        client.post(
            url("questions", course, quiz),
            {"visible": [q1.pk, q2.pk, q3.pk], "questions": [q2.pk, q1.pk]},
        )
        assert list(quiz.quiz_questions.values_list("question_id", flat=True)) == sorted(
            [q1.pk, q2.pk]
        )

        # Filtrlangan sahifada faqat q1, q3 ko'rinadi: q1 olib tashlanadi, q3 qo'shiladi, q2 qoladi
        client.post(
            url("questions", course, quiz), {"visible": [q1.pk, q3.pk], "questions": [q3.pk]}
        )
        assert list(quiz.quiz_questions.values_list("question_id", flat=True)) == [q2.pk, q3.pk]

    def test_cannot_add_question_from_other_course(
        self, client, teacher, other_teacher, course, quiz, make_question
    ):
        foreign_course = Course.objects.create(owner=other_teacher, title="F")
        foreign_q = make_question(context=foreign_course)
        client.force_login(teacher)
        client.post(
            url("questions", course, quiz), {"visible": [foreign_q.pk], "questions": [foreign_q.pk]}
        )
        assert not quiz.quiz_questions.exists()

    def test_filter_page(self, client, teacher, course, quiz, topic, make_question):
        make_question(topic=topic, text="Pufakchali saralash", difficulty=Difficulty.HARD)
        make_question(text="Boshqa savol")
        client.force_login(teacher)
        content = client.get(
            url("questions", course, quiz), {"q": "pufak", "topic": topic.pk, "difficulty": "hard"}
        ).content.decode()
        assert "Pufakchali saralash" in content and "Boshqa savol" not in content

    def test_questions_page_404_for_random_quiz(self, client, teacher, course, quiz):
        quiz.selection_mode = Quiz.Selection.RANDOM
        quiz.save()
        client.force_login(teacher)
        assert client.get(url("questions", course, quiz)).status_code == 404
        assert client.post(url("questions", course, quiz)).status_code == 404


class TestRules:
    def test_add_and_delete_rule(self, client, teacher, course, quiz, topic, make_question):
        quiz.selection_mode = Quiz.Selection.RANDOM
        quiz.save()
        for _ in range(2):
            make_question(topic=topic)
        client.force_login(teacher)
        client.post(
            url("rule_create", course, quiz), {"topic": topic.pk, "difficulty": "easy", "count": 2}
        )
        rule = quiz.rules.get()
        assert (rule.topic, rule.difficulty, rule.count) == (topic, "easy", 2)

        resp = client.get(url("detail", course, quiz))
        assert resp.context["rules"] == [(rule, 2, None)]

        client.post(url("rule_create", course, quiz), {"topic": "", "difficulty": "", "count": 5})
        assert quiz.rules.count() == 2
        resp = client.get(url("detail", course, quiz))
        assert resp.context["rules"][1][2] == 0  # yetarli emas

        client.post(url("rule_delete", course, quiz, rule.pk))
        assert quiz.rules.count() == 1

    def test_invalid_rule_and_foreign_topic(self, client, teacher, other_teacher, course, quiz):
        foreign_topic = Topic.objects.create(
            course=Course.objects.create(owner=other_teacher, title="F"), title="Begona"
        )
        client.force_login(teacher)
        client.post(url("rule_create", course, quiz), {"topic": foreign_topic.pk, "count": 1})
        client.post(url("rule_create", course, quiz), {"count": 0})
        assert not QuizRule.objects.exists()


class TestPublishAndPreview:
    def test_publish_requires_questions(self, client, teacher, course, quiz, make_question):
        client.force_login(teacher)
        client.post(url("publish", course, quiz), {"action": "publish"})
        quiz.refresh_from_db()
        assert not quiz.is_published

        quiz.quiz_questions.create(question=make_question())
        client.post(url("publish", course, quiz), {"action": "publish"})
        quiz.refresh_from_db()
        assert quiz.is_published

        client.post(url("publish", course, quiz), {"action": "unpublish"})
        quiz.refresh_from_db()
        assert not quiz.is_published

    def test_random_publish_needs_enough_questions(
        self, client, teacher, course, quiz, topic, make_question
    ):
        quiz.selection_mode = Quiz.Selection.RANDOM
        quiz.save()
        rule = QuizRule(quiz=quiz, count=2)
        rule.topic = topic
        rule.save()
        make_question(topic=topic)
        client.force_login(teacher)
        client.post(url("publish", course, quiz), {"action": "publish"})
        quiz.refresh_from_db()
        assert not quiz.is_published
        resp = client.get(url("preview", course, quiz))
        assert "faqat 1 ta" in resp.content.decode()

    def test_preview_shows_correct_answers_to_teacher(
        self, client, teacher, course, quiz, make_question
    ):
        quiz.quiz_questions.create(question=make_question(text="Ko'rib chiqish savoli"))
        client.force_login(teacher)
        content = client.get(url("preview", course, quiz)).content.decode()
        assert "Ko&#x27;rib chiqish savoli" in content and "bi-check-circle-fill" in content


class TestStudentView:
    def test_student_sees_only_published(
        self, client, student, teacher, course, quiz, make_question
    ):
        course.enroll(student)
        published = Quiz(
            owner=teacher,
            title="Ochiq test",
            is_published=True,
            opens_at=timezone.now() + timedelta(days=1),
        )
        published.context = course
        published.save()
        published.quiz_questions.create(question=make_question())
        client.force_login(student)

        content = client.get(url("list", course)).content.decode()
        assert "Ochiq test" in content and "Oraliq" not in content
        assert client.get(url("detail", course, quiz)).status_code == 404
        resp = client.get(url("detail", course, published))
        assert resp.status_code == 200
        assert "To&#x27;g&#x27;ri javob" not in resp.content.decode()  # javoblar ko'rinmaydi

    def test_non_member_forbidden(self, client, student, course, quiz):
        client.force_login(student)
        assert client.get(url("list", course)).status_code == 403
        assert client.get(url("detail", course, quiz)).status_code == 403
