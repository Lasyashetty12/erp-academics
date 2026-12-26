import pytest
from rest_framework.test import APIClient

from apps.academics.models import SchoolClass, StaffType, TeacherProfile
from apps.accounts.models import Role

from .conftest import PASSWORD, make_user


@pytest.fixture
def admin(db):
    make_user("boss", Role.ADMIN)
    c = APIClient()
    assert c.post("/api/auth/login", {"username": "boss", "password": PASSWORD}, format="json").status_code == 200
    return c


def teacher(username, staff_type=StaffType.TEACHING):
    user = make_user(username, Role.TEACHER, first_name=username.title())
    return TeacherProfile.objects.create(user=user, employee_code=username.upper(), staff_type=staff_type)


def test_new_class_gets_its_class_teacher(admin):
    asha = teacher("asha")
    res = admin.post("/api/classes", {"name": "11", "class_teacher_id": str(asha.id)}, format="json")
    assert res.status_code == 201, res.content
    assert SchoolClass.objects.get(standard="11", section="A").class_teacher_id == asha.id
    left = admin.get("/api/classes/class-teacher-options").json()["teachers"]
    assert str(asha.id) not in {t["id"] for t in left}


def test_new_class_without_class_teacher_still_works(admin):
    assert admin.post("/api/classes", {"name": "12"}, format="json").status_code == 201
    assert SchoolClass.objects.get(standard="12", section="A").class_teacher_id is None


def test_teacher_already_class_teacher_is_refused_and_no_class_is_made(admin):
    asha = teacher("asha")
    admin.post("/api/classes", {"name": "11", "class_teacher_id": str(asha.id)}, format="json")
    res = admin.post("/api/classes", {"name": "12", "class_teacher_id": str(asha.id)}, format="json")
    assert res.status_code == 409 and "already the class teacher" in res.json()["error"]
    assert not SchoolClass.objects.filter(standard="12").exists()


def test_non_teaching_staff_cannot_be_class_teacher(admin):
    cleaner = teacher("ravi", staff_type=StaffType.NON_TEACHING)
    res = admin.post("/api/classes", {"name": "11", "class_teacher_id": str(cleaner.id)}, format="json")
    assert res.status_code == 400
    assert not SchoolClass.objects.filter(standard="11").exists()


def test_section_create_still_takes_a_class_teacher(admin):
    asha, ravi = teacher("asha"), teacher("ravi")
    admin.post("/api/classes", {"name": "11", "class_teacher_id": str(asha.id)}, format="json")
    res = admin.post("/api/classes/11/sections", {"name": "B", "class_teacher_id": str(ravi.id)}, format="json")
    assert res.status_code == 201, res.content
    assert SchoolClass.objects.get(standard="11", section="B").class_teacher_id == ravi.id
