"""AppConfig for accounts."""
from django.apps import AppConfig


class AccountsConfig(AppConfig):
    """Authentication, RBAC users, and push subscriptions."""

    default_auto_field = "django.db.models.BigAutoField"
    name = "apps.accounts"

    def ready(self) -> None:
        from apps.accounts import schema  # noqa: F401  (registers OpenAPI auth extension)
