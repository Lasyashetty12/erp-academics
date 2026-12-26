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


def test_class_timetable_uses_the_generators_times_and_named_breaks(admin, sections, teacher):
    """What the generator saved (period times and its named breaks) shows on the class timetable, including Saturday."""
    from apps.academics.models import Room
    from apps.timetable.models import PeriodSlot, TimetableEntry, TimetableVersion
    a, _ = sections
    subj = Subject.objects.create(school_class=a, name="Physics", code="PHY", teacher=teacher)
    room = Room.objects.create(name="R-9")
    PeriodSlot.objects.create(number=1, start_time="08:00", end_time="08:45")  # the fixed table says something else
    PeriodSlot.objects.create(number=2, start_time="08:45", end_time="09:30")
    for day in ("Monday", "Saturday"):
        TimetableEntry.objects.create(school_class=a, subject=subj, teacher=teacher, room=room, day_of_week=day, period_number=2)
    slot = lambda key, label, s, e, kind: {"key": key, "label": label, "start": s, "end": e, "kind": kind}  # noqa: E731
    TimetableVersion.objects.create(
        label="made in the generator", is_live=True,
        grid={str(a.id): {
            "slots": [slot("P1", "Period 1", "08:30 AM", "09:20 AM", "class"), slot("B1", "Tea", "09:20 AM", "09:30 AM", "break"),
                      slot("P2", "Period 2", "09:30 AM", "01:00 PM", "class"), slot("L", "Lunch break", "01:00 PM", "01:40 PM", "lunch")],
            "sat_slots": [slot("P1", "Period 1", "08:30 AM", "09:00 AM", "class"), slot("B1", "Tea", "09:00 AM", "09:10 AM", "break"),
                          slot("P2", "Period 2", "09:10 AM", "09:40 AM", "class")],
            "cells": {},
        }},
    )
    group = admin.get("/api/timetable-generator/all-classes").json()["groups"][0]
    by_day = {e["day_of_week"]: e for e in group["entries"]}
    assert (by_day["Monday"]["start_time"], by_day["Monday"]["end_time"]) == ("09:30", "13:00")
    assert (by_day["Saturday"]["start_time"], by_day["Saturday"]["end_time"]) == ("09:10", "09:40")
    regular = [(b["after_period"], b["label"], b["start"], b["end"]) for b in group["breaks"] if not b["saturday"]]
    assert regular == [(1, "Tea", "09:20", "09:30"), (2, "Lunch break", "13:00", "13:40")]
    assert [(b["after_period"], b["label"]) for b in group["breaks"] if b["saturday"]] == [(1, "Tea")]
    mine = login("teacher1").get("/api/teachers/me/timetable").json()
    assert mine["timetable"][0]["start_time"] in ("09:30", "09:10")
    assert [b["label"] for b in mine["breaks"][str(a.id)] if not b["saturday"]] == ["Tea", "Lunch break"]


def test_class_timetable_falls_back_to_the_fixed_times_without_a_saved_grid(admin, sections, teacher):
    from apps.academics.models import Room
    from apps.timetable.models import PeriodSlot, TimetableEntry
    a, _ = sections
    subj = Subject.objects.create(school_class=a, name="Physics", code="PHY", teacher=teacher)
    PeriodSlot.objects.create(number=1, start_time="08:00", end_time="08:45")
    TimetableEntry.objects.create(school_class=a, subject=subj, teacher=teacher, room=Room.objects.create(name="R-9"), day_of_week="Monday", period_number=1)
    group = admin.get("/api/timetable-generator/all-classes").json()["groups"][0]
    assert (group["entries"][0]["start_time"], group["breaks"]) == ("08:00", [])


def test_saved_generator_grid_keeps_saturday_slots():
    from apps.timetable.views import _clean_grid
    slot = {"key": "P1", "label": "Period 1", "start": "08:30 AM", "end": "09:20 AM", "kind": "class"}
    out = _clean_grid({"7": {"slots": [slot], "sat_slots": [{**slot, "end": "09:00 AM"}], "cells": {"Mon|7|P1": "Physics"}}})
    assert out["7"]["sat_slots"][0]["end"] == "09:00 AM" and out["7"]["slots"][0]["end"] == "09:20 AM"
    assert _clean_grid({"7": {"slots": [slot], "cells": {}}})["7"]["sat_slots"] == []  # older saves still load


def test_every_student_gets_a_parent_login_by_mobile_number_and_brothers_share_it(admin, sections):
    from apps.accounts.models import User

    sec = list(sections.values())[0] if isinstance(sections, dict) else sections[0]
    assert add(admin, sec, reg="P1", parent_phone="98450 12345", parent_name="Mr Rao").status_code == 201
    assert add(admin, sec, reg="P2", parent_phone="+91 9845012345", parent_name="Mr Rao").status_code == 201
    parent = User.objects.get(username="9845012345")
    assert parent.role == "PARENT"
    assert [s.register_number for s in parent.children.order_by("register_number")] == ["P1", "P2"]
    c = APIClient()
    assert c.post("/api/auth/login", {"username": "9845012345", "password": "123456"}, format="json").status_code == 200
    assert APIClient().post("/api/auth/login", {"username": "98450 12345", "password": "123456"}, format="json").status_code == 200  # typed with a space


def test_class_teacher_is_one_per_section_and_hidden_once_taken(admin, sections):
    from apps.academics.models import TeacherProfile

    a, b = sections
    t1 = TeacherProfile.objects.create(user=make_user("t1", Role.TEACHER, first_name="Asha"), employee_code="T1")
    t2 = TeacherProfile.objects.create(user=make_user("t2", Role.TEACHER, first_name="Ravi"), employee_code="T2")
    # adding a section with a class teacher
    r = admin.post("/api/classes/11/sections", {"name": "GTB", "class_teacher_id": t1.id}, format="json")
    assert r.status_code == 201, r.content
    # t1 is no longer offered; t2 is
    ids = [t["id"] for t in admin.get("/api/classes/class-teacher-options").json()["teachers"]]
    assert str(t1.id) not in ids and str(t2.id) in ids
    # and cannot be class teacher of a second section
    assert admin.post("/api/classes/11/sections", {"name": "X", "class_teacher_id": t1.id}, format="json").status_code == 409
    # the section's own teacher stays in its own list; the cards carry the name
    new = SchoolClass.objects.get(code="11-GTB")
    own = [t["id"] for t in admin.get(f"/api/classes/class-teacher-options?section_id={new.id}").json()["teachers"]]
    assert str(t1.id) in own
    sec = next(s for c in admin.get("/api/classes").json()["classes"] for s in c["sections"] if s["id"] == str(new.id))
    assert sec["class_teacher_name"] == "Asha"
    # change and clear
    assert admin.put(f"/api/classes/sections/{new.id}/class-teacher", {"teacher_id": t2.id}, format="json").json()["class_teacher_name"] == "Ravi"
    assert admin.put(f"/api/classes/sections/{new.id}/class-teacher", {"teacher_id": None}, format="json").json()["class_teacher_name"] is None
