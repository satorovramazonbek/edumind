import csv
import io
from datetime import timedelta
from decimal import Decimal

import pytest
from django.http import QueryDict
from django.urls import reverse
from openpyxl import load_workbook

from apps.accounts.models import Role
from apps.assessment import services as assessment
from apps.courses.models import Course, Topic
from apps.reports import services
from apps.reports.services import StudentStatus
from quizkit.models import Attempt, Choice, Question, QuestionType, Quiz
from quizkit.services import set_manual_questions

pytestmark = pytest.mark.django_db


def make_question(teacher, course, text, qtype=QuestionType.SINGLE):
    q = Question(owner=teacher, type=qtype, text=text)
    q.context = course
    q.save()
    if qtype == QuestionType.SHORT:
        Choice.objects.create(question=q, text="Toshkent", is_correct=True)
    else:
        Choice.objects.create(question=q, text="to'g'ri", is_correct=True, order=0)
        Choice.objects.create(question=q, text="xato", is_correct=False, order=1)
    return q


@pytest.fixture
def questions(teacher, course):
    return [
        make_question(teacher, course, "Oson savol"),
        make_question(teacher, course, "Qiyin savol"),
        make_question(teacher, course, "Poytaxt?", QuestionType.SHORT),
    ]


@pytest.fixture
def quiz(teacher, course, questions):
    q = Quiz(
        owner=teacher,
        title="Oraliq nazorat",
        time_limit_min=10,
        max_attempts=0,
        shuffle=False,
        shuffle_choices=False,
        is_published=True,
    )
    q.context = course
    q.save()
    set_manual_questions(q, [x.pk for x in questions])
    return q


@pytest.fixture
def students(course, make_user):
    users = [make_user(Role.STUDENT, full_name=n) for n in ("Ali", "Bobur", "Dilnoza", "Zarina")]
    course.students.add(*users)
    return users


def answers(questions, *, easy=True, hard=False, short=""):
    data = QueryDict(mutable=True)
    for q, ok in ((questions[0], easy), (questions[1], hard)):
        if ok is not None:
            data[f"q-{q.pk}"] = str(q.choices.get(is_correct=ok).pk)
    data[f"q-{questions[2].pk}"] = short
    return data


@pytest.fixture
def taken(quiz, students, questions):
    """Ali: 2 urinish (1 va 3 ball), Bobur: 1 urinish (1 ball, qiyin savol javobsiz),
    Dilnoza: yechmoqda, Zarina: boshlamagan."""
    ali, bobur, dilnoza, _ = students
    assessment.submit_attempt(assessment.start_attempt(quiz, ali), answers(questions))
    assessment.submit_attempt(
        assessment.start_attempt(quiz, ali), answers(questions, hard=True, short="toshkent")
    )
    assessment.submit_attempt(assessment.start_attempt(quiz, bobur), answers(questions, hard=None))
    assessment.start_attempt(quiz, dilnoza)
    return students


class TestQuizReport:
    def test_students_best_attempt_and_statuses(self, quiz, course, taken):
        report = services.quiz_report(quiz, course)
        rows = {r.student.full_name: r for r in report.students}
        assert rows["Ali"].attempts == 2
        assert rows["Ali"].best.score == Decimal("3")
        assert rows["Ali"].percent == 100
        assert rows["Bobur"].best.score == Decimal("1")
        assert rows["Dilnoza"].status == StudentStatus.IN_PROGRESS
        assert rows["Zarina"].status == StudentStatus.NOT_STARTED
        assert [r.student.full_name for r in report.not_submitted] == ["Dilnoza", "Zarina"]

    def test_averages(self, quiz, course, taken):
        report = services.quiz_report(quiz, course)
        assert report.average_score == Decimal("2.00")  # (3 + 1) / 2
        assert report.average_max_score == Decimal("3.00")
        assert report.average_percent == 67  # (100% + 33.3%) / 2
        assert report.finished_attempts == 3

    def test_hardest_questions(self, quiz, course, taken, questions):
        report = services.quiz_report(quiz, course)
        by_text = {s.question.text: s for s in report.questions}
        hard, short, easy = by_text["Qiyin savol"], by_text["Poytaxt?"], by_text["Oson savol"]
        assert (hard.asked, hard.correct, hard.unanswered, hard.error_rate) == (3, 1, 1, 67)
        assert (short.wrong, short.unanswered) == (2, 2)
        assert easy.wrong == 0
        # xato foizi teng bo'lsa — xatolar soni, keyin savol tartibi bo'yicha
        assert [s.question.text for s in report.hardest] == ["Qiyin savol", "Poytaxt?"]

    def test_manual_override_counts_as_correct(self, quiz, course, students, questions):
        attempt = assessment.submit_attempt(
            assessment.start_attempt(quiz, students[0]), answers(questions, short="Tashkent")
        )
        answer = attempt.answers.select_related("question").get(question=questions[2])
        assessment.set_manual_score(answer, Decimal("1"))
        stat = next(
            s for s in services.quiz_report(quiz, course).questions if s.question == questions[2]
        )
        assert stat.correct == 1

    def test_expired_attempts_are_finalized(self, quiz, course, students):
        attempt = assessment.start_attempt(quiz, students[0])
        Attempt.objects.filter(pk=attempt.pk).update(
            started_at=attempt.started_at - timedelta(minutes=20)
        )
        report = services.quiz_report(quiz, course)
        assert report.students[0].status == StudentStatus.SUBMITTED
        attempt.refresh_from_db()
        assert attempt.status == Attempt.Status.EXPIRED

    def test_empty_report(self, quiz, course):
        report = services.quiz_report(quiz, course)
        assert report.average_score is None and report.average_percent is None
        assert report.hardest == []

    def test_course_report(self, quiz, course, taken):
        (summary,) = services.course_report(course)
        assert (summary.submitted_count, summary.student_count) == (2, 4)


