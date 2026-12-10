"""Excel (XLSX) adapteri, ``openpyxl`` orqali. Ustunlar: :mod:`edumind_io.formats.tabular`."""

from __future__ import annotations

import io
import zipfile
from collections.abc import Iterable, Iterator

from openpyxl import Workbook, load_workbook
from openpyxl.styles import Font
from openpyxl.utils.exceptions import InvalidFileException

from edumind_io.errors import FormatError
from edumind_io.formats.base import FormatAdapter, Source, Target, read_bytes, write_bytes
from edumind_io.formats.tabular import iter_table, to_table
from edumind_io.registry import register
from edumind_io.schema import QuestionDTO
from edumind_io.validation import RawRow

SHEET_TITLE = "Savollar"
_COLUMN_WIDTHS = {"text": 50, "explanation": 30, "topic": 20}


@register
class XlsxFormat(FormatAdapter):
    name = "xlsx"
    label = "Excel (XLSX)"
    extensions = ("xlsx",)

    def read_rows(self, source: Source) -> Iterator[RawRow]:
        try:
            workbook = load_workbook(io.BytesIO(read_bytes(source)), read_only=True, data_only=True)
        except (zipfile.BadZipFile, InvalidFileException, KeyError, OSError) as exc:
            raise FormatError("Fayl XLSX (Excel) formatida emas yoki buzilgan") from exc
        try:
            sheet = workbook.active
            yield from iter_table(sheet.iter_rows(values_only=True))
        finally:
            workbook.close()

    def write(self, questions: Iterable[QuestionDTO], target: Target) -> int:
        table = to_table(questions)
        workbook = Workbook()
        sheet = workbook.active
        sheet.title = SHEET_TITLE
        for row in table:
            sheet.append(row)
        for cell in sheet[1]:
            cell.font = Font(bold=True)
            width = _COLUMN_WIDTHS.get(str(cell.value))
            if width:
                sheet.column_dimensions[cell.column_letter].width = width
        sheet.freeze_panes = "A2"

        buffer = io.BytesIO()
        workbook.save(buffer)
        write_bytes(target, buffer.getvalue())
        return len(table) - 1
