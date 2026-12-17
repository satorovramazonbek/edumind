"""Format nomi -> adapter (Factory pattern).

Yangi format qo'shish uchun ``FormatAdapter`` dan meros olgan klassni ``@register``
bilan belgilash kifoya::

    @register
    class MyFormat(FormatAdapter):
        name = "my"
        ...
"""

from __future__ import annotations

import os
from pathlib import Path
from typing import TYPE_CHECKING, TypeVar

from edumind_io.errors import UnknownFormatError

if TYPE_CHECKING:
    from edumind_io.formats.base import FormatAdapter, Source

A = TypeVar("A", bound="type[FormatAdapter]")

_REGISTRY: dict[str, type[FormatAdapter]] = {}


def register(cls: A) -> A:
    """Adapter klassini nomi bo'yicha ro'yxatga oladi (dekorator)."""
    _REGISTRY[cls.name] = cls
    return cls


def _load_builtin() -> None:
    import edumind_io.formats  # noqa: F401  (o'rnatilgan formatlar shu yerda ro'yxatdan o'tadi)


def available_formats() -> list[str]:
    _load_builtin()
    return sorted(_REGISTRY)


def get_format(name: str) -> FormatAdapter:
    """Format nomi yoki fayl kengaytmasi (``"aiken"``, ``"xlsx"``, ``".txt"``) bo'yicha adapter."""
    _load_builtin()
    key = name.strip().lower().lstrip(".")
    cls = _REGISTRY.get(key)
    if cls is None:
        cls = next((c for c in _REGISTRY.values() if key in c.extensions), None)
    if cls is None:
        raise UnknownFormatError(
            f"Noma'lum format: {name!r}. Mavjud formatlar: {', '.join(available_formats())}"
        )
    return cls()


def get_format_for_path(path: str | os.PathLike[str]) -> FormatAdapter:
    """Fayl kengaytmasi bo'yicha adapter (``questions.xlsx`` -> XLSX)."""
    suffix = Path(path).suffix
    if not suffix:
        raise UnknownFormatError(f"Fayl kengaytmasi yo'q, formatni aniq ko'rsating: {path}")
    return get_format(suffix)


def detect_format(path: str | os.PathLike[str], source: Source | None = None) -> FormatAdapter:
    """O'qiladigan fayl formati: kengaytma bo'yicha, umumiy ``.txt`` esa mazmuniga qarab.

    ``.txt`` odatda Aiken, lekin Moodle GIFT'ni ham shu kengaytma bilan eksport qiladi.
    ``source`` — yuklangan fayl oqimi; berilmasa ``path`` dagi fayl o'qiladi.
    """
    adapter = get_format_for_path(path)
    if Path(path).suffix.lower() != ".txt":
        return adapter
    from edumind_io.formats.base import read_bytes

    data = read_bytes(path if source is None else source)
    return next((cls() for cls in _REGISTRY.values() if cls.sniff(data)), adapter)
