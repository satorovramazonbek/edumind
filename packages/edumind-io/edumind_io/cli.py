"""Buyruq satri interfeysi: ``python -m edumind_io ...``.

Misollar::

    python -m edumind_io formats
    python -m edumind_io validate questions.xlsx
    python -m edumind_io convert questions.xlsx questions.aiken
    python -m edumind_io convert savollar.txt savollar.csv --from aiken
    python -m edumind_io convert moodle.gift savollar.xlsx
"""

from __future__ import annotations

import argparse
import sys
from collections.abc import Sequence

from edumind_io import __version__
from edumind_io.convert import convert
from edumind_io.errors import EdumindIOError
from edumind_io.registry import available_formats, detect_format, get_format

EXIT_OK = 0
EXIT_ROW_ERRORS = 1
EXIT_FAILURE = 2


def build_parser() -> argparse.ArgumentParser:
    parser = argparse.ArgumentParser(
        prog="python -m edumind_io",
        description="Savollar fayllarini XLSX, CSV, Aiken va GIFT formatlari o'rtasida o'tkazish.",
    )
    parser.add_argument("--version", action="version", version=f"edumind-io {__version__}")
    sub = parser.add_subparsers(dest="command", required=True)

    sub.add_parser("formats", help="mavjud formatlar ro'yxati")

    validate = sub.add_parser("validate", help="faylni tekshirish va xato qatorlarni ko'rsatish")
    validate.add_argument("file")
    validate.add_argument("--format", dest="fmt", help="format (standart: kengaytmadan)")

    conv = sub.add_parser("convert", help="bir formatdan boshqasiga o'tkazish")
    conv.add_argument("src")
    conv.add_argument("dst")
    conv.add_argument("--from", dest="src_format", help="manba formati")
    conv.add_argument("--to", dest="dst_format", help="natija formati")
    conv.add_argument(
        "--strict", action="store_true", help="xato qator bo'lsa, natija faylni yozmaslik"
    )
    return parser


def main(argv: Sequence[str] | None = None) -> int:
    args = build_parser().parse_args(argv)
    try:
        if args.command == "formats":
            return _formats()
        if args.command == "validate":
            return _validate(args.file, args.fmt)
        return _convert(args)
    except (EdumindIOError, OSError) as exc:
        print(f"Xato: {exc}", file=sys.stderr)
        return EXIT_FAILURE


def _formats() -> int:
    for name in available_formats():
        adapter = get_format(name)
        extensions = ", ".join(f".{e}" for e in adapter.extensions)
        print(f"{name:<8} {adapter.label:<16} {extensions}")
    return EXIT_OK


def _print_errors(errors) -> None:
    for error in errors:
        print(f"  {error}", file=sys.stderr)


def _validate(path: str, fmt: str | None) -> int:
    adapter = get_format(fmt) if fmt else detect_format(path)
    result = adapter.parse(path)
    print(f"To'g'ri savollar: {len(result.entries)}, xato qatorlar: {len(result.errors)}")
    _print_errors(result.errors)
    return EXIT_OK if result.ok else EXIT_ROW_ERRORS


def _convert(args: argparse.Namespace) -> int:
    report = convert(
        args.src,
        args.dst,
        src_format=args.src_format,
        dst_format=args.dst_format,
        strict=args.strict,
    )
    _print_errors(report.errors)
    if args.strict and report.errors:
        print(f"{len(report.errors)} ta xato qator bor, fayl yozilmadi.", file=sys.stderr)
        return EXIT_ROW_ERRORS
    print(f"{report.written} ta savol yozildi: {args.dst}")
    if report.skipped:
        print(f"{report.skipped} ta savol bu formatda saqlanmaydi va o'tkazib yuborildi.")
    if report.errors:
        print(f"{len(report.errors)} ta xato qator o'tkazib yuborildi.")
        return EXIT_ROW_ERRORS
    return EXIT_OK
