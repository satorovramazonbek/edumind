# Qayta foydalanish hisoboti

Holat: 2026-12-15 (`edumind-io` 0.4.0, `django-quizkit` 0.2.0, `web` — hisobotlar va REST API bilan).

Uch savolga javob beradi: qaysi tayyor kutubxonalar olingan va nima uchun, o'zimiz yozgan qaysi
qismlar necha joyda qayta ishlatiladi, kodda qancha takror bor va u nega qolgan.

## Qisqacha

| Ko'rsatkich | Qiymat |
|---|---|
| Ishchi kod (Python, testlar va migratsiyalarsiz, bo'sh qator va izoh qatorlarisiz) | 5780 qator |
| Shundan qayta ishlatiladigan paketlarda | 2142 qator (37%): `edumind-io` 1325, `django-quizkit` 817 |
| `django-quizkit` ni ishlatadigan joylar | EduMind'ning 6 ta ilovasi va mustaqil `example_project` |
| `edumind-io` ni ishlatadigan joylar | `questionbank`, `reports` va buyruq qatori (CLI) |
| pylint topgan takror (kamida 4 qator) | 3 ta blok, 21 qator (≈ 0,4%) |

## 1. Tayyor kutubxonalar

Tanlash mezonlari: vazifani to'liq yopishi, Django 5.2 bilan ishlashi, ochiq litsenziya va
o'zimiz yozsak xavfsizlik yoki format tafsilotlarida xato qilish ehtimoli.

### Ishchi muhit

| Kutubxona (litsenziya) | Qayerda | Nima uchun tayyor yechim |
|---|---|---|
| Django 5.2 (BSD) | butun `web`, `django-quizkit` | ORM, auth, formalar, admin, CSRF himoyasi. `Group` / `Permission` rollar uchun yetarli, alohida rol tizimi yozilmadi |
| openpyxl (MIT) | `edumind-io`: `formats/xlsx.py`, `tables.py` | XLSX — ZIP ichidagi XML. `pandas` ham o'qiy oladi, lekin bizga faqat qatorlarni o'qish va yozish kerak, u ortiqcha og'ir bog'liqlik bo'lardi |
| django-filter (BSD) | `questionbank/filters.py` | Bitta `QuestionFilter` klassi uch joyda ishlaydi: bank sahifasi, fayl eksporti, REST API |
| Django REST Framework (BSD) | `apps/api` | Serializer, ruxsat, sahifalash, throttling |
| djangorestframework-simplejwt (MIT) | `/api/v1/auth/token/` | Token imzolash va muddatini tekshirishni o'zimiz yozish xavfli |
| drf-spectacular (BSD) | `/api/docs/` | Swagger serializer'lardan yaratiladi, hujjat koddan orqada qolmaydi. CI sxemani tekshiradi |
| django-environ (MIT) | `config/settings` | Maxfiy kalitlar `.env` dan, `DATABASE_URL` bitta qatorda |
| psycopg 3 (LGPL) | PostgreSQL | Django tavsiya qiladigan drayver. O'zgartirmasdan, kutubxona sifatida ishlatamiz |
| gunicorn (MIT) | prod server | WSGI server |
| Bootstrap 5.3 va Bootstrap Icons (MIT) | `templates/base.html` | Mobil qurilmaga mos tayyor komponentlar |

Standart kutubxona yetgan joyda paket qo'shilmadi: CSV — `csv`, CLI — `argparse`, formatlar
orasidagi model — `dataclasses`, taklif kodi — `secrets`.

### Ishlab chiqish

pytest, pytest-django, pytest-cov (testlar va qamrov), ruff (lint va format, `flake8` + `black`
o'rniga bitta vosita), pre-commit. pylint faqat shu hisobotdagi tahlil uchun ishlatildi.

### O'zimiz yozganlarimiz

| Vazifa | Sabab |
|---|---|
| Aiken va GIFT o'qish va yozish | Matnli, uncha katta bo'lmagan formatlar. Muhimi — xato qatorni raqami va o'zbekcha izohi bilan ko'rsatish |
| Baholash strategiyalari va savollarni tasodifiy tanlash | Loyihaning asosiy mantig'i va `django-quizkit` ning maqsadi |
| Javoblarni avtosaqlash (`static/js/attempt.js`) | Bitta sahifadagi vazifa uchun JS freymvork ortiqcha |

## 2. O'zimiz yozgan qayta ishlatiladigan komponentlar

### `edumind-io` — sof Python kutubxona

Django'ga bog'liq emas (CI har safar tekshiradi). Veb-ilovasiz ham ishlaydi:
`python -m edumind_io convert questions.xlsx questions.aiken`.

| Komponent | Pattern | Qayta ishlatilishi |
|---|---|---|
| `FormatAdapter` → `XlsxFormat`, `CsvFormat`, `AikenFormat`, `GiftFormat` | Adapter | Import, eksport, namuna fayllar, CLI. XLSX va CSV umumiy `formats/tabular.py` ga tayanadi |
| `get_format()`, `@register` | Factory | Yangi format — bitta klass, chaqiruvchi kod o'zgarmaydi |
| `BaseImporter.run()` | Template Method | `CourseQuestionImporter` faqat `check()` va `save()` ni yozadi |
| `Table`, `write_table()`, `TableWriter` | Strategy + Factory | `reports` eksporti. Savolga bog'liq emas, istalgan jadvalni yozadi |

### `django-quizkit` — qayta ishlatiladigan Django ilova

Loyiha modellarini bilmaydi: foydalanuvchi — `settings.AUTH_USER_MODEL`, kurs —
`GenericForeignKey`, mavzu — `QUIZKIT["TOPIC_MODEL"]`.

| Komponent | Pattern | Qayta ishlatilishi |
|---|---|---|
| Modellar va `QuerySet` metodlari (`for_context`, `with_choices`) | — | `questionbank`, `quizzes`, `assessment`, `reports`, `api`, `core` (`seed_demo`) |
| `ScoringStrategy`, `get_scoring()` | Strategy + Factory | Sayt, API va muddati tugaganda avtomatik topshirish bitta `grade_attempt()` orqali baholaydi |
| `publish_quiz()`, `create_attempt()`, `grade_attempt()` | Facade | `quizzes`, `assessment` |
| `quiz_published`, `attempt_graded` signallari | Observer | Yuboriladi; tinglovchisi `notifications` ilovasi bilan qo'shiladi |

**Mustaqillik isboti:** [`example_project`](../packages/django-quizkit/example_project/README.md) —
boshqa mavzudagi (haydovchilik guvohnomasi testi) loyiha. Unda EduMind kodi, kurs va mavzu
modellari yo'q, shablon va baholash usuli loyiha darajasida almashtirilgan.

### `web/apps/core` — ilovalar uchun umumiy qism

| Komponent | Qaysi ilovalarda |
|---|---|
| `CourseOwnerRequiredMixin` | 5 ta: `courses`, `questionbank`, `quizzes`, `assessment`, `reports` |
| `BootstrapFormMixin` | 4 ta ilovadagi 11 ta forma: `accounts`, `courses`, `questionbank`, `quizzes` |
| `CourseMemberRequiredMixin` | 3 ta: `courses`, `quizzes`, `assessment` |
| `TimeStampedModel` | 2 ta: `courses`, `questionbank` |
| `ExportFile`, `file_response()` | 3 ta: `questionbank`, `reports`, `api` |
| `percent()` | 2 ta: `assessment`, `reports` |
| `OwnedModel`, `TeacherRequiredMixin`, `StudentRequiredMixin`, `generate_code()` | 1 ta: `courses` |

Mixinlar `courses` ni import qilmaydi: kurs obyektida `is_member()` va `is_owned_by()` bo'lishi
kifoya.

**Ochiq band:** TZ bu komponentlar kamida 3 ta ilovada ishlatilishini talab qiladi. Kurs mixinlari
va forma mixini buni bajaradi, abstract modellar hali yo'q. `notifications` dagi `Notification`
modeli `TimeStampedModel` dan meros olsa, u uchinchi ilova bo'ladi. `Quiz` va `Question` `core` dan
meros ololmaydi, chunki `django-quizkit` EduMind'ga bog'lanmasligi kerak.

### Servis qatlami — sayt va API uchun bitta mantiq

REST API biznes qoidalarini qayta yozmaydi, sayt ishlatadigan servislarni chaqiradi:

| Servis | Sayt | API |
|---|---|---|
| `questionbank.services`: import va eksport | ✔ | ✔ |
| `assessment.services`: boshlash, topshirish, natija, muddat | ✔ | ✔ |
| `reports.services.quiz_report()` | ✔ | ✔ |
| `QuestionFilter`, `JoinCourseForm` | ✔ | ✔ |

`quizzes.views.QuizObjectMixin` ni `assessment` va `reports` ham ishlatadi. Shablonlarda umumiy
qismlar ajratilgan: `partials/form_fields.html` 10 marta, `partials/auth_card.html` 14 marta
chaqiriladi.

## 3. Takroriy kod tahlili

```bash
pip install pylint
cd web
PYTHONPATH="../packages/edumind-io:../packages/django-quizkit" pylint \
  --disable=all --enable=duplicate-code --min-similarity-lines=4 \
  --ignore=migrations,tests,example_project,conftest.py \
  apps config ../packages/edumind-io/edumind_io ../packages/django-quizkit/quizkit
```

(Windows'da `PYTHONPATH` ajratuvchisi `;`.) pylint 4.2.0 uchta blok topdi:

| № | Joylar | Hajmi | Qaror va sabab |
|---|---|---|---|
| 1 | `api/serializers.py` (`QuizSerializer`) va `quizzes/forms.py` (`QuizForm`) | 11 qator | **Qoladi.** Mantiq emas, maydon nomlari ro'yxati. Umumiy ro'yxat bo'lsa, formaga qo'shilgan maydon o'z-o'zidan ochiq API'ga ham chiqib ketardi |
| 2 | `core/models.py` va `quizkit/models.py` (`TimeStampedModel`) | 5 qator | **Qoladi.** Umumiy qilinsa, `django-quizkit` EduMind'ga bog'lanib, alohida o'rnatib bo'lmaydi |
| 3 | `edumind_io/validation.py` va `quizkit/models.py` (variantlarni tekshirish) | 5 qator | **Qoladi.** Biri DTO, ikkinchisi model bilan ishlaydi, paketlar bir-birini bilmaydi. Qoida o'zgarsa ikkala joyda ham yangilash kerak |

4 qator — pylint'ning standart chegarasi; 6 qatorga ko'tarilsa, faqat 1-blok qoladi.

### pylint ko'rmaydigan takrorlar

Kodni o'qib chiqishda topilgan, nomi yoki tuzilishi biroz farq qiladigan joylar:

| Joylar | Izoh |
|---|---|
| `edumind_io.validation.normalize()` va `quizkit.utils.normalize_answer()` | Apostrof va bo'shliqlarni bir xil qiladi. Sabab 3-blokdagi kabi: paketlar mustaqil |
| `QuestionType`, `Difficulty`: `edumind_io.schema` (`StrEnum`) va `quizkit.models` (`TextChoices`) | Qiymatlari bir xil, shu tufayli DTO va model orasida jadvalsiz o'tkaziladi |
| `ExportFile`: `questionbank/services.py` va `reports/services.py` | **Birlashtirildi**: `core/export.py` da bitta `ExportFile` va `file_response()`. `questionbank` undan meros olib, ikkita maydon qo'shadi |
| Foiz hisoblash: `assessment` (`AttemptResult.percent`) va `reports` (`_percent()`) | **Tuzatildi.** Yaxlitlash har xil edi: 4 balldan 2,5 ball natija sahifasida 62%, hisobotda 63% chiqardi. Endi ikkalasi `core.utils.percent()` ni chaqiradi |
| Kurs ro'yxati sanoqlari: `courses/views.py` va `api/views.py` | **Birlashtirildi**: `CourseQuerySet.with_counts()`. Sayt ro'yxatida yo'qolgan tartiblash ham shu bilan tuzaldi |
| Test sanalarini tekshirish: `Quiz.clean()` va `QuizSerializer.validate()` | DRF modelning `clean()` metodini chaqirmaydi, shuning uchun bitta shart takrorlangan |
| `core/mixins.py` va `api/permissions.py` (kurs egasi va a'zosi) | Django va DRF ruxsat interfeyslari har xil. Qoidaning o'zi bitta joyda: `Course.is_owned_by()`, `Course.is_member()` |

### Tahlil chegarasi

pylint faqat Python fayllarini solishtiradi. HTML shablonlar va `attempt.js` vosita bilan
tekshirilmagan.

## Xulosa

- Paketlar orasidagi kichik takror — ularning mustaqilligi uchun ongli to'lov: umumiy uchinchi paket
  ochish 10 qatordan qimmatroq tushardi.
- Asosiy mantiq (import, test topshirish, baholash, hisobot) bitta servis qatlamida: sayt va API uni
  birga ishlatadi. `web` ichida kichik takrorlar bor, ular yuqorida ko'rsatilgan.
- Qilinadigan ish: `TimeStampedModel` ni `notifications` da ishlatish.
