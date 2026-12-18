"""AppConfig for workers."""
from django.apps import AppConfig


class WorkersConfig(AppConfig):
    """Celery background workers (timetable, exam allocation, OMR/OCR, PDF, SMS)."""

    default_auto_field = "django.db.models.BigAutoField"
    name = "apps.workers"
