import os
from pathlib import Path

import dj_database_url
from django.core.exceptions import ImproperlyConfigured
from dotenv import load_dotenv

BASE_DIR = Path(__file__).resolve().parent.parent.parent
load_dotenv(BASE_DIR / ".env")


def env(name, default=None):
    return os.environ.get(name, default)


def env_bool(name, default=False):
    value = env(name)
    if value is None or value == "":
        return default
    return value.strip().lower() in {"1", "true", "yes", "on"}


def env_list(name, default=""):
    return [item.strip() for item in (env(name, default) or "").split(",") if item.strip()]


# No fallback: the server refuses to start without a secret key.
SECRET_KEY = env("DJANGO_SECRET_KEY")
if not SECRET_KEY:
    raise ImproperlyConfigured("DJANGO_SECRET_KEY must be set (see backend/.env.example).")

DEBUG = env_bool("DJANGO_DEBUG", False)
ALLOWED_HOSTS = env_list("DJANGO_ALLOWED_HOSTS", "localhost,127.0.0.1")

INSTALLED_APPS = [
    "apps.questions",
    "apps.online_tests",
    "django.contrib.admin",
    "django.contrib.auth",
    "django.contrib.contenttypes",
    "django.contrib.sessions",
    "django.contrib.messages",
    "django.contrib.staticfiles",
    "rest_framework",
    "drf_spectacular",
    "corsheaders",
    "apps.common",
    "apps.accounts",
    "apps.academics",
    "apps.timetable",
    "apps.attendance",
    "apps.exams",
    "apps.campus",
    "apps.workers",
    "qpaper",  # question paper generator (backend/qpaper, added from the OPG module)
]

