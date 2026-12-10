SECRET_KEY = "quizkit-tests"
INSTALLED_APPS = [
    "django.contrib.admin",
    "django.contrib.auth",
    "django.contrib.messages",
    "django.contrib.sessions",
    "django.contrib.contenttypes",
    "quizkit",
    "tests.testapp",
]
DATABASES = {"default": {"ENGINE": "django.db.backends.sqlite3", "NAME": ":memory:"}}
USE_TZ = True
ROOT_URLCONF = "quizkit.urls"
QUIZKIT = {"TOPIC_MODEL": "testapp.Topic"}
DEFAULT_AUTO_FIELD = "django.db.models.BigAutoField"
