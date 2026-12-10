"""Test uchun savollar to'plamini tuzish (qo'lda yoki qoida bo'yicha tasodifiy)."""

from __future__ import annotations

import random
from dataclasses import dataclass

from .models import Question, Quiz, QuizRule


class InsufficientQuestionsError(Exception):
    """Qoidani bajarish uchun bankda savol yetarli emas."""

    def __init__(self, problems: list[RuleProblem]):
        self.problems = problems
        super().__init__("; ".join(str(p) for p in problems))


@dataclass(frozen=True, slots=True)
class RuleProblem:
    rule: QuizRule
    available: int

    def __str__(self) -> str:
        return f"«{self.rule}»: bankda faqat {self.available} ta mos savol bor"


def question_bank(quiz: Quiz):
    """Test tuzish mumkin bo'lgan savollar — test konteksti (kursi) savollari."""
    qs = Question.objects.all()
    if quiz.context_type_id:
        qs = qs.filter(context_type_id=quiz.context_type_id, context_id=quiz.context_id)
    return qs


def rule_queryset(quiz: Quiz, rule: QuizRule):
    qs = question_bank(quiz)
    if rule.topic_type_id:
        qs = qs.filter(topic_type_id=rule.topic_type_id, topic_id=rule.topic_id)
    if rule.difficulty:
        qs = qs.filter(difficulty=rule.difficulty)
    return qs


def check_rules(quiz: Quiz) -> list[RuleProblem]:
    """Har bir qoida uchun yetarli savol bormi (qoidalar kesishishini hisobga olib)."""
    problems: list[RuleProblem] = []
    used: set[int] = set()
    for rule in quiz.rules.all():
        ids = list(rule_queryset(quiz, rule).exclude(pk__in=used).values_list("pk", flat=True))
        if len(ids) < rule.count:
            problems.append(RuleProblem(rule, len(ids)))
        used.update(ids[: rule.count])
    return problems


def validate_for_publish(quiz: Quiz) -> list[str]:
    """Testni e'lon qilishdan oldingi tekshiruv. Xatolar ro'yxatini qaytaradi."""
    errors: list[str] = []
    if quiz.is_random:
        if not quiz.rules.exists():
            errors.append("Kamida bitta tanlash qoidasi qo'shing.")
        errors.extend(str(p) for p in check_rules(quiz))
    elif not quiz.quiz_questions.exists():
        errors.append("Testga kamida bitta savol qo'shing.")
    return errors


def build_question_set(quiz: Quiz, rng: random.Random | None = None) -> list[Question]:
    """Bitta urinish uchun savollar ro'yxati.

    * qo'lda tanlangan testda — belgilangan tartibda;
    * tasodifiy testda — har bir qoidadan ``count`` ta, takrorlanmasdan;
    * ``quiz.shuffle`` yoqilgan bo'lsa tartib aralashtiriladi.
    """
    rng = rng or random.SystemRandom()
    if quiz.is_random:
        chosen: list[int] = []
        problems: list[RuleProblem] = []
        for rule in quiz.rules.all():
            ids = list(
                rule_queryset(quiz, rule).exclude(pk__in=chosen).values_list("pk", flat=True)
            )
            if len(ids) < rule.count:
                problems.append(RuleProblem(rule, len(ids)))
                continue
            chosen.extend(rng.sample(ids, rule.count))
        if problems:
            raise InsufficientQuestionsError(problems)
        by_id = Question.objects.prefetch_related("choices").in_bulk(chosen)
        questions = [by_id[pk] for pk in chosen]
    else:
        questions = [
            qq.question
            for qq in quiz.quiz_questions.select_related("question").prefetch_related(
                "question__choices"
            )
        ]
    if quiz.shuffle:
        rng.shuffle(questions)
    return questions


def choice_order(question: Question, shuffle: bool, rng: random.Random | None = None) -> list[int]:
    """Savol variantlari tartibi (ID'lar ro'yxati)."""
    ids = [c.pk for c in question.choices.all()]
    if shuffle and question.type != "true_false":
        (rng or random.SystemRandom()).shuffle(ids)
    return ids
