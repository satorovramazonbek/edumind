"""Bir formatdan boshqasiga o'tkazish."""

from __future__ import annotations

import os
from dataclasses import dataclass, field

from edumind_io.registry import detect_format, get_format, get_format_for_path
from edumind_io.schema import RowError


@dataclass(slots=True)
class ConvertReport:
    read: int = 0
    written: int = 0
    skipped: int = 0  # maqsad format qo'llamaydigan savollar
    errors: list[RowError] = field(default_factory=list)


def convert(
    src: str | os.PathLike[str],
    dst: str | os.PathLike[str],
    *,
    src_format: str | None = None,
    dst_format: str | None = None,
    strict: bool = False,
) -> ConvertReport:
    """``src`` faylni o'qib ``dst`` ga yozadi; format berilmasa kengaytmadan aniqlanadi
    (``.txt`` manba uchun — mazmunidan).

    Xato qatorlar o'tkazib yuboriladi va hisobotda qaytadi; ``strict=True`` bo'lsa,
    xato bo'lganda hech narsa yozilmaydi.
    """
    reader = get_format(src_format) if src_format else detect_format(src)
    writer = get_format(dst_format) if dst_format else get_format_for_path(dst)

    result = reader.parse(src)
    report = ConvertReport(read=len(result.entries), errors=result.errors)
    if strict and result.errors:
        return report
    report.written = writer.write(result.questions, dst)
    report.skipped = report.read - report.written
    return report
