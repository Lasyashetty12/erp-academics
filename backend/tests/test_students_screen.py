from datetime import date
from decimal import Decimal

import pytest
from django.core.files.uploadedfile import SimpleUploadedFile
from rest_framework.test import APIClient

from apps.academics.models import SchoolClass, StudentProfile, Subject
from apps.accounts.models import Role
from apps.exams.models import Exam, ExamSubject, StudentMark

from .conftest import PASSWORD, make_user

PNG = b"\x89PNG\r\n\x1a\n" + b"\x00" * 32


def login(username):
    c = APIClient()
    assert c.post("/api/auth/login", {"username": username, "password": PASSWORD}, format="json").status_code == 200
    return c


@pytest.fixture
def sections(db):
    from apps.academics.models import Batch

    pcmb = Batch.objects.create(name="PCMB", code="PCMB")
    pcmc = Batch.objects.create(name="PCMC", code="PCMC")
    a = SchoolClass.objects.create(name="11 PCMB FTB", code="11-PCMB-FTB", academic_year="2026-27", standard="11", stream="PCMB", section="FTB", default_batch=pcmb)
    b = SchoolClass.objects.create(name="12 PCMC A", code="12-PCMC-A", academic_year="2026-27", standard="12", stream="PCMC", section="A", default_batch=pcmc)
    return a, b


@pytest.fixture
def admin(db):
    make_user("boss", Role.ADMIN)
    return login("boss")


def add(admin, sec, reg="R1", **extra):
    body = {"name": "Meena Rao", "register_number": reg, "section_id": str(sec.id), "parent_name": "Rao", "parent_phone": "99999", **extra}
    return admin.post("/api/students", body, format="json")


def test_classes_group_sections_by_standard(admin, sections):
    a, b = sections
    add(admin, a)
    classes = admin.get("/api/classes").json()["classes"]
    assert [c["id"] for c in classes] == ["11", "12"]
    eleven = classes[0]
    assert eleven["name"] == "11th Standard" and eleven["studentCount"] == 1
    sec = eleven["sections"][0]
    assert sec["id"] == str(a.id) and sec["name"] == "FTB" and sec["default_batch_name"] == "PCMB" and sec["studentCount"] == 1
    options = admin.get("/api/students/options/classes-batches").json()
    assert [(b["name"], b["code"]) for b in options["batches"]] == [("PCMB", "PCMB"), ("PCMC", "PCMC"), ("Standard", "STD")]
    assert options["batches"][-1]["id"] == "STANDARD" and options["batches"][0]["id"].isdigit()
    assert options["classes"] == [{"id": "11", "name": "11th Standard"}, {"id": "12", "name": "12th Standard"}]
    assert {"id": str(a.id), "class_ref_id": "11", "name": "FTB"} in options["sections"]


def test_add_student_gives_login_and_roll_and_blocks_duplicates(admin, sections):
    a, _ = sections
    res = add(admin, a, gender="female", sslc_result="92%", residence_status="RESIDENT")
    assert res.status_code == 201
    body = res.json()
    assert body["temporaryPassword"] and body["username"] == "student_r1"
    again = add(admin, a)
    assert again.status_code == 409
    assert add(admin, a, reg="R2").status_code == 201
    listed = admin.get(f"/api/students?section_id={a.id}").json()["students"]
    assert [s["register_number"] for s in listed] == ["R1", "R2"]
    assert listed[0]["residence_status"] == "RESIDENT" and listed[0]["batch_name"] == "PCMB"
    assert StudentProfile.objects.get(register_number="R2").roll_number == 2
    assert add(admin, a, reg="R3", name="").status_code == 400
    # the new student can sign in with the one-time password
    assert APIClient().post("/api/auth/login", {"username": body["username"], "password": body["temporaryPassword"]}, format="json").status_code == 200


