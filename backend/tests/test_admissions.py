import pytest
from rest_framework.test import APIClient

from apps.academics.models import SchoolClass, StudentProfile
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
    return SchoolClass.objects.create(name="11 PCMB FTB", code="11-PCMB-FTB", academic_year="2026-27", standard="11", stream="PCMB", section="FTB")


APPLICANT = {"name": "Divya Nair", "parent_name": "Nair", "parent_phone": "98450", "admission_type": "1ST_PU", "wants_hostel": True, "sslc_result": "91%"}


def test_create_list_filter_and_validate(admin):
    assert admin.post("/api/admissions", {"name": "No Parent"}, format="json").status_code == 400
    assert admin.post("/api/admissions", {**APPLICANT, "admission_type": "BOGUS"}, format="json").status_code == 400
    res = admin.post("/api/admissions", APPLICANT, format="json")
    assert res.status_code == 201
    app = res.json()["application"]
    assert app["stage"] == "ENQUIRY" and app["wants_hostel"] is True and app["student_id"] is None and isinstance(app["id"], str)
    admin.post("/api/admissions", {**APPLICANT, "name": "Eshwar K", "parent_phone": "11111"}, format="json")
    assert len(admin.get("/api/admissions").json()["applications"]) == 2
    assert [a["name"] for a in admin.get("/api/admissions?search=Divya").json()["applications"]] == ["Divya Nair"]
    assert admin.get("/api/admissions?stage=APPLIED").json()["applications"] == []


def test_move_through_stages_and_edit(admin):
    aid = admin.post("/api/admissions", APPLICANT, format="json").json()["application"]["id"]
    for stage in ("APPLIED", "DOCUMENTS_VERIFIED", "SEAT_OFFERED", "FEE_PAID"):
        res = admin.patch(f"/api/admissions/{aid}", {"stage": stage}, format="json")
        assert res.status_code == 200 and res.json()["application"]["stage"] == stage
    assert admin.patch(f"/api/admissions/{aid}", {"stage": "ADMITTED"}, format="json").status_code == 400
    assert admin.patch(f"/api/admissions/{aid}", {"stage": "NOPE"}, format="json").status_code == 400
    assert admin.patch(f"/api/admissions/{aid}", {"note": "Called parents", "parent_phone": "70000"}, format="json").status_code == 200
    got = admin.get(f"/api/admissions/{aid}").json()["application"]
    assert got["note"] == "Called parents" and got["parent_phone"] == "70000"
    assert admin.get("/api/admissions/99999").status_code == 404


def test_admit_creates_the_student_and_links_it(admin, section):
    aid = admin.post("/api/admissions", APPLICANT, format="json").json()["application"]["id"]
    body = {"register_number": "REG77", "class_id": "11", "section_id": str(section.id), "batch_id": "PCMB"}
    assert admin.post(f"/api/admissions/{aid}/admit", {"register_number": "REG77"}, format="json").status_code == 400
    assert admin.post(f"/api/admissions/{aid}/admit", {**body, "class_id": "12"}, format="json").status_code == 400
    res = admin.post(f"/api/admissions/{aid}/admit", body, format="json")
    assert res.status_code == 201
    out = res.json()
    assert out["temporaryPassword"] and out["application"]["stage"] == "ADMITTED" and out["application"]["student_id"] == out["id"]
    sp = StudentProfile.objects.get(register_number="REG77")
    assert sp.residence_status == "RESIDENT" and sp.parent_name == "Nair" and sp.school_class_id == section.id
    assert str(sp.id) == out["id"]
    # the new student can sign in
    assert APIClient().post("/api/auth/login", {"username": out["username"], "password": out["temporaryPassword"]}, format="json").status_code == 200
    # already admitted: cannot admit, edit, or delete
    assert admin.post(f"/api/admissions/{aid}/admit", body, format="json").status_code == 409
    assert admin.patch(f"/api/admissions/{aid}", {"name": "Other"}, format="json").status_code == 409
    assert admin.delete(f"/api/admissions/{aid}").status_code == 409


def test_failed_admit_saves_nothing(admin, section):
    first = admin.post("/api/admissions", APPLICANT, format="json").json()["application"]["id"]
    second = admin.post("/api/admissions", {**APPLICANT, "name": "Second"}, format="json").json()["application"]["id"]
    body = {"register_number": "SAME", "class_id": "11", "section_id": str(section.id), "batch_id": "PCMB"}
    assert admin.post(f"/api/admissions/{first}/admit", body, format="json").status_code == 201
    dup = admin.post(f"/api/admissions/{second}/admit", body, format="json")
    assert dup.status_code == 409
    again = admin.get(f"/api/admissions/{second}").json()["application"]
    assert again["stage"] == "ENQUIRY" and again["student_id"] is None
    assert StudentProfile.objects.count() == 1


def test_rejected_cannot_be_admitted_and_delete_works(admin, section):
    aid = admin.post("/api/admissions", APPLICANT, format="json").json()["application"]["id"]
    admin.patch(f"/api/admissions/{aid}", {"stage": "REJECTED"}, format="json")
    body = {"register_number": "R9", "class_id": "11", "section_id": str(section.id), "batch_id": "PCMB"}
    assert admin.post(f"/api/admissions/{aid}/admit", body, format="json").status_code == 409
    assert admin.delete(f"/api/admissions/{aid}").status_code == 200
    assert admin.get(f"/api/admissions/{aid}").status_code == 404


def test_only_management_roles_can_use_admissions(admin, teacher):
    assert login("teacher1").get("/api/admissions").status_code == 403
    make_user("kid", Role.STUDENT)
    assert login("kid").post("/api/admissions", APPLICANT, format="json").status_code == 403
    make_user("hodx", Role.HOD)
    assert login("hodx").post("/api/admissions", APPLICANT, format="json").status_code == 201
    assert APIClient().get("/api/admissions").status_code in (401, 403)
