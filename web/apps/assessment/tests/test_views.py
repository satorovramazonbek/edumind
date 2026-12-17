from datetime import timedelta
from decimal import Decimal

import pytest
from django.urls import reverse

from apps.accounts.models import Role
from apps.assessment import services
from quizkit.models import Attempt

from .conftest import choice

pytestmark = pytest.mark.django_db


def start_url(quiz):
    return reverse("assessment:start", args=[quiz.context_id, quiz.pk])


def aurl(name, attempt, *extra):
    return reverse(f"assessment:{name}", args=[attempt.pk, *extra])


@pytest.fixture
def attempt(quiz, enrolled):
    return services.start_attempt(quiz, enrolled)


@pytest.fixture
def student_client(client, enrolled):
    client.force_login(enrolled)
    return client


class TestStart:
    def test_student_starts_quiz(self, student_client, quiz):
        resp = student_client.post(start_url(quiz))
        attempt = Attempt.objects.get()
        assert resp.status_code == 302
        assert resp.url == aurl("take", attempt)

    def test_quiz_page_shows_start_button(self, student_client, quiz):
        resp = student_client.get(reverse("quizzes:detail", args=[quiz.context_id, quiz.pk]))
        assert "Testni boshlash" in resp.content.decode()

    def test_blocked_start_shows_reason(self, student_client, quiz):
        for _ in range(2):
            services.submit_attempt(services.start_attempt(quiz, quiz.context.students.get()))
        resp = student_client.post(start_url(quiz), follow=True)
        assert "Urinishlar soni tugagan" in resp.content.decode()
        assert Attempt.objects.count() == 2

    def test_unpublished_quiz_is_404(self, student_client, quiz):
        quiz.is_published = False
        quiz.save()
        assert student_client.post(start_url(quiz)).status_code == 404

    def test_outsider_cannot_start(self, client, quiz, make_user):
        client.force_login(make_user(Role.STUDENT))
        assert client.post(start_url(quiz)).status_code == 403

    def test_teacher_cannot_start(self, client, quiz, teacher):
        client.force_login(teacher)
        assert client.post(start_url(quiz)).status_code == 403


class TestTake:
    def test_page_is_not_cached(self, student_client, attempt):
        """Topshirilgandan keyin "Orqaga" keshdagi savollarni ochmaydi."""
        resp = student_client.get(reverse("assessment:take", args=[attempt.pk]))
        assert "no-store" in resp["Cache-Control"]

    def test_page_does_not_leak_correct_answers(self, student_client, attempt, questions):
        html = student_client.get(aurl("take", attempt)).content.decode()
        assert "2 + 2 = ?" in html
        assert "is_correct" not in html
        assert "Toshkent" not in html  # qisqa javobning to'g'ri matni
        assert "Oddiy qo'shish" not in html  # izoh

    def test_other_student_cannot_open(self, client, attempt, quiz, make_user):
        intruder = make_user(Role.STUDENT)
        quiz.context.students.add(intruder)
        client.force_login(intruder)
        assert client.get(aurl("take", attempt)).status_code == 403
        assert client.post(aurl("autosave", attempt)).status_code == 403

    def test_save_button(self, student_client, attempt, questions):
        single = questions["single"]
        resp = student_client.post(
            aurl("take", attempt), {f"q-{single.pk}": choice(single, "4").pk}
        )
        assert resp.status_code == 302
        assert attempt.answers.get().selected_choices.get().text == "4"

    def test_autosave_returns_json(self, student_client, attempt, questions):
        short = questions["short"]
        resp = student_client.post(aurl("autosave", attempt), {f"q-{short.pk}": "Toshkent"})
        data = resp.json()
        assert data["ok"] is True and data["changed"] == 1
        assert 590 <= data["remaining"] <= 600

    def test_autosave_after_timeout_returns_409(self, student_client, attempt):
        Attempt.objects.filter(pk=attempt.pk).update(
            started_at=attempt.started_at - timedelta(minutes=15)
        )
        resp = student_client.post(aurl("autosave", attempt), {})
        assert resp.status_code == 409
        assert resp.json()["redirect"] == aurl("result", attempt)
        attempt.refresh_from_db()
        assert attempt.status == Attempt.Status.EXPIRED

    def test_opening_after_timeout_auto_submits(self, student_client, attempt, correct_data):
        services.save_answers(attempt, correct_data)
        Attempt.objects.filter(pk=attempt.pk).update(
            started_at=attempt.started_at - timedelta(minutes=15)
        )
        resp = student_client.get(aurl("take", attempt), follow=True)
        assert resp.redirect_chain[-1][0] == aurl("result", attempt)
        assert "avtomatik topshirildi" in resp.content.decode()
        attempt.refresh_from_db()
        assert attempt.status == Attempt.Status.EXPIRED
        assert attempt.score == Decimal("4")

    def test_finished_attempt_redirects_to_result(self, student_client, attempt):
        services.submit_attempt(attempt)
        assert student_client.get(aurl("take", attempt)).url == aurl("result", attempt)


