from datetime import timedelta
from decimal import Decimal

import pytest
from django.core.management import call_command
from django.http import QueryDict
from django.utils import timezone

from apps.assessment import services
from apps.assessment.services import AssessmentError, AttemptClosedError, ResultStatus
from quizkit.models import Answer, Attempt

from .conftest import choice

pytestmark = pytest.mark.django_db


def form(**fields):
    data = QueryDict(mutable=True)
    for name, value in fields.items():
        data.setlist(name, value if isinstance(value, list) else [value])
    return data


class TestStart:
    def test_creates_attempt_with_frozen_order(self, quiz, enrolled, questions):
        attempt = services.start_attempt(quiz, enrolled)
        assert attempt.status == Attempt.Status.IN_PROGRESS
        assert attempt.question_order == [questions[k].pk for k in ("single", "multiple", "short")]
        assert attempt.max_score == Decimal("4")

    def test_returns_existing_active_attempt(self, quiz, enrolled):
        first = services.start_attempt(quiz, enrolled)
        assert services.start_attempt(quiz, enrolled) == first
        assert Attempt.objects.count() == 1

    def test_unpublished(self, quiz, enrolled):
        quiz.is_published = False
        quiz.save()
        with pytest.raises(AssessmentError, match="e'lon"):
            services.start_attempt(quiz, enrolled)

    def test_not_open_yet(self, quiz, enrolled):
        quiz.opens_at = timezone.now() + timedelta(hours=1)
        quiz.save()
        with pytest.raises(AssessmentError, match="ochiladi"):
            services.start_attempt(quiz, enrolled)

    def test_closed(self, quiz, enrolled):
        quiz.closes_at = timezone.now() - timedelta(minutes=1)
        quiz.save()
        with pytest.raises(AssessmentError, match="yopilgan"):
            services.start_attempt(quiz, enrolled)

    def test_attempt_limit(self, quiz, enrolled):
        for _ in range(2):
            services.submit_attempt(services.start_attempt(quiz, enrolled))
        assert services.attempts_left(quiz, enrolled) == 0
        with pytest.raises(AssessmentError, match="tugagan"):
            services.start_attempt(quiz, enrolled)

    def test_unlimited_attempts(self, quiz, enrolled):
        quiz.max_attempts = 0
        quiz.save()
        for _ in range(3):
            services.submit_attempt(services.start_attempt(quiz, enrolled))
        assert services.attempts_left(quiz, enrolled) is None

    def test_expired_active_attempt_is_closed_before_new_one(self, quiz, enrolled, past):
        old = services.start_attempt(quiz, enrolled, now=past(30))
        new = services.start_attempt(quiz, enrolled)
        old.refresh_from_db()
        assert old.status == Attempt.Status.EXPIRED
        assert new != old


class TestSaveAnswers:
    def test_saves_and_updates(self, quiz, enrolled, questions, correct_data):
        attempt = services.start_attempt(quiz, enrolled)
        assert services.save_answers(attempt, correct_data) == 3
        assert services.save_answers(attempt, correct_data) == 0  # o'zgarish yo'q
        short = Answer.objects.get(attempt=attempt, question=questions["short"])
        assert short.text_answer == "toshkent"

        single = questions["single"]
        services.save_answers(attempt, form(**{f"q-{single.pk}": str(choice(single, "5").pk)}))
        answer = Answer.objects.get(attempt=attempt, question=single)
        assert [c.text for c in answer.selected_choices.all()] == ["5"]
        # formada yo'q savollar javobi tozalanadi (forma har doim to'liq yuboriladi)
        assert not Answer.objects.get(attempt=attempt, question=questions["short"]).text_answer

    def test_ignores_foreign_and_extra_choices(self, quiz, enrolled, questions):
        attempt = services.start_attempt(quiz, enrolled)
        single, multiple = questions["single"], questions["multiple"]
        foreign = choice(multiple, "2").pk
        services.save_answers(
            attempt,
            form(
                **{
                    f"q-{single.pk}": [str(foreign), str(choice(single, "4").pk), "x"],
                    "q-999999": "1",
                }
            ),
        )
        answer = Answer.objects.get(attempt=attempt, question=single)
        assert [c.text for c in answer.selected_choices.all()] == ["4"]
        assert attempt.answers.count() == 1

    def test_single_choice_keeps_only_one(self, quiz, enrolled, questions):
        attempt = services.start_attempt(quiz, enrolled)
        single = questions["single"]
        ids = [str(c.pk) for c in single.choices.all()]
        services.save_answers(attempt, form(**{f"q-{single.pk}": ids}))
        assert Answer.objects.get(attempt=attempt).selected_choices.count() == 1

    def test_rejected_after_submit(self, quiz, enrolled, correct_data):
        attempt = services.start_attempt(quiz, enrolled)
        services.submit_attempt(attempt, correct_data)
        with pytest.raises(AttemptClosedError):
            services.save_answers(attempt, correct_data)


