"""Isolated test settings (never touches production Supabase)."""
from __future__ import annotations

import os

# Override before importing base so test runs stay isolated even if parent .env exists.
os.environ.pop("DATABASE_URL", None)
os.environ.pop("REDIS_URL", None)
os.environ.pop("R2_ENABLED", None)
os.environ.setdefault("DJANGO_SECRET_KEY", "test-only-ephemeral-secret-key-do-not-use-in-prod-0000")

from .base import *  # noqa: F403
from .base import BASE_DIR

DEBUG = True
SECRET_KEY = os.environ["DJANGO_SECRET_KEY"]

DATABASES = {
    "default": {
        "ENGINE": "django.db.backends.sqlite3",
        "NAME": BASE_DIR / "test_db.sqlite3",
    }
}

CACHES = {
    "default": {
        "BACKEND": "django.core.cache.backends.locmem.LocMemCache",
        "LOCATION": "demo-erp-test",
    }
}
SESSION_ENGINE = "django.contrib.sessions.backends.cache"

PASSWORD_HASHERS = [
    "django.contrib.auth.hashers.MD5PasswordHasher",
]

COOKIE_SECURE = False
SESSION_COOKIE_SECURE = False
CSRF_COOKIE_SECURE = False

CELERY_BROKER_URL = "memory://"
CELERY_RESULT_BACKEND = "cache+memory://"
CELERY_TASK_ALWAYS_EAGER = True
CELERY_TASK_EAGER_PROPAGATES = True
R2_ENABLED = False
ALLOW_DEMO_SEED = True
