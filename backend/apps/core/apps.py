"""AppConfig for core."""
from django.apps import AppConfig


class CoreConfig(AppConfig):
    """Core campus entities (branches, departments, rooms, settings, calendar)."""

    default_auto_field = "django.db.models.BigAutoField"
    name = "apps.core"