class TestSubmitAndResult:
    def test_submit_then_result(self, student_client, attempt, correct_data):
        resp = student_client.post(aurl("submit", attempt), dict(correct_data.lists()), follow=True)
        html = resp.content.decode()
        assert "Test topshirildi" in html
        assert "100%" in html
        attempt.refresh_from_db()
        assert attempt.status == Attempt.Status.SUBMITTED

    def test_second_submit_is_rejected(self, student_client, attempt, correct_data):
        student_client.post(aurl("submit", attempt), dict(correct_data.lists()))
        resp = student_client.post(aurl("submit", attempt), {}, follow=True)
        assert "yakunlangan" in resp.content.decode()
        attempt.refresh_from_db()
        assert attempt.score == Decimal("4")

    def test_result_hides_key_unless_allowed(self, student_client, attempt, quiz):
        services.submit_attempt(attempt)
        html = student_client.get(aurl("result", attempt)).content.decode()
        assert "Oddiy qo'shish" not in html
        assert "Toshkent" not in html
        assert "ruxsat bermagan" in html

        quiz.show_explanations = True
        quiz.save()
        html = student_client.get(aurl("result", attempt)).content.decode()
        assert "Oddiy qo&#x27;shish" in html
        assert "Toshkent" in html

    def test_result_links_to_topic_chart(self, client, student_client, attempt, teacher):
        services.submit_attempt(attempt)
        course = attempt.quiz.context
        html = student_client.get(aurl("result", attempt)).content.decode()
        assert reverse("reports:my_topics", args=[course.pk]) in html

        client.force_login(teacher)
        html = client.get(aurl("result", attempt)).content.decode()
        assert reverse("reports:student_topics", args=[course.pk, attempt.user.pk]) in html

        # Kursdan chiqarilgan talabaning grafigi ochilmaydi — havola ham yo'q
        course.students.remove(attempt.user)
        html = client.get(aurl("result", attempt)).content.decode()
        assert "/topics/" not in html

    def test_in_progress_result_redirects_student_to_take(self, student_client, attempt):
        assert student_client.get(aurl("result", attempt)).url == aurl("take", attempt)

    def test_other_student_cannot_see_result(self, client, attempt, make_user, quiz):
        services.submit_attempt(attempt)
        intruder = make_user(Role.STUDENT)
        quiz.context.students.add(intruder)
        client.force_login(intruder)
        assert client.get(aurl("result", attempt)).status_code == 403


class TestTeacher:
    @pytest.fixture
    def graded(self, attempt, questions):
        data = {f"q-{questions['short'].pk}": "Tashkent"}
        from django.http import QueryDict

        qd = QueryDict(mutable=True)
        qd.update(data)
        return services.submit_attempt(attempt, qd)

    def test_attempts_list(self, client, teacher, quiz, graded):
        client.force_login(teacher)
        resp = client.get(reverse("assessment:quiz_attempts", args=[quiz.context_id, quiz.pk]))
        html = resp.content.decode()
        assert resp.status_code == 200
        assert "Talaba" in html
        assert "1 ta qisqa javobni ko" in html

    def test_attempts_list_closes_expired(self, client, teacher, quiz, attempt):
        Attempt.objects.filter(pk=attempt.pk).update(
            started_at=attempt.started_at - timedelta(minutes=15)
        )
        client.force_login(teacher)
        client.get(reverse("assessment:quiz_attempts", args=[quiz.context_id, quiz.pk]))
        attempt.refresh_from_db()
        assert attempt.status == Attempt.Status.EXPIRED

    def test_teacher_sees_key_and_grade_form(self, client, teacher, graded):
        client.force_login(teacher)
        html = client.get(aurl("result", graded)).content.decode()
        assert "Toshkent" in html
        assert 'name="score"' in html

    def test_manual_score(self, client, teacher, graded, questions):
        answer = graded.answers.get(question=questions["short"])
        client.force_login(teacher)
        resp = client.post(aurl("manual_score", graded, answer.pk), {"score": "1"})
        assert resp.status_code == 302
        graded.refresh_from_db()
        assert graded.score == Decimal("1")

    def test_manual_score_invalid_value(self, client, teacher, graded, questions):
        answer = graded.answers.get(question=questions["short"])
        client.force_login(teacher)
        resp = client.post(aurl("manual_score", graded, answer.pk), {"score": "5"}, follow=True)
        assert "gacha" in resp.content.decode()
        graded.refresh_from_db()
        assert graded.score == 0

    def test_other_teacher_forbidden(self, client, other_teacher, graded, questions, quiz):
        answer = graded.answers.get(question=questions["short"])
        client.force_login(other_teacher)
        assert (
            client.post(aurl("manual_score", graded, answer.pk), {"score": "1"}).status_code == 403
        )
        assert client.get(aurl("result", graded)).status_code == 403
        url = reverse("assessment:quiz_attempts", args=[quiz.context_id, quiz.pk])
        assert client.get(url).status_code == 403

    def test_student_cannot_grade(self, student_client, graded, questions):
        answer = graded.answers.get(question=questions["short"])
        resp = student_client.post(aurl("manual_score", graded, answer.pk), {"score": "1"})
        assert resp.status_code == 403
