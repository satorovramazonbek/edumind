import io

import pytest

from edumind_io import ChoiceDTO, InvalidQuestionsError, QuestionDTO, QuestionType, get_format

aiken = get_format("aiken")


def parse_text(text: str):
    return aiken.parse(io.BytesIO(text.encode("utf-8")))


def test_sample_file(data_dir):
    first, second = aiken.read(data_dir / "questions.txt")
    assert first.text == "O'zbekiston poytaxti qaysi shahar?"
    assert first.type is QuestionType.SINGLE
    assert [c.text for c in first.correct_choices] == ["Toshkent"]
    assert [c.text for c in second.choices] == ["size()", "count()", "len()", "length()"]
    assert second.correct_choices[0].text == "len()"


def test_broken_sample_file(data_dir):
    result = aiken.parse(data_dir / "broken.txt")
    assert result.entries == []
    assert [(e.row, e.message) for e in result.errors] == [
        (1, "Savolda javob variantlari yo'q"),
        (4, "ANSWER qatori topilmadi"),
        (8, "Variant harfi 'B' bo'lishi kerak edi, 'C' keldi"),
        (13, "ANSWER qiymati variantlar orasida yo'q: 'E'"),
    ]
    with pytest.raises(InvalidQuestionsError):
        aiken.read(data_dir / "broken.txt")


def test_multiline_question_and_lowercase_answer():
    (q,) = parse_text("Birinchi qator\nikkinchi qator\nA. x\nB. y\nanswer: b\n").questions
    assert q.text == "Birinchi qator ikkinchi qator"
    assert q.correct_choices[0].text == "y"


def test_answer_without_question():
    result = parse_text("ANSWER: A\n")
    assert result.errors[0].message == "ANSWER qatoridan oldin savol yo'q"


def test_missing_answer_at_end_of_file():
    result = parse_text("Savol\nA. x\nB. y\n")
    assert [(e.row, e.message) for e in result.errors] == [(1, "ANSWER qatori topilmadi")]


def test_write_skips_unsupported_types(questions):
    buffer = io.BytesIO()
    # single va true_false yoziladi, multiple va short — yo'q
    assert aiken.write(questions, buffer) == 2
    text = buffer.getvalue().decode("utf-8")
    assert text.startswith("O'zbekiston poytaxti?\nA. Samarqand\nB. Toshkent\nC. Buxoro\nANSWER: B")
    assert "Yer Quyosh atrofida aylanadi\nA. To'g'ri\nB. Noto'g'ri\nANSWER: A\n" in text


def test_write_flattens_newlines_and_round_trips(tmp_path):
    q = QuestionDTO(text="Ko'p\nqatorli", choices=[ChoiceDTO("a\nb", True), ChoiceDTO("c")])
    path = tmp_path / "out.txt"
    aiken.write([q], path)
    (back,) = aiken.read(path)
    assert back.text == "Ko'p qatorli"
    assert [c.text for c in back.choices] == ["a b", "c"]


def test_write_empty(tmp_path):
    path = tmp_path / "empty.txt"
    assert aiken.write([], path) == 0
    assert path.read_text() == ""
