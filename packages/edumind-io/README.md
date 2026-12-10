# edumind-io

Savollar bankini fayl formatlari o'rtasida o'qish va yozish uchun **Django'ga bog'liq bo'lmagan** sof Python kutubxona.

> Holat: `0.1.0` — skelet. Format adapterlari (XLSX, CSV, Aiken) va CLI `0.2.0` versiyada qo'shiladi.

## O'rnatish

```bash
pip install -e packages/edumind-io
```

## Asosiy tushunchalar

- `QuestionDTO`, `ChoiceDTO` — formatdan mustaqil savol tasviri (`dataclass`).
- `formats/` — har bir fayl formati uchun bitta adapter (Adapter pattern).
- `registry.py` — format nomi bo'yicha adapter qaytaradi (Factory pattern).

## Testlar

```bash
pip install -e ".[dev]"
pytest --cov=edumind_io
```
