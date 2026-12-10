"""Test va urinishlar bilan ishlovchi servis funksiyalari."""

from __future__ import annotations

import random
from decimal import Decimal

from django.db import transaction
from django.utils import timezone

from .models import Attempt, Quiz, QuizQuestion
from .scoring import QuestionData
from .selectors import build_question_set, choice_order, validate_for_publish
from .signals import attempt_graded, quiz_published


class PublishError(Exception):
    def __init__(self, errors: list[str]):
        self.errors = errors
        super().__init__("; ".join(errors))


@transaction.atomic
def set_manual_questions(quiz: Quiz, question_ids: list[int]) -> None:
    """Qo'lda tanlangan savollarni berilgan tartibda saqlaydi."""
    quiz.quiz_questions.all().delete()
    QuizQuestion.objects.bulk_create(
        QuizQuestion(quiz=quiz, question_id=qid, order=i) for i, qid in enumerate(question_ids, 1)
    )


def publish_quiz(quiz: Quiz) -> Quiz:
    """Testni tekshirib e'lon qiladi va ``quiz_published`` signalini yuboradi."""
    errors = validate_for_publish(quiz)
    if errors:
        raise PublishError(errors)
    if not quiz.is_published:
        quiz.is_published = True
        quiz.save(update_fields=["is_published", "updated_at"])
        quiz_published.send(sender=Quiz, quiz=quiz)
    return quiz


def unpublish_quiz(quiz: Quiz) -> Quiz:
    quiz.is_published = False
    quiz.save(update_fields=["is_published", "updated_at"])
    return quiz


def preview_questions(quiz: Quiz, rng: random.Random | None = None):
    """O'qituvchi uchun: talabaga tushishi mumkin bo'lgan savollar namunasi."""
    rng = rng or random.SystemRandom()
    result = []
    for question in build_question_set(quiz, rng):
        by_id = {c.pk: c for c in question.choices.all()}
        order = choice_order(question, quiz.shuffle_choices, rng)
        result.append((question, [by_id[pk] for pk in order]))
    return result


@transaction.atomic
def create_attempt(quiz: Quiz, user, rng: random.Random | None = None) -> Attempt:
    """Urinish yaratadi va savollar/variantlar tartibini muzlatadi."""
    rng = rng or random.SystemRandom()
    questions = build_question_set(quiz, rng)
    return Attempt.objects.create(
        quiz=quiz,
        user=user,
        max_score=sum((Decimal(q.points) for q in questions), Decimal(0)),
        question_order=[q.pk for q in questions],
        choice_order={str(q.pk): choice_order(q, quiz.shuffle_choices, rng) for q in questions},
    )


@transaction.atomic
def grade_attempt(attempt: Attempt, *, status: str = Attempt.Status.SUBMITTED) -> Attempt:
    """Urinishni testning baholash strategiyasi bilan baholaydi.

    Qo'lda qo'yilgan ball (``manual_override``) saqlanib qoladi. Umumiy ball 0 dan kam bo'lmaydi.
    """
    strategy = attempt.quiz.get_scoring_strategy()
    total = Decimal(0)
    answers = attempt.answers.select_related("question").prefetch_related(
        "selected_choices", "question__choices"
    )
    for answer in answers:
        data = QuestionData.from_question(answer.question)
        answer.score = strategy.score(
            data, [c.pk for c in answer.selected_choices.all()], answer.text_answer
        )
        answer.save(update_fields=["score"])
        total += answer.final_score
    attempt.score = max(total, Decimal(0))
    attempt.status = status
    attempt.finished_at = attempt.finished_at or timezone.now()
    attempt.save(update_fields=["score", "status", "finished_at"])
    transaction.on_commit(lambda: attempt_graded.send(sender=Attempt, attempt=attempt))
    return attempt
