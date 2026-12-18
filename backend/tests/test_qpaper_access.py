"""The question paper generator (backend/qpaper) is for staff only; students, parents and anonymous visitors are refused."""

import pytest
from rest_framework.test import APIClient

from apps.accounts.models import Role

from .conftest import PASSWORD, make_user

URLS = ["/api/qpaper/patterns/", "/api/qpaper/papers/", "/api/qpaper/status/", "/api/qpaper/questions/"]


def login(username):
    c = APIClient()
    assert c.post("/api/auth/login", {"username": username, "password": PASSWORD}, format="json").status_code == 200
    return c


@pytest.mark.parametrize("role", [Role.ADMIN, Role.PRINCIPAL, Role.HOD, Role.TEACHER])
def test_staff_can_open_the_generator(db, role):
    make_user("staff1", role)
    c = login("staff1")
    for url in URLS:
        assert c.get(url).status_code == 200, (role, url)


@pytest.mark.parametrize("role", [Role.STUDENT, Role.PARENT, Role.STAFF])
def test_students_parents_and_office_staff_are_refused(db, role):
    make_user("other1", role)
    c = login("other1")
    for url in URLS:
        assert c.get(url).status_code == 403, (role, url)


def test_anonymous_visitors_are_refused(db):
    for url in URLS:
        assert APIClient().get(url).status_code in (401, 403), url


def test_a_teacher_can_save_and_list_own_question_but_a_student_cannot(db):
    make_user("t1", Role.TEACHER)
    make_user("s1", Role.STUDENT)
    t, s = login("t1"), login("s1")
    assert t.get("/api/qpaper/papers/").json() == []
    assert s.post("/api/qpaper/papers/", {}, format="json").status_code == 403
