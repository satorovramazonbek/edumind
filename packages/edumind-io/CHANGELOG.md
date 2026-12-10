# Changelog

Format: [Keep a Changelog](https://keepachangelog.com/), versiyalash: [SemVer](https://semver.org/).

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
