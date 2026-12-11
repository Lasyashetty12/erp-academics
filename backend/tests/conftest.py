import pytest
from django.core.cache import cache
from rest_framework.test import APIClient

from apps.academics.models import Room, SchoolClass, StudentProfile, Subject, TeacherProfile
from apps.accounts.models import Role, User

PASSWORD = "Strong-Passw0rd!"


@pytest.fixture(autouse=True)
def _clear_cache():
    # Login throttling is stored in the cache, so each test starts with a clean slate.
    cache.clear()
    yield
    cache.clear()


def make_user(username, role, **extra):
    user = User.objects.create_user(username=username, password=PASSWORD, role=role, **extra)
    return user


@pytest.fixture
def school_class(db):
    return SchoolClass.objects.create(name="Class 11", code="11A", academic_year="2026-27")


@pytest.fixture
def other_class(db):
    return SchoolClass.objects.create(name="Class 12", code="12A", academic_year="2026-27")


@pytest.fixture
def teacher(db):
    user = make_user("teacher1", Role.TEACHER, first_name="Asha", last_name="Rao")
    return TeacherProfile.objects.create(user=user, employee_code="T001")


@pytest.fixture
def other_teacher(db):
    user = make_user("teacher2", Role.TEACHER, first_name="Ravi", last_name="Kumar")
    return TeacherProfile.objects.create(user=user, employee_code="T002")


@pytest.fixture
def maths(db, school_class, teacher):
    return Subject.objects.create(school_class=school_class, name="Mathematics", code="MAT", teacher=teacher)


@pytest.fixture
def students(db, school_class, other_class):
    made = []
    for i in range(1, 4):
        user = make_user(f"stu{i}", Role.STUDENT, first_name=f"Student{i}")
        made.append(StudentProfile.objects.create(user=user, school_class=school_class, roll_number=i))
    outsider_user = make_user("outsider", Role.STUDENT)
    made.append(StudentProfile.objects.create(user=outsider_user, school_class=other_class, roll_number=1))
    return made


@pytest.fixture
def admin(db):
    return make_user("admin", Role.ADMIN, is_staff=True)


def login_client(user, password=PASSWORD):
    """A client with a session, and the CSRF token that unsafe requests must echo back."""
    client = APIClient(enforce_csrf_checks=True)
    client.get("/api/auth/csrf")
    token = client.cookies["csrftoken"].value
    response = client.post(
        "/api/auth/login",
        {"username": user.username, "password": password},
        format="json",
        HTTP_X_CSRFTOKEN=token,
    )
    assert response.status_code == 200, response.content
    # Django rotates the CSRF token on login, so the client must read the new cookie.
    client.csrf_token = client.cookies["csrftoken"].value
    return client


@pytest.fixture
def rooms(db):
    return [Room.objects.create(name=f"R{i}", capacity=2) for i in range(1, 3)]
