from apps.academics.models import StaffType, StudentProfile, TeacherProfile
from apps.accounts.models import Role
from apps.attendance.models import DailyStaffAttendance, DailyStudentAttendance
from tests.conftest import login_client, make_user

DAY = "2026-12-11"


def _mark_direct(students, codes, day=DAY):
    for student, code in zip(students, codes):
        DailyStudentAttendance.objects.create(student=student, date=day, status=code)


def test_student_overview_counts_and_percentages(db, admin, students):
    _mark_direct(students[:3], ["P", "P", "A"])
    client = login_client(admin)
    data = client.get(f"/api/attendance/daily/students/overview?date={DAY}").json()
    assert data["total_students"] == 4
    assert data["present"] == 2
    assert data["absent"] == 1
    assert data["leave"] == 0
    assert data["not_marked"] == 1
    assert data["percent_of_total"] == 50
    assert data["percent_of_marked"] == 67
    codes = {row["code"]: row for row in data["by_section"]}
    assert codes["11A"]["present"] == 2 and codes["11A"]["marked"] == 3
    assert codes["12A"]["students"] == 1


def test_student_list_filters_by_status_and_search(db, admin, students):
    _mark_direct(students[:3], ["P", "A", "L"])
    client = login_client(admin)
    present = client.get(f"/api/attendance/daily/students?date={DAY}&status=P").json()
    assert present["count"] == 1
    assert present["results"][0]["status"] == "P"
    found = client.get(f"/api/attendance/daily/students?date={DAY}&q=Student2").json()
    assert found["count"] == 1
    assert found["results"][0]["status"] == "A"


def test_mark_students_upserts_and_marks_by(db, admin, students):
    client = login_client(admin)
    body = {"date": DAY, "entries": [{"student": students[0].id, "status": "P"}, {"student": students[1].id, "status": "L"}]}
    assert client.put("/api/attendance/daily/students/mark", body, format="json", HTTP_X_CSRFTOKEN=client.csrf_token).status_code == 200
    body["entries"][0]["status"] = "A"
    assert client.put("/api/attendance/daily/students/mark", body, format="json", HTTP_X_CSRFTOKEN=client.csrf_token).status_code == 200
    row = DailyStudentAttendance.objects.get(student=students[0], date=DAY)
    assert row.status == "A"
    assert row.marked_by == admin
    assert DailyStudentAttendance.objects.filter(date=DAY).count() == 2


def test_mark_rejects_bad_input(db, admin, students):
    client = login_client(admin)
    url = "/api/attendance/daily/students/mark"
    bad_code = {"date": DAY, "entries": [{"student": students[0].id, "status": "X"}]}
    assert client.put(url, bad_code, format="json", HTTP_X_CSRFTOKEN=client.csrf_token).status_code == 400
    unknown = {"date": DAY, "entries": [{"student": 99999, "status": "P"}]}
    assert client.put(url, unknown, format="json", HTTP_X_CSRFTOKEN=client.csrf_token).status_code == 400
    bad_date = {"date": "11/12/2026", "entries": [{"student": students[0].id, "status": "P"}]}
    assert client.put(url, bad_date, format="json", HTTP_X_CSRFTOKEN=client.csrf_token).status_code == 400


def test_students_cannot_see_daily_attendance(db, students):
    student_user = make_user("viewer", Role.STUDENT)
    client = login_client(student_user)
    assert client.get(f"/api/attendance/daily/students/overview?date={DAY}").status_code == 403
    assert client.get("/api/attendance/daily/staff/overview").status_code == 403


def test_staff_overview_by_range_and_category(db, admin, teacher):
    support_user = make_user("support1", Role.TEACHER)
    support = TeacherProfile.objects.create(
        user=support_user, employee_code="N001", staff_type=StaffType.NON_TEACHING, department="Administration"
    )
    DailyStaffAttendance.objects.create(teacher=teacher, date=DAY, status="P")
    DailyStaffAttendance.objects.create(teacher=support, date=DAY, status="A")
    client = login_client(admin)
    teaching = client.get(f"/api/attendance/daily/staff/overview?date={DAY}&range=week&staff_type=TEACHING").json()
    assert teaching["present"] == 1
    assert teaching["average_percent_present"] == 100
    assert len(teaching["last_7_days"]) == 7
    non_teaching = client.get(f"/api/attendance/daily/staff/overview?date={DAY}&staff_type=NON_TEACHING").json()
    assert non_teaching["absent"] == 1
    assert non_teaching["average_percent_present"] == 0


def test_staff_mark_and_list(db, admin, teacher):
    client = login_client(admin)
    body = {"date": DAY, "entries": [{"teacher": teacher.id, "status": "L"}]}
    assert client.put("/api/attendance/daily/staff/mark", body, format="json", HTTP_X_CSRFTOKEN=client.csrf_token).status_code == 200
    listed = client.get(f"/api/attendance/daily/staff?date={DAY}&status=L").json()
    assert listed["count"] == 1
    assert listed["results"][0]["employee_code"] == "T001"


def test_seed_attendance_demo_creates_screen_data(db):
    from django.core.management import call_command

    call_command("seed_attendance_demo", "--seed", "1")
    assert StudentProfile.objects.filter(user__username__startswith="demo_").count() == 330
    assert TeacherProfile.objects.filter(staff_type=StaffType.TEACHING).count() == 40
    assert TeacherProfile.objects.filter(staff_type=StaffType.NON_TEACHING).count() == 15
    assert DailyStudentAttendance.objects.count() > 9000
    # Running again without --reset must refuse, so real data is never overwritten by accident.
    import pytest
    from django.core.management.base import CommandError

    with pytest.raises(CommandError):
        call_command("seed_attendance_demo")
    call_command("seed_attendance_demo", "--reset", "--seed", "1")
    assert StudentProfile.objects.filter(user__username__startswith="demo_").count() == 330


