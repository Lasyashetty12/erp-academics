"""Run on this computer only: a private SQLite file, whatever DATABASE_URL backend/.env holds.

Use it with  --settings=config.settings.local  or  $env:DJANGO_SETTINGS_MODULE = "config.settings.local".
"""

from .dev import *  # noqa: F401,F403
from .dev import BASE_DIR

DATABASES = {
    "default": {
        "ENGINE": "django.db.backends.sqlite3",
        "NAME": BASE_DIR / "dev.sqlite3",
    }
}

# The Vite dev server on port 3000 proxies /api here, so its origin must be trusted for CSRF.
CORS_ALLOWED_ORIGINS = ["http://localhost:3000", "http://127.0.0.1:3000"]
CSRF_TRUSTED_ORIGINS = CORS_ALLOWED_ORIGINS
