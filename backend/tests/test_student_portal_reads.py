"""What a student can open in their own portal: their attendance, and the college campuses behind the timetable."""

from datetime import date

from rest_framework.test import APIClient

from apps.academics.models import SchoolClass, StudentProfile
from apps.accounts.models import Role
from apps.attendance.models import DailyStudentAttendance
from apps.campus.models import Campus

from .conftest import PASSWORD, make_user


def login(username):
    c = APIClient()
    assert c.post("/api/auth/login", {"username": username, "password": PASSWORD}, format="json").status_code == 200
    return c


def test_a_student_sees_their_own_attendance_calendar_and_day(db, school_class, students):
    me, other = students[0], students[1]
    for day, code in ((1, "P"), (2, "P"), (3, "A"), (4, "H"), (5, "L")):
        DailyStudentAttendance.objects.create(student=me, date=date(2026, 12, day), status=code)
    c = login("stu1")
    cal = c.get(f"/api/attendance/student/{me.id}/calendar?month=2026-12").json()
    assert (cal["overallTotal"], cal["overallAttended"], cal["overallPercentage"]) == (4, 2, 50)  # the holiday is left out
    assert {d["date"]: d["status"] for d in cal["days"]} == {"2026-12-01": "PRESENT", "2026-12-02": "PRESENT", "2026-12-03": "ABSENT", "2026-12-05": "PARTIAL"}
    day = c.get(f"/api/attendance/student/{me.id}/day?date=2026-12-03").json()
    assert [(p["subject_name"], p["status"]) for p in day["periods"]] == [("Whole day", "ABSENT")]
    assert c.get(f"/api/attendance/student/{other.id}/calendar?month=2026-12").status_code == 403  # not their classmate's


def test_a_student_reads_their_class_timetable_and_the_period_times(db, school_class, students):
    from apps.accounts.models import Role as R
    from apps.academics.models import Room, Subject, TeacherProfile
    from apps.timetable.models import PeriodSlot, TimetableEntry

    PeriodSlot.objects.create(number=1, start_time="09:00", end_time="09:50")
    t = TeacherProfile.objects.create(user=make_user("tt1", R.TEACHER, first_name="Asha"), employee_code="T9")
    subj = Subject.objects.create(school_class=school_class, name="Physics", code="PHY", teacher=t)
    TimetableEntry.objects.create(school_class=school_class, subject=subj, teacher=t, room=Room.objects.create(name="101", capacity=4), day_of_week="Monday", period_number=1)
    c = login("stu1")
    rows = c.get("/api/timetable/")
    assert rows.status_code == 200
    data = rows.json()
    data = data["results"] if isinstance(data, dict) else data
    assert [(r["subject_name"], r["day_of_week"], r["period_number"]) for r in data] == [("Physics", "Monday", 1)]
    assert c.get("/api/timetable/periods").json() == [{"number": 1, "start": "09:00", "end": "09:50"}]


def test_a_notice_and_a_calendar_event_reach_the_bell_of_the_people_they_are_for(db, school_class, students):
    from apps.campus.models import Notification

    admin = make_user("off1", Role.ADMIN)
    a = login("off1")
    assert a.post("/api/announcements", {"title": "Fee date", "content": "Pay by Friday", "target_roles": ["STUDENT"]}, format="json").status_code == 201
    assert Notification.objects.filter(user=students[0].user, title="Notice: Fee date").count() == 1
    assert not Notification.objects.filter(user=admin).exists()  # not the person who posted it
    assert a.post("/api/calendar", {"title": "Sports day", "event_date": "2026-12-30", "event_type": "EVENT"}, format="json").status_code == 201
    assert Notification.objects.filter(user=students[1].user, title="Event: Sports day").count() == 1