def test_profile_edit_and_deactivate(admin, sections):
    a, _ = sections
    sid = add(admin, a).json()["id"]
    prof = admin.get(f"/api/students/{sid}").json()
    assert prof["profile"]["name"] == "Meena Rao" and prof["documents"] == []
    res = admin.put(
        f"/api/students/{sid}",
        {"name": "Meena K Rao", "gender": "Female", "date_of_birth": "2009-04-02", "parent_phone": "88888", "address": "Mysuru", "sslc_result": "95%"},
        format="json",
    )
    assert res.status_code == 200
    p = admin.get(f"/api/students/{sid}").json()["profile"]
    assert p["name"] == "Meena K Rao" and p["date_of_birth"] == "2009-04-02" and p["parent_phone"] == "88888" and p["address"] == "Mysuru"
    admin.put(f"/api/students/{sid}", {"is_active": False}, format="json")
    row = admin.get(f"/api/students?section_id={a.id}").json()["students"][0]
    assert row["is_active"] == 0
    assert admin.get("/api/students/99999").status_code == 404


def test_teacher_sees_only_their_sections(admin, sections, teacher):
    a, b = sections
    add(admin, a, reg="A1")
    other = add(admin, b, reg="B1").json()["id"]
    Subject.objects.create(school_class=a, name="Physics", code="PHY", teacher=teacher)
    t = login("teacher1")
    assert [c["id"] for c in t.get("/api/classes").json()["classes"]] == ["11"]
    assert [s["register_number"] for s in t.get("/api/students").json()["students"]] == ["A1"]
    assert t.get(f"/api/students/{other}").status_code == 404
    assert t.put(f"/api/students/{other}", {"name": "X"}, format="json").status_code == 404
    assert t.get("/api/teachers/me/profile").json()["assignments"] == [{"section_id": str(a.id), "is_class_teacher": False}]
    assert t.post("/api/students", {}, format="json").status_code == 403


def test_students_cannot_read_roster_or_others(admin, sections):
    a, _ = sections
    mine = add(admin, a, reg="S1").json()
    other = add(admin, a, reg="S2").json()["id"]
    kid = APIClient()
    kid.post("/api/auth/login", {"username": mine["username"], "password": mine["temporaryPassword"]}, format="json")
    assert kid.get("/api/students").status_code == 403
    assert kid.get("/api/classes").status_code == 403
    assert kid.get(f"/api/students/{mine['id']}").status_code == 200
    assert kid.get(f"/api/students/{other}").status_code == 404
    assert kid.put(f"/api/students/{mine['id']}", {"name": "X"}, format="json").status_code == 403


def test_marks_split_into_theory_and_competitive(admin, sections):
    a, _ = sections
    sid = add(admin, a).json()["id"]
    sp = StudentProfile.objects.get(pk=sid)
    subj = Subject.objects.create(school_class=a, name="Physics", code="PHY")
    for name, kind, got in (("Unit Test 1", "Unit Test", 40), ("NEET Mock", "NEET Test", 500)):
        exam = Exam.objects.create(name=name, exam_type=kind, academic_year="2026-27", start_date=date(2026, 12, 1), end_date=date(2026, 12, 2))
        es = ExamSubject.objects.create(exam=exam, subject=subj, max_marks=Decimal("50" if kind == "Unit Test" else "720"))
        StudentMark.objects.create(exam_subject=es, student=sp, marks=Decimal(got))
    theory = admin.get(f"/api/students/{sid}/marks/theory").json()["exams"]
    comp = admin.get(f"/api/students/{sid}/marks/competitive").json()["exams"]
    assert [(e["name"], e["total_obtained"], e["total_max"]) for e in theory] == [("Unit Test 1", 40.0, 50.0)]
    assert [(e["name"], e["total_obtained"], e["total_max"]) for e in comp] == [("NEET Mock", 500.0, 720.0)]
    assert admin.get(f"/api/students/{sid}/marks/board").status_code == 400


