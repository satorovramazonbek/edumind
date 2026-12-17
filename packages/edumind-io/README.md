# edumind-io

Savollar bankini fayl formatlari o'rtasida o'qish va yozish uchun **Django'ga bog'liq bo'lmagan**
sof Python kutubxona. Yagona tashqi bog'liqlik — `openpyxl`.

| Format | Nomi | Kengaytma | O'qish | Yozish |
|---|---|---|---|---|
| Excel | `xlsx` | `.xlsx` | ✅ | ✅ |
| CSV | `csv` | `.csv` | ✅ (`,` `;` tab; UTF-8 yoki Windows-1251) | ✅ (UTF-8 BOM) |
| Aiken (Moodle) | `aiken` | `.txt`, `.aiken` | ✅ | ✅ faqat bir javobli va to'g'ri/noto'g'ri |
| Moodle GIFT | `gift` | `.gift`, `.txt` (mazmunidan aniqlanadi) | ✅ | ✅ hamma turlar; qiyinlik va ball saqlanmaydi |

## O'rnatish

Repozitoriydan:

```bash
pip install -e "packages/edumind-io[dev]"
```

> Paket TestPyPI'ga **hali nashr qilinmagan** (nashr workflow'i tayyor, pastdagi "Nashr qilish"
> bo'limiga qarang). Nashrdan keyin o'rnatish (`openpyxl` oddiy PyPI'dan olinadi):
>
> ```bash
> pip install -i https://test.pypi.org/simple/ --extra-index-url https://pypi.org/simple/ edumind-io
> ```

## Foydalanish

```python
from edumind_io import get_format, get_format_for_path

adapter = get_format_for_path("savollar.xlsx")  # yoki get_format("xlsx")
result = adapter.parse("savollar.xlsx")  # fayl yo'li yoki ikkilik oqim
for entry in result.entries:  # to'g'ri savollar
    print(entry.row, entry.question.text)
for error in result.errors:  # xato qatorlar
    print(error)  # "5-qator: Aynan bitta to'g'ri javob bo'lishi kerak"

questions = adapter.read("savollar.xlsx")  # qat'iy: xato bo'lsa InvalidQuestionsError
get_format("csv").write(questions, "savollar.csv")
```

## CLI

```bash
python -m edumind_io formats
python -m edumind_io validate questions.xlsx
python -m edumind_io convert questions.xlsx questions.aiken
python -m edumind_io convert savollar.txt savollar.csv --from aiken --strict
python -m edumind_io convert moodle.gift savollar.xlsx
```

Chiqish kodlari: `0` — muvaffaqiyatli, `1` — faylda xato qatorlar bor, `2` — faylni o'qib bo'lmadi
yoki format noma'lum. `--strict` bilan xato qator bo'lsa natija fayl yozilmaydi.

## CSV va XLSX ustunlari

Birinchi qator — sarlavha. Ustun nomlari katta-kichik harfga sezgir emas, o'zbekcha nomlar ham bo'ladi.

| Ustun | O'zbekcha | Qiymat |
|---|---|---|
| `type` | `turi` | `single`, `multiple`, `true_false`, `short` (bo'sh bo'lsa aniqlanadi) |
| `text` | `savol` | savol matni — **majburiy** |
| `topic` | `mavzu` | mavzu nomi |
| `difficulty` | `qiyinlik` | `oson` / `o'rta` / `qiyin` (yoki `easy` / `medium` / `hard`) |
| `points` | `ball` | musbat son, standart `1` |
| `explanation` | `izoh` | izoh |
| `A`, `B`, `C`, … | | javob variantlari |
| `correct` | `javob` | to'g'ri harf(lar): `B`, `A,C`; true_false uchun `to'g'ri`/`noto'g'ri` ham bo'ladi; short uchun javoblar `\|` bilan: `6\|olti` |

Namuna: [`tests/data/questions.csv`](https://github.com/satorovramazonbek/edumind/blob/main/packages/edumind-io/tests/data/questions.csv), Aiken:
[`tests/data/questions.txt`](https://github.com/satorovramazonbek/edumind/blob/main/packages/edumind-io/tests/data/questions.txt), GIFT:
[`tests/data/questions.gift`](https://github.com/satorovramazonbek/edumind/blob/main/packages/edumind-io/tests/data/questions.gift).

## Moodle GIFT

| GIFT | Savol turi |
|---|---|
| `{=to'g'ri ~xato ~xato}` | `single` |
| `{~%50%a ~%50%b ~%-100%c}` | `multiple` (ulushi musbat variantlar to'g'ri) |
| `{TRUE}` / `{FALSE}` | `true_false` |
| `{=6 =olti}` | `short` |

`$CATEGORY` ning oxirgi qismi — mavzu, `####` — izoh (bo'lmasa, to'g'ri javob izohi olinadi).
Esse, raqamli (`{#...}`), moslashtirish (`=a -> b`) va rasmli savollar xato qator sifatida qaytadi.
Ichida `->` bor qisqa javob GIFT'da moslashtirish deb o'qiladi, shuning uchun eksport qilinmaydi.

## Arxitektura va patternlar

- **Adapter** — `formats/`: har bir format `FormatAdapter` dan meros oladi va faqat
  `read_rows()` va `write()` ni yozadi. Tekshirish (`parse`) va qat'iy o'qish (`read`) umumiy.
- **Factory** — `registry.py`: `get_format("aiken")`, `get_format_for_path("a.xlsx")`.
  Yangi format qo'shish — bitta klass:

  ```python
  from edumind_io import register
  from edumind_io.formats import FormatAdapter


  @register
  class JsonFormat(FormatAdapter):
      name, label, extensions = "json", "JSON", ("json",)

      def read_rows(self, source): ...
      def write(self, questions, target): ...
  ```

- **Template Method** — `importer.py`: `BaseImporter.run()` = o'qish → tekshirish (`check` ilmog'i)
  → ko'rib chiqish (`preview` ilmog'i) → saqlash (`save`, abstrakt). `run(dry_run=True)` faqat
  natijani qaytaradi, hech narsa saqlamaydi. `allow_partial = False` — xato bo'lsa hech narsa
  saqlanmaydi.

  ```python
  from edumind_io import BaseImporter


  class DbImporter(BaseImporter):
      def save(self, questions):
          ...  # bazaga yozish
          return len(questions)


  report = DbImporter("xlsx").run(uploaded_file, dry_run=True)
  ```

- `schema.py` — `QuestionDTO`, `ChoiceDTO`, `ParseResult`, `RowError` (`dataclass`).
- `validation.py` — savol qoidalari: bir javobli savolda aynan 1 ta to'g'ri javob, kamida 2 ta
  variant, takroriy variant yo'q, qisqa javobli savolda javob matni bor va h.k.

## Testlar

```bash
pip install -e ".[dev]"
pytest --cov=edumind_io
```

## Jadval eksporti (0.3.0)

Savollardan tashqari istalgan jadvalni (masalan, test natijalarini) yozish mumkin:

```python
from edumind_io import Table, write_table

table = Table("Natijalar", ["Talaba", "Ball"], [["Ali", 8.5], ["Vali", 6]])
write_table(table, "natijalar.xlsx")  # format kengaytmadan aniqlanadi
write_table(table, buffer, fmt="csv")  # oqimga yozishda format ko'rsatiladi
```

XLSX'da sonlar va sanalar o'z turida saqlanadi, CSV UTF-8 BOM bilan yoziladi (Excel o'zbekcha
harflarni to'g'ri ochadi). Yangi format: `TableWriter` dan meros olib `@register_table_writer`.

## Nashr qilish (TestPyPI)

GitHub Actions'dagi **Publish edumind-io to TestPyPI** workflow'i (`.github/workflows/testpypi.yml`)
paketni yig'adi, `twine check` bilan tekshiradi va TestPyPI'ga yuklaydi. Token saqlanmaydi —
[trusted publishing](https://docs.pypi.org/trusted-publishers/) (OIDC) ishlatiladi.

1. `pyproject.toml` dagi `version` ni oshirib, `CHANGELOG.md` ga yozing — TestPyPI bir versiyani
   ikki marta qabul qilmaydi.
2. GitHub → Actions → *Publish edumind-io to TestPyPI* → **Run workflow**.

Qo'lda yuklash (TestPyPI API tokeni bilan):

```bash
cd packages/edumind-io
python -m build
twine check dist/*
twine upload -r testpypi dist/*
```

