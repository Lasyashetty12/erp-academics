"""AppConfig for campus."""
from django.apps import AppConfig


class CampusConfig(AppConfig):
    """Hostels, outpasses, grievances, SMS workflows, and Parent Connect."""

    default_auto_field = "django.db.models.BigAutoField"
    name = "apps.campus"
