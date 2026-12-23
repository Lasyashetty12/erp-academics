import pytest
from rest_framework.test import APIClient

from apps.academics.models import StudentProfile
from apps.accounts.models import Role

from .conftest import PASSWORD, make_user


def post_login(username, password=PASSWORD):
    client = APIClient(enforce_csrf_checks=True)
    client.get("/api/auth/csrf")
    token = client.cookies["csrftoken"].value
    return client.post(
        "/api/auth/login", {"username": username, "password": password}, format="json", HTTP_X_CSRFTOKEN=token
    )


@pytest.fixture
def student(db, school_class):
    user = make_user("student_REG202601", Role.STUDENT)
    return StudentProfile.objects.create(user=user, school_class=school_class, roll_number=1, register_number="REG202601")


def test_student_signs_in_with_register_number(student):
    response = post_login("REG202601")
    assert response.status_code == 200, response.content
    assert response.json()["username"] == "student_REG202601"


def test_register_number_ignores_case_and_spaces(student):
    assert post_login("  reg202601 ").status_code == 200


def test_username_still_works(student):
    assert post_login("student_REG202601").status_code == 200


def test_wrong_password_is_refused(student):
    assert post_login("REG202601", "wrong").status_code == 401


def test_inactive_student_is_refused(student):
    student.user.is_active = False
    student.user.save()
    assert post_login("REG202601").status_code == 401
