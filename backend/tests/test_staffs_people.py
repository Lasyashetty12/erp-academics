import io

import pytest
from django.core.files.uploadedfile import SimpleUploadedFile
from rest_framework.test import APIClient

from apps.academics.models import Department, StaffType, TeacherProfile
from apps.accounts.models import Role
from apps.attendance.models import DailyStaffAttendance

from .conftest import PASSWORD, make_user

PNG = b"\x89PNG\r\n\x1a\n" + b"\x00" * 32


@pytest.fixture
def admin_client(db):
    make_user("boss", Role.ADMIN)
    c = APIClient()
    assert c.post("/api/auth/login", {"username": "boss", "password": PASSWORD}, format="json").status_code == 200
    return c


def login(username):
    c = APIClient()
    assert c.post("/api/auth/login", {"username": username, "password": PASSWORD}, format="json").status_code == 200
    return c


def physics(admin_client):
    depts = admin_client.get("/api/teachers/departments").json()["departments"]
    return next(d for d in depts if d["code"] == "PHY")


def add_hod(admin_client, dept, emp="H1"):
    return admin_client.post(
        "/api/teachers",
        {"name": "Hari Om", "employee_id": emp, "department_id": dept["id"], "is_hod": True, "phone": "999"},
        format="json",
    )


def test_departments_are_created_with_string_ids(admin_client):
    depts = admin_client.get("/api/teachers/departments").json()["departments"]
    assert len(depts) == 10 and isinstance(depts[0]["id"], str) and depts[0]["hod_name"] is None


def test_hod_comes_first_and_gets_a_one_time_login(admin_client):
    dept = physics(admin_client)
    blocked = admin_client.post(
        "/api/teachers", {"name": "Asha Rao", "employee_id": "T9", "department_id": dept["id"]}, format="json"
    )
    assert blocked.status_code == 409 and "HOD" in blocked.json()["error"]
    res = add_hod(admin_client, dept)
    assert res.status_code == 201
    body = res.json()
    assert body["temporaryPassword"] and body["username"]
    again = add_hod(admin_client, dept, emp="H2")
    assert again.status_code == 409
    listed = admin_client.get("/api/teachers").json()["teachers"]
    assert listed[0]["is_hod"] == 1 and listed[0]["designation"] == "Professor & HOD"
    assert listed[0]["department_name"] == "Physics Department" and listed[0]["id"] == body["teacherId"]
    depts = admin_client.get("/api/teachers/departments").json()["departments"]
    assert next(d for d in depts if d["code"] == "PHY")["hod_name"] == "Hari Om"


def test_add_teacher_edit_and_duplicate_employee_id(admin_client):
    dept = physics(admin_client)
    add_hod(admin_client, dept)
    res = admin_client.post(
        "/api/teachers",
        {"name": "Asha Rao", "employee_id": "T9", "department_id": dept["id"], "designation": "Faculty", "experience_years": 4},
        format="json",
    )
    assert res.status_code == 201
    tid = res.json()["teacherId"]
    dup = admin_client.post(
        "/api/teachers", {"name": "X", "employee_id": "T9", "department_id": dept["id"]}, format="json"
    )
    assert dup.status_code == 409
    upd = admin_client.put(
        f"/api/teachers/{tid}", {"name": "Asha K Rao", "qualification": "MSc", "experience_years": "6"}, format="json"
    )
    assert upd.status_code == 200
    profile = admin_client.get(f"/api/teachers/{tid}").json()["profile"]
    assert profile["name"] == "Asha K Rao" and profile["qualification"] == "MSc" and profile["experience_years"] == 6
    assert admin_client.get(f"/api/teachers/{tid}").json()["timetable"] == []


def test_cannot_make_someone_hod_by_designation(admin_client):
    dept = physics(admin_client)
    add_hod(admin_client, dept)
    tid = admin_client.post(
        "/api/teachers", {"name": "Asha", "employee_id": "T9", "department_id": dept["id"]}, format="json"
    ).json()["teacherId"]
    assert admin_client.put(f"/api/teachers/{tid}", {"designation": "Professor & HOD"}, format="json").status_code == 400


