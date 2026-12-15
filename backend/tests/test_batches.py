import pytest
from rest_framework.test import APIClient

from apps.academics.models import Batch, SchoolClass, StudentProfile
from apps.accounts.models import Role

from .conftest import PASSWORD, make_user


def login(username):
    c = APIClient()
    assert c.post("/api/auth/login", {"username": username, "password": PASSWORD}, format="json").status_code == 200
    return c


@pytest.fixture
def admin(db):
    make_user("boss", Role.ADMIN)
    return login("boss")


@pytest.fixture
def section(db):
    return SchoolClass.objects.create(name="11 A", code="11-A", academic_year="2026-27", standard="11", section="A")


def add_student(admin, section, reg, **extra):
    body = {"name": f"Stu {reg}", "register_number": reg, "section_id": str(section.id), "parent_name": "P", "parent_phone": "1", **extra}
    res = admin.post("/api/students", body, format="json")
    assert res.status_code == 201
    return res.json()["id"]


def test_presets_shrink_as_batches_are_created(admin):
    codes = [p["code"] for p in admin.get("/api/batches/name-presets").json()["presets"]]
    assert codes == ["NEET", "JEE", "KCET", "REG"]
    assert admin.post("/api/batches", {"name": "NEET Batch", "code": "neet"}, format="json").status_code == 201
    assert [p["code"] for p in admin.get("/api/batches/name-presets").json()["presets"]] == ["JEE", "KCET", "REG"]
    assert admin.post("/api/batches", {"name": "Again", "code": "NEET"}, format="json").status_code == 409
    assert admin.post("/api/batches", {"name": "", "code": "X"}, format="json").status_code == 400
    listed = admin.get("/api/batches").json()["batches"]
    assert listed[0]["code"] == "NEET" and listed[0]["studentCount"] == 0 and isinstance(listed[0]["id"], str)


def test_students_count_by_own_batch_or_section_default(admin, section):
    neet = Batch.objects.create(name="NEET Batch", code="NEET")
    jee = Batch.objects.create(name="JEE Batch", code="JEE")
    add_student(admin, section, "S1", batch_id=str(neet.id))   # own batch
    add_student(admin, section, "S2")                           # no batch yet
    section.default_batch = jee
    section.save()
    counts = {b["code"]: b["studentCount"] for b in admin.get("/api/batches").json()["batches"]}
    assert counts == {"JEE": 1, "NEET": 1}  # S2 follows the section's default, S1 keeps NEET
    detail = admin.get(f"/api/batches/{neet.id}").json()
    assert [s["register_number"] for s in detail["students"]] == ["S1"]
    assert detail["coverage"] == [{"class_id": "11", "section_id": str(section.id), "class_name": "11th Standard", "section_name": "A"}]
    assert detail["defaultSections"] == []
    jd = admin.get(f"/api/batches/{jee.id}").json()
    assert [s["register_number"] for s in jd["students"]] == ["S2"]
    assert [d["section_name"] for d in jd["defaultSections"]] == ["A"]
    # the Students screen shows the effective batch and can filter by it
    rows = {s["register_number"]: s for s in admin.get(f"/api/students?section_id={section.id}").json()["students"]}
    assert rows["S1"]["batch_name"] == "NEET Batch" and rows["S2"]["batch_name"] == "JEE Batch"
    assert [s["register_number"] for s in admin.get(f"/api/students?batch_id={neet.id}").json()["students"]] == ["S1"]


def test_edit_and_delete_rules(admin, section):
    neet = Batch.objects.create(name="NEET Batch", code="NEET")
    Batch.objects.create(name="JEE Batch", code="JEE")
    assert admin.put(f"/api/batches/{neet.id}", {"name": "NEET 2026", "code": "jee"}, format="json").status_code == 409
    assert admin.put(f"/api/batches/{neet.id}", {"name": "NEET 2026"}, format="json").status_code == 200
    sid = add_student(admin, section, "S1", batch_id=str(neet.id))
    blocked = admin.delete(f"/api/batches/{neet.id}")
    assert blocked.status_code == 400 and "1 student" in blocked.json()["error"]
    assert admin.put(f"/api/students/{sid}", {"is_active": False}, format="json").status_code == 200
    assert admin.delete(f"/api/batches/{neet.id}").status_code == 400  # deactivated students still count
    assert admin.delete("/api/batches/99999").status_code == 404
    empty = Batch.objects.get(code="JEE")
    assert admin.delete(f"/api/batches/{empty.id}").status_code == 200
    assert not Batch.objects.filter(code="JEE").exists()


def test_admit_stores_the_chosen_batch(admin, section):
    neet = Batch.objects.create(name="NEET Batch", code="NEET")
    aid = admin.post("/api/admissions", {"name": "Divya", "parent_name": "N", "parent_phone": "9"}, format="json").json()["application"]["id"]
    res = admin.post(f"/api/admissions/{aid}/admit", {"register_number": "R1", "class_id": "11", "section_id": str(section.id), "batch_id": str(neet.id)}, format="json")
    assert res.status_code == 201
    assert StudentProfile.objects.get(register_number="R1").batch_id == neet.id


def test_batch_permissions(admin, section, teacher):
    t = login("teacher1")
    assert t.get("/api/batches").status_code == 200
    assert t.post("/api/batches", {"name": "X", "code": "X"}, format="json").status_code == 403
    make_user("kid", Role.STUDENT)
    assert login("kid").get("/api/batches").status_code == 403
    assert APIClient().get("/api/batches").status_code in (401, 403)


def test_existing_streams_become_batches(db):
    """The data migration turns each stream into a batch and makes it the section's default."""
    from importlib import import_module

    from django.apps import apps as live_apps

    sc = SchoolClass.objects.create(name="11 PCMB A", code="11-PCMB-A", academic_year="2026-27", standard="11", stream="PCMB", section="A")
    import_module("apps.academics.migrations.0009_batches").streams_to_batches(live_apps, None)
    sc.refresh_from_db()
    assert sc.default_batch and sc.default_batch.code == "PCMB" and sc.default_batch.name == "PCMB"
