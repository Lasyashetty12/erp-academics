"""A teacher asks for leave in one period; the head of department accepts it with a substitute or rejects it."""

from datetime import date, timedelta

import pytest
from rest_framework.test import APIClient

from apps.academics.models import Department, Room, Subject, TeacherProfile
from apps.accounts.models import Role
from apps.timetable.models import Day, TimetableEntry

from .conftest import PASSWORD, make_user


def login(username):
    c = APIClient()
    assert c.post("/api/auth/login", {"username": username, "password": PASSWORD}, format="json").status_code == 200
    return c


def teacher(username, role=Role.TEACHER, dept="Physics"):
    user = make_user(username, role, first_name=username.title())
    return TeacherProfile.objects.create(user=user, employee_code=username.upper(), department=dept)


def next_weekday(index):
    d = date.today() + timedelta(days=1)
    while d.weekday() != index:
        d += timedelta(days=1)
    return d


@pytest.fixture
def world(db, school_class):
    room = Room.objects.create(name="R1", capacity=40) if hasattr(Room, "capacity") else Room.objects.create(name="R1")
    ravi, hod, free, busy, other_hod = teacher("ravi"), teacher("hodphy", Role.HOD), teacher("freed"), teacher("busyb"), teacher("hodchem", Role.HOD, "Chemistry")
    dept = Department.objects.create(name="Physics", code="PHY", hod=hod)
    Department.objects.create(name="Chemistry", code="CHE", hod=other_hod)
    phy = Subject.objects.create(school_class=school_class, name="Physics", code="PHY", teacher=ravi)
    room2 = Room.objects.create(name="R2")
    mine = TimetableEntry.objects.create(school_class=school_class, subject=phy, teacher=ravi, room=room, day_of_week=Day.MONDAY, period_number=3)
    # `busy` teaches another class in the same period
    from apps.academics.models import SchoolClass
    c2 = SchoolClass.objects.create(name="Class 12", code="12Z", academic_year="2026-27")
    s2 = Subject.objects.create(school_class=c2, name="Physics", code="PH2", teacher=busy)
    TimetableEntry.objects.create(school_class=c2, subject=s2, teacher=busy, room=room2, day_of_week=Day.MONDAY, period_number=3)
    return dict(ravi=ravi, hod=hod, free=free, busy=busy, entry=mine, other_hod=other_hod, dept=dept)


def ask(world, **kw):
    body = {"entry_id": world["entry"].id, "date": next_weekday(0).isoformat(), "reason": "Fever", **kw}
    return login("ravi").post("/api/timetable/leave-requests", body, format="json")


def test_teacher_asks_for_leave_on_their_own_period(world):
    r = ask(world)
    assert r.status_code == 201 and r.json()["status"] == "PENDING" and r.json()["period"] == 3
    assert ask(world).status_code == 409  # not twice


def test_the_date_must_match_the_day_of_the_period_and_not_be_past(world):
    assert ask(world, date=next_weekday(1).isoformat()).status_code == 400
    assert ask(world, date=(date.today() - timedelta(days=7)).isoformat()).status_code == 400


def test_a_teacher_cannot_ask_for_someone_elses_period(world):
    r = login("freed").post("/api/timetable/leave-requests", {"entry_id": world["entry"].id, "date": next_weekday(0).isoformat()}, format="json")
    assert r.status_code == 400


def test_hod_sees_their_department_only_and_accepts_with_a_free_substitute(world):
    rid = ask(world).json()["id"]
    assert len(login("hodphy").get("/api/timetable/leave-requests").json()["review"]) == 1
    assert login("hodchem").get("/api/timetable/leave-requests").json()["review"] == []
    c = login("hodphy")
    avail = {t["name"] for t in c.get(f"/api/timetable/leave-requests/{rid}/available").json()["teachers"]}
    assert "Freed" in avail and "Busyb" not in avail and "Ravi" not in avail
    assert c.post(f"/api/timetable/leave-requests/{rid}/decide", {"action": "approve", "substitute_id": world["busy"].id}, format="json").status_code == 409
    ok = c.post(f"/api/timetable/leave-requests/{rid}/decide", {"action": "approve", "substitute_id": world["free"].id}, format="json")
    assert ok.status_code == 200 and ok.json()["status"] == "APPROVED" and ok.json()["substitute_name"] == "Freed"
    assert c.post(f"/api/timetable/leave-requests/{rid}/decide", {"action": "reject"}, format="json").status_code == 409  # decided once


def test_another_head_cannot_decide_and_a_substitute_is_not_double_booked(world):
    rid = ask(world).json()["id"]
    assert login("hodchem").post(f"/api/timetable/leave-requests/{rid}/decide", {"action": "reject"}, format="json").status_code == 403
    login("hodphy").post(f"/api/timetable/leave-requests/{rid}/decide", {"action": "approve", "substitute_id": world["free"].id}, format="json")
    # a second teacher in the same period that day cannot use the same substitute
    from apps.timetable.models import LeaveRequest
    other = TimetableEntry.objects.get(teacher=world["busy"])
    row = LeaveRequest.objects.create(teacher=world["busy"], entry=other, school_class=other.school_class, subject=other.subject, day_of_week=other.day_of_week, period_number=3, date=next_weekday(0))
    world["busy"].department = "Physics"; world["busy"].save()
    r = login("hodphy").post(f"/api/timetable/leave-requests/{row.id}/decide", {"action": "approve", "substitute_id": world["free"].id}, format="json")
    assert r.status_code == 409


def test_rejecting_and_the_substitution_feed(world):
    rid = ask(world).json()["id"]
    c = login("hodphy")
    assert c.post(f"/api/timetable/leave-requests/{rid}/decide", {"action": "reject", "note": "Exam day"}, format="json").json()["status"] == "REJECTED"
    day = next_weekday(0)
    feed = lambda: login("ravi").get(f"/api/timetable/substitutions?from={day}&to={day}").json()["substitutions"]
    assert feed() == []
    rid2 = ask(world).json()["id"]  # a rejected request can be asked again
    c.post(f"/api/timetable/leave-requests/{rid2}/decide", {"action": "approve", "substitute_id": world["free"].id}, format="json")
    f = feed()
    assert len(f) == 1 and f[0]["substitute_name"] == "Freed" and f[0]["teacher_name"] == "Ravi" and f[0]["day"] == 0 and f[0]["period"] == 3


def test_a_pending_request_can_be_withdrawn_only_by_its_owner(world):
    rid = ask(world).json()["id"]
    assert login("freed").delete(f"/api/timetable/leave-requests/{rid}").status_code == 403
    assert login("ravi").delete(f"/api/timetable/leave-requests/{rid}").status_code == 204


def test_floor_attender_marks_daily_attendance_for_students_and_teachers(world, school_class, students):
    fl = make_user("floorx", Role.FLOOR_ATTENDER)
    c = login("floorx")
    today = date.today().isoformat()
    r = c.put("/api/attendance/daily/students/mark", {"date": today, "entries": [{"student": students[0].id, "status": "P"}]}, format="json")
    assert r.status_code == 200, r.content
    r = c.put("/api/attendance/daily/staff/mark", {"date": today, "entries": [{"teacher": world["ravi"].id, "status": "A"}]}, format="json")
    assert r.status_code == 200, r.content
    assert c.get("/api/attendance/daily/students").status_code == 200