def test_student_overview_uses_a_fixed_number_of_queries(db, admin, students):
    # The Attendance screen waits on this call, so its query count must not grow with the data.
    from django.db import connection
    from django.test.utils import CaptureQueriesContext

    _mark_direct(students[:3], ["P", "P", "A"])
    client = login_client(admin)
    with CaptureQueriesContext(connection) as small:
        assert client.get(f"/api/attendance/daily/students/overview?date={DAY}").status_code == 200
    for i in range(20):
        user = make_user(f"bulk{i}", Role.STUDENT)
        StudentProfile.objects.create(user=user, school_class=students[0].school_class, roll_number=100 + i)
    with CaptureQueriesContext(connection) as large:
        assert client.get(f"/api/attendance/daily/students/overview?date={DAY}").status_code == 200
    assert len(large.captured_queries) <= len(small.captured_queries)


def test_seeded_sections_have_subjects_and_faculty(db, admin):
    from django.core.management import call_command

    from apps.academics.models import Subject

    call_command("seed_attendance_demo", "--reset", "--seed", "1")
    assert Subject.objects.count() == 11 * 6  # 4 core + English + one second language per section
    pcmb = Subject.objects.filter(school_class__stream="PCMB")
    pcmc = Subject.objects.filter(school_class__stream="PCMC")
    assert pcmb.filter(name="Biology").exists() and not pcmb.filter(name="Computer Science").exists()
    assert pcmc.filter(name="Computer Science").exists() and not pcmc.filter(name="Biology").exists()
    client = login_client(admin)
    cls = Subject.objects.filter(school_class__stream="PCMB").first().school_class
    plan = client.get(f"/api/academics/section-plan?school_class={cls.id}").json()
    kinds = {row["name"]: row["kind"] for row in plan}
    assert kinds["Biology"] == "core"
    assert kinds["English"] == "language"
    assert [k for k, v in kinds.items() if v == "language" and k in ("Kannada", "Hindi", "Sanskrit")]
    assert any(row["faculty"] for row in plan)
    assert any(row["track1"] for row in plan)
    # Faculty list is live from the table and filters by department.
    physics = client.get("/api/academics/teachers?department=Physics").json()
    assert physics["count"] >= 1 and all(t["department"] == "Physics" for t in physics["results"])


def test_section_plan_saves_weekly_counts(db, admin):
    from django.core.management import call_command

    from apps.academics.models import Subject

    call_command("seed_attendance_demo", "--reset", "--seed", "1")
    client = login_client(admin)
    subject = Subject.objects.filter(name="Physics").first()
    body = {"school_class": subject.school_class_id, "plan": [{"subject": subject.id, "weekly_periods": 12}]}
    response = client.put("/api/academics/section-plan", body, format="json", HTTP_X_CSRFTOKEN=client.csrf_token)
    assert response.status_code == 200, response.content
    subject.refresh_from_db()
    assert subject.weekly_periods == 12
    bad = {"school_class": subject.school_class_id, "plan": [{"subject": subject.id, "weekly_periods": 99}]}
    assert client.put("/api/academics/section-plan", bad, format="json", HTTP_X_CSRFTOKEN=client.csrf_token).status_code == 400


def test_section_plan_sets_track_teachers_from_the_faculty_table(db, admin):
    from django.core.management import call_command

    from apps.academics.models import Subject, TeacherProfile

    call_command("seed_attendance_demo", "--reset", "--seed", "1")
    client = login_client(admin)
    subject = Subject.objects.filter(name="Physics").first()
    physics = list(TeacherProfile.objects.filter(department="Physics"))
    other = TeacherProfile.objects.exclude(department="Physics").first()
    good = {"school_class": subject.school_class_id, "plan": [
        {"subject": subject.id, "weekly_periods": 6, "track1_teacher": physics[0].id, "track2_teacher": physics[1].id}]}
    assert client.put("/api/academics/section-plan", good, format="json", HTTP_X_CSRFTOKEN=client.csrf_token).status_code == 200
    subject.refresh_from_db()
    assert subject.teacher_id == physics[0].id and subject.teacher2_id == physics[1].id
    wrong = {"school_class": subject.school_class_id, "plan": [{"subject": subject.id, "weekly_periods": 6, "track1_teacher": other.id}]}
    assert client.put("/api/academics/section-plan", wrong, format="json", HTTP_X_CSRFTOKEN=client.csrf_token).status_code == 400


def test_timetable_screen_data_endpoints(db, admin):
    from django.core.management import call_command

    from apps.timetable.models import TimetableEntry

    call_command("seed_attendance_demo", "--reset", "--seed", "1")
    client = login_client(admin)
    periods = client.get("/api/timetable/periods").json()
    assert len(periods) == 7 and periods[0] == {"number": 1, "start": "08:30", "end": "09:20"}
    classes = client.get("/api/academics/classes?page_size=50").json()["results"]
    assert all("student_count" in c for c in classes)
    assert sum(c["student_count"] for c in classes) == 330
    # Generate the timetable through the real engine, then read the workload from it.
    assert client.post("/api/timetable/generate", {}, format="json", HTTP_X_CSRFTOKEN=client.csrf_token).status_code == 202
    assert TimetableEntry.objects.exists()
    workload = client.get("/api/timetable/workload?period_minutes=50").json()
    assert workload["total_periods"] == TimetableEntry.objects.count()
    assert workload["rows"] and workload["rows"][0]["periods"] >= workload["rows"][-1]["periods"]
