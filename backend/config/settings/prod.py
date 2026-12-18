"""Production Django settings for Render web and Celery workers."""
from __future__ import annotations

import os

from django.core.exceptions import ImproperlyConfigured

from .base import *  # noqa: F403
from .base import build_postgres_database, env_list, question_pool_databases, require_secret_key

DEBUG = False
SECRET_KEY = require_secret_key()

db_url = os.environ.get("DATABASE_URL", "").strip()
if not db_url:
    raise ImproperlyConfigured("DATABASE_URL must be set in production.")

# Enforce TLS in production database connections.
ssl_mode = os.environ.get("DB_SSL_MODE", "require").strip()
if ssl_mode not in {"require", "verify-ca", "verify-full"}:
    raise ImproperlyConfigured("DB_SSL_MODE must be require, verify-ca, or verify-full in production.")

DATABASES = {
    "default": build_postgres_database(db_url, ssl_mode=ssl_mode),
    **question_pool_databases(),
}

if not os.environ.get("REDIS_URL", "").strip():
    raise ImproperlyConfigured("REDIS_URL must be set in production for sessions, rate limits, and Celery.")

CORS_ALLOWED_ORIGINS = env_list("CORS_ALLOWED_ORIGINS")
if not CORS_ALLOWED_ORIGINS:
    raise ImproperlyConfigured("CORS_ALLOWED_ORIGINS must restrict access to the frontend domain in production.")
CSRF_TRUSTED_ORIGINS = env_list("CSRF_TRUSTED_ORIGINS", CORS_ALLOWED_ORIGINS)

# Render sets RENDER_EXTERNAL_HOSTNAME (e.g. demo-erp-api.onrender.com) on every web service; allow it so
# Render's own address and health checks work without listing it in DJANGO_ALLOWED_HOSTS.
render_host = os.environ.get("RENDER_EXTERNAL_HOSTNAME", "").strip()
if render_host and render_host not in ALLOWED_HOSTS:  # noqa: F405
    ALLOWED_HOSTS = [*ALLOWED_HOSTS, render_host]  # noqa: F405

# Enforce secure cookies and Render proxy TLS headers.
COOKIE_SECURE = True
SESSION_COOKIE_SECURE = True
CSRF_COOKIE_SECURE = True
COOKIE_SAMESITE = os.environ.get("COOKIE_SAMESITE", "None")
SESSION_COOKIE_SAMESITE = COOKIE_SAMESITE
CSRF_COOKIE_SAMESITE = COOKIE_SAMESITE

SECURE_PROXY_SSL_HEADER = ("HTTP_X_FORWARDED_PROTO", "https")
SECURE_SSL_REDIRECT = True
SECURE_REDIRECT_EXEMPT = [r"^api/health/?$"]  # Render's internal health check uses plain HTTP
SECURE_HSTS_SECONDS = 31536000
SECURE_HSTS_INCLUDE_SUBDOMAINS = True
SECURE_HSTS_PRELOAD = True
SECURE_CONTENT_TYPE_NOSNIFF = True

# Demo seeding is unconditionally disabled in production.
ALLOW_DEMO_SEED = False
