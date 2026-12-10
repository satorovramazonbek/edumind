"""CSV va XLSX uchun umumiy jadval tuzilmasi: qator <-> QuestionDTO.

Ustunlar (sarlavha nomlari katta-kichik harfga sezgir emas, o'zbekcha nomlar ham qabul qilinadi):

=============  ==================  ===============================================
Ustun          O'zbekcha nomi      Qiymat
=============  ==================  ===============================================
type           turi                single / multiple / true_false / short
text           savol               savol matni (majburiy)
topic          mavzu               mavzu nomi
difficulty     qiyinlik            oson / o'rta / qiyin (easy / medium / hard)
points         ball                musbat son, standart 1
explanation    izoh                izoh matni
A, B, C, ...                       javob variantlari
correct        javob               to'g'ri variant harfi(lari): ``B`` yoki ``A,C``;
                                   true_false uchun ``to'g'ri``/``noto'g'ri`` ham bo'ladi;
                                   short uchun javob matnlari ``|`` bilan ajratiladi
=============  ==================  ===============================================

``type`` bo'sh bo'lsa, tur aniqlanadi: variantsiz — short, bir nechta to'g'ri harf — multiple,
aks holda single.
"""

from __future__ import annotations

import re
import string
from collections.abc import Iterable, Iterator, Sequence

from edumind_io.errors import FormatError
from edumind_io.schema import ChoiceDTO, QuestionDTO, QuestionType
from edumind_io.validation import (
    RawRow,
    coerce_bool,
    coerce_difficulty,
    coerce_points,
    coerce_type,
    normalize,
)

FIELDS = ("type", "text", "topic", "difficulty", "points", "explanation")
LETTERS = string.ascii_uppercase
MIN_CHOICE_COLUMNS = 4
TRUE_FALSE_LABELS = ("To'g'ri", "Noto'g'ri")

_HEADER_ALIASES = {
    "turi": "type",
    "tur": "type",
    "savol": "text",
    "matn": "text",
    "mavzu": "topic",
    "qiyinlik": "difficulty",
    "ball": "points",
    "izoh": "explanation",
    "javob": "correct",
    "to'g'ri javob": "correct",
    "answer": "correct",
    "question": "text",
}
_LETTER_SPLIT = re.compile(r"[\s,;]+")


def cell_text(value: object) -> str:
    """Jadval katagidagi qiymatni matnga aylantiradi (``1.0`` -> ``"1"``)."""
    if value is None:
        return ""
    if isinstance(value, float) and value.is_integer():
        return str(int(value))
    return str(value).strip()


def map_header(header: Sequence[object]) -> dict[int, str]:
    """Sarlavha qatoridan ``{ustun_indeksi: maydon_nomi}`` lug'atini tuzadi."""
    mapping: dict[int, str] = {}
    for index, raw in enumerate(header):
        key = normalize(raw)
        if not key:
            continue
        if len(key) == 1 and key.upper() in LETTERS:
            mapping[index] = key.upper()
            continue
        name = _HEADER_ALIASES.get(key, key)
        if name in FIELDS or name == "correct":
            mapping[index] = name
    present = set(mapping.values())
    if "text" not in present:
        raise FormatError("Sarlavha qatorida 'text' (savol) ustuni topilmadi")
    if "correct" not in present:
        raise FormatError("Sarlavha qatorida 'correct' (javob) ustuni topilmadi")
    return mapping


def iter_table(rows: Iterable[Sequence[object]]) -> Iterator[RawRow]:
    """Jadval qatorlarini (1-qator — sarlavha) savollarga aylantiradi."""
    iterator = iter(enumerate(rows, start=1))
    mapping: dict[int, str] | None = None
    for _, row in iterator:
        if any(cell_text(c) for c in row):
            mapping = map_header(row)
            break
    if mapping is None:
        raise FormatError("Fayl bo'sh: sarlavha qatori topilmadi")

    for row_no, row in iterator:
        values = {name: cell_text(row[i]) for i, name in mapping.items() if i < len(row)}
        if not any(values.values()):
            continue
        try:
            yield row_no, row_to_question(values)
        except ValueError as exc:
            yield row_no, str(exc)


