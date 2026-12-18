from django.apps import AppConfig


class CampusConfig(AppConfig):
    default_auto_field = "django.db.models.BigAutoField"
    name = "apps.campus"
    label = "campus"

    def ready(self):
        from . import signals  # noqa: F401  (keeps hostel beds in step with students)
