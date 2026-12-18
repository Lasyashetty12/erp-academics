"""Shared Django settings for Demo ERP (Django 5 + DRF + Celery + Supabase + R2)."""
from __future__ import annotations

import os
from datetime import timedelta
from pathlib import Path

import dj_database_url
from django.core.exceptions import ImproperlyConfigured
from dotenv import load_dotenv

BASE_DIR = Path(__file__).resolve().parent.parent.parent

# Load backend/.env first, falling back to repo root .env for shared developer variables.
for env_candidate in (BASE_DIR / ".env", BASE_DIR.parent / ".env"):
    if env_candidate.exists():
        load_dotenv(env_candidate, override=False)


def env_bool(name: str, default: bool = False) -> bool:
    """Parse common boolean environment strings safely."""
    raw = os.environ.get(name)
    if raw is None:
        return default
    return raw.strip().lower() in {"1", "true", "yes", "on"}


def env_list(name: str, default: list[str] | None = None) -> list[str]:
    """Parse a comma-separated environment list, stripping whitespace and empties."""
    raw = os.environ.get(name)
    if not raw:
        return list(default or [])
    return [item.strip() for item in raw.split(",") if item.strip()]


def require_secret_key() -> str:
    """Refuse startup if no real cryptographic secret is supplied."""
    key = os.environ.get("DJANGO_SECRET_KEY", "").strip()
    if not key or key.startswith("replace-with-") or len(key) < 32:
        raise ImproperlyConfigured(
            "DJANGO_SECRET_KEY must be set to a random string of at least 32 characters."
        )
    return key


def build_postgres_database(url: str, ssl_mode: str = "require") -> dict[str, object]:
    """Build Django database settings compatible with Supabase Supavisor/PgBouncer pooler."""
    cfg = dj_database_url.parse(url, conn_max_age=0)
    # Supavisor / PgBouncer transaction pooler (port 6543) does not preserve named prepared
    # statements or server-side cursors across transactions.
    options: dict[str, object] = dict(cfg.get("OPTIONS") or {})
    options["prepare_threshold"] = None
    if ssl_mode:
        options["sslmode"] = ssl_mode
    ssl_root_cert = os.environ.get("DB_SSL_ROOT_CERT", "").strip()
    if ssl_root_cert:
        options["sslrootcert"] = ssl_root_cert

    cfg["CONN_MAX_AGE"] = 0
    cfg["CONN_HEALTH_CHECKS"] = True
    cfg["DISABLE_SERVER_SIDE_CURSORS"] = True
    cfg["OPTIONS"] = options
    return cfg


QUESTION_POOL_KEYS = ("MATH_11", "MATH_12", "PHY_11", "PHY_12", "CHEM_11", "CHEM_12", "BIO_11", "BIO_12")


def question_pool_databases() -> dict[str, dict[str, object]]:
    """Read-only external question-bank Postgres databases (DB_<SUBJECT>_<CLASS>_URL) as Django aliases."""
    result: dict[str, dict[str, object]] = {}
    for key in QUESTION_POOL_KEYS:
        url = os.environ.get(f"DB_{key}_URL", "").strip()
        if url:
            cfg = build_postgres_database(url, ssl_mode=os.environ.get("QUESTION_POOL_SSL_MODE", "require"))
            cfg.setdefault("OPTIONS", {})["connect_timeout"] = 10  # type: ignore[index]
            result[f"qp_{key.lower()}"] = cfg
    return result


DATABASE_ROUTERS = ["apps.exams.question_pools.QuestionPoolRouter"]

DEBUG = False
ALLOWED_HOSTS = env_list("DJANGO_ALLOWED_HOSTS", ["127.0.0.1", "localhost"])

INSTALLED_APPS = [
    "django.contrib.admin",
    "django.contrib.auth",
    "django.contrib.contenttypes",
    "django.contrib.sessions",
    "django.contrib.messages",
    "django.contrib.staticfiles",
    # Third-party
    "corsheaders",
    "rest_framework",
    "drf_spectacular",
    "storages",
    # Domain apps
    "apps.common",
    "apps.core",
    "apps.accounts",
    "apps.academics",
    "apps.attendance",
    "apps.exams",
    "apps.campus",
    "apps.workers",
]

MIDDLEWARE = [
    "django.middleware.security.SecurityMiddleware",
    "apps.common.middleware.StripApiTrailingSlashMiddleware",
    "whitenoise.middleware.WhiteNoiseMiddleware",
    "corsheaders.middleware.CorsMiddleware",
    "django.contrib.sessions.middleware.SessionMiddleware",
    "django.middleware.common.CommonMiddleware",
    "django.middleware.csrf.CsrfViewMiddleware",
    "django.contrib.auth.middleware.AuthenticationMiddleware",
    "django.contrib.messages.middleware.MessageMiddleware",
    "django.middleware.clickjacking.XFrameOptionsMiddleware",
]

