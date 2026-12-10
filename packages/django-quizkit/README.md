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

## Sozlamalar

Barcha standart qiymatlar `quizkit/conf.py` faylida. Loyiha `QUIZKIT` lug'ati orqali istalgan kalitni qayta belgilaydi.

## Testlar

```bash
pip install -e ".[dev]"
pytest --cov=quizkit
```
