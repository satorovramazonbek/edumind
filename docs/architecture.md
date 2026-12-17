# Arxitektura

## Uch qatlam

1. **`edumind-io`** — sof Python kutubxona. Django importi taqiqlangan (CI'da `grep` bilan tekshiriladi).
2. **`django-quizkit`** — qayta ishlatiladigan Django ilova. Foydalanuvchi modeliga
   `settings.AUTH_USER_MODEL`, kursga `GenericForeignKey`, mavzuga `QUIZKIT["TOPIC_MODEL"]` orqali bog'lanadi.
3. **`web/`** — EduMind loyihasi, ikkala paketni ishlatadi.

## `web/apps`

| Ilova | Vazifasi |
|---|---|
| `core` | Abstract modellar (`TimeStampedModel`, `OwnedModel`), mixinlar (`TeacherRequiredMixin`, `StudentRequiredMixin`, `CourseMemberRequiredMixin`, `CourseOwnerRequiredMixin`), `BootstrapFormMixin`, `generate_code`, `seed_demo` |
| `accounts` | Email bilan kiradigan `User`, rollar → `Group`/`Permission` (`roles.py`), auth sahifalari |
| `courses` | `Course` (taklif kodi, talabalar M2M), `Topic` |
| `questionbank` | Savollar banki sahifalari, `ImportJob` (yuklash → ko'rib chiqish → tasdiqlash), eksport. Mantiq `services.py` da (Facade): `import_questions()`, `create_import_job()`, `export_questions()`; `CourseQuestionImporter` — `edumind_io.BaseImporter` ning davomi (Template Method), filtr — `django-filter` |
| `quizzes` | Kurs ichida testlarni boshqarish — `django-quizkit` ustidagi yupqa qatlam (ruxsatlar, formalar, shablonlar) |
| `assessment` | Test topshirish: boshlash, avtosaqlash, topshirish, natija, o'qituvchi bahosi. Mantiq `services.py` da (Facade): `start_attempt()`, `save_answers()`, `submit_attempt()`, `finalize_expired()`, `set_manual_score()`, `build_result()`; baholashni `quizkit.services.grade_attempt` (Strategy) bajaradi. `quizzes` sahifasiga `{% quiz_attempt_panel %}` tegi orqali ulanadi |
| `reports` | O'qituvchi hisobotlari: `quiz_report()` (eng yaxshi urinish bo'yicha o'rtacha ball, eng ko'p xato qilingan savollar, topshirmagan talabalar), `course_report()`, `export_quiz_report()` — jadval `edumind_io.write_table()` orqali XLSX/CSV ga yoziladi |
| `api` | REST API (`/api/v1/`, DRF + JWT + drf-spectacular). Yangi mantiq yo'q: view'lar `questionbank`, `assessment`, `reports` servislarini chaqiradi |
| `notifications` | Talabaga xabar: yangi test e'lon qilinganda va natija chiqqanda. `receivers.py` quizkit signallarini tinglaydi (Observer), `channels.py` — `InAppChannel`, `EmailChannel` (Strategy) va `get_channel()` (Factory), `services.py` — `notify()` (Facade) |

## django-quizkit ichida

| Modul | Vazifasi | Pattern |
|---|---|---|
| `models.py` | `Question`, `Choice`, `Quiz`, `QuizQuestion`, `QuizRule`, `Attempt`, `Answer` | — |
| `scoring.py` | `AllOrNothing`, `PartialCredit`, `NegativeMarking`, `get_scoring()` | Strategy + Factory |
| `selectors.py` | Qo'lda / qoida bo'yicha tanlash, aralashtirish, e'lon oldi tekshiruvi | — |
| `services.py` | `publish_quiz`, `create_attempt`, `grade_attempt` | Facade |
| `signals.py` | `quiz_published`, `attempt_graded` | Observer |

## Rollar va ruxsatlar

- Har bir rol bitta `Group`: *Administrator*, *O'qituvchi*, *Talaba*. Guruhlar va ularning ruxsatlari
  `post_migrate` signalida `accounts/roles.py` dagi `ROLE_PERMISSIONS` lug'atidan yaratiladi.
- Foydalanuvchi saqlanganda (`post_save`) u faqat o'z roli guruhida qoldiriladi.
- View'larda ikki daraja tekshiruv: **model darajasidagi ruxsat** (`PermissionRequiredMixin`,
  masalan `courses.add_course`) va **obyekt darajasidagi ruxsat** (`CourseOwnerRequiredMixin` —
  faqat kurs egasi; `CourseMemberRequiredMixin` — egasi yoki kurs talabasi).
- `core` mixinlari `courses` ni import qilmaydi: kurs obyekti `is_member()` / `is_owned_by()`
  metodlariga ega bo'lishi kifoya.

## Savollar importi

```mermaid
sequenceDiagram
    participant T as O'qituvchi
    participant V as ImportView
    participant S as services (Facade)
    participant IO as edumind-io
    participant DB as quizkit.Question
    T->>V: fayl (≤ 5 MB, .xlsx/.csv/.txt/.gift)
    V->>S: create_import_job()
    S->>IO: BaseImporter.run(dry_run=True) — o'qish, tekshirish
    S-->>V: ImportJob (to'g'ri / xato qatorlar, yangi mavzular)
    T->>V: ko'rib chiqish sahifasida "Import qilish"
    V->>S: confirm_import_job()
    S->>IO: run() — to'g'ri qatorlar
    IO->>S: save() — bulk_create
    S->>DB: Question + Choice
```