class TestExport:
    def test_results_xlsx(self, quiz, course, taken):
        export = services.export_quiz_report(services.quiz_report(quiz, course), "xlsx")
        assert export.filename == "oraliq-nazorat-natijalar.xlsx"
        sheet = load_workbook(io.BytesIO(export.content)).active
        rows = list(sheet.iter_rows(values_only=True))
        assert rows[0][:3] == ("Talaba", "Email", "Holat")
        assert rows[1][0] == "Ali" and rows[1][4] == 3 and rows[1][6] == 100
        assert rows[4][2] == "Topshirmagan" and rows[4][4] is None

    def test_questions_csv(self, quiz, course, taken):
        export = services.export_quiz_report(
            services.quiz_report(quiz, course), "csv", kind="questions"
        )
        rows = list(csv.reader(io.StringIO(export.content.decode("utf-8-sig"))))
        assert rows[0][0] == "Savol"
        assert rows[1][0] == "Qiyin savol" and rows[1][-1] == "67"
        assert export.content_type.startswith("text/csv")

    @pytest.mark.parametrize(("fmt", "kind"), [("pdf", "results"), ("csv", "grades")])
    def test_invalid_options(self, quiz, course, fmt, kind):
        from django.core.exceptions import ValidationError

        with pytest.raises(ValidationError):
            services.export_quiz_report(services.quiz_report(quiz, course), fmt, kind)


class TestViews:
    def url(self, name, quiz):
        return reverse(f"reports:{name}", args=[quiz.context_id, quiz.pk])

    def test_teacher_sees_quiz_report(self, client, teacher, quiz, taken):
        client.force_login(teacher)
        html = client.get(self.url("quiz", quiz)).content.decode()
        assert "Eng ko'p xato qilingan savollar" in html
        assert "Zarina" in html and "Yechmoqda" in html
        assert "67%" in html

    def test_course_report_page(self, client, teacher, quiz, taken, course):
        client.force_login(teacher)
        resp = client.get(reverse("reports:course", args=[course.pk]))
        assert resp.status_code == 200
        assert "2 / 4" in resp.content.decode()

    def test_export_download(self, client, teacher, quiz, taken):
        client.force_login(teacher)
        resp = client.get(self.url("export", quiz), {"format": "csv", "kind": "results"})
        assert resp.status_code == 200
        assert 'attachment; filename="oraliq-nazorat-natijalar.csv"' == resp["Content-Disposition"]
        assert "Ali" in resp.content.decode("utf-8-sig")

    def test_export_bad_format_is_404(self, client, teacher, quiz):
        client.force_login(teacher)
        assert client.get(self.url("export", quiz), {"format": "pdf"}).status_code == 404

    @pytest.mark.parametrize("who", ["student", "other_teacher"])
    def test_forbidden(self, client, request, quiz, students, course, who):
        user = students[0] if who == "student" else request.getfixturevalue("other_teacher")
        client.force_login(user)
        assert client.get(self.url("quiz", quiz)).status_code == 403
        assert client.get(self.url("export", quiz)).status_code == 403
        assert client.get(reverse("reports:course", args=[course.pk])).status_code == 403


def test_percent_is_the_same_in_result_and_report(quiz, student):
    """Talaba natijasi va o'qituvchi hisobotidagi foiz bir xil yaxlitlanadi."""
    attempt = Attempt(quiz=quiz, user=student, score=Decimal("2.5"), max_score=Decimal("4"))
    result = assessment.AttemptResult(attempt, [])
    row = services.StudentRow(student, best=attempt)
    assert result.percent == row.percent == 63


def test_error_rate_rounds_half_up(questions):
    assert services.QuestionStat(questions[0], asked=8, correct=3).error_rate == 63  # 62,5


# ---------------------------------------------------------------- Mavzular grafigi


@pytest.fixture
def topics(course, questions):
    """Oson va qiyin savol — "Ro'yxatlar", poytaxt — "Satrlar", "Lug'atlar"da savol yo'q."""
    lists, strings, dicts = (
        Topic.objects.create(course=course, title=t) for t in ("Ro'yxatlar", "Satrlar", "Lug'atlar")
    )
    for q, topic in zip(questions, (lists, lists, strings), strict=True):
        q.topic = topic
        q.save()
    return lists, strings, dicts


def percents(report):
    return [(t.title, t.percent) for t in report.topics]


