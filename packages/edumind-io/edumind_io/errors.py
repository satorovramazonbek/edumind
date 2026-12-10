"""edumind-io istisnolari."""

from __future__ import annotations

from edumind_io.schema import RowError


class EdumindIOError(Exception):
    """Kutubxonadagi barcha xatolarning asosi."""


class UnknownFormatError(EdumindIOError):
    """So'ralgan format ro'yxatdan o'tmagan."""


class FormatError(EdumindIOError):
    """Faylni umuman o'qib bo'lmadi (buzilgan fayl, noto'g'ri sarlavha va h.k.)."""


class InvalidQuestionsError(EdumindIOError):
    """Faylda xato qatorlar bor (``read()`` qat'iy rejimda chaqirilganda)."""

    def __init__(self, errors: list[RowError]):
        self.errors = errors
        lines = "\n".join(str(e) for e in errors[:10])
        more = f"\n... yana {len(errors) - 10} ta" if len(errors) > 10 else ""
        super().__init__(f"Faylda {len(errors)} ta xato qator bor:\n{lines}{more}")
