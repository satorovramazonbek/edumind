import os

os.environ.setdefault("SECRET_KEY", "test-secret-key")

from .base import *  # noqa: E402,F403
from .base import env  # noqa: E402

DEBUG = False
DATABASES = {"default": env.db("DATABASE_URL", default="sqlite:///:memory:")}
PASSWORD_HASHERS = ["django.contrib.auth.hashers.MD5PasswordHasher"]
EMAIL_BACKEND = "django.core.mail.backends.locmem.EmailBackend"
