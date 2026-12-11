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
