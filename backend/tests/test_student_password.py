import pytest
from rest_framework.test import APIClient

from apps.academics.models import StudentProfile
from apps.accounts.models import Role

from .conftest import PASSWORD, make_user


def login_client(user):
    c = APIClient()
    assert c.post("/api/auth/login", {"username": user.username, "password": PASSWORD}, format="json").status_code == 200
    return c


def sign_in(username, password):
    return APIClient().post("/api/auth/login", {"username": username, "password": password}, format="json")


@pytest.fixture
def student(db, school_class):
    user = make_user("student_reg9", Role.STUDENT)
    return StudentProfile.objects.create(user=user, school_class=school_class, roll_number=1, register_number="REG9")


def test_new_student_gets_default_password(admin, school_class):
    client = login_client(admin)
    res = client.post(
        "/api/students",
        {"name": "New Kid", "register_number": "REG100", "parent_name": "P", "parent_phone": "9", "section_id": school_class.id},
        format="json",
    )
    assert res.status_code == 201, res.content
    assert res.json()["temporaryPassword"] == "123456"
    assert sign_in("REG100", "123456").status_code == 200


def test_admin_resets_student_password(admin, student):
    res = login_client(admin).post(f"/api/students/{student.id}/password", {"password": "newpass1"}, format="json")
    assert res.status_code == 200, res.content
    assert sign_in("REG9", "newpass1").status_code == 200


def test_short_password_is_refused(admin, student):
    res = login_client(admin).post(f"/api/students/{student.id}/password", {"password": "123"}, format="json")
    assert res.status_code == 400


@pytest.mark.parametrize("role", [Role.PRINCIPAL, Role.HOD, Role.TEACHER, Role.STUDENT])
def test_only_admin_may_reset(db, student, role):
    other = make_user(f"u_{role}", role)
    res = login_client(other).post(f"/api/students/{student.id}/password", {"password": "newpass1"}, format="json")
    assert res.status_code == 403
