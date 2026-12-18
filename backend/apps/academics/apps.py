"""AppConfig for academics."""
from django.apps import AppConfig


class AcademicsConfig(AppConfig):
    """Academic structure, profiles, lectures, timetable, and operations."""

    default_auto_field = "django.db.models.BigAutoField"
    name = "apps.academics"
