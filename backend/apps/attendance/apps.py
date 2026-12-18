"""AppConfig for attendance."""
from django.apps import AppConfig


class AttendanceConfig(AppConfig):
    """Classroom, evening study, and hostel attendance."""

    default_auto_field = "django.db.models.BigAutoField"
    name = "apps.attendance"
