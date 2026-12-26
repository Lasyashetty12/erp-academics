from rest_framework.test import APIClient

from apps.academics.models import StaffType, StudentProfile, TeacherProfile
from apps.accounts.models import Role

from .conftest import PASSWORD, make_user


def me(user):
    c = APIClient()
    assert c.post("/api/auth/login", {"username": user.username, "password": PASSWORD}, format="json").status_code == 200
    res = c.get("/api/people/me")
    assert res.status_code == 200, res.content
    return res.json()


def details(body):
    return {d["label"]: d["value"] for d in body["details"]}


def test_student_profile_shows_class_and_sign_in_id(db, school_class):
    parent = make_user("9845012345", Role.PARENT)
    user = make_user("student_r7", Role.STUDENT, first_name="Asha")
    StudentProfile.objects.create(
        user=user, school_class=school_class, roll_number=3, register_number="R7", parent_name="Ravi", parent_user=parent
    )
    body = me(user)
    assert body["login_id"] == "R7" and body["role"] == "STUDENT"
    assert details(body)["Class"] == "Class 11" and details(body)["Parent"] == "Ravi"
    kids = me(parent)["children"]
    assert kids == [{"name": "Asha", "register_number": "R7", "class_name": "Class 11"}]


def test_faculty_profile_shows_department_and_employee_id(db):
    user = make_user("asha", Role.TEACHER)
    TeacherProfile.objects.create(user=user, employee_code="EMP-9", department="Physics Department", designation="Faculty")
    body = me(user)
    assert body["login_id"] == "EMP-9"
    assert details(body)["Department"] == "Physics Department"


def test_non_teaching_staff_signs_in_with_username(db):
    user = make_user("ravi.bus", Role.STAFF)
    TeacherProfile.objects.create(user=user, employee_code="NT-0001", staff_type=StaffType.NON_TEACHING, staff_category="Bus")
    body = me(user)
    assert body["login_id"] == "ravi.bus" and details(body)["Category"] == "Bus"


def test_admin_profile_has_no_extra_details(db):
    body = me(make_user("boss", Role.ADMIN))
    assert body["login_id"] == "boss" and body["details"] == [] and body["children"] == []


def test_profile_needs_sign_in(db):
    assert APIClient().get("/api/people/me").status_code in (401, 403)
