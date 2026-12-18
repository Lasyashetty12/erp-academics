"""Cookie auth round trip, CSRF enforcement, bearer tokens for mobile, and health."""
from __future__ import annotations

from django.conf import settings
from rest_framework.test import APIClient

from tests.conftest import PASSWORD


def test_health_is_public(db):
    res = APIClient().get("/api/health")
    assert res.status_code == 200


def test_login_sets_httponly_cookies_and_me_works(campus):
    client = APIClient(enforce_csrf_checks=True)
    res = client.post("/api/auth/login", {"username": "admin", "password": PASSWORD}, format="json")
    assert res.status_code == 200, res.content
    assert "token" not in res.data  # web clients never see raw JWTs
    access = res.cookies[settings.AUTH_ACCESS_COOKIE_NAME]
    assert access["httponly"]
    me = client.get("/api/auth/me")
    assert me.status_code == 200
    assert me.data["user"]["role"] == "ADMIN"


def test_wrong_password_rejected(campus):
    res = APIClient().post("/api/auth/login", {"username": "admin", "password": "nope"}, format="json")
    assert res.status_code == 401
    assert "error" in res.data


def test_cookie_auth_requires_csrf_on_unsafe_methods(campus):
    client = APIClient(enforce_csrf_checks=True)
    login = client.post("/api/auth/login", {"username": "admin", "password": PASSWORD}, format="json")
    csrf = login.data["csrfToken"]
    payload = {"title": "Quiz", "mode": "OFFLINE", "class_id": campus.klass.id, "batch_id": campus.batch.id, "scheduled_date": "2026-12-10"}
    blocked = client.post("/api/tests", payload, format="json")
    assert blocked.status_code == 403
    allowed = client.post("/api/tests", payload, format="json", HTTP_X_CSRFTOKEN=csrf)
    assert allowed.status_code == 201, allowed.content


def test_logout_clears_cookies_even_with_expired_access_cookie(campus):
    client = APIClient(enforce_csrf_checks=True)
    client.post("/api/auth/login", {"username": "admin", "password": PASSWORD}, format="json")
    client.cookies[settings.AUTH_ACCESS_COOKIE_NAME] = "expired-or-garbage"
    res = client.post("/api/auth/logout")
    assert res.status_code == 200
    assert res.cookies[settings.AUTH_REFRESH_COOKIE_NAME].value == ""
    assert client.post("/api/auth/refresh").status_code == 401


def test_refresh_rotates_access_cookie(campus):
    client = APIClient()
    client.post("/api/auth/login", {"username": "admin", "password": PASSWORD}, format="json")
    del client.cookies[settings.AUTH_ACCESS_COOKIE_NAME]
    assert client.get("/api/auth/me").status_code in (401, 403)
    assert client.post("/api/auth/refresh").status_code == 200
    assert client.get("/api/auth/me").status_code == 200


def test_mobile_bearer_token_flow(campus):
    res = APIClient().post("/api/auth/login", {"username": "admin", "password": PASSWORD}, format="json", HTTP_X_CLIENT_TYPE="expo")
    token = res.data["token"]
    client = APIClient()
    client.credentials(HTTP_AUTHORIZATION=f"Bearer {token}")
    assert client.get("/api/auth/me").status_code == 200


def test_unauthenticated_api_is_rejected(campus):
    assert APIClient().get("/api/tests").status_code in (401, 403)
    assert APIClient().get("/api/question-papers/saved").status_code in (401, 403)


def _login(client, username, password):
    return client.post("/api/auth/login", {"username": username, "password": password}, format="json")


def test_login_limit_counts_per_account_not_per_address(campus):
    """A whole campus shares one address: one account's failures must not lock out the others."""
    from django.core.cache import cache

    cache.clear()
    try:
        client = APIClient()  # every request below comes from the same address
        for _ in range(10):
            assert _login(client, "student0", "wrong-password").status_code == 401
        assert _login(client, "student0", "wrong-password").status_code == 429
        # "name@anything" reaches the same account, so it shares that account's limit.
        assert _login(client, "student0@example.com", "wrong-password").status_code == 429
        # Other students on the same address can still sign in.
        for i in range(1, 8):
            assert _login(client, f"student{i}", PASSWORD).status_code == 200
    finally:
        cache.clear()


def test_refresh_is_limited_per_session_not_shared_by_address(campus):
    from django.core.cache import cache

    cache.clear()
    try:
        clients = []
        for i in range(3):
            c = APIClient()
            assert _login(c, f"student{i}", PASSWORD).status_code == 200
            clients.append(c)
        # Many refreshes from one address, spread over several sessions, are all allowed.
        for _ in range(25):
            for c in clients:
                assert c.post("/api/auth/refresh").status_code == 200
    finally:
        cache.clear()
