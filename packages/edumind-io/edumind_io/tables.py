"""Umumiy jadvallarni (masalan, test natijalarini) XLSX yoki CSV fayliga yozish.

Savol adapterlaridan (:mod:`edumind_io.formats`) farqli o'laroq, bu yozuvchilar istalgan
jadval bilan ishlaydi: sarlavhalar va qatorlar. Yozuvchi nomi bo'yicha tanlanadi (Factory)::

    from edumind_io import Table, write_table

    table = Table("Natijalar", ["Talaba", "Ball"], [["Ali", 8.5], ["Vali", 6]])
    write_table(table, "natijalar.xlsx")          # format kengaytmadan
    write_table(table, buffer, fmt="csv")         # yoki aniq ko'rsatiladi
"""

from __future__ import annotations

import csv
import io
import os
from abc import ABC, abstractmethod
from collections.abc import Sequence
from dataclasses import dataclass, field
from datetime import date, datetime
from decimal import Decimal
from pathlib import Path
from typing import ClassVar

from edumind_io.errors import UnknownFormatError
from edumind_io.formats.base import Target, write_bytes

Cell = str | int | float | Decimal | date | datetime | bool | None

#: Excel varaq nomida taqiqlangan belgilar
_SHEET_FORBIDDEN = str.maketrans({c: " " for c in "[]:*?/\\"})


@dataclass
class Table:
    """Sarlavhali jadval. ``title`` — XLSX varaq nomi."""

    title: str
    headers: Sequence[str]
    rows: list[Sequence[Cell]] = field(default_factory=list)

    def __post_init__(self) -> None:
        width = len(self.headers)
        for number, row in enumerate(self.rows, start=1):
            if len(row) != width:
                raise ValueError(
                    f"{number}-qatorda {len(row)} ta qiymat bor, sarlavhada esa {width} ta"
                )


class TableWriter(ABC):
    """Bitta fayl formati uchun jadval yozuvchi (Strategy)."""

    name: ClassVar[str]
    extension: ClassVar[str]
    content_type: ClassVar[str]

    @abstractmethod
    def to_bytes(self, table: Table) -> bytes:
        """Jadvalni fayl mazmuniga aylantiradi."""

    def write(self, table: Table, target: Target) -> int:
        """Jadvalni yozadi va qatorlar sonini (sarlavhasiz) qaytaradi."""
        write_bytes(target, self.to_bytes(table))
        return len(table.rows)


def _plain(value: Cell) -> Cell:
    """XLSX uchun: ``Decimal`` -> ``float``, vaqt mintaqasi olib tashlanadi (Excel qo'llamaydi)."""
    if isinstance(value, Decimal):
        return float(value)
    if isinstance(value, datetime) and value.tzinfo is not None:
        return value.replace(tzinfo=None)
    return value


def _text(value: Cell) -> str:
    """CSV uchun matn ko'rinishi."""
    if value is None:
        return ""
    if isinstance(value, bool):
        return "ha" if value else "yo'q"
    if isinstance(value, Decimal):
        return format(value.normalize(), "f")
    if isinstance(value, datetime):
        return value.strftime("%Y-%m-%d %H:%M")
    if isinstance(value, date):
        return value.isoformat()
    return str(value)


class XlsxTableWriter(TableWriter):
    name = "xlsx"
    extension = "xlsx"
    content_type = "application/vnd.openxmlformats-officedocument.spreadsheetml.sheet"

    def to_bytes(self, table: Table) -> bytes:
        from openpyxl import Workbook
        from openpyxl.styles import Font

        workbook = Workbook()
        sheet = workbook.active
        sheet.title = (table.title.translate(_SHEET_FORBIDDEN).strip() or "Jadval")[:31]
        sheet.append(list(table.headers))
        for row in table.rows:
            sheet.append([_plain(v) for v in row])
        for cell in sheet[1]:
            cell.font = Font(bold=True)
        for index, header in enumerate(table.headers, start=1):
            longest = max(
                [len(str(header))] + [len(_text(row[index - 1])) for row in table.rows[:200]]
            )
            letter = sheet.cell(row=1, column=index).column_letter
            sheet.column_dimensions[letter].width = min(max(10, longest + 2), 60)
            for (cell,) in sheet.iter_rows(min_row=2, min_col=index, max_col=index):
                if isinstance(cell.value, datetime):
                    cell.number_format = "dd.mm.yyyy hh:mm"
        sheet.freeze_panes = "A2"
        buffer = io.BytesIO()
        workbook.save(buffer)
        return buffer.getvalue()


class CsvTableWriter(TableWriter):
    name = "csv"
    extension = "csv"
    content_type = "text/csv; charset=utf-8"

    def to_bytes(self, table: Table) -> bytes:
        buffer = io.StringIO(newline="")
        writer = csv.writer(buffer)
        writer.writerow(table.headers)
        writer.writerows([_text(v) for v in row] for row in table.rows)
        # BOM: Excel o'zbekcha harflarni to'g'ri ochishi uchun
        return buffer.getvalue().encode("utf-8-sig")


_WRITERS: dict[str, type[TableWriter]] = {
    cls.name: cls for cls in (XlsxTableWriter, CsvTableWriter)
}


def register_table_writer(cls: type[TableWriter]) -> type[TableWriter]:
    """Yangi jadval formatini ro'yxatga oladi (dekorator)."""
    _WRITERS[cls.name] = cls
    return cls


def table_formats() -> list[str]:
    return sorted(_WRITERS)


def get_table_writer(name: str) -> TableWriter:
    """Format nomi yoki kengaytmasi (``"xlsx"``, ``".csv"``) bo'yicha yozuvchi (Factory)."""
    key = name.strip().lower().lstrip(".")
    cls = _WRITERS.get(key) or next((c for c in _WRITERS.values() if c.extension == key), None)
    if cls is None:
        raise UnknownFormatError(
            f"Jadval uchun noma'lum format: {name!r}. Mavjudlari: {', '.join(table_formats())}"
        )
    return cls()


def write_table(table: Table, target: Target, fmt: str | None = None) -> int:
    """Jadvalni yozadi. ``fmt`` berilmasa, fayl kengaytmasidan aniqlanadi."""
    if fmt is None:
        if not isinstance(target, str | os.PathLike):
            raise UnknownFormatError("Oqimga yozishda formatni (fmt) ko'rsating")
        fmt = Path(target).suffix
        if not fmt:
            raise UnknownFormatError(f"Fayl kengaytmasi yo'q, formatni ko'rsating: {target}")
    return get_table_writer(fmt).write(table, target)
