"""Format adapterlarining umumiy interfeysi (Adapter pattern)."""

from __future__ import annotations

import os
from abc import ABC, abstractmethod
from collections.abc import Iterable, Iterator
from pathlib import Path
from typing import BinaryIO, ClassVar

from edumind_io.errors import InvalidQuestionsError
from edumind_io.schema import ParseResult, QuestionDTO
from edumind_io.validation import RawRow, validate_rows

# Fayl yo'li yoki ikkilik oqim (masalan, Django ``UploadedFile``)
Source = str | os.PathLike[str] | BinaryIO
Target = str | os.PathLike[str] | BinaryIO


class FormatAdapter(ABC):
    """Bitta fayl formati uchun adapter.

    Har bir format faqat ``read_rows`` va ``write`` ni yozadi; tekshirish (``parse``)
    va qat'iy o'qish (``read``) hamma formatlar uchun umumiy.
    """

    name: ClassVar[str]
    label: ClassVar[str]
    extensions: ClassVar[tuple[str, ...]]

    @classmethod
    def sniff(cls, data: bytes) -> bool:
        """Umumiy ``.txt`` fayl mazmunan shu formatdami (``detect_format`` uchun)."""
        return False

    @abstractmethod
    def read_rows(self, source: Source) -> Iterator[RawRow]:
        """Faylni o'qib, har bir qator uchun ``(qator_raqami, QuestionDTO | xato_matni)`` beradi.

        Faylni umuman o'qib bo'lmasa ``FormatError`` ko'taradi.
        """

    @abstractmethod
    def write(self, questions: Iterable[QuestionDTO], target: Target) -> int:
        """Savollarni faylga yozadi va yozilganlar sonini qaytaradi.

        Format qo'llamaydigan savollar (``supports() is False``) o'tkazib yuboriladi.
        """

    def supports(self, question: QuestionDTO) -> bool:
        """Format bu savolni yo'qotishsiz saqlay oladimi."""
        return True

    def parse(self, source: Source) -> ParseResult:
        """O'qiydi va tekshiradi: to'g'ri savollar va xato qatorlar alohida qaytadi."""
        return validate_rows(self.read_rows(source))

    def read(self, source: Source) -> list[QuestionDTO]:
        """Qat'iy o'qish: birorta xato qator bo'lsa ``InvalidQuestionsError``."""
        result = self.parse(source)
        if result.errors:
            raise InvalidQuestionsError(result.errors)
        return result.questions


def read_bytes(source: Source) -> bytes:
    if isinstance(source, str | os.PathLike):
        return Path(source).read_bytes()
    if hasattr(source, "seek"):
        source.seek(0)
    data = source.read()
    return data.encode("utf-8") if isinstance(data, str) else data


def decode_text(data: bytes) -> str:
    """UTF-8 (BOM bilan ham) yoki Windows-1251 (eski Excel CSV) matnni o'qiydi."""
    try:
        return data.decode("utf-8-sig")
    except UnicodeDecodeError:
        return data.decode("cp1251", errors="replace")


def write_bytes(target: Target, data: bytes) -> None:
    if isinstance(target, str | os.PathLike):
        Path(target).write_bytes(data)
    else:
        target.write(data)