MIDDLEWARE = [
    "apps.common.middleware.HealthCheckMiddleware",  # first: Render's health check uses a private host name
    "django.middleware.security.SecurityMiddleware",
    "django.middleware.gzip.GZipMiddleware",  # JSON lists shrink about 5x: less bandwidth and faster on slow phones
    "whitenoise.middleware.WhiteNoiseMiddleware",
    "corsheaders.middleware.CorsMiddleware",
    "django.contrib.sessions.middleware.SessionMiddleware",
    "django.middleware.common.CommonMiddleware",
    "django.middleware.csrf.CsrfViewMiddleware",
    "django.contrib.auth.middleware.AuthenticationMiddleware",
    "django.contrib.messages.middleware.MessageMiddleware",
    "django.middleware.clickjacking.XFrameOptionsMiddleware",
    "apps.common.middleware.NoStoreApiMiddleware",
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
AUTHENTICATION_BACKENDS = [
    "django.contrib.auth.backends.ModelBackend",
    "apps.accounts.backends.RegisterNumberBackend",  # students: register / roll number; faculty: employee ID
]

# Argon2 first (fast to check on the free tier), the old PBKDF2 hashes still work and upgrade on the next login.
PASSWORD_HASHERS = [
    "apps.common.hashers.FastArgon2PasswordHasher",
    "django.contrib.auth.hashers.PBKDF2PasswordHasher",
    "django.contrib.auth.hashers.PBKDF2SHA1PasswordHasher",
]

AUTH_PASSWORD_VALIDATORS = [
    {"NAME": "django.contrib.auth.password_validation.UserAttributeSimilarityValidator"},
    {"NAME": "django.contrib.auth.password_validation.MinimumLengthValidator"},
    {"NAME": "django.contrib.auth.password_validation.CommonPasswordValidator"},
    {"NAME": "django.contrib.auth.password_validation.NumericPasswordValidator"},
]

# ---- Database -------------------------------------------------------------
# Production: DATABASE_URL points at the Supabase transaction pooler (port 6543).
# Development without DATABASE_URL: a private local SQLite file, never shared.
DATABASE_URL = env("DATABASE_URL", "")
if DATABASE_URL:
    DATABASES = {
        "default": dj_database_url.parse(
            DATABASE_URL,
            conn_max_age=int(env("DB_CONN_MAX_AGE", "60")),
            conn_health_checks=True,
            ssl_require=env("DB_SSL_MODE", "require") == "require",
        )
    }
    # Transaction-mode poolers do not support server-side cursors.
    DATABASES["default"]["DISABLE_SERVER_SIDE_CURSORS"] = True
    # Prepared statements also need session state, so they are off for the transaction pooler (psycopg 3).
    DATABASES["default"].setdefault("OPTIONS", {})["prepare_threshold"] = None
else:
    DATABASES = {
        "default": {
            "ENGINE": "django.db.backends.sqlite3",
            "NAME": BASE_DIR / "dev.sqlite3",
        }
    }

DEFAULT_AUTO_FIELD = "django.db.models.BigAutoField"

# ---- Cache, sessions and Celery (Redis) -----------------------------------
REDIS_URL = env("REDIS_URL", "")
if REDIS_URL:
    CACHES = {
        "default": {
            "BACKEND": "django_redis.cache.RedisCache",
            "LOCATION": REDIS_URL,
            "OPTIONS": {"CLIENT_CLASS": "django_redis.client.DefaultClient"},
        }
    }
else:
    CACHES = {"default": {"BACKEND": "django.core.cache.backends.locmem.LocMemCache"}}

# Sessions are stored in the cache (Redis when set) and backed by the database.
SESSION_ENGINE = "django.contrib.sessions.backends.cached_db"

CELERY_BROKER_URL = REDIS_URL or "memory://"
CELERY_RESULT_BACKEND = REDIS_URL or None
CELERY_TASK_ALWAYS_EAGER = not REDIS_URL  # no Redis or worker (free tier): run jobs inline
CELERY_TASK_EAGER_PROPAGATES = True
CELERY_TIMEZONE = "Asia/Kolkata"
CELERY_TASK_TRACK_STARTED = True

# ---- Session cookies and CSRF ---------------------------------------------
# Session cookies are httpOnly, so the browser cannot read them from JavaScript.
SESSION_COOKIE_HTTPONLY = True
SESSION_COOKIE_SAMESITE = env("COOKIE_SAMESITE", "Lax")
SESSION_COOKIE_AGE = 60 * 60 * 24 * 30  # students stay signed in for a term
SESSION_COOKIE_DOMAIN = env("COOKIE_DOMAIN") or None
CSRF_COOKIE_DOMAIN = env("COOKIE_DOMAIN") or None
CSRF_COOKIE_SAMESITE = env("COOKIE_SAMESITE", "Lax")
CSRF_COOKIE_HTTPONLY = False  # the SPA echoes this token in the X-CSRFToken header

# ---- CORS -----------------------------------------------------------------
CORS_ALLOWED_ORIGINS = env_list("CORS_ALLOWED_ORIGINS", "http://localhost:3000")
CORS_ALLOW_CREDENTIALS = True
CSRF_TRUSTED_ORIGINS = CORS_ALLOWED_ORIGINS

# ---- Static and media -----------------------------------------------------
STATIC_URL = "static/"
STATIC_ROOT = BASE_DIR / "staticfiles"
MEDIA_URL = "media/"
MEDIA_ROOT = BASE_DIR / "media"

if env_bool("R2_ENABLED", False):
    STORAGES = {
        "default": {"BACKEND": "storages.backends.s3.S3Storage"},
        "staticfiles": {"BACKEND": "whitenoise.storage.CompressedManifestStaticFilesStorage"},
    }
    AWS_STORAGE_BUCKET_NAME = env("R2_BUCKET")
    AWS_S3_ENDPOINT_URL = env("R2_ENDPOINT")
    AWS_ACCESS_KEY_ID = env("R2_ACCESS_KEY_ID")
    AWS_SECRET_ACCESS_KEY = env("R2_SECRET_ACCESS_KEY")
    AWS_S3_CUSTOM_DOMAIN = env("R2_PUBLIC_BASE_URL", "").replace("https://", "") or None
    AWS_S3_SIGNATURE_VERSION = "s3v4"
    AWS_DEFAULT_ACL = None
    AWS_QUERYSTRING_AUTH = False  # photo URLs are saved in the database, so they must not expire
    AWS_S3_REGION_NAME = "auto"  # Cloudflare R2
else:
    STORAGES = {
        "default": {"BACKEND": "django.core.files.storage.FileSystemStorage"},
        "staticfiles": {"BACKEND": "whitenoise.storage.CompressedManifestStaticFilesStorage"},
    }

# ---- Django REST Framework ------------------------------------------------
REST_FRAMEWORK = {
    "DEFAULT_AUTHENTICATION_CLASSES": ["rest_framework.authentication.SessionAuthentication"],
    "DEFAULT_PERMISSION_CLASSES": ["rest_framework.permissions.IsAuthenticated"],
    "DEFAULT_PAGINATION_CLASS": "apps.common.pagination.StandardPagination",
    "PAGE_SIZE": 25,
    "DEFAULT_THROTTLE_RATES": {
        "login_user": env("LOGIN_USER_RATE", "10/min"),
        "login_ip": env("LOGIN_IP_RATE", "300/min"),
    },
    "DEFAULT_SCHEMA_CLASS": "drf_spectacular.openapi.AutoSchema",
}

SPECTACULAR_SETTINGS = {
    "TITLE": "Manchester Campus ERP API",
    "DESCRIPTION": "Campus management API for the Manchester Campus ERP.",
    "VERSION": "1.0.0",
    "SERVE_INCLUDE_SCHEMA": False,
}

# ---- Question paper generator (backend/qpaper) ----------------------------
from qpaper.choices import QPAPER_ENUM_NAME_OVERRIDES  # noqa: E402

SPECTACULAR_SETTINGS["ENUM_NAME_OVERRIDES"] = {**SPECTACULAR_SETTINGS.get("ENUM_NAME_OVERRIDES", {}), **QPAPER_ENUM_NAME_OVERRIDES}
QPAPER_FRONTEND_URL = env("QPAPER_FRONTEND_URL", "http://localhost:3000")  # the PDF worker opens the print screen here
QPAPER_PRINT_PATH = "/question-papers/print/{id}"  # the real URL the client serves (see client/src/main.tsx)
QPAPER_DB_SSLROOTCERT = env("QPAPER_DB_SSLROOTCERT") or None  # Supabase CA certificate for the question banks
QPAPER_OWNER_ONLY = env_bool("QPAPER_OWNER_ONLY", False)  # True: each user sees only their own papers and questions
QPAPER_MATHPIX_APP_ID = env("MATHPIX_APP_ID", "")  # the Scan / crop reader; without it typing still works
QPAPER_MATHPIX_APP_KEY = env("MATHPIX_APP_KEY", "")
# Only staff use the generator. The module's own default would let any signed-in user (students, parents) in.
QPAPER_PERMISSION_CLASSES = ["apps.common.permissions.QuestionPaperStaff"]
DATA_UPLOAD_MAX_MEMORY_SIZE = 20 * 1024 * 1024  # scanned crops arrive as data URLs (Django's default is 2.5 MB)

LANGUAGE_CODE = "en-us"
TIME_ZONE = "Asia/Kolkata"
USE_I18N = True
USE_TZ = True

# OTP service used for hostel pickups (see apps/campus/otp.py). The key is set on the server only.
OTP_API_URL = env("OTP_API_URL") or env("HUB_URL") or "http://localhost:18089"
OTP_API_KEY = env("OTP_API_KEY") or env("HUB_API_KEY") or ""

# Separate OMR scanner service (omr_service/, hosted on Hugging Face Spaces). When the address is set, sheets are scanned there
# instead of on this server, which is too small for the image engine.
OMR_SERVICE_URL = env("OMR_SERVICE_URL") or ""
OMR_SERVICE_KEY = env("OMR_SERVICE_KEY") or ""
