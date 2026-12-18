"""Local development Django settings."""
from __future__ import annotations

import os

from .base import *  # noqa: F403
from .base import (
    BASE_DIR,
    build_postgres_database,
    env_bool,
    env_list,
    question_pool_databases,
    require_secret_key,
)

DEBUG = env_bool("DJANGO_DEBUG", True)
SECRET_KEY = require_secret_key()

db_url = os.environ.get("DATABASE_URL", "").strip()
if db_url:
    DATABASES = {
        "default": build_postgres_database(
            db_url,
            ssl_mode=os.environ.get("DB_SSL_MODE", "require"),
        )
    }
else:
    DATABASES = {
        "default": {
            "ENGINE": "django.db.backends.sqlite3",
            "NAME": BASE_DIR / "dev.sqlite3",
        }
    }

DATABASES.update(question_pool_databases())

COOKIE_SECURE = env_bool("COOKIE_SECURE", False)
SESSION_COOKIE_SECURE = COOKIE_SECURE
CSRF_COOKIE_SECURE = COOKIE_SECURE

if not CORS_ALLOWED_ORIGINS:  # noqa: F405
    CORS_ALLOWED_ORIGINS = [
        "http://localhost:3000",
        "http://127.0.0.1:3000",
        "http://localhost:5173",
        "http://127.0.0.1:5173",
    ]
    CSRF_TRUSTED_ORIGINS = list(CORS_ALLOWED_ORIGINS)
else:
    CORS_ALLOWED_ORIGINS = env_list("CORS_ALLOWED_ORIGINS")
    CSRF_TRUSTED_ORIGINS = env_list("CSRF_TRUSTED_ORIGINS", CORS_ALLOWED_ORIGINS)

if not EMAIL_HOST:  # noqa: F405 - until email is set up, messages are saved as files instead of being sent
    EMAIL_BACKEND = "django.core.mail.backends.filebased.EmailBackend"
    EMAIL_FILE_PATH = BASE_DIR / "sent_emails"

if not os.environ.get("REDIS_URL"):
    CELERY_TASK_ALWAYS_EAGER = True
    CELERY_TASK_EAGER_PROPAGATES = True
