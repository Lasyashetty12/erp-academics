"""Cookie-first JWT authentication for Vercel SPA + Bearer fallback for Expo mobile clients."""
from __future__ import annotations

from django.conf import settings
from django.middleware.csrf import CsrfViewMiddleware
from rest_framework import exceptions
from rest_framework.request import Request
from rest_framework_simplejwt.authentication import JWTAuthentication
from rest_framework_simplejwt.tokens import AccessToken, RefreshToken

from apps.accounts.models import User


class _DummyCallback:
    pass


def _enforce_csrf(request: Request) -> None:
    """Validate Django CSRF token when authentication relies on httpOnly browser cookies."""
    check = CsrfViewMiddleware(lambda _req: None)
    check.process_request(request)
    reason = check.process_view(request, _DummyCallback(), (), {})
    if reason:
        raise exceptions.PermissionDenied(f"CSRF Failed: {reason}")


class CookieOrBearerJWTAuthentication(JWTAuthentication):
    """Authenticate via Authorization Bearer header (mobile/API) or httpOnly cookie (browser)."""

    def authenticate(self, request: Request):
        header = self.get_header(request)
        if header is not None:
            raw_token = self.get_raw_token(header)
            if raw_token is None:
                return None
            validated_token = self.get_validated_token(raw_token)
            return self.get_user(validated_token), validated_token

        raw_cookie = request.COOKIES.get(settings.AUTH_ACCESS_COOKIE_NAME)
        if not raw_cookie:
            return None

        validated_token = self.get_validated_token(raw_cookie.encode("utf-8"))
        user = self.get_user(validated_token)
        if request.method not in ("GET", "HEAD", "OPTIONS", "TRACE"):
            _enforce_csrf(request)
        return user, validated_token


def build_auth_tokens(user: User) -> tuple[str, str]:
    """Mint access and refresh JWTs embedding minimal user role claims."""
    refresh = RefreshToken.for_user(user)
    refresh["role"] = user.role
    refresh["branch_id"] = user.branch_id
    access: AccessToken = refresh.access_token
    access["role"] = user.role
    access["branch_id"] = user.branch_id
    return str(access), str(refresh)


def set_auth_cookies(response, access_token: str, refresh_token: str | None = None) -> None:
    """Attach secure httpOnly access and refresh cookies to a DRF response."""
    common_kwargs = {
        "httponly": True,
        "secure": settings.COOKIE_SECURE,
        "samesite": settings.COOKIE_SAMESITE,
        "domain": settings.COOKIE_DOMAIN,
        "path": "/",
    }
    response.set_cookie(
        settings.AUTH_ACCESS_COOKIE_NAME,
        access_token,
        max_age=int(settings.SIMPLE_JWT["ACCESS_TOKEN_LIFETIME"].total_seconds()),
        **common_kwargs,
    )
    if refresh_token:
        response.set_cookie(
            settings.AUTH_REFRESH_COOKIE_NAME,
            refresh_token,
            max_age=int(settings.SIMPLE_JWT["REFRESH_TOKEN_LIFETIME"].total_seconds()),
            **common_kwargs,
        )


def clear_auth_cookies(response) -> None:
    """Clear auth cookies on logout."""
    for name in (settings.AUTH_ACCESS_COOKIE_NAME, settings.AUTH_REFRESH_COOKIE_NAME):
        response.delete_cookie(
            name,
            path="/",
            domain=settings.COOKIE_DOMAIN,
            samesite=settings.COOKIE_SAMESITE,
        )
