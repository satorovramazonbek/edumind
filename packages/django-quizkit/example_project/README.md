# example_project

`django-quizkit` paketi **EduMind'siz** ishlashini ko'rsatuvchi mini-loyiha
(mavzu: haydovchilik guvohnomasi testi). Loyihada kurs ham, mavzu modeli ham yo'q —
paket faqat standart `auth.User` bilan ishlaydi.

## Ishga tushirish

```bash
pip install -e ..            # django-quizkit
python manage.py migrate
python manage.py seed_example   # demo savollar, test va admin/admin12345
python manage.py runserver
```

- <http://localhost:8000/admin/> — savollar va testlarni boshqarish (`admin` / `admin12345`)
- <http://localhost:8000/quiz/> — `include("quizkit.urls")` orqali ulangan test ro'yxati

## Nimani ko'rsatadi

| Talab | Qayerda |
|---|---|
| `pip install` + `INSTALLED_APPS` + `include("quizkit.urls")` | `example/settings.py`, `example/urls.py` |
| `QUIZKIT = {...}` sozlamalari | `example/settings.py` (baholash: `partial`) |
| Shablonni qayta yozish (override) | `templates/quizkit/quiz_detail.html` |
| Loyiha modellariga bog'lanmaslik | `TOPIC_MODEL` berilmagan, `context` bo'sh |
