"""Import jarayonining skeleti (Template Method pattern).

``BaseImporter.run()`` qadamlari hamma formatlar va hamma loyihalar uchun bir xil:

1. **o'qish** — format adapteri (``read``);
2. **tekshirish** — umumiy qoidalar + loyihaga xos ``check`` (``validate``);
3. **ko'rib chiqish** — natijani ko'rsatish uchun ilmoq (``preview``);
4. **saqlash** — loyiha o'zi yozadi (``save``, abstrakt).

Format faqat 1-qadamni almashtiradi; loyiha (masalan, EduMind ``questionbank``) faqat
``save`` va kerak bo'lsa ``check`` ni yozadi. Kutubxona Django'ni bilmaydi.
"""

from __future__ import annotations

from abc import ABC, abstractmethod
from collections.abc import Iterable, Iterator
from dataclasses import dataclass

from edumind_io.formats.base import FormatAdapter, Source
from edumind_io.registry import get_format
from edumind_io.schema import ParseResult, QuestionDTO
from edumind_io.validation import RawRow, validate_rows


@dataclass(slots=True)
class ImportReport:
    result: ParseResult
    saved: int = 0
    dry_run: bool = False

    @property
    def ok(self) -> bool:
        return self.result.ok


class BaseImporter(ABC):
    #: Xato qatorlar bo'lsa ham to'g'rilarini saqlash (``False`` — hammasi yoki hech narsa)
    allow_partial: bool = False

    def __init__(self, fmt: str | FormatAdapter):
        self.adapter = get_format(fmt) if isinstance(fmt, str) else fmt

    def run(self, source: Source, *, dry_run: bool = False) -> ImportReport:
        rows = self.read(source)
        result = self.validate(rows)
        self.preview(result)
        if dry_run or (result.errors and not self.allow_partial):
            return ImportReport(result, saved=0, dry_run=True)
        saved = self.save(result.questions)
        return ImportReport(result, saved=saved, dry_run=False)

    def read(self, source: Source) -> Iterator[RawRow]:
        return self.adapter.read_rows(source)

    def validate(self, rows: Iterable[RawRow]) -> ParseResult:
        return validate_rows(rows, extra=self.check)

    def check(self, question: QuestionDTO) -> list[str]:
        """Loyihaga xos qo'shimcha tekshiruv (masalan, mavzu kursda bormi)."""
        return []

    def preview(self, result: ParseResult) -> None:  # noqa: B027 (ixtiyoriy ilmoq)
        """Saqlashdan oldingi ilmoq; standart holatda hech narsa qilmaydi."""

    @abstractmethod
    def save(self, questions: list[QuestionDTO]) -> int:
        """Savollarni saqlaydi va saqlanganlar sonini qaytaradi."""