## Test topshirish

```mermaid
stateDiagram-v2
    [*] --> in_progress: start_attempt()\nsavollar va variantlar tartibi muzlatiladi
    in_progress --> in_progress: save_answers()\n(avtosaqlash, "Saqlash")
    in_progress --> submitted: submit_attempt()
    in_progress --> expired: vaqt tugadi\nfinalize_expired()
    submitted --> submitted: set_manual_score()
    expired --> expired: set_manual_score()
```

- **Muddat** = `started_at + time_limit_min` va test `closes_at` dan eng ertasi. Server muddatni har
  so'rovda o'zi tekshiradi (`QUIZKIT["GRACE_PERIOD_SECONDS"]` imtiyoz bilan), brauzer taymeri faqat
  qulaylik uchun. Muddat o'tgan urinish keyingi murojaatda (talaba, o'qituvchi sahifasi yoki
  `python manage.py close_expired_attempts`) saqlangan javoblar bilan `expired` holatida baholanadi.
- **Javoblar yo'qolmasligi**: `static/js/attempt.js` har o'zgarishni `localStorage` ga yozadi va
  `POST /attempts/<id>/autosave/` ga yuboradi. Server saqlamaguncha yozuv "sinxronlanmagan" bo'lib
  qoladi — sahifa yangilansa yoki internet qaytsa javoblar tiklanib, qayta yuboriladi.
  Saqlangani faqat serverning `{"ok": true}` javobi bilan tasdiqlanadi (sessiya tugasa login sahifasi
  ham 200 qaytaradi). "Topshirish" avval javoblarni saqlaydi: internet yo'q bo'lsa, talaba sahifada
  qoladi. Sahifa keshlanmaydi (`never_cache`).
- **Sizib chiqmaslik**: test yechish sahifasida `is_correct`, qisqa javob matni va izohlar
  yuborilmaydi (testlar bilan tekshiriladi). Variant qiymati — faqat ID.
- **Ruxsatlar**: talaba — `quizkit.add_attempt` + kurs a'zosi + faqat o'z urinishi; o'qituvchi —
  `quizkit.view_attempt` / `quizkit.change_answer` + kurs egasi.

## Bildirishnomalar

```mermaid
flowchart LR
    P["publish_quiz()"] -- quiz_published --> R["notifications/receivers.py"]
    G["grade_attempt()"] -- attempt_graded --> R
    R --> N["services.notify()"]
    N --> I["InAppChannel<br/>(sayt ichida)"]
    N --> E["EmailChannel"]
```

- `quizkit`, `quizzes` va `assessment` bildirishnomalar borligini bilmaydi: ular faqat signal yuboradi.
- Har bir kanal uchun alohida `Notification` yozuvi. Yuborib bo'lmagan xabarda `sent_at` bo'sh qoladi.
- Xabar yuborishdagi xato testni e'lon qilish yoki topshirishni to'xtatmaydi, faqat logga yoziladi.
- Test e'londan olinib, qayta e'lon qilinsa, xabar faqat uni hali olmagan talabalarga boradi.
- Yangi kanal: `Channel` dan meros olgan klass + `@register_channel`, `Notification.Channel` dagi nom va
  `NOTIFICATION_CHANNELS` sozlamasi.
- Xatlar so'rov ichida, bitta ulanish orqali ketadi (fon navbati yo'q): katta kurslarda Celery kabi
  navbat kerak bo'ladi.

## REST API

- **Autentifikatsiya**: JWT (`simplejwt`) yoki sessiya (CSRF bilan). Tokensiz so'rov — 401.
- **Ruxsatlar** (`api/permissions.py`) — saytdagi kabi ikki daraja: `HasModelPermissions` (rol guruhi
  ruxsati) va `IsCourseOwner` / `IsCourseMember` / `IsAttemptOwner` (obyekt).
- **Xatolar** (`api/exceptions.py`): noto'g'ri ma'lumot — 400; holat to'g'ri kelmasa (vaqt tugagan,
  urinishlar soni tugagan, import allaqachon yakunlangan) — 409; e'lon qilinmagan test talabaga — 404.
- **Javoblarni saqlash**: sayt formasi har doim to'liq yuboriladi (`save_answers`), API esa faqat
  o'zgargan savollarni yuboradi (`update_answers`); bitta javob xato bo'lsa hech biri saqlanmaydi.
- **Sizib chiqmaslik**: talaba uchun alohida serializer'lar (`AttemptQuestionSerializer`), ularda
  `is_correct` maydoni umuman yo'q, qisqa javobli savolda `choices` bo'sh.
- **Throttling**: login va import. Hisoblagich Django keshida, standart `LocMemCache` har bir server
  jarayoni uchun alohida — bir nechta worker bilan ishlaganda umumiy kesh (Redis) kerak.