ROOT_URLCONF = "config.urls"
WSGI_APPLICATION = "config.wsgi.application"
ASGI_APPLICATION = "config.asgi.application"

TEMPLATES = [
    {
        "BACKEND": "django.template.backends.django.DjangoTemplates",
        "DIRS": [],
        "APP_DIRS": True,
        "OPTIONS": {
            "context_processors": [
                "django.template.context_processors.request",
                "django.contrib.auth.context_processors.auth",
                "django.contrib.messages.context_processors.messages",
            ],
        },
    },
]

AUTH_USER_MODEL = "accounts.User"

AUTH_PASSWORD_VALIDATORS = [
    {"NAME": "django.contrib.auth.password_validation.UserAttributeSimilarityValidator"},
    {"NAME": "django.contrib.auth.password_validation.MinimumLengthValidator", "OPTIONS": {"min_length": 8}},
    {"NAME": "django.contrib.auth.password_validation.CommonPasswordValidator"},
    {"NAME": "django.contrib.auth.password_validation.NumericPasswordValidator"},
]

LANGUAGE_CODE = "en-us"
TIME_ZONE = "Asia/Kolkata"
USE_I18N = True
USE_TZ = True

STATIC_URL = "/static/"
STATIC_ROOT = BASE_DIR / "staticfiles"
MEDIA_URL = "/media/"
MEDIA_ROOT = BASE_DIR / "media"

DEFAULT_AUTO_FIELD = "django.db.models.BigAutoField"

# Cloudflare R2 (S3-compatible) media storage when enabled
R2_ENABLED = env_bool("R2_ENABLED", False)
if R2_ENABLED:
    AWS_ACCESS_KEY_ID = os.environ.get("R2_ACCESS_KEY_ID", "")
    AWS_SECRET_ACCESS_KEY = os.environ.get("R2_SECRET_ACCESS_KEY", "")
    AWS_STORAGE_BUCKET_NAME = os.environ.get("R2_BUCKET", "")
    AWS_S3_ENDPOINT_URL = os.environ.get("R2_ENDPOINT", "")
    AWS_S3_REGION_NAME = "auto"
    AWS_S3_SIGNATURE_VERSION = "s3v4"
    AWS_S3_FILE_OVERWRITE = False
    AWS_DEFAULT_ACL = None
    r2_public = os.environ.get("R2_PUBLIC_BASE_URL", "").strip().rstrip("/")
    if r2_public:
        AWS_S3_CUSTOM_DOMAIN = r2_public.replace("https://", "").replace("http://", "")
        AWS_QUERYSTRING_AUTH = False
    STORAGES = {
        "default": {"BACKEND": "storages.backends.s3.S3Storage"},
        "staticfiles": {"BACKEND": "whitenoise.storage.CompressedManifestStaticFilesStorage"},
    }
else:
    STORAGES = {
        "default": {"BACKEND": "django.core.files.storage.FileSystemStorage"},
        "staticfiles": {"BACKEND": "whitenoise.storage.CompressedManifestStaticFilesStorage"},
    }

# Redis Cache & Sessions
REDIS_URL = os.environ.get("REDIS_URL", "").strip()
if REDIS_URL:
    CACHES = {
        "default": {
            "BACKEND": "django_redis.cache.RedisCache",
            "LOCATION": REDIS_URL,
            "OPTIONS": {
                "CLIENT_CLASS": "django_redis.client.DefaultClient",
            },
        }
    }
    SESSION_ENGINE = "django.contrib.sessions.backends.cache"
    SESSION_CACHE_ALIAS = "default"
else:
    CACHES = {
        "default": {
            "BACKEND": "django.core.cache.backends.locmem.LocMemCache",
            "LOCATION": "demo-erp-local",
        }
    }
    SESSION_ENGINE = "django.contrib.sessions.backends.db"

# Celery
CELERY_BROKER_URL = os.environ.get("CELERY_BROKER_URL", REDIS_URL or "memory://")
CELERY_RESULT_BACKEND = REDIS_URL or "cache+memory://"
CELERY_ACCEPT_CONTENT = ["json"]
CELERY_TASK_SERIALIZER = "json"
CELERY_RESULT_SERIALIZER = "json"
CELERY_TIMEZONE = TIME_ZONE
CELERY_TASK_TRACK_STARTED = True
CELERY_TASK_TIME_LIMIT = 900

# Auth cookies & CORS
AUTH_ACCESS_COOKIE_NAME = "demo_erp_access"
AUTH_REFRESH_COOKIE_NAME = "demo_erp_refresh"
COOKIE_SECURE = env_bool("COOKIE_SECURE", True)
COOKIE_SAMESITE = os.environ.get("COOKIE_SAMESITE", "Lax")
COOKIE_DOMAIN = os.environ.get("COOKIE_DOMAIN", "").strip() or None

