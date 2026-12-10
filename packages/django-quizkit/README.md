# django-quizkit

Istalgan Django loyihasiga ulanadigan, qayta ishlatiladigan test (quiz) ilovasi.
Loyihaning foydalanuvchi, kurs yoki mavzu modellariga to'g'ridan-to'g'ri bog'lanmaydi.

## Ulash

```bash
pip install django-quizkit        # yoki: pip install -e packages/django-quizkit
```

```python
# settings.py
INSTALLED_APPS = [..., "django.contrib.contenttypes", "quizkit"]

QUIZKIT = {
    "DEFAULT_SCORING": "partial",  # all_or_nothing | partial | negative
    "TOPIC_MODEL": "courses.Topic",  # ixtiyoriy
}

# urls.py
(path("quiz/", include("quizkit.urls")),)
```

```bash
python manage.py migrate quizkit
```

## Loyihaga bog'lanish

| Bog'lanish | Qanday |
|---|---|
| Foydalanuvchi | `settings.AUTH_USER_MODEL` |
| Kontekst (kurs, guruh, …) | `GenericForeignKey`: `quiz.context = course`, `Quiz.objects.for_context(course)` |
| Mavzu | `GenericForeignKey`: `question.topic = topic`, `Question.objects.for_topic(topic)` (`None` — mavzusiz savollar) |

Mavzu modeli `QUIZKIT["TOPIC_MODEL"]` bilan tekshiriladi (`Question.clean()`). Mavzu o'chirilsa,
savollar o'chmaydi — mavzusiz qoladi; shu mavzuga tegishli tanlash qoidalari o'chiriladi.

## Savollar

- Turlar: `single`, `multiple`, `true_false`, `short`; qiyinlik: `easy`, `medium`, `hard`
  (`edumind-io` qiymatlari bilan bir xil).
- Qisqa javobli savolda qabul qilinadigan javoblar — `is_correct=True` variantlar;
  `matches_text_answer()` katta-kichik harf, bo'shliq va apostrof farqini e'tiborsiz qoldiradi.
- `choice_errors()` — variantlar savol turiga mosligini tekshiradi (formset uchun).
- `QuestionQuerySet`: `for_context`, `for_topic`, `for_topics`, `search`, `with_choices`.

## Sozlamalar (`QUIZKIT`)

| Kalit | Standart | Tavsif |
|---|---|---|
| `DEFAULT_SCORING` | `"all_or_nothing"` | Yangi testning baholash usuli |
| `NEGATIVE_MARKING_PENALTY` | `0.25` | Manfiy baholashda noto'g'ri javob uchun ayiriladigan ulush |
| `TOPIC_MODEL` | `None` | Mavzu modeli (`"app_label.Model"`) |
| `GRACE_PERIOD_SECONDS` | `5` | Vaqt tugaganidan keyingi imtiyoz |
| `BASE_TEMPLATE` | `"quizkit/base.html"` | Paket shablonlari kengaytiradigan bazaviy shablon |

Shablonlarni loyihaning `templates/quizkit/` papkasida qayta yozish mumkin.

## Baholash strategiyalari (Strategy + Factory)

| Nomi | Klass | Qoida |
|---|---|---|
| `all_or_nothing` | `AllOrNothing` | To'liq to'g'ri — to'liq ball, aks holda 0 |
| `partial` | `PartialCredit` | `ball × max(0, to'g'ri/jami_to'g'ri − noto'g'ri/jami_noto'g'ri)` |
| `negative` | `NegativeMarking` | To'g'ri — ball, noto'g'ri — `−ball × penalty`, javobsiz — 0 |

Qisqa javob `Question.matches_text_answer` bilan bir xil qoida (`normalize_answer`) bo'yicha solishtiriladi. Yangi usul qo'shish:

```python
from quizkit.scoring import ScoringStrategy, register_scoring


@register_scoring
class Strict(ScoringStrategy):
    name = "strict"
    label = "Qattiq"

    def score_choices(self, *, correct, selected, total, points):
        return points if selected == correct else -points
```

Usul avtomatik ravishda `Quiz.scoring` tanlovlarida paydo bo'ladi, migratsiya kerak emas.

## Test tuzish

```python
from quizkit.services import set_manual_questions, publish_quiz, create_attempt, grade_attempt

set_manual_questions(quiz, [q1.pk, q2.pk])  # qo'lda
QuizRule(quiz=quiz, topic=topic, difficulty="easy", count=5)  # yoki qoida bo'yicha tasodifiy
publish_quiz(quiz)  # tekshiradi va quiz_published signalini yuboradi
attempt = create_attempt(quiz, user)  # savollar va variantlar tartibi muzlatiladi
grade_attempt(attempt)  # testning strategiyasi bilan baholaydi -> attempt_graded signali
```

## Signallar (Observer)

- `quizkit.signals.quiz_published(quiz)` — test e'lon qilinganda;
- `quizkit.signals.attempt_graded(attempt)` — natija chiqqanda (tranzaksiyadan keyin).

## example_project

[`example_project/`](example_project/README.md) — paketni EduMind'siz ishlatuvchi
"haydovchilik guvohnomasi testi" loyihasi.

## Testlar

```bash
pip install -e ".[dev]"
pytest --cov=quizkit
```