class TestSubmitAndTimeout:
    def test_submit_grades_attempt(self, quiz, enrolled, correct_data):
        attempt = services.submit_attempt(services.start_attempt(quiz, enrolled), correct_data)
        assert attempt.status == Attempt.Status.SUBMITTED
        assert attempt.score == Decimal("4")
        assert attempt.finished_at is not None

    def test_time_out_auto_submits_saved_answers(self, quiz, enrolled, correct_data, past):
        start = past(5)
        attempt = services.start_attempt(quiz, enrolled, now=start)
        services.save_answers(attempt, correct_data)
        later = start + timedelta(minutes=11)
        with pytest.raises(AttemptClosedError, match="avtomatik"):
            services.save_answers(attempt, QueryDict(), now=later)
        attempt.refresh_from_db()
        assert attempt.status == Attempt.Status.EXPIRED
        assert attempt.score == Decimal("4")  # vaqt tugashidan oldingi javoblar hisobga olinadi
        assert attempt.finished_at == start + timedelta(minutes=10)

    def test_submit_within_grace_period_is_accepted(self, quiz, enrolled, correct_data, past):
        start = past(20)
        attempt = services.start_attempt(quiz, enrolled, now=start)
        just_after = start + timedelta(minutes=10, seconds=2)
        attempt = services.submit_attempt(attempt, correct_data, now=just_after)
        assert attempt.status == Attempt.Status.EXPIRED
        assert attempt.score == Decimal("4")

    def test_quiz_close_date_limits_deadline(self, quiz, enrolled):
        quiz.closes_at = timezone.now() + timedelta(minutes=3)
        quiz.save()
        attempt = services.start_attempt(quiz, enrolled)
        assert services.attempt_deadline(attempt) == quiz.closes_at
        assert 170 <= services.remaining_seconds(attempt) <= 180

    def test_no_time_limit_never_expires(self, quiz, enrolled, past):
        quiz.time_limit_min = None
        quiz.save()
        attempt = services.start_attempt(quiz, enrolled, now=past(600))
        assert services.attempt_deadline(attempt) is None
        assert services.remaining_seconds(attempt) is None
        assert not services.finalize_expired(attempt)

    def test_close_expired_attempts_command(self, quiz, enrolled, student, make_user, past):
        services.start_attempt(quiz, enrolled, now=past(30))
        other = make_user()
        quiz.context.students.add(other)
        fresh = services.start_attempt(quiz, other)
        call_command("close_expired_attempts")
        assert Attempt.objects.filter(status=Attempt.Status.EXPIRED).count() == 1
        fresh.refresh_from_db()
        assert fresh.status == Attempt.Status.IN_PROGRESS


class TestManualScore:
    @pytest.fixture
    def graded(self, quiz, enrolled, questions):
        attempt = services.start_attempt(quiz, enrolled)
        data = form(**{f"q-{questions['short'].pk}": "Tashkent"})
        return services.submit_attempt(attempt, data)

    def short_answer(self, attempt, questions):
        return attempt.answers.select_related("question").get(question=questions["short"])

    def test_override_recalculates_total(self, graded, questions):
        assert graded.score == 0
        answer = self.short_answer(graded, questions)
        services.set_manual_score(answer, Decimal("1"))
        graded.refresh_from_db()
        assert graded.score == Decimal("1")
        answer.refresh_from_db()
        assert answer.final_score == Decimal("1")

        services.set_manual_score(answer, None)
        graded.refresh_from_db()
        assert graded.score == 0

    def test_out_of_range(self, graded, questions):
        with pytest.raises(AssessmentError, match="0 dan 1 gacha"):
            services.set_manual_score(self.short_answer(graded, questions), Decimal("2"))

    def test_only_short_questions(self, quiz, enrolled, questions, correct_data):
        attempt = services.submit_attempt(services.start_attempt(quiz, enrolled), correct_data)
        answer = attempt.answers.select_related("question").get(question=questions["single"])
        with pytest.raises(AssessmentError, match="qisqa javobli"):
            services.set_manual_score(answer, Decimal("0"))

    def test_not_while_in_progress(self, quiz, enrolled, questions, correct_data):
        attempt = services.start_attempt(quiz, enrolled)
        services.save_answers(attempt, correct_data)
        with pytest.raises(AssessmentError, match="yakunlanmagan"):
            services.set_manual_score(self.short_answer(attempt, questions), Decimal("1"))

    @pytest.mark.parametrize(
        ("raw", "expected"), [("", None), (" 0,5 ", Decimal("0.5")), ("1", Decimal("1"))]
    )
    def test_parse_score(self, raw, expected):
        assert services.parse_score(raw) == expected

    def test_parse_score_invalid(self):
        with pytest.raises(AssessmentError):
            services.parse_score("bir")


class TestResult:
    def test_statuses_and_counts(self, quiz, enrolled, questions):
        single, multiple = questions["single"], questions["multiple"]
        quiz.scoring = "partial"
        quiz.save()
        data = form(
            **{
                f"q-{single.pk}": str(choice(single, "4").pk),
                f"q-{multiple.pk}": [str(choice(multiple, "2").pk)],
            }
        )
        attempt = services.submit_attempt(services.start_attempt(quiz, enrolled), data)
        result = services.build_result(attempt)
        assert [r.status for r in result.rows] == [
            ResultStatus.CORRECT,
            ResultStatus.PARTIAL,
            ResultStatus.UNANSWERED,
        ]
        assert (result.correct_count, result.wrong_count, result.unanswered_count) == (1, 1, 1)
        assert attempt.score == Decimal("2")
        assert result.percent == 50

    def test_negative_total_is_not_below_zero(self, quiz, enrolled, questions):
        quiz.scoring = "negative"
        quiz.save()
        single = questions["single"]
        data = form(**{f"q-{single.pk}": str(choice(single, "5").pk)})
        attempt = services.submit_attempt(services.start_attempt(quiz, enrolled), data)
        assert attempt.score == 0
        assert services.build_result(attempt).rows[0].status == ResultStatus.WRONG
