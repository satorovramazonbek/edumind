"""Umumiy jadval eksporti (XLSX / CSV)."""

import csv
import io
from datetime import UTC, datetime
from decimal import Decimal

import pytest
from openpyxl import load_workbook

from edumind_io import (
    Table,
    TableWriter,
    UnknownFormatError,
    get_table_writer,
    register_table_writer,
    table_formats,
    tables,
    write_table,
)

TABLE = Table(
    "Natijalar: 1/2 [oraliq]",
    ["Talaba", "Ball", "Foiz", "Tugagan", "Topshirdi"],
    [
        ["Ali Valiyev", Decimal("8.50"), 85, datetime(2026, 12, 12, 9, 30, tzinfo=UTC), True],
        ["Ra'no O'tkirova", Decimal("4.00"), 40, None, False],
    ],
)


def read_csv(data: bytes) -> list[list[str]]:
    return list(csv.reader(io.StringIO(data.decode("utf-8-sig"))))


def test_formats_and_factory():
    assert {"csv", "xlsx"} <= set(table_formats())
    assert get_table_writer(".XLSX").extension == "xlsx"
    with pytest.raises(UnknownFormatError, match="noma'lum"):
        get_table_writer("pdf")


def test_csv_values_are_human_readable():
    buffer = io.BytesIO()
    assert write_table(TABLE, buffer, fmt="csv") == 2
    data = buffer.getvalue()
    assert data.startswith(b"\xef\xbb\xbf")  # BOM — Excel uchun
    rows = read_csv(data)
    assert rows[0] == ["Talaba", "Ball", "Foiz", "Tugagan", "Topshirdi"]
    assert rows[1] == ["Ali Valiyev", "8.5", "85", "2026-12-12 09:30", "ha"]
    assert rows[2] == ["Ra'no O'tkirova", "4", "40", "", "yo'q"]


def test_xlsx_keeps_types(tmp_path):
    path = tmp_path / "natija.xlsx"
    assert write_table(TABLE, path) == 2
    sheet = load_workbook(path).active
    assert sheet.title == "Natijalar  1 2  oraliq"
    assert sheet["A1"].font.bold
    assert sheet.freeze_panes == "A2"
    assert sheet["B2"].value == 8.5
    assert sheet["D2"].value == datetime(2026, 12, 12, 9, 30)
    assert sheet["A3"].value == "Ra'no O'tkirova"


def test_empty_table_has_header_only():
    buffer = io.BytesIO()
    write_table(Table("Bo'sh", ["A", "B"]), buffer, fmt="xlsx")
    sheet = load_workbook(io.BytesIO(buffer.getvalue())).active
    assert [c.value for c in sheet[1]] == ["A", "B"]
    assert sheet.max_row == 1


def test_row_width_is_checked():
    with pytest.raises(ValueError, match="2-qatorda"):
        Table("x", ["A", "B"], [[1, 2], [1]])


def test_format_required_for_streams_and_extensionless_paths(tmp_path):
    with pytest.raises(UnknownFormatError, match="fmt"):
        write_table(TABLE, io.BytesIO())
    with pytest.raises(UnknownFormatError, match="kengaytmasi"):
        write_table(TABLE, tmp_path / "natija")


def test_register_new_writer(monkeypatch):
    monkeypatch.setattr(tables, "_WRITERS", dict(tables._WRITERS))

    @register_table_writer
    class TsvWriter(TableWriter):
        name = "tsv"
        extension = "tsv"
        content_type = "text/tab-separated-values"

        def to_bytes(self, table):
            lines = ["\t".join(table.headers)] + [
                "\t".join(str(v) for v in row) for row in table.rows
            ]
            return "\n".join(lines).encode()

    buffer = io.BytesIO()
    write_table(Table("t", ["A"], [[1]]), buffer, fmt="tsv")
    assert buffer.getvalue() == b"A\n1"
    assert "tsv" in table_formats()