def test_student_photo(admin, sections, settings, tmp_path):
    settings.MEDIA_ROOT = tmp_path
    a, _ = sections
    sid = add(admin, a).json()["id"]
    ok = admin.post(f"/api/students/{sid}/photo", {"photo": SimpleUploadedFile("p.png", PNG, content_type="image/png")}, format="multipart")
    assert ok.status_code == 200
    assert admin.get(f"/api/students/{sid}").json()["profile"]["photo_url"] == ok.json()["photoUrl"]
    bad = admin.post(f"/api/students/{sid}/photo", {"photo": SimpleUploadedFile("p.png", b"nope nope nope nope", content_type="image/png")}, format="multipart")
    assert bad.status_code == 400


# ---- Classes screen ----------------------------------------------------------------------------

def test_add_class_then_sections_with_a_room(admin, sections):
    from apps.academics.models import Room
    room = Room.objects.create(name="R-101", capacity=40, floor=1)
    assert [r["room_number"] for r in admin.get("/api/classes/rooms").json()["rooms"]] == ["R-101"]
    assert admin.get("/api/classes/rooms").json()["rooms"][0]["floor"] == 1
    assert admin.post("/api/classes", {"name": ""}, format="json").status_code == 400
    assert admin.post("/api/classes", {"name": "11th Standard"}, format="json").status_code == 409
    made = admin.post("/api/classes", {"name": "Long Term"}, format="json")
    assert made.status_code == 201 and made.json()["id"] == "LT"
    classes = {c["id"]: c for c in admin.get("/api/classes").json()["classes"]}
    assert [s["name"] for s in classes["LT"]["sections"]] == ["A"]
    sec = admin.post("/api/classes/11/sections", {"name": "B", "room_id": str(room.id)}, format="json")
    assert sec.status_code == 201
    eleven = {c["id"]: c for c in admin.get("/api/classes").json()["classes"]}["11"]
    b = next(s for s in eleven["sections"] if s["name"] == "B")
    assert b["room_number"] == "R-101" and b["room_floor"] == 1 and b["room_id"] == str(room.id)
    assert admin.post("/api/classes/11/sections", {"name": "B"}, format="json").status_code == 409
    assert admin.post("/api/classes/99/sections", {"name": "A"}, format="json").status_code == 404
    assert admin.post("/api/classes/11/sections", {"name": "C", "room_id": "9999"}, format="json").status_code == 400


def test_only_admin_and_principal_change_classes(admin, sections, teacher):
    t = login("teacher1")
    assert t.post("/api/classes", {"name": "12"}, format="json").status_code == 403
    assert t.post("/api/classes/11/sections", {"name": "Z"}, format="json").status_code == 403


def test_all_classes_timetable_and_teacher_timetable(admin, sections, teacher):
    from apps.academics.models import Room
    from apps.timetable.models import PeriodSlot, TimetableEntry
    a, _ = sections
    subj = Subject.objects.create(school_class=a, name="Physics", code="PHY", teacher=teacher)
    room = Room.objects.create(name="R-9")
    PeriodSlot.objects.create(number=1, start_time="08:00", end_time="08:45")
    TimetableEntry.objects.create(school_class=a, subject=subj, teacher=teacher, room=room, day_of_week="Monday", period_number=1)
    groups = admin.get("/api/timetable-generator/all-classes").json()["groups"]
    assert len(groups) == 1 and groups[0]["section_id"] == str(a.id)
    e = groups[0]["entries"][0]
    assert (e["day_of_week"], e["period_number"], e["start_time"], e["subject_name"], e["room_number"], e["teacher_name"]) == (
        "Monday", 1, "08:00", "Physics", "R-9", "Asha Rao")
    mine = login("teacher1").get("/api/teachers/me/timetable").json()["timetable"]
    assert mine[0]["section_id"] == str(a.id) and mine[0]["subject_name"] == "Physics"
    assert login("teacher1").get("/api/timetable-generator/all-classes").status_code == 403
