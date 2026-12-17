"""EduMind umumiy sozlamalari. Maxfiy qiymatlar faqat .env orqali."""

from datetime import timedelta
from pathlib import Path

import environ

BASE_DIR = Path(__file__).resolve().parent.parent.parent  # web/
REPO_DIR = BASE_DIR.parent

env = environ.Env(DEBUG=(bool, False))
environ.Env.read_env(REPO_DIR / ".env")

SECRET_KEY = env("SECRET_KEY")
DEBUG = env("DEBUG")
ALLOWED_HOSTS = env.list("ALLOWED_HOSTS", default=["localhost", "127.0.0.1"])

DJANGO_APPS = [
    "django.contrib.admin",
    "django.contrib.auth",
    "django.contrib.contenttypes",
    "django.contrib.sessions",
    "django.contrib.messages",
    "django.contrib.staticfiles",
]
THIRD_PARTY_APPS = [
    "django_filters",
    "rest_framework",
    "drf_spectacular",
    "quizkit",
]
LOCAL_APPS = [
    "apps.core",
    "apps.accounts",
    "apps.courses",
    "apps.questionbank",
    "apps.quizzes",
    "apps.assessment",
    "apps.reports",
    "apps.notifications",
    "apps.api",
]
INSTALLED_APPS = DJANGO_APPS + THIRD_PARTY_APPS + LOCAL_APPS

MIDDLEWARE = [
    "django.middleware.security.SecurityMiddleware",
    "django.contrib.sessions.middleware.SessionMiddleware",
    "django.middleware.locale.LocaleMiddleware",
    "django.middleware.common.CommonMiddleware",
    "django.middleware.csrf.CsrfViewMiddleware",
    "django.contrib.auth.middleware.AuthenticationMiddleware",
    "django.contrib.messages.middleware.MessageMiddleware",
    "django.middleware.clickjacking.XFrameOptionsMiddleware",
]

ROOT_URLCONF = "config.urls"
WSGI_APPLICATION = "config.wsgi.application"

TEMPLATES = [
    {
        "BACKEND": "django.template.backends.django.DjangoTemplates",
        "DIRS": [BASE_DIR / "templates"],
        "APP_DIRS": True,
        "OPTIONS": {
            "context_processors": [
                "django.template.context_processors.request",
                "django.contrib.auth.context_processors.auth",
                "django.contrib.messages.context_processors.messages",
                "apps.notifications.context_processors.unread_notifications",
            ],
        },
    },
]

DATABASES = {
    "default": env.db("DATABASE_URL", default=f"sqlite:///{BASE_DIR / 'db.sqlite3'}"),
}
DEFAULT_AUTO_FIELD = "django.db.models.BigAutoField"

AUTH_USER_MODEL = "accounts.User"
LOGIN_URL = "accounts:login"
LOGIN_REDIRECT_URL = "courses:list"
LOGOUT_REDIRECT_URL = "accounts:login"

AUTH_PASSWORD_VALIDATORS = [
    {"NAME": "django.contrib.auth.password_validation.UserAttributeSimilarityValidator"},
    {"NAME": "django.contrib.auth.password_validation.MinimumLengthValidator"},
    {"NAME": "django.contrib.auth.password_validation.CommonPasswordValidator"},
    {"NAME": "django.contrib.auth.password_validation.NumericPasswordValidator"},
]

LANGUAGE_CODE = "uz"
TIME_ZONE = "Asia/Tashkent"
USE_I18N = True
USE_TZ = True

STATIC_URL = "static/"
STATICFILES_DIRS = [BASE_DIR / "static"]
STATIC_ROOT = BASE_DIR / "staticfiles"
MEDIA_URL = "media/"
MEDIA_ROOT = BASE_DIR / "media"

EMAIL_BACKEND = env("EMAIL_BACKEND", default="django.core.mail.backends.console.EmailBackend")
DEFAULT_FROM_EMAIL = env("DEFAULT_FROM_EMAIL", default="EduMind <noreply@edumind.local>")
EMAIL_TIMEOUT = 10  # email serveri javob bermasa, sahifa uzoq kutib qolmasin

# Bildirishnoma kanallari (notifications/channels.py) va xatlardagi havolalar uchun sayt manzili
NOTIFICATION_CHANNELS = env.list("NOTIFICATION_CHANNELS", default=["in_app", "email"])
SITE_URL = env("SITE_URL", default="http://localhost:8000")

MESSAGE_TAGS = {40: "danger"}  # messages.ERROR -> Bootstrap "danger"

# Yuklanadigan fayllar hajmi questionbank.services.MAX_UPLOAD_SIZE (5 MB) da tekshiriladi
DATA_UPLOAD_MAX_MEMORY_SIZE = 6 * 1024 * 1024

QUIZKIT = {
    "TOPIC_MODEL": "courses.Topic",
}

# ---------- REST API ----------

REST_FRAMEWORK = {
    # JWT birinchi: autentifikatsiyasiz so'rovga 401 + WWW-Authenticate qaytadi
    "DEFAULT_AUTHENTICATION_CLASSES": [
        "rest_framework_simplejwt.authentication.JWTAuthentication",
        "rest_framework.authentication.SessionAuthentication",
    ],
    "DEFAULT_PERMISSION_CLASSES": ["rest_framework.permissions.IsAuthenticated"],
    "DEFAULT_RENDERER_CLASSES": ["rest_framework.renderers.JSONRenderer"],
    "DEFAULT_PAGINATION_CLASS": "apps.api.pagination.DefaultPagination",
    "DEFAULT_SCHEMA_CLASS": "drf_spectacular.openapi.AutoSchema",
    "DEFAULT_THROTTLE_RATES": {
        "login": env("API_LOGIN_RATE", default="10/min"),
        "import": env("API_IMPORT_RATE", default="20/hour"),
    },
    # X-Forwarded-For'ga ishonilmaydi, aks holda login cheklovini soxta IP bilan aylanib
    # o'tish mumkin. Ilova teskari proksi ortida bo'lsa, proksilar soni beriladi.
    "NUM_PROXIES": env.int("API_NUM_PROXIES", default=0),
    # ?format= eksport fayli formati uchun ishlatiladi
    "URL_FORMAT_OVERRIDE": None,
}

SIMPLE_JWT = {
    "ACCESS_TOKEN_LIFETIME": timedelta(minutes=30),
    "REFRESH_TOKEN_LIFETIME": timedelta(days=7),
}

SPECTACULAR_SETTINGS = {
    "TITLE": "EduMind API",
    "DESCRIPTION": "Kurslar, savollar banki, testlar va hisobotlar uchun REST API.",
    "VERSION": "1.0.0",
    "SERVE_INCLUDE_SCHEMA": False,
    "ENUM_NAME_OVERRIDES": {
        "AttemptStatusEnum": "quizkit.models.Attempt.Status",
        "ImportJobStatusEnum": "apps.questionbank.models.ImportJob.Status",
    },
}
