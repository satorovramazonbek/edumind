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
| `quizzes` | Kurs ichida testlarni boshqarish — `django-quizkit` ustidagi yupqa qatlam (ruxsatlar, formalar, shablonlar) |
| `questionbank`, `assessment`, `notifications`, `reports` | keyingi bosqichlarda |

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
