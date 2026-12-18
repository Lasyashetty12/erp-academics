"""drf-spectacular description of cookie-or-bearer JWT auth (browser cookie, Expo/mobile bearer)."""
from django.conf import settings
from drf_spectacular.extensions import OpenApiAuthenticationExtension


class CookieOrBearerJWTScheme(OpenApiAuthenticationExtension):
    target_class = "apps.accounts.authentication.CookieOrBearerJWTAuthentication"
    name = ["cookieAuth", "bearerAuth"]

    def get_security_definition(self, auto_schema):
        return [
            {"type": "apiKey", "in": "cookie", "name": settings.AUTH_ACCESS_COOKIE_NAME},
            {"type": "http", "scheme": "bearer", "bearerFormat": "JWT"},
        ]
