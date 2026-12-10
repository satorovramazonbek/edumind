"""Baholash strategiyalari (Strategy pattern) va ularning reestri (Factory).

Har bir strategiya bitta savolga berilgan javob uchun ball hisoblaydi. Yangi usul
qo'shish uchun ``ScoringStrategy`` dan meros olib ``@register_scoring`` bilan
belgilash kifoya — modellar, formalar va view'lar o'zgarmaydi::

    @register_scoring
    class Strict(ScoringStrategy):
        name = "strict"
        label = "Qattiq"

        def score_choices(self, *, correct, selected, total, points):
            ...

Strategiyalar Django modellarini bilmaydi: ular ``QuestionData`` / to'plamlar bilan ishlaydi,
shuning uchun bazasiz test qilinadi.
"""

from __future__ import annotations

import re
from abc import ABC, abstractmethod
from collections.abc import Iterable
from dataclasses import dataclass, field
from decimal import ROUND_HALF_UP, Decimal

TWO_PLACES = Decimal("0.01")


@dataclass(frozen=True, slots=True)
class QuestionData:
    """Baholash uchun kerakli savol ma'lumotlari."""

    type: str
    points: Decimal
    correct_ids: frozenset[int] = frozenset()
    all_ids: frozenset[int] = frozenset()
    accepted_answers: tuple[str, ...] = field(default_factory=tuple)

    @classmethod
    def from_question(cls, question) -> QuestionData:
        choices = list(question.choices.all())
        correct = frozenset(c.pk for c in choices if c.is_correct)
        return cls(
            type=question.type,
            points=Decimal(question.points),
            correct_ids=correct,
            all_ids=frozenset(c.pk for c in choices),
            accepted_answers=tuple(c.text for c in choices if c.is_correct),
        )


def normalize_text(value: str) -> str:
    """Qisqa javobni solishtirish uchun: kichik harf, ortiqcha bo'shliqlarsiz."""
    return re.sub(r"\s+", " ", (value or "").strip()).casefold()


def _q(value: Decimal | float | int) -> Decimal:
    return Decimal(value).quantize(TWO_PLACES, rounding=ROUND_HALF_UP)


class ScoringStrategy(ABC):
    name: str = ""
    label: str = ""

    def score(
        self,
        question: QuestionData,
        selected_ids: Iterable[int] = (),
        text_answer: str = "",
    ) -> Decimal:
        if question.type == "short":
            result = self.score_text(question=question, text_answer=text_answer)
        else:
            result = self.score_choices(
                correct=question.correct_ids,
                selected=frozenset(selected_ids) & question.all_ids,
                total=len(question.all_ids),
                points=question.points,
            )
        return _q(result)

    def score_text(self, *, question: QuestionData, text_answer: str) -> Decimal:
        given = normalize_text(text_answer)
        if not given:
            return Decimal(0)
        accepted = {normalize_text(a) for a in question.accepted_answers}
        return question.points if given in accepted else self.wrong_text_penalty(question)

    def wrong_text_penalty(self, question: QuestionData) -> Decimal:
        return Decimal(0)

    @abstractmethod
    def score_choices(
        self, *, correct: frozenset[int], selected: frozenset[int], total: int, points: Decimal
    ) -> Decimal:
        """Variantli savol uchun ball."""


_REGISTRY: dict[str, type[ScoringStrategy]] = {}


def register_scoring(cls: type[ScoringStrategy]) -> type[ScoringStrategy]:
    if not cls.name:
        raise ValueError("Strategiyada 'name' bo'lishi shart")
    _REGISTRY[cls.name] = cls
    return cls


def get_scoring(name: str) -> ScoringStrategy:
    try:
        return _REGISTRY[name]()
    except KeyError as exc:
        raise ValueError(
            f"Noma'lum baholash usuli: {name!r}. Mavjudlari: {', '.join(sorted(_REGISTRY))}"
        ) from exc


def scoring_choices() -> list[tuple[str, str]]:
    """Model/forma ``choices`` uchun (callable — yangi strategiyalar avtomatik qo'shiladi)."""
    return [(name, cls.label) for name, cls in _REGISTRY.items()]


# ---------------------------------------------------------------- Strategiyalar


@register_scoring
class AllOrNothing(ScoringStrategy):
    """Javob to'liq to'g'ri bo'lsa — to'liq ball, aks holda 0."""

    name = "all_or_nothing"
    label = "Hammasi yoki hech narsa"

    def score_choices(self, *, correct, selected, total, points):
        return points if selected and selected == correct else Decimal(0)


@register_scoring
class PartialCredit(ScoringStrategy):
    """Ko'p javobli savolda har bir to'g'ri belgi ulush beradi, noto'g'ri belgi ulush ayiradi.

    ``ball = points * max(0, to'g'ri_belgilar/jami_to'g'ri - noto'g'ri_belgilar/jami_noto'g'ri)``.
    Bir javobli savollarda "hammasi yoki hech narsa" bilan bir xil ishlaydi.
    """

    name = "partial"
    label = "Qisman ball"

    def score_choices(self, *, correct, selected, total, points):
        if not correct or not selected:
            return Decimal(0)
        hits = len(selected & correct)
        wrong = len(selected - correct)
        incorrect_total = total - len(correct)
        fraction = Decimal(hits) / len(correct)
        if incorrect_total:
            fraction -= Decimal(wrong) / incorrect_total
        elif wrong:
            fraction = Decimal(0)
        return points * max(Decimal(0), fraction)


@register_scoring
class NegativeMarking(ScoringStrategy):
    """To'g'ri javob — to'liq ball, noto'g'ri javob — manfiy ball, javobsiz — 0.

    Ayiriladigan ulush ``QUIZKIT["NEGATIVE_MARKING_PENALTY"]`` (standart 0.25).
    """

    name = "negative"
    label = "Noto'g'ri javob uchun manfiy ball"

    def __init__(self, penalty: float | Decimal | None = None):
        if penalty is None:
            from .conf import quizkit_settings

            penalty = quizkit_settings.NEGATIVE_MARKING_PENALTY
        self.penalty = Decimal(str(penalty))

    def score_choices(self, *, correct, selected, total, points):
        if not selected:
            return Decimal(0)
        return points if selected == correct else -points * self.penalty

    def wrong_text_penalty(self, question):
        return -question.points * self.penalty
