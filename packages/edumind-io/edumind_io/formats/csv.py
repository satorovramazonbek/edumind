"""CSV adapteri (standart ``csv`` moduli). Ustunlar: :mod:`edumind_io.formats.tabular`."""

from __future__ import annotations

import csv
import io
from collections.abc import Iterable, Iterator

from edumind_io.errors import FormatError
from edumind_io.formats.base import (
    FormatAdapter,
    Source,
    Target,
    decode_text,
    read_bytes,
    write_bytes,
)
from edumind_io.formats.tabular import iter_table, to_table
from edumind_io.registry import register
from edumind_io.schema import QuestionDTO
from edumind_io.validation import RawRow


@register
class CsvFormat(FormatAdapter):
    name = "csv"
    label = "CSV"
    extensions = ("csv",)

    def read_rows(self, source: Source) -> Iterator[RawRow]:
        text = decode_text(read_bytes(source))
        try:
            dialect: type[csv.Dialect] | csv.Dialect = csv.Sniffer().sniff(
                text[:4096], delimiters=",;\t"
            )
        except csv.Error:
            dialect = csv.excel
        try:
            rows = list(csv.reader(io.StringIO(text, newline=""), dialect))
        except csv.Error as exc:
            raise FormatError(f"CSV faylni o'qib bo'lmadi: {exc}") from exc
        yield from iter_table(rows)

    def write(self, questions: Iterable[QuestionDTO], target: Target) -> int:
        table = to_table(questions)
        buffer = io.StringIO(newline="")
        csv.writer(buffer).writerows(table)
        # BOM: Excel o'zbekcha harflarni to'g'ri ochishi uchun
        write_bytes(target, buffer.getvalue().encode("utf-8-sig"))
        return len(table) - 1
