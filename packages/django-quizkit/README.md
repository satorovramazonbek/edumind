# django-quizkit

Istalgan Django loyihasiga ulanadigan, qayta ishlatiladigan test (quiz) ilovasi.
Foydalanuvchi va kurs modellariga to'g'ridan-to'g'ri bog'lanmaydi.

> Holat: `0.1.0` — skelet. Modellar, baholash strategiyalari va `example_project` `0.2.0` versiyada qo'shiladi.

## Ulash

```bash
pip install django-quizkit
```

```python
# settings.py
INSTALLED_APPS = [..., "quizkit"]

QUIZKIT = {
    "DEFAULT_SCORING": "all_or_nothing",
}

# urls.py
(path("quiz/", include("quizkit.urls")),)
```

## Modellar

| Model | Maydonlar | Bog'lanish |
|---|---|---|
| `Question` | `type`, `text`, `difficulty`, `explanation`, `points` | `owner` → `AUTH_USER_MODEL`; `context` va `topic` — `GenericForeignKey` |
| `Choice` | `text`, `is_correct`, `order` | `question` → `Question` |

Paket loyihaning kurs/mavzu modellarini import qilmaydi. Mavzu modeli sozlamada beriladi:

```python
QUIZKIT = {"TOPIC_MODEL": "courses.Topic"}
```

Kurs o'chirilganda uning savollari ham o'chishi uchun loyiha modeliga `GenericRelation` qo'shiladi:

```python
from django.contrib.contenttypes.fields import GenericRelation


class Course(models.Model):
    questions = GenericRelation(
        "quizkit.Question", content_type_field="context_ct", object_id_field="context_id"
    )
```

Qisqa javobli savolda qabul qilinadigan javoblar `is_correct=True` bo'lgan `Choice` lar sifatida
saqlanadi; tekshirish — `question.matches_text_answer("toshkent")`.

```python
Question.objects.for_context(course).for_topic(topic).filter(difficulty="easy").with_choices()
```

## Sozlamalar

Barcha standart qiymatlar `quizkit/conf.py` faylida. Loyiha `QUIZKIT` lug'ati orqali istalgan kalitni qayta belgilaydi.

## Testlar

```bash
pip install -e ".[dev]"
pytest --cov=quizkit
```
