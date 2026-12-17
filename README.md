# EduMind

[![CI](https://github.com/satorovramazonbek/edumind/actions/workflows/ci.yml/badge.svg)](https://github.com/satorovramazonbek/edumind/actions/workflows/ci.yml)

O'qituvchilar kurs, savollar banki va testlar yaratadigan, talabalar test topshirib natijalarini
kuzatadigan Django veb-platformasi. Platforma qayta ishlatiladigan komponentlardan yig'iladi.

> **Holat:** savollar banki (XLSX/CSV/Aiken/GIFT import), testlar, test topshirish, hisobotlar,
> talabaning mavzular grafigi, bildirishnomalar (sayt ichida va email) va REST API tayyor.

## Skrinshotlar

Demo ma'lumotlar bilan olingan.

| Savollar banki | Import: ko'rib chiqish va xato qatorlar |
|---|---|
| ![Savollar banki: filtr, qidiruv va savollar ro'yxati](docs/screenshots/question-bank.png) | ![Import sahifasi: to'g'ri va xato qatorlar](docs/screenshots/import-preview.png) |
| **Test topshirish: taymer va avtosaqlash** | **O'qituvchi hisoboti** |
| ![Test topshirish sahifasi](docs/screenshots/attempt.png) | ![Test bo'yicha hisobot: o'rtacha ball va eng ko'p xato qilingan savollar](docs/screenshots/report.png) |
| **REST API (Swagger)** | **Telefonda** |
| ![Swagger sahifasi](docs/screenshots/swagger.png) | <img src="docs/screenshots/attempt-mobile.png" alt="Test topshirish sahifasi telefon ekranida" width="260"> |
| **Talaba: mavzular bo'yicha natijalar** | |
| ![Mavzular grafigi: umumiy natija, eng zaif mavzu va har bir mavzu foizi](docs/screenshots/topic-chart.png) | |

## Arxitektura

```mermaid
flowchart LR
    io["edumind-io<br/>(sof Python)"] --> web
    qk["django-quizkit<br/>(Django ilova)"] --> web
    subgraph web["web/ — EduMind"]
        core --> accounts & courses & questionbank & assessment & notifications & reports
    end
```

| Qism | Joyi | Vazifasi |
|---|---|---|
| `edumind-io` | [`packages/edumind-io`](packages/edumind-io/README.md) | Savollarni XLSX/CSV/Aiken/GIFT formatlarida o'qish va yozish, jadvallarni eksport qilish, Django'siz |
| `django-quizkit` | [`packages/django-quizkit`](packages/django-quizkit/README.md) | Istalgan Django loyihasiga ulanadigan test ilovasi |
| `web/` | `web/apps/*` | EduMind loyihasi |

Batafsil: [`docs/architecture.md`](docs/architecture.md).
Qayta foydalanish hisoboti (kutubxonalar, umumiy komponentlar, takroriy kod tahlili):
[`docs/reuse-report.md`](docs/reuse-report.md).

## Ishga tushirish (Docker)

```bash
cp .env.example .env          # SECRET_KEY ni o'zgartiring
docker compose up --build
docker compose exec web python manage.py seed_demo
```

Sayt: <http://localhost:8000>, admin panel: <http://localhost:8000/admin/>.

## Lokal ishga tushirish (Docker'siz)

```bash
python3.12 -m venv .venv && source .venv/bin/activate
pip install -e packages/edumind-io -e packages/django-quizkit -r web/requirements-dev.txt
cp .env.example .env          # DATABASE_URL qatorini o'chirsangiz SQLite ishlatiladi
cd web
python manage.py migrate
python manage.py seed_demo
python manage.py runserver
```

## `.env` o'zgaruvchilari

| O'zgaruvchi | Tavsif |
|---|---|
| `SECRET_KEY` | Django maxfiy kaliti (majburiy) |
| `DEBUG` | `True` faqat dev rejimida |
| `ALLOWED_HOSTS` | Vergul bilan ajratilgan hostlar |
| `DATABASE_URL` | `postgres://user:pass@host:5432/db` (bo'lmasa SQLite) |
| `POSTGRES_DB`, `POSTGRES_USER`, `POSTGRES_PASSWORD` | `db` konteyneri uchun |
| `EMAIL_BACKEND`, `DEFAULT_FROM_EMAIL` | Email sozlamalari (dev: konsol) |
| `NOTIFICATION_CHANNELS` | Xabar kanallari (standart: `in_app,email`) |
| `SITE_URL` | Xatlardagi havolalar uchun sayt manzili (standart: `http://localhost:8000`) |
| `API_LOGIN_RATE`, `API_IMPORT_RATE` | API so'rovlar cheklovi (standart: `10/min`, `20/hour`) |
| `API_NUM_PROXIES` | Ilova oldidagi ishonchli proksilar soni (standart: `0`) |

## Demo foydalanuvchilar

`python manage.py seed_demo` buyrug'idan keyin (parol hammasida `demo12345`):

| Email | Rol |
|---|---|
| admin@edumind.uz | Administrator |
| teacher@edumind.uz | O'qituvchi |
| student1@edumind.uz, student2@edumind.uz | Talaba |

## Testlar

```bash
cd web && pytest --cov=apps
cd packages/edumind-io && pytest --cov=edumind_io
cd packages/django-quizkit && pytest --cov=quizkit
ruff check . && ruff format --check .
```

Coverage (2026-12-17): `web` — 99%, `edumind-io` — 99%, `django-quizkit` — 99%.

## Bajarilgan funksional talablar

**1. Foydalanuvchilar va kurslar**
- [x] Ro'yxatdan o'tish, kirish, chiqish (email orqali)
- [x] Rollar: Administrator, O'qituvchi, Talaba — Django `Group` / `Permission` orqali
- [x] O'qituvchi kurs yaratadi, tahrirlaydi, o'chiradi; talabalar taklif kodi orqali qo'shiladi
- [x] Kurs ichida mavzular (Topic)
- [x] (Q) Parolni email orqali tiklash
- [ ] (Q) Google orqali kirish (OAuth2)

**2. Savollar banki** (`questionbank` + `edumind-io`)
- [x] Savol turlari: bir javobli, ko'p javobli, to'g'ri/noto'g'ri, qisqa javob (aniq matn bilan)
- [x] Har bir savolda mavzu, qiyinlik darajasi, izoh, ball
- [x] Savollarni qo'lda yaratish, tahrirlash, o'chirish; mavzu, qiyinlik, tur bo'yicha filtr va qidiruv
- [x] Import: Excel (XLSX), CSV, Aiken; import oldidan ko'rib chiqish sahifasi va xato qatorlar ro'yxati
- [x] Eksport: XLSX, CSV (va Aiken); namuna fayllar
- [x] (Q) Moodle GIFT formati: import va eksport

**3. Testlar (`django-quizkit` + `web/apps/quizzes`)**
- [x] Test sozlamalari: nomi, vaqt cheklovi, urinishlar soni, boshlanish va tugash sanasi
- [x] Ikki usulda tuzish: bankdan qo'lda tanlash (filtr/qidiruv bilan) yoki qoida bo'yicha tasodifiy
  tanlash ("1-mavzudan 5 ta oson")
- [x] Savol va javob variantlari tartibini aralashtirish
- [x] Baholash usuli testga qarab: hammasi yoki hech narsa, qisman ball, manfiy ball
- [x] E'lon qilishdan oldin tekshiruv va o'qituvchi uchun "ko'rib chiqish" sahifasi
- [ ] (Q) PDF sertifikat

**4. Test topshirish (`web/apps/assessment`)**
- [x] Talaba testni boshlaydi, javoblar saqlanib boradi; vaqt tugaganda test avtomatik topshiriladi
  (brauzerda taymer + serverda muddat tekshiruvi va `close_expired_attempts` buyrug'i)
- [x] Natijalar sahifasi: umumiy ball, to'g'ri / noto'g'ri / javobsiz savollar; to'g'ri javoblar va
  izohlar — o'qituvchi testda ruxsat bersa
- [x] O'qituvchi qisqa javobli savollarga ballni qo'lda o'zgartiradi (umumiy ball qayta hisoblanadi)
- [x] (Q) Avtosaqlash: sahifa yangilansa yoki internet uzilsa javoblar yo'qolmaydi (JS + localStorage)

**5. Bildirishnomalar (`notifications`)**
- [x] Yangi test e'lon qilinganda va natija chiqqanda talabaga xabar (`django-quizkit` signallari orqali)
- [x] 2 kanal: email (dev rejimida konsol) va sayt ichida (navbarda o'qilmaganlar soni)
- [ ] (Q) Telegram bot

**6. Hisobotlar (`web/apps/reports`)**
- [x] O'qituvchi paneli: har bir test bo'yicha o'rtacha ball, eng ko'p xato qilingan savollar,
  topshirmagan talabalar (kurs bo'yicha umumiy jadval va test bo'yicha batafsil)
- [x] Natijalarni va savollar statistikasini XLSX yoki CSV ga eksport (`edumind_io.write_table`)
- [x] (Q) Talaba uchun mavzular kesimidagi natijalar grafigi: umumiy natija, har bir mavzu foizi va
  eng zaif mavzu (har bir test bo'yicha eng yaxshi urinish); o'qituvchi ham istalgan talabaning
  grafigini ko'radi

## REST API (`web/apps/api`)

Swagger: <http://localhost:8000/api/docs/>, OpenAPI sxemasi: `/api/schema/`. Barcha manzillar
`/api/v1/` ostida; JWT (`Authorization: Bearer <access>`) yoki sayt sessiyasi bilan ishlaydi.

| Metod | Endpoint | Kim uchun |
|---|---|---|
| POST | `/auth/token/`, `/auth/token/refresh/` | Hamma |
| GET, POST | `/courses/` | O'qituvchi, talaba (yaratish — o'qituvchi) |
| POST | `/courses/join/` | Talaba |
| GET, POST | `/courses/{id}/questions/` (`q`, `topic`, `difficulty`, `type`) | Kurs egasi |
| POST | `/courses/{id}/questions/import/` → `/import/{job}/confirm/` | Kurs egasi |
| GET | `/courses/{id}/questions/export/?format=xlsx` | Kurs egasi |
| GET, POST | `/courses/{id}/quizzes/` | Kurs a'zolari (yaratish — kurs egasi) |
| POST | `/quizzes/{id}/attempts/` | Talaba |
| PATCH | `/attempts/{id}/answers/` | Talaba (o'z urinishi) |
| POST | `/attempts/{id}/submit/` | Talaba (o'z urinishi) |
| GET | `/attempts/{id}/result/` | Talaba (o'z urinishi), kurs egasi |
| GET | `/quizzes/{id}/report/` | Kurs egasi |
| GET | `/notifications/` (`is_read`) | Hamma (o'ziniki) |

```bash
curl -X POST localhost:8000/api/v1/auth/token/ \
  -H "Content-Type: application/json" \
  -d '{"email": "teacher@edumind.uz", "password": "demo12345"}'
```

## AI foydalanish

Loyihada AI yordamchi — Claude Code (Anthropic) ishlatildi. U yordamida yozilgan qismlar:

| Qism | Nima uchun ishlatildi |
|---|---|
| 1-bosqich: papka tuzilmasi, Docker, CI, `core`, `accounts`, `courses` | kod, shablonlar, testlar, README |
| `edumind-io`: format adapterlari, registry, `BaseImporter`, CLI, jadval eksporti | kod, testlar, hujjat |
| `django-quizkit`: `Question` va `Choice` modellari | kod, testlar |
| `questionbank`, `assessment` (JS taymer va avtosaqlash bilan), `reports`, `notifications`, `api` | kod, shablonlar, testlar, hujjat |
| `docs/reuse-report.md`, README, skrinshotlar | matn, takroriy kod tahlili, sahifalarni suratga olish |

AI ishtirok etgan commitlarning ko'pida `Co-Authored-By: Claude` belgisi bor:
`git log --grep="Co-Authored-By: Claude"`.

Natija avtomatik testlar (440 ta), `ruff` va CI bilan tekshiriladi. Test topshirish sahifasi
qo'shimcha ravishda Chrome brauzerida ham sinaldi.

## Litsenziya

[MIT](LICENSE)
