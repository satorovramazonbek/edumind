# Changelog

Format: [Keep a Changelog](https://keepachangelog.com/), versiyalash: [SemVer](https://semver.org/).

## [Unreleased]
### Added
- TestPyPI'ga nashr: PyPI metama'lumotlari (havolalar, tasniflar, kalit so'zlar), paket ichida
  `LICENSE`, trusted publishing bilan GitHub Actions workflow'i (`testpypi.yml`). CI har safar paketni
  yig'ib, `twine check --strict` bilan tekshiradi.
### Changed
- README: TestPyPI'dan o'rnatish va nashr qilish yo'riqnomasi; namuna fayllarga havolalar to'liq
  manzil bilan (PyPI sahifasida ham ochiladi).

## [0.4.0] - 2026-12-15
### Added
- `GiftFormat` — Moodle GIFT formatini o'qish va yozish: to'rt savol turi, mavzu (`$CATEGORY`), izoh,
  `[html]` matn, maxsus belgilar. Esse, raqamli, moslashtirish va rasmli savollar xato qator bo'ladi.
- `detect_format()` — `.txt` fayl Aiken yoki GIFT ekanini mazmunidan aniqlaydi; `convert()` va CLI
  ham shundan foydalanadi. Yangi format uchun `FormatAdapter.sniff()` ilmog'i.

## [0.3.0] - 2026-12-12
### Added
- `edumind_io.tables`: istalgan jadvalni (masalan, test natijalarini) XLSX yoki CSV ga yozish —
  `Table`, `write_table()`, `get_table_writer()` (Factory), `TableWriter` (Strategy),
  `@register_table_writer`. XLSX'da sonlar va sanalar o'z turida, CSV — UTF-8 BOM bilan.

## [0.2.0] - 2026-12-10
### Added
- Format adapterlari (Adapter pattern): `XlsxFormat`, `CsvFormat`, `AikenFormat`; umumiy
  `FormatAdapter` interfeysi: `read_rows()`, `parse()`, `read()`, `write()`, `supports()`.
- CSV va XLSX uchun umumiy jadval tuzilmasi; o'zbekcha sarlavhalar va qiymatlar
  (`oson/o'rta/qiyin`, `to'g'ri/noto'g'ri`) qabul qilinadi, savol turi bo'sh bo'lsa aniqlanadi.
- `registry`: `get_format()`, `get_format_for_path()`, `available_formats()`, `@register`
  (Factory pattern).
- `validation`: `validate_question()`, `validate_rows()`; xato qatorlar `RowError` sifatida qator
  raqami bilan qaytadi (`ParseResult`).
- `BaseImporter.run()`: o'qish -> tekshirish -> ko'rib chiqish -> saqlash (Template Method).
- `convert()` va CLI: `python -m edumind_io formats | validate | convert`.

## [0.1.0] - 2026-12-10
### Added
- Paket skeleti: `pyproject.toml`, README.
- `QuestionDTO`, `ChoiceDTO` ma'lumot sxemasi.
