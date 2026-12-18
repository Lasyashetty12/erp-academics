"""Shared fixtures: a small self-contained campus (no demo seed) on the isolated SQLite test DB."""
from __future__ import annotations

from types import SimpleNamespace

import pytest
from rest_framework.test import APIClient

from apps.academics.models import Batch, ClassRoom, Section, StudentProfile, Subject, TeacherAssignment, TeacherProfile
from apps.accounts.models import User
from apps.core.models import AcademicYear, Branch, Department, Room

PASSWORD = "Str0ng-Test-Passw0rd!"


def make_user(username: str, role: str, branch: Branch, **extra) -> User:
    return User.objects.create_user(username=username, password=PASSWORD, role=role, name=username.title(), branch=branch, **extra)


@pytest.fixture
def campus(db):
    branch = Branch.objects.create(
        id="branch-t", name="Test Campus", code="T-1", city="Davangere", address="Addr", phone="1", email="t@example.com",
        principal_name="Principal",
    )
    year = AcademicYear.objects.create(id="ay-1", name="2026-27", is_current=True)
    admin = make_user("admin", "ADMIN", branch)
    exam_dept = make_user("examdept", "EXAM_DEPARTMENT", branch)
    hod_user = make_user("hod", "HOD", branch)
    floor = make_user("floor", "FLOOR_ATTENDER", branch)
    dept = Department.objects.create(id="dept-phy", branch=branch, name="Physics", code="PHY", hod_user=hod_user)
    subject = Subject.objects.create(id="sub-phy", department=dept, name="Physics", code="PHY")
    klass = ClassRoom.objects.create(id="cls-2pu", branch=branch, name="2 PU")
    batch = Batch.objects.create(id="batch-neet", branch=branch, name="NEET", code="NEET")
    rooms = [Room.objects.create(id=f"room-{n}", branch=branch, room_number=str(n), floor=1) for n in (101, 102)]
    sec_a = Section.objects.create(id="sec-a", class_ref=klass, name="A", room=rooms[0])
    sec_b = Section.objects.create(id="sec-b", class_ref=klass, name="B")

    teachers = []
    for i in range(3):
        u = make_user(f"teacher{i}", "TEACHER", branch)
        tp = TeacherProfile.objects.create(id=f"tp-{i}", user=u, employee_id=f"EMP-{i}", designation="Faculty", department=dept)
        TeacherAssignment.objects.create(
            id=f"ta-{i}", teacher=tp, department=dept, subject=subject, class_ref=klass, section=sec_a, batch=batch, academic_year=year,
        )
        teachers.append(tp)

    parent = make_user("parent", "PARENT", branch)
    students = []
    for i in range(8):
        sec = sec_a if i < 5 else sec_b
        u = make_user(f"student{i}", "STUDENT", branch)
        students.append(StudentProfile.objects.create(
            id=f"sp-{i}", user=u, branch=branch, register_number=f"REG{i:03d}", name=f"Student {i}",
            parent_name="Parent", parent_phone="9", parent_user=parent if i == 0 else None,
            class_ref=klass, section=sec, batch=batch, gender="MALE" if i % 2 else "FEMALE",
        ))
    return SimpleNamespace(
        branch=branch, year=year, admin=admin, exam_dept=exam_dept, hod=hod_user, floor=floor, dept=dept, subject=subject,
        klass=klass, batch=batch, rooms=rooms, sec_a=sec_a, sec_b=sec_b, teachers=teachers, students=students, parent=parent,
    )


@pytest.fixture
def api():
    """Return a factory producing an APIClient force-authenticated as the given user (or anonymous)."""

    def _client(user=None) -> APIClient:
        client = APIClient()
        if user is not None:
            client.force_authenticate(user)
        return client

    return _client