def row_to_question(values: dict[str, str]) -> QuestionDTO:
    choice_texts = [(letter, values.get(letter, "")) for letter in LETTERS if letter in values]
    # Oxiridagi bo'sh variant ustunlarini tashlab yuboramiz, o'rtadagi bo'sh joy esa xato
    while choice_texts and not choice_texts[-1][1]:
        choice_texts.pop()
    correct_raw = values.get("correct", "")
    qtype = coerce_type(values.get("type"))

    if qtype is None:
        if not choice_texts:
            qtype = QuestionType.SHORT
        elif len(_split_letters(correct_raw)) > 1:
            qtype = QuestionType.MULTIPLE
        else:
            qtype = QuestionType.SINGLE

    question = QuestionDTO(
        text=values.get("text", ""),
        type=qtype,
        topic=values.get("topic", ""),
        difficulty=coerce_difficulty(values.get("difficulty")),
        explanation=values.get("explanation", ""),
        points=coerce_points(values.get("points")),
    )

    if qtype is QuestionType.SHORT:
        question.answers = [a.strip() for a in correct_raw.split("|") if a.strip()]
        question.choices = [ChoiceDTO(text) for _, text in choice_texts]
        return question

    if qtype is QuestionType.TRUE_FALSE and not choice_texts:
        is_true = coerce_bool(correct_raw)
        question.choices = [
            ChoiceDTO(TRUE_FALSE_LABELS[0], is_true),
            ChoiceDTO(TRUE_FALSE_LABELS[1], not is_true),
        ]
        return question

    letters = _split_letters(correct_raw)
    available = [letter for letter, _ in choice_texts]
    unknown = [letter for letter in letters if letter not in available]
    if not letters:
        raise ValueError("To'g'ri javob harfi ko'rsatilmagan ('correct' ustuni)")
    if unknown:
        raise ValueError(f"To'g'ri javob harfi variantlar orasida yo'q: {', '.join(unknown)}")
    question.choices = [ChoiceDTO(text, letter in letters) for letter, text in choice_texts]
    return question


def _split_letters(raw: str) -> list[str]:
    raw = raw.strip().upper()
    if not raw:
        return []
    parts = [p for p in _LETTER_SPLIT.split(raw) if p]
    # "AC" ko'rinishidagi yozuvni ham qabul qilamiz
    if len(parts) == 1 and parts[0].isalpha() and len(parts[0]) > 1:
        parts = list(parts[0])
    return parts


def header_for(questions: Sequence[QuestionDTO]) -> list[str]:
    width = max([MIN_CHOICE_COLUMNS, *(len(q.choices) for q in questions)])
    if width > len(LETTERS):
        raise ValueError(f"Savolda {len(LETTERS)} tadan ko'p variant bo'lishi mumkin emas")
    return [*FIELDS, *LETTERS[:width], "correct"]


def question_to_row(question: QuestionDTO, width: int) -> list[object]:
    choices = [c.text for c in question.choices]
    choices += [""] * (width - len(choices))
    if question.type == QuestionType.SHORT:
        correct = "|".join(question.answers)
    else:
        correct = ",".join(LETTERS[i] for i, c in enumerate(question.choices) if c.is_correct)
    points = float(question.points)
    return [
        str(question.type),
        question.text,
        question.topic,
        str(question.difficulty),
        int(points) if points.is_integer() else points,
        question.explanation,
        *choices,
        correct,
    ]


def to_table(questions: Iterable[QuestionDTO]) -> list[list[object]]:
    """Savollarni sarlavha + qatorlar ko'rinishidagi jadvalga aylantiradi."""
    items = list(questions)
    header = header_for(items)
    width = len(header) - len(FIELDS) - 1
    return [header, *(question_to_row(q, width) for q in items)]
