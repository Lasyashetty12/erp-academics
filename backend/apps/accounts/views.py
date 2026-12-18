"""Authentication endpoints with httpOnly cookies, CSRF rotation, and login rate limiting."""
from __future__ import annotations

from django.conf import settings
from django.db.models import Q
from django.middleware.csrf import get_token, rotate_token
from django.views.decorators.csrf import ensure_csrf_cookie
from django.utils.decorators import method_decorator
from drf_spectacular.utils import extend_schema
from rest_framework import serializers, status
from rest_framework.permissions import AllowAny, IsAuthenticated
from rest_framework.response import Response
from rest_framework.views import APIView
from rest_framework_simplejwt.exceptions import TokenError
from rest_framework_simplejwt.settings import api_settings as jwt_settings
from rest_framework_simplejwt.tokens import RefreshToken
from rest_framework_simplejwt.utils import get_md5_hash_password

from apps.accounts.authentication import (
    CookieOrBearerJWTAuthentication,
    build_auth_tokens,
    clear_auth_cookies,
    set_auth_cookies,
)
from apps.accounts.models import User
from apps.accounts.throttles import LoginAccountThrottle, LoginAddressThrottle, RefreshSessionThrottle
from apps.accounts.serializers import (
    AuthUserSerializer,
    CsrfTokenResponseSerializer,
    LoginRequestSerializer,
    LoginResponseSerializer,
)
from apps.common.audit import log_audit


def _find_login_user(identifier: str) -> User | None:
    """Resolve user by username, email, email local-part, or role matching legacy semantics."""
    cleaned = identifier.strip()
    local_part = cleaned.split("@", 1)[0].lower() if "@" in cleaned else cleaned.lower()
    qs = User.objects.select_related("branch", "teacher_profile", "student_profile")
    # A full username or email always wins over the looser matches below.
    exact = qs.filter(username=cleaned.lower()).first() or qs.filter(email__iexact=cleaned).order_by("created_at").first()
    if exact:
        return exact
    return (
        qs.filter(
            Q(username=cleaned)
            | Q(email__iexact=cleaned)
            | Q(username=local_part)
            | Q(role__iexact=cleaned)
        )
        .order_by("created_at")
        .first()
    )


class CsrfBootstrapView(APIView):
    """Ensure the browser has a valid CSRF cookie and return the header token."""

    permission_classes = (AllowAny,)
    authentication_classes = ()
    throttle_classes = ()

    @method_decorator(ensure_csrf_cookie)
    @extend_schema(responses=CsrfTokenResponseSerializer, tags=["auth"])
    def get(self, request):
        return Response({"csrfToken": get_token(request)})


class LoginView(APIView):
    """Authenticate campus user and issue httpOnly JWT cookies (or mobile tokens)."""

    permission_classes = (AllowAny,)
    authentication_classes = ()
    throttle_classes = (LoginAccountThrottle, LoginAddressThrottle)

    @extend_schema(request=LoginRequestSerializer, responses=LoginResponseSerializer, tags=["auth"])
    def post(self, request):
        serializer = LoginRequestSerializer(data=request.data)
        serializer.is_valid(raise_exception=True)
        data = serializer.validated_data
        identifier = (
            data.get("email") or data.get("username") or data.get("identifier") or ""
        ).strip()
        password = data.get("password") or ""

        if not identifier or not password:
            return Response(
                {"error": "Email/Username and password are required."},
                status=status.HTTP_400_BAD_REQUEST,
            )

        user = _find_login_user(identifier)
        if not user or not user.check_password(password):
            return Response(
                {"error": "Invalid credentials. Please check your password."},
                status=status.HTTP_401_UNAUTHORIZED,
            )

        if not user.is_active:
            return Response(
                {"error": "Account is deactivated. Please contact campus administration."},
                status=status.HTTP_403_FORBIDDEN,
            )

        access_token, refresh_token = build_auth_tokens(user)
        rotate_token(request)
        csrf_token = get_token(request)
        user_data = AuthUserSerializer(user).data

        payload: dict[str, object] = {
            "user": user_data,
            "csrfToken": csrf_token,
        }
        # Only expose raw tokens in JSON body when an explicit native mobile client requests it.
        client_type = (
            request.headers.get("X-Client-Type") or request.query_params.get("client") or ""
        ).lower()
        if client_type in {"mobile", "expo"}:
            payload["token"] = access_token
            payload["refresh"] = refresh_token

        response = Response(payload, status=status.HTTP_200_OK)
        set_auth_cookies(response, access_token, refresh_token)
        log_audit(
            request,
            "USER_LOGIN",
            "users",
            user.id,
            {"username": user.username, "email": user.email, "role": user.role},
            user=user,
        )
        return response


class RefreshTokenView(APIView):
    """Rotate access token from httpOnly refresh cookie (or body for Expo mobile)."""

    permission_classes = (AllowAny,)
    authentication_classes = ()
    throttle_classes = (RefreshSessionThrottle,)

    @extend_schema(responses=CsrfTokenResponseSerializer, tags=["auth"])
    def post(self, request):
        raw_refresh = request.COOKIES.get(settings.AUTH_REFRESH_COOKIE_NAME) or request.data.get(
            "refresh"
        )
        if not raw_refresh:
            return Response(
                {"error": "Refresh token missing."},
                status=status.HTTP_401_UNAUTHORIZED,
            )
        try:
            refresh = RefreshToken(raw_refresh)
            user_id = refresh.get("user_id")
            user = User.objects.select_related(
                "branch", "teacher_profile", "student_profile"
            ).get(id=user_id, is_active=True)
            if refresh.get(jwt_settings.REVOKE_TOKEN_CLAIM) != get_md5_hash_password(user.password):
                raise TokenError("The password was changed after this session started.")
            access_token, new_refresh = build_auth_tokens(user)
        except (TokenError, User.DoesNotExist):
            return Response(
                {"error": "Invalid or expired refresh token."},
                status=status.HTTP_401_UNAUTHORIZED,
            )

        response = Response({"csrfToken": get_token(request)}, status=status.HTTP_200_OK)
        set_auth_cookies(response, access_token, new_refresh)
        return response


class LogoutView(APIView):
    """Clear auth cookies and record audit event."""

    permission_classes = (AllowAny,)
    # Must succeed even with an expired access cookie, otherwise the refresh cookie survives and
    # silently signs the user back in. Auth is attempted only to attribute the audit entry.
    authentication_classes = ()

    @extend_schema(request=None, responses={"200": serializers.DictField()}, tags=["auth"])
    def post(self, request):
        try:
            auth = CookieOrBearerJWTAuthentication().authenticate(request)
        except Exception:  # noqa: BLE001 - expired/invalid token or CSRF: still clear cookies
            auth = None
        if auth:
            log_audit(request, "USER_LOGOUT", "users", auth[0].id, {}, user=auth[0])
        response = Response({"success": True}, status=status.HTTP_200_OK)
        clear_auth_cookies(response)
        return response


class CurrentUserView(APIView):
    """Return currently authenticated user profile."""

    permission_classes = (IsAuthenticated,)

    @extend_schema(responses={"200": serializers.DictField()}, tags=["auth"])
    def get(self, request):
        user = (
            User.objects.select_related("branch", "teacher_profile", "student_profile")
            .filter(id=request.user.id)
            .first()
        )
        if not user:
            return Response({"error": "User not found."}, status=status.HTTP_404_NOT_FOUND)
        return Response({"user": AuthUserSerializer(user).data})
