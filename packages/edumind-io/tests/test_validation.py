import pytest

from edumind_io import ChoiceDTO, Difficulty, QuestionDTO, QuestionType, validate_question
from edumind_io.validation import (
    coerce_bool,
    coerce_difficulty,
    coerce_points,
    coerce_type,
    normalize,
    validate_rows,
)


def single(*choices, **kwargs):
    kwargs.setdefault("text", "Savol")
    return QuestionDTO(choices=list(choices), **kwargs)


def test_valid_questions_have_no_errors(questions):
    assert [validate_question(q) for q in questions] == [[], [], [], []]


@pytest.mark.parametrize(
    ("question", "message"),
    [
        (single(ChoiceDTO("a", True), ChoiceDTO("b"), text=" "), "matni bo'sh"),
        (single(ChoiceDTO("a", True), ChoiceDTO("b"), points=0), "Ball musbat"),
        (single(ChoiceDTO("a", True)), "Kamida 2 ta"),
        (single(ChoiceDTO("a", True), ChoiceDTO("")), "Bo'sh javob"),
        (single(ChoiceDTO("a", True), ChoiceDTO("A ")), "takrorlangan"),
        (single(ChoiceDTO("a"), ChoiceDTO("b")), "Aynan bitta"),
        (single(ChoiceDTO("a", True), ChoiceDTO("b", True)), "Aynan bitta"),
        (
            single(ChoiceDTO("a"), ChoiceDTO("b"), type=QuestionType.MULTIPLE),
            "Kamida bitta to'g'ri",
        ),
        (
            single(
                ChoiceDTO("a", True), ChoiceDTO("b"), ChoiceDTO("c"), type=QuestionType.TRUE_FALSE
            ),
            "aynan 2 ta",
        ),
        (QuestionDTO(text="Q", type=QuestionType.SHORT), "javob matni"),
        (
            QuestionDTO(text="Q", type=QuestionType.SHORT, answers=["x"], choices=[ChoiceDTO("x")]),
            "variantlari bo'lmasligi",
        ),
    ],
)
def test_invalid_questions(question, message):
    errors = validate_question(question)
    assert any(message in e for e in errors), errors


def test_normalize_unifies_apostrophes_and_spaces():
    assert normalize("  O‘RTA  ") == "o'rta"
    assert normalize("Oʻrta") == "o'rta"
    assert normalize(None) == ""


@pytest.mark.parametrize(
    ("raw", "expected"),
    [
        ("single", QuestionType.SINGLE),
        ("Ko'p javobli", QuestionType.MULTIPLE),
        ("TF", QuestionType.TRUE_FALSE),
        ("qisqa", QuestionType.SHORT),
        ("", None),
    ],
)
def test_coerce_type(raw, expected):
    assert coerce_type(raw) is expected


@pytest.mark.parametrize(
    ("raw", "expected"),
    [
        ("oson", Difficulty.EASY),
        ("O‘rta", Difficulty.MEDIUM),
        ("3", Difficulty.HARD),
        ("", "medium"),
    ],
)
def test_coerce_difficulty(raw, expected):
    assert coerce_difficulty(raw) == expected


def test_coerce_points():
    assert coerce_points("2,5") == 2.5
    assert coerce_points(None) == 1.0
    assert coerce_points(3) == 3.0


def test_coerce_bool():
    assert coerce_bool("To'g'ri") is True
    assert coerce_bool("yo'q") is False


@pytest.mark.parametrize(
    ("func", "value"),
    [
        (coerce_type, "essay"),
        (coerce_difficulty, "juda qiyin"),
        (coerce_points, "bir"),
        (coerce_bool, "balki"),
    ],
)
def test_coerce_rejects_unknown_values(func, value):
    with pytest.raises(ValueError):
        func(value)


def test_validate_rows_splits_entries_and_errors(questions):
    bad = QuestionDTO(text="")
    result = validate_rows([(2, questions[0]), (3, "Buzilgan qator"), (4, bad)])
    assert [e.row for e in result.entries] == [2]
    assert [e.row for e in result.errors] == [3, 4]
    assert str(result.errors[0]) == "3-qator: Buzilgan qator"
    assert result.total_rows == 3
    assert not result.ok


def test_validate_rows_extra_check(questions):
    result = validate_rows([(2, questions[0])], extra=lambda q: ["Mavzu kursda yo'q"])
    assert result.errors[0].message == "Mavzu kursda yo'q"
