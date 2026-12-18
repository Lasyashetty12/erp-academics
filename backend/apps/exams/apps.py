"""AppConfig for exams."""
from django.apps import AppConfig


class ExamsConfig(AppConfig):
    """Exams, marks, tests, PU exam allocation/invigilation, and Paper Studio."""

    default_auto_field = "django.db.models.BigAutoField"
    name = "apps.exams"
