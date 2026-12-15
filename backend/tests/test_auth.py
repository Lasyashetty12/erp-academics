from rest_framework.test import APIClient

from tests.conftest import PASSWORD, login_client, make_user
from apps.accounts.models import Role


def test_login_requires_csrf_token(db):
    user = make_user("u1", Role.TEACHER)
    client = APIClient(enforce_csrf_checks=True)
    response = client.post("/api/auth/login", {"username": "u1", "password": PASSWORD}, format="json")
    assert response.status_code == 403


def test_login_sets_httponly_session_and_me_returns_role(db):
    user = make_user("u2", Role.TEACHER, first_name="Asha", last_name="Rao")
    client = login_client(user)
    assert client.cookies["sessionid"]["httponly"] is True
    me = client.get("/api/auth/me").json()
    assert me["role"] == "TEACHER"
    assert me["full_name"] == "Asha Rao"
    assert "password" not in me


def test_wrong_password_is_rejected(db):
    user = make_user("u3", Role.STUDENT)
    client = APIClient(enforce_csrf_checks=True)
    client.get("/api/auth/csrf")
    token = client.cookies["csrftoken"].value
    response = client.post(
        "/api/auth/login",
        {"username": user.username, "password": "wrong"},
        format="json",
        HTTP_X_CSRFTOKEN=token,
    )
    assert response.status_code == 401


def test_csrf_token_from_response_body_allows_login(db):
    # A cross-site SPA cannot read the API's csrftoken cookie, so it relies on the token in the body.
    user = make_user("u5", Role.TEACHER)
    client = APIClient(enforce_csrf_checks=True)
    token = client.get("/api/auth/csrf").json()["csrfToken"]
    response = client.post(
        "/api/auth/login",
        {"username": user.username, "password": PASSWORD},
        format="json",
        HTTP_X_CSRFTOKEN=token,
    )
    assert response.status_code == 200


def test_protected_endpoint_needs_session(db):
    assert APIClient().get("/api/timetable/").status_code in (401, 403)


def test_logout_ends_session(db):
    user = make_user("u4", Role.ADMIN)
    client = login_client(user)
    assert client.post("/api/auth/logout", HTTP_X_CSRFTOKEN=client.csrf_token).status_code == 204
    assert client.get("/api/auth/me").status_code in (401, 403)


def test_health_endpoint(db):
    response = APIClient().get("/api/health")
    assert response.status_code == 200
    assert response.json() == {"status": "ok"}


def test_login_limit_is_per_username_so_a_shared_ip_is_not_blocked(db):
    # Uses the default 10 per minute per username (DRF reads rates once, so settings overrides do not apply here).
    make_user("alice", Role.STUDENT)
    make_user("bob", Role.STUDENT)
    client = APIClient(enforce_csrf_checks=True)
    client.get("/api/auth/csrf")
    token = client.cookies["csrftoken"].value

    def attempt(username):
        return client.post(
            "/api/auth/login", {"username": username, "password": "wrong"}, format="json", HTTP_X_CSRFTOKEN=token
        ).status_code

    for _ in range(10):
        assert attempt("alice") == 401
    assert attempt("alice") == 429  # the eleventh try for the same account is throttled
    assert attempt("bob") == 401  # another student on the same IP still gets in


def test_branding_and_branches_are_public(db):
    client = APIClient()
    assert client.get("/api/branding").json()["branding"]["collegeName"] == "Manchester PU College"
    assert client.get("/api/branches").json()["branches"][0]["name"] == "Manchester PU College"
