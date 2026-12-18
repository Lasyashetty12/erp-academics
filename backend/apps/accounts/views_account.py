"""The signed-in admin's own account: name, username, email, and changing the password with an emailed code."""
from __future__ import annotations

import logging
import re
import secrets

from django.conf import settings
from django.contrib.auth.password_validation import validate_password
from django.core.cache import cache
from django.core.exceptions import ValidationError
from django.core.mail import send_mail
from django.core.validators import validate_email
from django.middleware.csrf import get_token
from django.utils.crypto import constant_time_compare, salted_hmac
from drf_spectacular.utils import extend_schema
from rest_framework import serializers, status
from rest_framework.permissions import IsAuthenticated
from rest_framework.response import Response
from rest_framework.views import APIView

from apps.accounts.authentication import build_auth_tokens, set_auth_cookies
from apps.accounts.models import User
from apps.accounts.serializers import AuthUserSerializer
from apps.accounts.throttles import AccountPasswordThrottle
from apps.common.audit import log_audit
from apps.common.permissions import IsAdminOrPrincipal

logger = logging.getLogger(__name__)

CODE_MINUTES = 10
RESEND_SECONDS = 60
MAX_TRIES = 5
USERNAME_RULE = re.compile(r"[a-z0-9][a-z0-9._-]{2,63}")


def _error(message: str, code: int = status.HTTP_400_BAD_REQUEST) -> Response:
    return Response({"error": message}, status=code)


def _keys(user: User) -> tuple[str, str, str]:
    """Cache keys for the saved code, the wrong tries, and the wait before another code."""
    return tuple(f"password-code:{part}:{user.id}" for part in ("code", "tries", "wait"))


def _code_digest(user: User, code: str) -> str:
    return salted_hmac("password-code", f"{user.id}:{code}", algorithm="sha256").hexdigest()


def _forget_code(user: User) -> None:
    cache.delete_many(_keys(user))


def _hide_email(email: str) -> str:
    name, _, domain = email.partition("@")
    return f"{name[:2]}***@{domain}"


class AccountView(APIView):
    """Change name, username and email. A new username or email also needs the current password."""

    permission_classes = (IsAuthenticated, IsAdminOrPrincipal)
    throttle_classes = (AccountPasswordThrottle,)

    @extend_schema(responses={"200": serializers.DictField()}, tags=["auth"])
    def put(self, request):
        user = User.objects.get(id=request.user.id)
        data = request.data
        name = str(data.get("name", user.name) or "").strip()
        username = str(data.get("username", user.username) or "").strip().lower()
        email = str(data.get("email", user.email) or "").strip().lower()
        if not name or len(name) > 128:
            return _error("Enter your name.")

        username_changed = username != user.username
        email_changed = email != (user.email or "").lower()
        if username_changed and not USERNAME_RULE.fullmatch(username):
            return _error("A username needs 3 to 64 letters or numbers. It can also have dots, dashes and underscores.")
        if email_changed:
            try:
                validate_email(email)
            except ValidationError:
                return _error("Enter a correct email address.")
            if len(email) > 128:
                return _error("This email address is too long.")
        if (username_changed or email_changed) and not user.check_password(str(data.get("current_password") or "")):
            return _error("The current password is not correct.", status.HTTP_403_FORBIDDEN)
        others = User.objects.exclude(id=user.id)
        if username_changed and others.filter(username__iexact=username).exists():
            return _error("This username is already used by someone else.", status.HTTP_409_CONFLICT)
        if email_changed and others.filter(email__iexact=email).exists():
            return _error("This email is already used by someone else.", status.HTTP_409_CONFLICT)

        user.name, user.username = name, username
        if email_changed:
            user.email = email
            _forget_code(user)  # a code sent to the old address must stop working
        user.save(update_fields=["name", "username", "email"])
        log_audit(request, "ACCOUNT_UPDATED", "users", user.id, {"username_changed": username_changed, "email_changed": email_changed})
        return Response({"user": AuthUserSerializer(user).data})


class PasswordCodeView(APIView):
    """Email a 6-digit code that allows one password change."""

    permission_classes = (IsAuthenticated, IsAdminOrPrincipal)

    @extend_schema(request=None, responses={"200": serializers.DictField()}, tags=["auth"])
    def post(self, request):
        user = request.user
        if not user.email:
            return _error("Add your Gmail address and save it first. The code is sent there.")
        if settings.EMAIL_BACKEND.endswith("smtp.EmailBackend") and not settings.EMAIL_HOST:
            return _error("Sending email is not set up on the server yet.", status.HTTP_503_SERVICE_UNAVAILABLE)
        code_key, tries_key, wait_key = _keys(user)
        if not cache.add(wait_key, 1, RESEND_SECONDS):
            return _error("Wait one minute before asking for another code.", status.HTTP_429_TOO_MANY_REQUESTS)

        code = f"{secrets.randbelow(1_000_000):06d}"
        cache.set(tries_key, 0, CODE_MINUTES * 60)
        cache.set(code_key, _code_digest(user, code), CODE_MINUTES * 60)
        try:
            send_mail(
                "Your password change code",
                f"Hello {user.name},\n\nYour code to change the password is {code}.\nIt works for {CODE_MINUTES} minutes.\n\n"
                "If you did not ask for this, do not share the code and change your password.",
                None,
                [user.email],
            )
        except Exception:  # SMTP and network problems raise many different errors
            logger.exception("Could not email a password change code")
            _forget_code(user)
            return _error("The code could not be emailed. Please try again.", status.HTTP_502_BAD_GATEWAY)
        log_audit(request, "PASSWORD_CODE_SENT", "users", user.id, {})
        message = f"A code was sent to {_hide_email(user.email)}. It works for {CODE_MINUTES} minutes."
        if settings.EMAIL_BACKEND.endswith("filebased.EmailBackend"):
            message = "Email is not set up yet, so nothing was sent. Open the newest file in backend/sent_emails to see the code."
        return Response({"message": message, "resend_after": RESEND_SECONDS})


class PasswordChangeView(APIView):
    """Set a new password using the emailed code. Every other signed-in device is signed out."""

    permission_classes = (IsAuthenticated, IsAdminOrPrincipal)

    @extend_schema(responses={"200": serializers.DictField()}, tags=["auth"])
    def put(self, request):
        user = User.objects.get(id=request.user.id)
        code = str(request.data.get("code") or "").strip()
        password = str(request.data.get("new_password") or "")
        try:
            validate_password(password, user)
        except ValidationError as exc:
            return _error(" ".join(exc.messages))
        if user.check_password(password):
            return _error("Choose a password different from the current one.")

        code_key, tries_key, _ = _keys(user)
        saved = cache.get(code_key)
        try:
            tries = cache.incr(tries_key)  # counted before checking, so parallel guesses cannot pass the limit
        except ValueError:
            saved = None
        if not saved:
            return _error("The code has expired. Ask for a new one.")
        if tries > MAX_TRIES:
            cache.delete(code_key)
            return _error("Too many wrong codes. Ask for a new one.")
        if not constant_time_compare(saved, _code_digest(user, code)):
            return _error("The code is not correct.")
        if not cache.delete(code_key):  # someone used this code at the same moment
            return _error("The code has expired. Ask for a new one.")
        _forget_code(user)

        user.set_password(password)
        user.save(update_fields=["password"])
        log_audit(request, "PASSWORD_CHANGED", "users", user.id, {})
        response = Response({"success": True, "csrfToken": get_token(request)})
        set_auth_cookies(response, *build_auth_tokens(user))
        return response
