from datetime import date

from rest_framework.test import APIClient

from apps.accounts.models import Role
from apps.attendance.models import AttendanceRecord, LectureSession
from tests.conftest import login_client, make_user


def _open_session(client, subject, school_class, period=1):
    response = client.post(
        "/api/attendance/sessions",
        {"school_class": school_class.id, "subject": subject.id, "date": "2026-12-14", "period_number": period},
        format="json",
        HTTP_X_CSRFTOKEN=client.csrf_token,
    )
    return response


def test_teacher_opens_and_marks_own_lecture(db, teacher, maths, school_class, students):
    client = login_client(teacher.user)
    response = _open_session(client, maths, school_class)
    assert response.status_code == 201, response.content
    session_id = response.json()["id"]

    marks = [{"student": s.id, "status": "PRESENT" if i else "ABSENT"} for i, s in enumerate(students[:3])]
    response = client.put(
        f"/api/attendance/sessions/{session_id}/marks",
        {"marks": marks},
        format="json",
        HTTP_X_CSRFTOKEN=client.csrf_token,
    )
    assert response.status_code == 200
    assert AttendanceRecord.objects.filter(session_id=session_id).count() == 3


def test_teacher_cannot_open_lecture_for_subject_they_do_not_teach(db, other_teacher, maths, school_class):
    client = login_client(other_teacher.user)
    response = _open_session(client, maths, school_class)
    assert response.status_code == 403


def test_marks_for_student_in_another_class_are_rejected(db, teacher, maths, school_class, students):
    client = login_client(teacher.user)
    session_id = _open_session(client, maths, school_class).json()["id"]
    outsider = students[-1]
    response = client.put(
        f"/api/attendance/sessions/{session_id}/marks",
        {"marks": [{"student": outsider.id, "status": "PRESENT"}]},
        format="json",
        HTTP_X_CSRFTOKEN=client.csrf_token,
    )
    assert response.status_code == 400
    assert "not in this class" in str(response.json())


def test_marking_twice_replaces_status(db, teacher, maths, school_class, students):
    client = login_client(teacher.user)
    session_id = _open_session(client, maths, school_class).json()["id"]
    url = f"/api/attendance/sessions/{session_id}/marks"
    for status in ("ABSENT", "LATE"):
        client.put(url, {"marks": [{"student": students[0].id, "status": status}]}, format="json", HTTP_X_CSRFTOKEN=client.csrf_token)
    record = AttendanceRecord.objects.get(session_id=session_id, student=students[0])
    assert record.status == "LATE"


def test_student_cannot_mark_attendance(db, students, maths, school_class):
    client = login_client(students[0].user)
    response = _open_session(client, maths, school_class)
    assert response.status_code == 403


def test_student_summary_counts_attended_lectures(db, teacher, maths, school_class, students):
    staff = login_client(teacher.user)
    for period, status in ((1, "PRESENT"), (2, "ABSENT"), (3, "LATE")):
        sid = _open_session(staff, maths, school_class, period=period).json()["id"]
        staff.put(
            f"/api/attendance/sessions/{sid}/marks",
            {"marks": [{"student": students[0].id, "status": status}]},
            format="json",
            HTTP_X_CSRFTOKEN=staff.csrf_token,
        )
    student_client = login_client(students[0].user)
    summary = student_client.get("/api/attendance/me/summary").json()
    assert summary == [
        {"subject_code": "MAT", "subject_name": "Mathematics", "total": 3, "attended": 2, "percentage": 66.7}
    ]


def test_student_summary_shows_only_own_records(db, teacher, maths, school_class, students):
    staff = login_client(teacher.user)
    sid = _open_session(staff, maths, school_class).json()["id"]
    staff.put(
        f"/api/attendance/sessions/{sid}/marks",
        {"marks": [{"student": students[1].id, "status": "PRESENT"}]},
        format="json",
        HTTP_X_CSRFTOKEN=staff.csrf_token,
    )
    assert login_client(students[0].user).get("/api/attendance/me/summary").json() == []


def test_opening_the_same_lecture_twice_returns_409(db, teacher, maths, school_class, students):
    client = login_client(teacher.user)
    assert _open_session(client, maths, school_class).status_code == 201
    second = _open_session(client, maths, school_class)
    assert second.status_code == 409
    assert second.json()["detail"].startswith("A lecture is already open")
