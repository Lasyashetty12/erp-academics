"""Auth URL routing under /api/auth/*."""
from django.urls import path

from apps.accounts.views import (
    CsrfBootstrapView,
    CurrentUserView,
    LoginView,
    LogoutView,
    RefreshTokenView,
)
from apps.accounts.views_account import AccountView, PasswordChangeView, PasswordCodeView

urlpatterns = [
    path("csrf", CsrfBootstrapView.as_view(), name="auth-csrf"),
    path("login", LoginView.as_view(), name="auth-login"),
    path("refresh", RefreshTokenView.as_view(), name="auth-refresh"),
    path("logout", LogoutView.as_view(), name="auth-logout"),
    path("me", CurrentUserView.as_view(), name="auth-me"),
    path("account", AccountView.as_view(), name="auth-account"),
    path("password/code", PasswordCodeView.as_view(), name="auth-password-code"),
    path("password", PasswordChangeView.as_view(), name="auth-password"),
]
