"""Savollarni tekshirish va fayldagi matn qiymatlarini DTO maydonlariga aylantirish."""

from __future__ import annotations

from collections.abc import Callable, Iterable

from edumind_io.schema import (
    Difficulty,
    ParsedQuestion,
    ParseResult,
    QuestionDTO,
    QuestionType,
    RowError,
)

# Fayldan o'qilgan qator: (qator raqami, savol yoki xato matni)
RawRow = tuple[int, QuestionDTO | str]
ExtraCheck = Callable[[QuestionDTO], list[str]]

_APOSTROPHES = str.maketrans({"ʻ": "'", "ʼ": "'", "‘": "'", "’": "'", "`": "'"})


def normalize(value: object) -> str:
    """Qiymatni solishtirish uchun kichik harfli, apostroflari bir xil matnga aylantiradi."""
    if value is None:
        return ""
    return " ".join(str(value).translate(_APOSTROPHES).lower().split())


_TYPE_ALIASES: dict[str, QuestionType] = {
    **{t.value: t for t in QuestionType},
    "bir javobli": QuestionType.SINGLE,
    "bir": QuestionType.SINGLE,
    "ko'p javobli": QuestionType.MULTIPLE,
    "ko'p": QuestionType.MULTIPLE,
    "true/false": QuestionType.TRUE_FALSE,
    "truefalse": QuestionType.TRUE_FALSE,
    "tf": QuestionType.TRUE_FALSE,
    "to'g'ri/noto'g'ri": QuestionType.TRUE_FALSE,
    "qisqa javob": QuestionType.SHORT,
    "qisqa": QuestionType.SHORT,
}

_DIFFICULTY_ALIASES: dict[str, Difficulty] = {
    **{d.value: d for d in Difficulty},
    "oson": Difficulty.EASY,
    "1": Difficulty.EASY,
    "o'rta": Difficulty.MEDIUM,
    "orta": Difficulty.MEDIUM,
    "2": Difficulty.MEDIUM,
    "qiyin": Difficulty.HARD,
    "3": Difficulty.HARD,
}

_TRUE_WORDS = {"true", "t", "1", "ha", "to'g'ri", "togri", "rost", "yes"}
_FALSE_WORDS = {"false", "f", "0", "yo'q", "yoq", "noto'g'ri", "notogri", "yolg'on", "no"}


def coerce_type(value: object) -> QuestionType | None:
    """Savol turini o'qiydi; bo'sh qiymat uchun ``None`` (turni chaqiruvchi aniqlaydi)."""
    key = normalize(value)
    if not key:
        return None
    try:
        return _TYPE_ALIASES[key]
    except KeyError:
        allowed = ", ".join(t.value for t in QuestionType)
        raise ValueError(f"Noma'lum savol turi: {value!r} (mumkin: {allowed})") from None


def coerce_difficulty(value: object) -> Difficulty:
    key = normalize(value)
    if not key:
        return Difficulty.MEDIUM
    try:
        return _DIFFICULTY_ALIASES[key]
    except KeyError:
        raise ValueError(
            f"Noma'lum qiyinlik darajasi: {value!r} (mumkin: oson, o'rta, qiyin)"
        ) from None


def coerce_points(value: object) -> float:
    key = normalize(value).replace(",", ".")
    if not key:
        return 1.0
    try:
        return float(key)
    except ValueError:
        raise ValueError(f"Ball son bo'lishi kerak: {value!r}") from None


def coerce_bool(value: object) -> bool:
    key = normalize(value)
    if key in _TRUE_WORDS:
        return True
    if key in _FALSE_WORDS:
        return False
    raise ValueError(f"To'g'ri/noto'g'ri qiymati tushunarsiz: {value!r}")


def validate_question(q: QuestionDTO) -> list[str]:
    """Savolni tekshiradi va topilgan muammolar ro'yxatini qaytaradi (bo'sh — savol to'g'ri)."""
    errors: list[str] = []
    if not q.text.strip():
        errors.append("Savol matni bo'sh")
    if q.points <= 0:
        errors.append("Ball musbat son bo'lishi kerak")

    if q.type == QuestionType.SHORT:
        if q.choices:
            errors.append("Qisqa javobli savolda javob variantlari bo'lmasligi kerak")
        if not any(a.strip() for a in q.answers):
            errors.append("Qisqa javobli savolda to'g'ri javob matni ko'rsatilmagan")
        return errors

    texts = [normalize(c.text) for c in q.choices]
    correct = len(q.correct_choices)
    if len(q.choices) < 2:
        errors.append("Kamida 2 ta javob varianti kerak")
    if any(not t for t in texts):
        errors.append("Bo'sh javob varianti bor")
    elif len(set(texts)) != len(texts):
        errors.append("Javob variantlari takrorlangan")

    if q.type == QuestionType.TRUE_FALSE and len(q.choices) != 2:
        errors.append("To'g'ri/noto'g'ri savolda aynan 2 ta variant bo'lishi kerak")
    if q.type in (QuestionType.SINGLE, QuestionType.TRUE_FALSE) and correct != 1:
        errors.append(f"Aynan bitta to'g'ri javob bo'lishi kerak (hozir {correct} ta)")
    if q.type == QuestionType.MULTIPLE and correct < 1:
        errors.append("Kamida bitta to'g'ri javob belgilanishi kerak")
    return errors


def validate_rows(rows: Iterable[RawRow], extra: ExtraCheck | None = None) -> ParseResult:
    """Adapter o'qigan qatorlarni tekshirib, to'g'ri savollar va xatolarga ajratadi."""
    result = ParseResult()
    for row, item in rows:
        if isinstance(item, str):
            result.errors.append(RowError(row, item))
            continue
        problems = validate_question(item)
        if extra is not None and not problems:
            problems = extra(item)
        if problems:
            result.errors.append(RowError(row, "; ".join(problems)))
        else:
            result.entries.append(ParsedQuestion(row, item))
    return result