def test_non_teaching_staff_attendance_and_edit(admin_client):
    assert "Warden" in admin_client.get("/api/staff/categories").json()["categories"]
    res = admin_client.post("/api/staff", {"name": "Mani Kumar", "staff_category": "Warden"}, format="json")
    assert res.status_code == 201 and res.json()["temporaryPassword"]
    sid = res.json()["staffId"]
    bad = admin_client.post("/api/staff", {"name": "Z", "staff_category": "Pilot"}, format="json")
    assert bad.status_code == 400
    row = admin_client.get("/api/staff").json()["staffMembers"][0]
    assert row["attendance_status"] == "NOT_MARKED" and row["staff_category"] == "Warden" and row["role"] == "STAFF"
    assert admin_client.post(f"/api/staff/{sid}/attendance", {"status": "ABSENT"}, format="json").status_code == 200
    assert admin_client.get("/api/staff").json()["staffMembers"][0]["attendance_status"] == "ABSENT"
    assert DailyStaffAttendance.objects.filter(teacher_id=sid, status="A").count() == 1
    assert admin_client.post(f"/api/staff/{sid}/attendance", {"status": "LATE"}, format="json").status_code == 400
    assert admin_client.put(f"/api/staff/{sid}", {"name": "Mani K", "staff_category": "Bus"}, format="json").status_code == 200
    assert admin_client.get("/api/staff").json()["staffMembers"][0]["staff_category"] == "Bus"
    # Non-teaching staff are not listed as teachers, and the reverse.
    assert admin_client.get("/api/teachers").json()["teachers"] == []


def test_photo_upload_checks_the_file(admin_client, settings, tmp_path):
    settings.MEDIA_ROOT = tmp_path
    sid = admin_client.post("/api/staff", {"name": "Mani", "staff_category": "Bus"}, format="json").json()["staffId"]
    good = admin_client.post(
        f"/api/staff/{sid}/photo", {"photo": SimpleUploadedFile("p.png", PNG, content_type="image/png")}, format="multipart"
    )
    assert good.status_code == 200 and good.json()["photoUrl"].endswith(".png")
    assert admin_client.get("/api/staff").json()["staffMembers"][0]["avatar_url"] == good.json()["photoUrl"]
    fake = admin_client.post(
        f"/api/staff/{sid}/photo", {"photo": SimpleUploadedFile("p.png", b"not an image at all", content_type="image/png")}, format="multipart"
    )
    assert fake.status_code == 400
    assert admin_client.post(f"/api/staff/{sid}/photo", {}, format="multipart").status_code == 400


def test_teachers_and_students_permissions(admin_client):
    dept = physics(admin_client)
    add_hod(admin_client, dept)
    make_user("kid", Role.STUDENT)
    kid = login("kid")
    assert kid.get("/api/teachers").status_code == 403
    assert kid.get("/api/staff").status_code == 403
    teacher_user = make_user("tea", Role.TEACHER)
    TeacherProfile.objects.create(user=teacher_user, employee_code="TT1", staff_type=StaffType.TEACHING)
    tea = login("tea")
    assert tea.get("/api/teachers").status_code == 200
    assert tea.post("/api/teachers", {"name": "N", "employee_id": "E", "department_id": dept["id"]}, format="json").status_code == 403
    assert tea.post("/api/staff", {"name": "N", "staff_category": "Bus"}, format="json").status_code == 403
    assert APIClient().get("/api/teachers").status_code in (401, 403)


def test_hod_sees_only_their_own_department(admin_client):
    phy = physics(admin_client)
    chem = next(d for d in admin_client.get("/api/teachers/departments").json()["departments"] if d["code"] == "CHEM")
    res = add_hod(admin_client, phy)
    add_hod(admin_client, chem, emp="H2")
    hod_username = res.json()["username"]
    from apps.accounts.models import User
    u = User.objects.get(username=hod_username)
    u.set_password(PASSWORD)
    u.save()
    hod = login(hod_username)
    depts = hod.get("/api/teachers/departments").json()["departments"]
    assert [d["code"] for d in depts] == ["PHY"]
    assert [t["employee_id"] for t in hod.get("/api/teachers").json()["teachers"]] == ["H1"]
    # An HOD can read but not change people.
    assert hod.post("/api/staff", {"name": "N", "staff_category": "Bus"}, format="json").status_code == 403


def test_own_photo_upload_shows_in_me(admin_client):
    assert admin_client.get("/api/auth/me").json()["avatar_url"] == ""
    res = admin_client.post(
        "/api/people/me/photo", {"photo": SimpleUploadedFile("me.png", PNG, content_type="image/png")}, format="multipart"
    )
    assert res.status_code == 200, res.content
    assert admin_client.get("/api/auth/me").json()["avatar_url"] == res.json()["photoUrl"]
    bad = SimpleUploadedFile("x.png", b"not an image at all", content_type="image/png")
    assert admin_client.post("/api/people/me/photo", {"photo": bad}, format="multipart").status_code == 400


def test_teacher_attendance_is_not_marked_until_someone_marks_it(admin_client):
    from apps.academics.models import TeacherProfile
    from apps.accounts.models import Role
    from .conftest import make_user

    tp = TeacherProfile.objects.create(user=make_user("tnm", Role.TEACHER, first_name="Meera"), employee_code="TNM1")
    row = next(t for t in admin_client.get("/api/teachers").json()["teachers"] if t["id"] == str(tp.id))
    assert row["attendance_status"] == "NOT_MARKED" and row["is_absent_today"] is False
