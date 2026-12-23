import pytest
from rest_framework.test import APIClient

from apps.academics.models import StaffType, TeacherProfile
from apps.accounts.models import Role

from .conftest import PASSWORD, make_user


def login(username, password=PASSWORD):
    c = APIClient()
    assert c.post("/api/auth/login", {"username": username, "password": password}, format="json").status_code == 200
    return c


def sign_in(username, password):
    return APIClient().post("/api/auth/login", {"username": username, "password": password}, format="json")


@pytest.fixture
def admin_client(db):
    make_user("boss", Role.ADMIN)
    return login("boss")


@pytest.fixture
def faculty(admin_client):
    depts = admin_client.get("/api/teachers/departments").json()["departments"]
    phy = next(d for d in depts if d["code"] == "PHY")
    res = admin_client.post(
        "/api/teachers",
        {"name": "Hari Om", "employee_id": "EMP-101", "email": "hari@college.in", "department_id": phy["id"], "is_hod": True},
        format="json",
    )
    assert res.status_code == 201, res.content
    return res.json()


def test_new_faculty_gets_default_password_and_signs_in_with_employee_id(faculty):
    assert faculty["temporaryPassword"] == "123456"
    assert faculty["username"] == "hari"  # stored username differs from the employee ID
    res = sign_in("emp-101", "123456")
    assert res.status_code == 200 and res.json()["username"] == "hari"


def test_admin_resets_faculty_password(admin_client, faculty):
    res = admin_client.post(f"/api/teachers/{faculty['teacherId']}/password", {"password": "newpass1"}, format="json")
    assert res.status_code == 200, res.content
    assert sign_in("EMP-101", "newpass1").status_code == 200
    assert sign_in("EMP-101", "123456").status_code == 401


def test_short_faculty_password_is_refused(admin_client, faculty):
    res = admin_client.post(f"/api/teachers/{faculty['teacherId']}/password", {"password": "12"}, format="json")
    assert res.status_code == 400


@pytest.mark.parametrize("role", [Role.PRINCIPAL, Role.HOD, Role.TEACHER, Role.STUDENT])
def test_only_admin_may_reset_faculty_password(faculty, role):
    make_user(f"u_{role}", role)
    res = login(f"u_{role}").post(f"/api/teachers/{faculty['teacherId']}/password", {"password": "newpass1"}, format="json")
    assert res.status_code == 403


def test_non_teaching_staff_code_is_not_a_login(db):
    user = make_user("cleaner", Role.STAFF)
    TeacherProfile.objects.create(user=user, employee_code="NT-0001", staff_type=StaffType.NON_TEACHING)
    assert sign_in("NT-0001", PASSWORD).status_code == 401
