"""Formatdan mustaqil savol tasviri (Data Transfer Object)."""

from __future__ import annotations

from dataclasses import dataclass, field
from enum import StrEnum


class QuestionType(StrEnum):
    SINGLE = "single"  # bir javobli
    MULTIPLE = "multiple"  # ko'p javobli
    TRUE_FALSE = "true_false"  # to'g'ri / noto'g'ri
    SHORT = "short"  # qisqa javob


class Difficulty(StrEnum):
    EASY = "easy"
    MEDIUM = "medium"
    HARD = "hard"


@dataclass(slots=True)
class ChoiceDTO:
    text: str
    is_correct: bool = False


@dataclass(slots=True)
class QuestionDTO:
    text: str
    type: QuestionType = QuestionType.SINGLE
    choices: list[ChoiceDTO] = field(default_factory=list)
    topic: str = ""
    difficulty: Difficulty = Difficulty.MEDIUM
    explanation: str = ""
    points: float = 1.0
    # Qisqa javobli savollar uchun to'g'ri javob(lar) matni
    answers: list[str] = field(default_factory=list)

    @property
    def correct_choices(self) -> list[ChoiceDTO]:
        return [c for c in self.choices if c.is_correct]


@dataclass(slots=True, frozen=True)
class RowError:
    """Fayldagi bitta xato qator: qator raqami (1 dan) va sababi."""

    row: int
    message: str

    def __str__(self) -> str:
        return f"{self.row}-qator: {self.message}"


@dataclass(slots=True, frozen=True)
class ParsedQuestion:
    """Fayldan muvaffaqiyatli o'qilgan savol va u turgan qator raqami."""

    row: int
    question: QuestionDTO


@dataclass(slots=True)
class ParseResult:
    """Faylni o'qish natijasi: to'g'ri savollar va xato qatorlar ro'yxati."""

    entries: list[ParsedQuestion] = field(default_factory=list)
    errors: list[RowError] = field(default_factory=list)

    @property
    def questions(self) -> list[QuestionDTO]:
        return [e.question for e in self.entries]

    @property
    def ok(self) -> bool:
        return not self.errors

    @property
    def total_rows(self) -> int:
        return len(self.entries) + len(self.errors)