SESSION_COOKIE_HTTPONLY = True
SESSION_COOKIE_SECURE = COOKIE_SECURE
SESSION_COOKIE_SAMESITE = COOKIE_SAMESITE
CSRF_COOKIE_SECURE = COOKIE_SECURE
CSRF_COOKIE_SAMESITE = COOKIE_SAMESITE
CSRF_COOKIE_HTTPONLY = False

CORS_ALLOW_CREDENTIALS = True
CORS_ALLOWED_ORIGINS = env_list("CORS_ALLOWED_ORIGINS", [])
CSRF_TRUSTED_ORIGINS = env_list("CSRF_TRUSTED_ORIGINS", CORS_ALLOWED_ORIGINS)

# DRF + SimpleJWT + drf-spectacular OpenAPI
REST_FRAMEWORK = {
    "DEFAULT_SCHEMA_CLASS": "drf_spectacular.openapi.AutoSchema",
    "DEFAULT_AUTHENTICATION_CLASSES": (
        "apps.accounts.authentication.CookieOrBearerJWTAuthentication",
    ),
    "DEFAULT_PERMISSION_CLASSES": (
        "rest_framework.permissions.IsAuthenticated",
    ),
    "DEFAULT_THROTTLE_CLASSES": (
        "rest_framework.throttling.ScopedRateThrottle",
    ),
    "DEFAULT_THROTTLE_RATES": {
        "login": "10/minute",  # password attempts per account (apps.accounts.throttles)
        "login_ip": os.environ.get("LOGIN_IP_RATE", "600/minute"),  # per address: a campus shares one
        "refresh": "60/minute",  # token refreshes per signed-in session
        "otp": "5/minute",
        "account_password": "10/minute",  # current-password checks in Settings, per account
        "anon": "120/minute",
        "user": "1000/minute",
    },
    # Render's load balancer appends the caller's address to X-Forwarded-For; trusting only that last
    # entry stops clients from dodging limits with a forged header. Behind Cloudflare it is the edge address.
    "NUM_PROXIES": int(os.environ.get("DRF_NUM_PROXIES", "1")),
    "EXCEPTION_HANDLER": "apps.common.exceptions.erp_exception_handler",
}

SIMPLE_JWT = {
    "ACCESS_TOKEN_LIFETIME": timedelta(hours=8),
    "REFRESH_TOKEN_LIFETIME": timedelta(days=7),
    "ROTATE_REFRESH_TOKENS": True,
    "BLACKLIST_AFTER_ROTATION": False,
    "USER_ID_FIELD": "id",
    "USER_ID_CLAIM": "user_id",
    "CHECK_REVOKE_TOKEN": True,  # changing a password signs out every other device
}

SPECTACULAR_SETTINGS = {
    "TITLE": "Demo ERP API",
    "DESCRIPTION": "Campus ERP API (Django 5 + DRF) serving React Vite web and future Expo mobile clients.",
    "VERSION": "1.0.0",
    "SERVE_INCLUDE_SCHEMA": False,
    "COMPONENT_SPLIT_REQUEST": True,
}

# Outgoing email (password change codes). For Gmail: smtp.gmail.com with an app password.
EMAIL_HOST = os.environ.get("EMAIL_HOST", "").strip()
EMAIL_PORT = int(os.environ.get("EMAIL_PORT") or 587)
EMAIL_HOST_USER = os.environ.get("EMAIL_HOST_USER", "").strip()
EMAIL_HOST_PASSWORD = os.environ.get("EMAIL_HOST_PASSWORD", "")
EMAIL_USE_TLS = True
EMAIL_TIMEOUT = 10
DEFAULT_FROM_EMAIL = os.environ.get("DEFAULT_FROM_EMAIL", "").strip() or EMAIL_HOST_USER or "noreply@localhost"

# External service knobs
ALLOW_DEMO_SEED = env_bool("DJANGO_ALLOW_SEED", False)
VAPID_PUBLIC_KEY = os.environ.get("VAPID_PUBLIC_KEY", "")
VAPID_PRIVATE_KEY = os.environ.get("VAPID_PRIVATE_KEY", "")
VAPID_CLAIMS_EMAIL = os.environ.get("VAPID_CLAIMS_EMAIL", "mailto:admin@example.com")
SMS_WEBHOOK_URL = os.environ.get("SMS_WEBHOOK_URL", "")
SMS_API_KEY = os.environ.get("SMS_API_KEY", "")
FACE_MATCHING_ENABLED = env_bool("FACE_MATCHING_ENABLED", False)

# Sentry monitoring (free tier to start)
SENTRY_DSN = os.environ.get("SENTRY_DSN", "").strip()
if SENTRY_DSN:
    import sentry_sdk
    from sentry_sdk.integrations.celery import CeleryIntegration
    from sentry_sdk.integrations.django import DjangoIntegration

    sentry_sdk.init(
        dsn=SENTRY_DSN,
        integrations=[DjangoIntegration(), CeleryIntegration()],
        traces_sample_rate=float(os.environ.get("SENTRY_TRACES_SAMPLE_RATE", "0.1")),
        send_default_pii=False,
    )
