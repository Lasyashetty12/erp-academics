"""Rate limits for login and token refresh.

A college network usually reaches the internet through one shared address, so limiting logins
per address would let a whole campus in at 10 a minute. Password attempts are therefore counted
per account (this is what stops someone guessing a student's password), with a much higher
per-address ceiling that only stops a single machine from flooding the server.
"""
from __future__ import annotations

import hashlib

from django.conf import settings
from rest_framework.throttling import SimpleRateThrottle


def _digest(value: str) -> str:
    return hashlib.sha256(value.encode("utf-8")).hexdigest()


def _field(request, name: str) -> str:
    data = getattr(request, "data", None)
    return str(data.get(name) or "") if hasattr(data, "get") else ""


class LoginAccountThrottle(SimpleRateThrottle):
    """Password attempts per account, from any address (rate: ``login``)."""

    scope = "login"

    def get_cache_key(self, request, view):
        identifier = (
            _field(request, "email") or _field(request, "username") or _field(request, "identifier")
        ).strip().lower()
        if not identifier:
            return None  # nothing to count; the view rejects the request anyway
        # "name@anything" signs in the account "name" too, so count both under the same key.
        account = identifier.split("@", 1)[0] if "@" in identifier else identifier
        return self.cache_format % {"scope": self.scope, "ident": _digest(account)}


class LoginAddressThrottle(SimpleRateThrottle):
    """High per-address ceiling on login attempts (rate: ``login_ip``)."""

    scope = "login_ip"

    def get_cache_key(self, request, view):
        return self.cache_format % {"scope": self.scope, "ident": self.get_ident(request)}


class RefreshSessionThrottle(SimpleRateThrottle):
    """Token refreshes per signed-in session, never per address (rate: ``refresh``)."""

    scope = "refresh"

    def get_cache_key(self, request, view):
        raw = request.COOKIES.get(settings.AUTH_REFRESH_COOKIE_NAME) or _field(request, "refresh")
        if not raw:
            return None  # no session to refresh; the view answers 401 straight away
        return self.cache_format % {"scope": self.scope, "ident": _digest(raw)}


class AccountPasswordThrottle(SimpleRateThrottle):
    """Guesses of the current password in Settings, per signed-in account (rate: ``account_password``)."""

    scope = "account_password"

    def get_cache_key(self, request, view):
        if not _field(request, "current_password"):
            return None
        return self.cache_format % {"scope": self.scope, "ident": request.user.pk}