class TestStudentTopicReport:
    def test_best_attempt_per_topic(self, course, topics, taken):
        ali, bobur = taken[0], taken[1]
        report = services.student_topic_report(course, ali)
        assert report.quizzes == 1
        assert percents(report) == [("Ro'yxatlar", 100), ("Satrlar", 100), ("Lug'atlar", None)]

        report = services.student_topic_report(course, bobur)
        lists, strings, _ = report.topics
        assert (lists.questions, lists.correct, lists.earned, lists.possible) == (2, 1, 1, 2)
        assert (lists.percent, lists.level) == (50, "fair")
        assert (strings.percent, strings.level) == (0, "weak")
        assert report.weakest is strings
        total = report.total
        assert (total.questions, total.correct, total.earned, total.possible) == (3, 1, 1, 3)
        assert total.percent == 33  # quiz_report dagi Bobur foizi bilan bir xil
        assert services.student_topic_report(course, ali).total.percent == 100

    def test_not_started_and_in_progress_have_no_data(self, course, topics, taken):
        for student in taken[2:]:
            report = services.student_topic_report(course, student)
            assert report.with_data == []
            assert report.quizzes == 0
            assert report.weakest is None

    def test_questions_without_course_topic_are_grouped_last(
        self, quiz, course, topics, students, questions, other_teacher
    ):
        questions[2].topic = None
        questions[2].save()
        assessment.submit_attempt(
            assessment.start_attempt(quiz, students[0]), answers(questions, short="Toshkent")
        )
        report = services.student_topic_report(course, students[0])
        assert percents(report)[-1] == ("Mavzusiz savollar", 100)
        assert len(report.topics) == 4

    def test_manual_override_is_counted(self, quiz, course, topics, students, questions):
        attempt = assessment.submit_attempt(
            assessment.start_attempt(quiz, students[0]), answers(questions, short="Tashkent")
        )
        answer = attempt.answers.select_related("question").get(question=questions[2])
        assessment.set_manual_score(answer, Decimal("1"))
        report = services.student_topic_report(course, students[0])
        assert report.topics[1].percent == 100

    def test_expired_attempt_is_finalized(self, quiz, course, topics, students):
        attempt = assessment.start_attempt(quiz, students[0])
        Attempt.objects.filter(pk=attempt.pk).update(
            started_at=attempt.started_at - timedelta(minutes=20)
        )
        report = services.student_topic_report(course, students[0])
        assert report.quizzes == 1
        assert report.topics[0].percent == 0

    def test_other_courses_are_ignored(self, teacher, course, topics, taken):
        other = Course.objects.create(owner=teacher, title="Boshqa kurs")
        other.students.add(taken[0])
        report = services.student_topic_report(other, taken[0])
        assert report.topics == []
        assert report.quizzes == 0


class TestStudentTopicViews:
    def test_student_sees_own_chart(self, client, course, topics, taken):
        client.force_login(taken[1])
        response = client.get(reverse("reports:my_topics", args=[course.pk]))
        assert response.status_code == 200
        content = response.content.decode()
        assert "Ro&#x27;yxatlar" in content and "50%" in content
        assert "Eng past natija" in content
        assert "Umumiy natija" in content and "33%" in content

    def test_empty_state(self, client, course, topics, students):
        client.force_login(students[3])
        response = client.get(reverse("reports:my_topics", args=[course.pk]))
        assert "Hali birorta testni topshirmagansiz" in response.content.decode()

    def test_only_enrolled_students(self, client, course, teacher, make_user):
        url = reverse("reports:my_topics", args=[course.pk])
        client.force_login(make_user(Role.STUDENT))
        assert client.get(url).status_code == 403
        client.force_login(teacher)
        assert client.get(url).status_code == 403

    def test_teacher_sees_student_chart(self, client, course, teacher, topics, taken):
        client.force_login(teacher)
        url = reverse("reports:student_topics", args=[course.pk, taken[0].pk])
        response = client.get(url)
        assert response.status_code == 200
        assert "Ali" in response.content.decode()

    def test_teacher_access_rules(
        self, client, course, teacher, other_teacher, students, make_user
    ):
        url = reverse("reports:student_topics", args=[course.pk, students[0].pk])
        client.force_login(other_teacher)
        assert client.get(url).status_code == 403
        client.force_login(students[0])
        assert client.get(url).status_code == 403
        client.force_login(teacher)
        outsider = make_user(Role.STUDENT)
        assert (
            client.get(reverse("reports:student_topics", args=[course.pk, outsider.pk])).status_code
            == 404
        )

    def test_links(self, client, course, teacher, quiz, taken):
        client.force_login(taken[0])
        detail = client.get(reverse("courses:detail", args=[course.pk])).content.decode()
        assert reverse("reports:my_topics", args=[course.pk]) in detail
        client.force_login(teacher)
        detail = client.get(reverse("courses:detail", args=[course.pk])).content.decode()
        assert reverse("reports:my_topics", args=[course.pk]) not in detail
        report = client.get(reverse("reports:quiz", args=[course.pk, quiz.pk])).content.decode()
        assert reverse("reports:student_topics", args=[course.pk, taken[0].pk]) in report
