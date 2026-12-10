"""CSV va XLSX adapterlari (umumiy jadval tuzilmasi bilan)."""

import csv
import io
import time

import pytest
from openpyxl import Workbook

from edumind_io import (
    ChoiceDTO,
    FormatError,
    InvalidQuestionsError,
    QuestionDTO,
    QuestionType,
    get_format,
)


def table_to_bytes(fmt: str, rows: list[list[object]]) -> bytes:
    if fmt == "csv":
        buffer = io.StringIO()
        csv.writer(buffer).writerows(rows)
        return buffer.getvalue().encode("utf-8")
    workbook = Workbook()
    for row in rows:
        workbook.active.append(row)
    out = io.BytesIO()
    workbook.save(out)
    return out.getvalue()


HEADER = ["type", "text", "topic", "difficulty", "points", "explanation", "A", "B", "C", "correct"]


@pytest.fixture(params=["csv", "xlsx"])
def fmt(request):
    return request.param


def test_round_trip_keeps_all_fields(fmt, questions, tmp_path):
    adapter = get_format(fmt)
    path = tmp_path / f"out.{fmt}"
    assert adapter.write(questions, path) == 4
    assert adapter.read(path) == questions


def test_write_to_binary_stream(fmt, questions):
    buffer = io.BytesIO()
    get_format(fmt).write(questions, buffer)
    assert get_format(fmt).read(io.BytesIO(buffer.getvalue())) == questions


def test_empty_export_is_a_header_only_template(fmt):
    buffer = io.BytesIO()
    assert get_format(fmt).write([], buffer) == 0
    result = get_format(fmt).parse(io.BytesIO(buffer.getvalue()))
    assert result.ok and result.entries == []


def test_uzbek_headers_and_inferred_type(fmt):
    data = table_to_bytes(
        fmt,
        [
            ["Savol", "Mavzu", "Qiyinlik", "A", "B", "C", "Javob"],
            ["Bir javobli", "M1", "oson", "x", "y", "", "b"],
            ["Ko'p javobli", "M1", "qiyin", "x", "y", "z", "A, C"],
            ["Qisqa", "M2", "", "", "", "", "6 | olti"],
            [None, None, None, None, None, None, None],  # bo'sh qator o'tkazib yuboriladi
        ],
    )
    result = get_format(fmt).parse(io.BytesIO(data))
    assert result.ok, result.errors
    first, second, third = result.questions
    assert first.type is QuestionType.SINGLE and len(first.choices) == 2
    assert [c.is_correct for c in first.choices] == [False, True]
    assert second.type is QuestionType.MULTIPLE
    assert [c.is_correct for c in second.choices] == [True, False, True]
    assert third.type is QuestionType.SHORT and third.answers == ["6", "olti"]
    assert third.difficulty == "medium"


def test_true_false_by_word(fmt):
    data = table_to_bytes(
        fmt, [HEADER, ["true_false", "Yer yumaloq", "", "", "", "", "", "", "", "ha"]]
    )
    (q,) = get_format(fmt).read(io.BytesIO(data))
    assert [(c.text, c.is_correct) for c in q.choices] == [("To'g'ri", True), ("Noto'g'ri", False)]


def test_broken_rows_are_reported_with_row_numbers(fmt):
    data = table_to_bytes(
        fmt,
        [
            HEADER,
            ["single", "Yaxshi", "", "easy", 1, "", "a", "b", "", "A"],
            ["single", "", "", "easy", 1, "", "a", "b", "", "A"],
            ["single", "Harf yo'q", "", "easy", 1, "", "a", "b", "", "D"],
            ["essay", "Tur xato", "", "easy", 1, "", "a", "b", "", "A"],
            ["single", "Ball xato", "", "easy", "ko'p", "", "a", "b", "", "A"],
            ["single", "Javob ko'rsatilmagan", "", "easy", 1, "", "a", "b", "", ""],
            ["single", "O'rtada bo'sh variant", "", "", 1, "", "a", "", "c", "A"],
        ],
    )
    result = get_format(fmt).parse(io.BytesIO(data))
    assert [e.row for e in result.entries] == [2]
    assert [e.row for e in result.errors] == [3, 4, 5, 6, 7, 8]
    messages = [e.message for e in result.errors]
    assert "matni bo'sh" in messages[0]
    assert "D" in messages[1]
    assert "essay" in messages[2]
    assert "Ball" in messages[3]
    assert "ko'rsatilmagan" in messages[4]
    assert "Bo'sh javob" in messages[5]
    with pytest.raises(InvalidQuestionsError, match="6 ta xato"):
        get_format(fmt).read(io.BytesIO(data))


@pytest.mark.parametrize(
    ("header", "missing"),
    [(["text", "A", "B"], "correct"), (["topic", "A", "correct"], "text")],
)
def test_missing_required_columns(fmt, header, missing):
    data = table_to_bytes(fmt, [header, ["x", "y", "z"]])
    with pytest.raises(FormatError, match=missing):
        get_format(fmt).parse(io.BytesIO(data))


def test_empty_file(fmt):
    data = table_to_bytes(fmt, [])
    with pytest.raises(FormatError, match="bo'sh"):
        get_format(fmt).parse(io.BytesIO(data))


def test_csv_semicolon_and_cp1251(data_dir):
    text = "text;A;B;correct\nСавол;бир;икки;B\n"
    (q,) = get_format("csv").read(io.BytesIO(text.encode("cp1251")))
    assert q.text == "Савол"
    assert q.correct_choices[0].text == "икки"


def test_csv_sample_file(data_dir):
    result = get_format("csv").parse(data_dir / "questions.csv")
    assert result.ok, result.errors
    assert [q.type for q in result.questions] == list(QuestionType)
    assert result.questions[1].points == 2
    assert result.questions[1].explanation == "2 ga qoldiqsiz bo'linadi"


def test_csv_broken_sample_file(data_dir):
    result = get_format("csv").parse(data_dir / "broken.csv")
    assert len(result.entries) == 1
    assert [e.row for e in result.errors] == [3, 4, 5, 6, 7]


def test_xlsx_rejects_non_excel_file(tmp_path):
    path = tmp_path / "fake.xlsx"
    path.write_text("bu Excel emas")
    with pytest.raises(FormatError, match="XLSX"):
        get_format("xlsx").parse(path)


def test_xlsx_numbers_are_read_as_text():
    data = table_to_bytes("xlsx", [["text", "A", "B", "correct"], [2026, 1.0, 2.5, "A"]])
    (q,) = get_format("xlsx").read(io.BytesIO(data))
    assert q.text == "2026"
    assert [c.text for c in q.choices] == ["1", "2.5"]


def test_too_many_choices_for_export():
    q = QuestionDTO(text="q", choices=[ChoiceDTO(str(i)) for i in range(27)])
    with pytest.raises(ValueError, match="26"):
        get_format("csv").write([q], io.BytesIO())


def test_xlsx_500_rows_import_under_10_seconds(tmp_path):
    rows = [HEADER] + [
        ["single", f"Savol {i}", f"Mavzu {i % 5}", "easy", 1, "", "a", "b", "c", "B"]
        for i in range(500)
    ]
    path = tmp_path / "big.xlsx"
    path.write_bytes(table_to_bytes("xlsx", rows))
    start = time.perf_counter()
    assert len(get_format("xlsx").read(path)) == 500
    assert time.perf_counter() - start < 10
