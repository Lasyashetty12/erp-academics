import pytest
from rest_framework.test import APIClient

from apps.accounts.models import Role

from .conftest import PASSWORD, make_user

PNG = b"\x89PNG\r\n\x1a\n" + b"\x00" * 32


def login(username, password=PASSWORD):
    c = APIClient()
    assert c.post("/api/auth/login", {"username": username, "password": password}, format="json").status_code == 200
    return c


@pytest.fixture
def setup(db):
    """Physics and Chemistry each have an HOD (added by the admin); returns the admin client and departments."""
    make_user("boss", Role.ADMIN)
    admin = login("boss")
    depts = {d["code"]: d for d in admin.get("/api/teachers/departments").json()["departments"]}
    for code, emp in (("PHY", "HOD-PHY"), ("CHEM", "HOD-CHEM")):
        res = admin.post(
            "/api/teachers",
            {"name": f"Head {code}", "employee_id": emp, "department_id": depts[code]["id"], "is_hod": True},
            format="json",
        )
        assert res.status_code == 201, res.content
    return admin, depts


def faculty(dept, emp="F1", **extra):
    return {"name": "Asha Rao", "employee_id": emp, "department_id": dept["id"], **extra}


def test_hod_adds_faculty_to_own_department(setup):
    _, depts = setup
    hod = login("HOD-PHY", "123456")
    res = hod.post("/api/teachers", faculty(depts["PHY"]), format="json")
    assert res.status_code == 201, res.content
    listed = hod.get("/api/teachers").json()["teachers"]
    assert any(t["employee_id"] == "F1" and t["department_name"] == "Physics Department" for t in listed)


def test_hod_cannot_add_to_another_department(setup):
    _, depts = setup
    res = login("HOD-PHY", "123456").post("/api/teachers", faculty(depts["CHEM"]), format="json")
    assert res.status_code == 403
    assert "own department" in res.json()["error"]


def test_hod_cannot_add_an_hod(setup):
    _, depts = setup
    res = login("HOD-PHY", "123456").post("/api/teachers", faculty(depts["MATH"], is_hod=True), format="json")
    assert res.status_code == 403


def test_hod_cannot_add_non_teaching_staff(setup):
    res = login("HOD-PHY", "123456").post("/api/staff", {"name": "Ravi", "staff_category": "Cleaning"}, format="json")
    assert res.status_code == 403


def test_teacher_cannot_add_faculty(setup):
    admin, depts = setup
    admin.post("/api/teachers", faculty(depts["PHY"], emp="T1"), format="json")
    res = login("T1", "123456").post("/api/teachers", faculty(depts["PHY"], emp="T2"), format="json")
    assert res.status_code == 403


def test_hod_uploads_photo_only_in_own_department(setup):
    from django.core.files.uploadedfile import SimpleUploadedFile

    admin, depts = setup
    mine = admin.post("/api/teachers", faculty(depts["PHY"], emp="P1"), format="json").json()["teacherId"]
    theirs = admin.post("/api/teachers", faculty(depts["CHEM"], emp="C1"), format="json").json()["teacherId"]
    hod = login("HOD-PHY", "123456")
    ok = hod.post(f"/api/teachers/{mine}/photo", {"photo": SimpleUploadedFile("a.png", PNG, "image/png")}, format="multipart")
    assert ok.status_code == 200, ok.content
    no = hod.post(f"/api/teachers/{theirs}/photo", {"photo": SimpleUploadedFile("a.png", PNG, "image/png")}, format="multipart")
    assert no.status_code == 403


def test_hod_edits_faculty_of_own_department(setup):
    admin, depts = setup
    tid = admin.post("/api/teachers", faculty(depts["PHY"], emp="P2"), format="json").json()["teacherId"]
    res = login("HOD-PHY", "123456").put(
        f"/api/teachers/{tid}", {"name": "Asha K Rao", "phone": "9000", "experience_years": 4}, format="json"
    )
    assert res.status_code == 200, res.content
    got = admin.get(f"/api/teachers/{tid}").json()["profile"]
    assert got["name"] == "Asha K Rao" and got["phone"] == "9000" and got["experience_years"] == 4


def test_hod_cannot_edit_faculty_of_another_department(setup):
    admin, depts = setup
    tid = admin.post("/api/teachers", faculty(depts["CHEM"], emp="C2"), format="json").json()["teacherId"]
    res = login("HOD-PHY", "123456").put(f"/api/teachers/{tid}", {"name": "Changed"}, format="json")
    assert res.status_code == 404
    assert admin.get(f"/api/teachers/{tid}").json()["profile"]["name"] == "Asha Rao"


def test_hod_cannot_deactivate_or_demote_the_hod(setup):
    admin, depts = setup
    hod = login("HOD-PHY", "123456")
    tid = admin.post("/api/teachers", faculty(depts["PHY"], emp="P3"), format="json").json()["teacherId"]
    assert hod.put(f"/api/teachers/{tid}", {"is_active": False}, format="json").status_code == 403
    me = next(t for t in hod.get("/api/teachers").json()["teachers"] if t["employee_id"] == "HOD-PHY")
    assert hod.put(f"/api/teachers/{me['id']}", {"designation": "Faculty"}, format="json").status_code == 403


def test_bad_experience_changes_nothing(setup):
    admin, depts = setup
    tid = admin.post("/api/teachers", faculty(depts["PHY"], emp="P4"), format="json").json()["teacherId"]
    res = admin.put(f"/api/teachers/{tid}", {"name": "Should Not Save", "experience_years": "lots"}, format="json")
    assert res.status_code == 400
    assert admin.get(f"/api/teachers/{tid}").json()["profile"]["name"] == "Asha Rao"
