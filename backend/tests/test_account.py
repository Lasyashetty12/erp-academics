"""An admin's own account: details, and changing the password with an emailed code."""
from __future__ import annotations

import re

import pytest
from django.core import mail
from django.core.cache import cache
from rest_framework.test import APIClient

from tests.conftest import PASSWORD, make_user

ACCOUNT, CODE, CHANGE = "/api/auth/account", "/api/auth/password/code", "/api/auth/password"
NEW = "Another-Str0ng-One!"
pytestmark = pytest.mark.django_db


@pytest.fixture(autouse=True)
def clean_cache():
    cache.clear()


@pytest.fixture
def admin(campus):
    campus.admin.email = "boss@gmail.com"
    campus.admin.save()
    return campus.admin


def login(username="admin", password=PASSWORD):
    client = APIClient()
    res = client.post("/api/auth/login", {"username": username, "password": password}, format="json")
    return client, res.status_code


def ask_code(client):
    res = client.post(CODE)
    assert res.status_code == 200, res.content
    return re.search(r"\b\d{6}\b", mail.outbox[-1].body).group()


def change(client, code, password=NEW):
    return client.put(CHANGE, {"code": code, "new_password": password}, format="json")


def test_change_details_and_sign_in_with_the_new_username(campus, api):
    client = api(campus.admin)
    assert client.put(ACCOUNT, {"name": "The Boss"}, format="json").json()["user"]["name"] == "The Boss"
    change_to = {"username": " Teacher ", "email": "Boss@Gmail.com"}
    assert client.put(ACCOUNT, change_to, format="json").status_code == 403
    res = client.put(ACCOUNT, {**change_to, "current_password": PASSWORD}, format="json")
    assert res.json()["user"]["username"] == "teacher" and res.json()["user"]["email"] == "boss@gmail.com"
    # The username is also a role name; it must still open this account, not the first teacher's.
    res = APIClient().post("/api/auth/login", {"username": "teacher", "password": PASSWORD}, format="json")
    assert res.status_code == 200 and res.json()["user"]["id"] == campus.admin.id


def test_details_are_checked(campus, api):
    make_user("other", "TEACHER", campus.branch, email="taken@gmail.com")
    client = api(campus.admin)
    for data, code in [
        ({"username": "other"}, 409), ({"email": "TAKEN@gmail.com"}, 409), ({"username": "a b"}, 400), ({"email": "nope"}, 400),
        ({"name": " "}, 400),
    ]:
        assert client.put(ACCOUNT, {**data, "current_password": PASSWORD}, format="json").status_code == code, data
    for user in (campus.teachers[0].user, campus.students[0].user):
        assert api(user).put(ACCOUNT, {"name": "x"}, format="json").status_code == 403
        assert api(user).post(CODE).status_code == 403


def test_password_changes_with_the_emailed_code(admin):
    client, _ = login()
    other_device, _ = login()
    code = ask_code(client)
    assert mail.outbox[-1].to == ["boss@gmail.com"]
    assert client.post(CODE).status_code == 429
    assert change(client, code, "123456").status_code == 400
    assert change(client, "wrong").status_code == 400
    assert change(client, code).status_code == 200

    assert client.get("/api/auth/me").status_code == 200  # this device stays signed in
    assert other_device.get("/api/auth/me").status_code == 401
    assert other_device.post("/api/auth/refresh").status_code == 401
    assert login()[1] == 401 and login(password=NEW)[1] == 200
    assert change(client, code, "Third-Str0ng-One!").status_code == 400  # a code works once


def test_code_stops_after_too_many_wrong_tries(admin, api):
    client = api(admin)
    code = ask_code(client)
    for _ in range(5):
        assert change(client, "000000" if code != "000000" else "111111").status_code == 400
    assert "Too many" in change(client, code).json()["error"]
    assert login()[1] == 200


def test_code_needs_an_email_and_dies_when_the_email_changes(campus, api):
    client = api(campus.admin)
    assert client.post(CODE).status_code == 400
    campus.admin.email = "boss@gmail.com"
    campus.admin.save()
    code = ask_code(client)
    client.put(ACCOUNT, {"email": "new@gmail.com", "current_password": PASSWORD}, format="json")
    assert change(client, code).status_code == 400


def test_server_without_email_says_so(admin, api, settings):
    settings.EMAIL_BACKEND, settings.EMAIL_HOST = "django.core.mail.backends.smtp.EmailBackend", ""
    assert api(admin).post(CODE).status_code == 503
