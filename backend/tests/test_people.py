"""People module API tests: classes, batches, staff, teachers, students, counselling, discipline, parent-connect."""
from __future__ import annotations

import pytest

from apps.academics.models import Batch, ClassRoom, Section, StudentProfile
from apps.core.models import Branch
from tests.conftest import make_user


def _other_branch_setup():
    other_branch = Branch.objects.create(
        id="branch-other", name="Other Campus", code="O-1", city="Hubli",
        address="Addr 2", phone="2", email="o@example.com", principal_name="Principal 2",
    )
    other_admin = make_user("other_admin", "ADMIN", other_branch)
    other_class = ClassRoom.objects.create(id="cls-other", branch=other_branch, name="1 PU Other")
    other_sec = Section.objects.create(id="sec-other", class_ref=other_class, name="Z")
    other_batch = Batch.objects.create(id="batch-other", branch=other_branch, name="Other Batch", code="OTH")
    other_stu_user = make_user("other_stu", "STUDENT", other_branch)
    other_stu = StudentProfile.objects.create(
        id="sp-other", user=other_stu_user, branch=other_branch, register_number="REG-OTH-1",
        name="Other Student", parent_name="Other Parent", parent_phone="9999999999",
        class_ref=other_class, section=other_sec, batch=other_batch, gender="MALE",
    )
    return other_branch, other_admin, other_class, other_batch, other_stu


@pytest.mark.django_db
def test_classes_crud_permissions_and_branch_isolation(campus, api):
    admin_c = api(campus.admin)
    stu_c = api(campus.students[0].user)
    par_c = api(campus.parent)
    _, _, other_class, _, _ = _other_branch_setup()

    # Read + branch isolation
    res = admin_c.get("/api/classes")
    assert res.status_code == 200
    ids = [c["id"] for c in res.json()["classes"]]
    assert campus.klass.id in ids
    assert other_class.id not in ids

    # Bad input -> 400
    assert admin_c.post("/api/classes", {"name": ""}, format="json").status_code == 400

    # Student / Parent forbidden -> 403
    assert stu_c.post("/api/classes", {"name": "New Class"}, format="json").status_code == 403
    assert par_c.post("/api/classes", {"name": "New Class"}, format="json").status_code == 403

    # Create, Update, Add Section, Delete Section, Delete Class
    create_res = admin_c.post("/api/classes", {"name": "1 PU"}, format="json")
    assert create_res.status_code == 201
    cid = create_res.json()["id"]

    assert admin_c.put(f"/api/classes/{cid}", {"name": "1st PUC"}, format="json").status_code == 200
    sec_res = admin_c.post(f"/api/classes/{cid}/sections", {"name": "C"}, format="json")
    assert sec_res.status_code == 201
    sid = sec_res.json()["id"]

    assert stu_c.delete(f"/api/classes/sections/{sid}").status_code == 403
    assert admin_c.delete(f"/api/classes/sections/{sid}").status_code == 200
    assert admin_c.delete(f"/api/classes/{cid}").status_code == 200


@pytest.mark.django_db
def test_batches_crud_permissions_and_branch_isolation(campus, api):
    admin_c = api(campus.admin)
    stu_c = api(campus.students[0].user)
    par_c = api(campus.parent)
    _, _, _, other_batch, _ = _other_branch_setup()

    # Read + branch isolation
    res = admin_c.get("/api/batches")
    assert res.status_code == 200
    ids = [b["id"] for b in res.json()["batches"]]
    assert campus.batch.id in ids
    assert other_batch.id not in ids

    # Bad input -> 400
    assert admin_c.post("/api/batches", {"name": "Missing Code"}, format="json").status_code == 400

    # Role checks -> 403
    assert stu_c.post("/api/batches", {"name": "JEE", "code": "JEE"}, format="json").status_code == 403
    assert par_c.post("/api/batches", {"name": "JEE", "code": "JEE"}, format="json").status_code == 403

    # Create, Read detail, Update, Delete
    cr = admin_c.post("/api/batches", {"name": "KCET Batch", "code": "KCET"}, format="json")
    assert cr.status_code == 201
    bid = cr.json()["id"]

    assert admin_c.get(f"/api/batches/{bid}").status_code == 200
    assert admin_c.put(f"/api/batches/{bid}", {"name": "KCET Updated"}, format="json").status_code == 200
    assert admin_c.delete(f"/api/batches/{bid}").status_code == 200


@pytest.mark.django_db
def test_staff_crud_permissions_and_branch_isolation(campus, api):
    admin_c = api(campus.admin)
    stu_c = api(campus.students[0].user)
    par_c = api(campus.parent)
    other_branch, _, _, _, _ = _other_branch_setup()
    other_staff = make_user("other_warden", "WARDEN", other_branch, staff_category="Warden")

    # Bad input -> 400
    assert admin_c.post("/api/staff", {"name": "No Role"}, format="json").status_code == 400
    assert admin_c.post("/api/staff", {"name": "Bad Cat", "staff_category": "InvalidCat"}, format="json").status_code == 400

    # Role checks -> 403
    assert stu_c.post("/api/staff", {"name": "S1", "staff_category": "Warden"}, format="json").status_code == 403
    assert par_c.post("/api/staff", {"name": "S1", "staff_category": "Warden"}, format="json").status_code == 403

    # Create, Read, Update, Attendance
    cr = admin_c.post("/api/staff", {"name": "Ramesh Warden", "staff_category": "Warden", "phone": "9876543210"}, format="json")
    assert cr.status_code == 201
    sid = cr.json()["staffId"]

    list_res = admin_c.get("/api/staff")
    assert list_res.status_code == 200
    ids = [m["id"] for m in list_res.json()["staffMembers"]]
    assert sid in ids
    assert other_staff.id not in ids

    assert admin_c.get(f"/api/staff/{sid}").status_code == 200
    assert stu_c.put(f"/api/staff/{sid}", {"name": "Hacked"}, format="json").status_code == 403
    assert admin_c.put(f"/api/staff/{sid}", {"name": "Ramesh Updated", "is_active": False}, format="json").status_code == 200

    assert admin_c.post(f"/api/staff/{sid}/attendance", {"status": "INVALID"}, format="json").status_code == 400
    assert stu_c.post(f"/api/staff/{sid}/attendance", {"status": "ABSENT"}, format="json").status_code == 403
    assert admin_c.post(f"/api/staff/{sid}/attendance", {"status": "ABSENT"}, format="json").status_code == 200


@pytest.mark.django_db
def test_teachers_crud_permissions_and_branch_isolation(campus, api):
    admin_c = api(campus.admin)
    stu_c = api(campus.students[0].user)
    par_c = api(campus.parent)
    other_branch, _, _, _, _ = _other_branch_setup()
    other_t_user = make_user("other_t", "TEACHER", other_branch)
    from apps.academics.models import TeacherProfile
    from apps.core.models import Department
    other_dept = Department.objects.create(id="dept-oth", branch=other_branch, name="Chemistry", code="CHM")
    other_tp = TeacherProfile.objects.create(id="tp-other", user=other_t_user, employee_id="EMP-OTH", designation="Faculty", department=other_dept)

    # Bad input -> 400
    assert admin_c.post("/api/teachers", {"name": "Incomplete"}, format="json").status_code == 400
    assert admin_c.post("/api/teachers", {"name": "T", "employee_id": "E-9", "department_id": campus.dept.id, "designation": "Wizard"}, format="json").status_code == 400

    # Role checks -> 403
    assert stu_c.post("/api/teachers", {"name": "T", "employee_id": "E-9", "department_id": campus.dept.id}, format="json").status_code == 403
    assert par_c.post("/api/teachers", {"name": "T", "employee_id": "E-9", "department_id": campus.dept.id}, format="json").status_code == 403

    # Create, Read, Update + branch isolation
    cr = admin_c.post("/api/teachers", {
        "name": "Anita Physics", "employee_id": "EMP-99", "department_id": campus.dept.id,
        "designation": "Faculty", "qualification": "M.Sc", "experience_years": 4,
    }, format="json")
    assert cr.status_code == 201
    tid = cr.json()["teacherId"]

    list_res = admin_c.get("/api/teachers")
    assert list_res.status_code == 200
    ids = [t["id"] for t in list_res.json()["teachers"]]
    assert tid in ids
    assert other_tp.id not in ids

    assert admin_c.get(f"/api/teachers/{tid}").status_code == 200
    assert stu_c.put(f"/api/teachers/{tid}", {"qualification": "PhD"}, format="json").status_code == 403
    assert admin_c.put(f"/api/teachers/{tid}", {"qualification": "PhD", "is_active": False}, format="json").status_code == 200


@pytest.mark.django_db
def test_students_crud_permissions_and_branch_isolation(campus, api):
    admin_c = api(campus.admin)
    stu0_c = api(campus.students[0].user)
    par_c = api(campus.parent)
    _, _, _, _, other_stu = _other_branch_setup()

    # Bad input -> 400
    assert admin_c.post("/api/students", {"name": "Missing Fields"}, format="json").status_code == 400

    # Role checks -> 403
    payload = {
        "name": "Kiran Rao", "register_number": "REG900", "parent_name": "Suresh Rao",
        "parent_phone": "9876543210", "class_id": campus.klass.id, "section_id": campus.sec_a.id, "batch_id": campus.batch.id,
    }
    assert stu0_c.post("/api/students", payload, format="json").status_code == 403
    assert par_c.post("/api/students", payload, format="json").status_code == 403

    # Create, Read, Update, Deactivate (DELETE)
    cr = admin_c.post("/api/students", payload, format="json")
    assert cr.status_code == 201
    sid = cr.json()["id"]

    list_res = admin_c.get("/api/students")
    assert list_res.status_code == 200
    ids = [s["id"] for s in list_res.json()["students"]]
    assert sid in ids
    assert other_stu.id not in ids

    assert admin_c.get(f"/api/students/{sid}").status_code == 200
    assert stu0_c.get(f"/api/students/{sid}").status_code == 403
    assert stu0_c.get(f"/api/students/{campus.students[0].id}").status_code == 200

    # Parent sees only their own child on /students/me/profile
    me_res = par_c.get("/api/students/me/profile")
    assert me_res.status_code == 200
    assert me_res.json()["profile"]["id"] == campus.students[0].id

    assert par_c.put(f"/api/students/{sid}", {"name": "Nope"}, format="json").status_code == 403
    assert admin_c.put(f"/api/students/{sid}", {"name": "Kiran R"}, format="json").status_code == 200

    assert stu0_c.delete(f"/api/students/{sid}").status_code == 403
    assert admin_c.delete(f"/api/students/{sid}").status_code == 200


@pytest.mark.django_db
def test_counselling_crud_permissions_and_branch_isolation(campus, api):
    admin_c = api(campus.admin)
    stu_c = api(campus.students[0].user)
    par_c = api(campus.parent)
    _, other_admin, _, _, other_stu = _other_branch_setup()
    other_c = api(other_admin)

    # Create record in other branch
    assert other_c.post("/api/counselling", {
        "student_id": other_stu.id, "session_date": "2026-12-01", "reason": "Other branch",
    }, format="json").status_code == 201

    # Bad input -> 400
    assert admin_c.post("/api/counselling", {"reason": "No student"}, format="json").status_code == 400

    # Student / Parent forbidden -> 403
    assert stu_c.get("/api/counselling").status_code == 403
    assert par_c.post("/api/counselling", {"student_id": campus.students[0].id, "session_date": "2026-12-01"}, format="json").status_code == 403

    # Create, Read, Update + branch isolation
    cr = admin_c.post("/api/counselling", {
        "student_id": campus.students[0].id, "session_date": "2026-12-10", "reason": "Exam stress", "notes": "Initial",
    }, format="json")
    assert cr.status_code == 201
    rid = cr.json()["id"]

    res = admin_c.get("/api/counselling")
    assert res.status_code == 200
    ids = [r["id"] for r in res.json()["records"]]
    assert rid in ids
    assert len(ids) == 1  # other branch's record is hidden

    assert admin_c.put(f"/api/counselling/{rid}", {"notes": "Follow-up done", "status": "CLOSED"}, format="json").status_code == 200


@pytest.mark.django_db
def test_discipline_crud_permissions_and_branch_isolation(campus, api):
    admin_c = api(campus.admin)
    stu_c = api(campus.students[0].user)
    par_c = api(campus.parent)
    _, other_admin, _, _, other_stu = _other_branch_setup()
    other_c = api(other_admin)

    assert other_c.post("/api/discipline", {
        "student_id": other_stu.id, "incident_date": "2026-12-01", "description": "Other branch incident",
    }, format="json").status_code == 201

    # Bad input -> 400
    assert admin_c.post("/api/discipline", {"student_id": campus.students[0].id}, format="json").status_code == 400

    # Student / Parent forbidden -> 403
    assert stu_c.get("/api/discipline").status_code == 403
    assert par_c.post("/api/discipline", {"student_id": campus.students[0].id, "incident_date": "2026-12-01", "description": "X"}, format="json").status_code == 403

    # Create, Read, Update + branch isolation
    cr = admin_c.post("/api/discipline", {
        "student_id": campus.students[0].id, "incident_date": "2026-12-10", "category": "Uniform", "description": "Late arrival",
    }, format="json")
    assert cr.status_code == 201
    rid = cr.json()["id"]

    res = admin_c.get("/api/discipline")
    assert res.status_code == 200
    ids = [r["id"] for r in res.json()["records"]]
    assert rid in ids
    assert len(ids) == 1  # other branch's record is hidden

    assert admin_c.put(f"/api/discipline/{rid}", {"action_taken": "Warning issued", "status": "RESOLVED"}, format="json").status_code == 200


@pytest.mark.django_db
def test_parent_connect_permissions_and_parent_scoping(campus, api):
    admin_c = api(campus.admin)
    stu_c = api(campus.students[0].user)
    par_c = api(campus.parent)
    _, _, _, _, other_stu = _other_branch_setup()

    # Parent sees ONLY their own child (sp-0)
    par_contacts = par_c.get("/api/parent-connect/contacts")
    assert par_contacts.status_code == 200
    child_user_ids = [c["studentUserId"] for c in par_contacts.json()["contacts"]]
    assert child_user_ids == [campus.students[0].user_id]

    # Student / Parent cannot access admin register or schedule mutations -> 403
    assert stu_c.get("/api/parent-connect/register").status_code == 403
    assert par_c.get("/api/parent-connect/register").status_code == 403
    assert par_c.put("/api/parent-connect/schedule", {"schedule": []}, format="json").status_code == 403

    # Admin register lists branch students and hides other branch
    reg_res = admin_c.get("/api/parent-connect/register")
    assert reg_res.status_code == 200
    reg_ids = [s["id"] for s in reg_res.json()["students"]]
    assert campus.students[0].id in reg_ids
    assert other_stu.id not in reg_ids

    # Bad input -> 400
    assert admin_c.post(f"/api/parent-connect/register/{campus.students[0].id}/contacts", {"relationship": "Father"}, format="json").status_code == 400

    # Add contact, edit contact, authorize/revoke
    add_res = admin_c.post(f"/api/parent-connect/register/{campus.students[0].id}/contacts", {
        "relationship": "Father", "name": "Mr. Parent", "phone": "9876543210",
    }, format="json")
    assert add_res.status_code == 200
    cid = add_res.json()["id"]

    assert admin_c.put(f"/api/parent-connect/contacts/{cid}", {"name": "Mr. Parent Sr", "phone": "9876543211"}, format="json").status_code == 200
    assert admin_c.post(f"/api/parent-connect/contacts/{cid}/authorize", {"authorized": False}, format="json").status_code == 200
    assert admin_c.post(f"/api/parent-connect/contacts/{cid}/authorize", {"authorized": True}, format="json").status_code == 200


def test_student_list_is_limited_by_role(campus, api):
    """Teachers get only their own sections; students and parents never get the roster."""
    teacher_ids = {s["id"] for s in api(campus.teachers[0].user).get("/api/students").data["students"]}
    assert teacher_ids == {s.id for s in campus.students[:5]}  # section A only (their assignment)

    admin_ids = {s["id"] for s in api(campus.admin).get("/api/students").data["students"]}
    assert admin_ids == {s.id for s in campus.students}

    assert api(campus.students[0].user).get("/api/students").status_code == 403
    assert api(campus.parent).get("/api/students").status_code == 403
    # Their own records still work through the "me" endpoint.
    assert api(campus.students[0].user).get("/api/students/me/profile").status_code == 200


def _apply(client, **extra):
    body = {"name": "Asha K", "parent_name": "Kumar K", "parent_phone": "9876501234", "admission_type": "1ST_PU",
            "gender": "FEMALE", "sslc_result": "91%", "wants_hostel": True, **extra}
    return client.post("/api/admissions", body, format="json")


def test_admission_pipeline_from_enquiry_to_admitted_student(campus, api):
    admin = api(campus.admin)
    res = _apply(admin)
    assert res.status_code == 201 and res.data["application"]["stage"] == "ENQUIRY"
    app_id = res.data["application"]["id"]

    for stage in ("APPLIED", "DOCUMENTS_VERIFIED", "SEAT_OFFERED", "FEE_PAID"):
        moved = admin.patch(f"/api/admissions/{app_id}", {"stage": stage}, format="json")
        assert moved.status_code == 200 and moved.data["application"]["stage"] == stage
    # ADMITTED can only be reached through "admit", which creates the student.
    assert admin.patch(f"/api/admissions/{app_id}", {"stage": "ADMITTED"}, format="json").status_code == 400

    place = {"register_number": "REG-ADM-1", "class_id": campus.klass.id, "section_id": campus.sec_a.id, "batch_id": campus.batch.id}
    admitted = admin.post(f"/api/admissions/{app_id}/admit", place, format="json")
    assert admitted.status_code == 201, admitted.content
    student = StudentProfile.objects.get(id=admitted.data["id"])
    assert student.name == "Asha K" and student.parent_phone == "9876501234" and student.is_hostelite
    assert student.residence_status == "RESIDENT" and admitted.data["temporaryPassword"]
    assert admitted.data["application"]["stage"] == "ADMITTED" and admitted.data["application"]["student_id"] == student.id

    # Admitted applications are locked: no second admit, no stage change, no delete; notes still editable.
    assert admin.post(f"/api/admissions/{app_id}/admit", {**place, "register_number": "REG-ADM-2"}, format="json").status_code == 409
    assert admin.patch(f"/api/admissions/{app_id}", {"stage": "APPLIED"}, format="json").status_code == 409
    assert admin.patch(f"/api/admissions/{app_id}", {"note": "Fee receipt 42"}, format="json").status_code == 200
    assert admin.delete(f"/api/admissions/{app_id}").status_code == 409

    # Persisted: shows up again on a fresh request, filtered by stage.
    listed = admin.get("/api/admissions?stage=ADMITTED").data["applications"]
    assert [a["id"] for a in listed] == [app_id]


def test_admission_bad_input_and_failed_admit_saves_nothing(campus, api):
    admin = api(campus.admin)
    assert admin.post("/api/admissions", {"name": "No Parent"}, format="json").status_code == 400
    assert _apply(admin, admission_type="3RD_PU").status_code == 400
    assert _apply(admin, stage="SOMETHING").status_code == 400
    app_id = _apply(admin).data["application"]["id"]
    assert admin.patch(f"/api/admissions/{app_id}", {"parent_phone": ""}, format="json").status_code == 400

    # Missing placement, or a section from another class/branch: 400 and no student created.
    assert admin.post(f"/api/admissions/{app_id}/admit", {"register_number": "R1"}, format="json").status_code == 400
    _, _, other_class, other_batch, _ = _other_branch_setup()
    bad = {"register_number": "R1", "class_id": other_class.id, "section_id": "sec-other", "batch_id": other_batch.id}
    assert admin.post(f"/api/admissions/{app_id}/admit", bad, format="json").status_code == 400
    # Register number already taken: 409, application unchanged, no extra student.
    before = StudentProfile.objects.count()
    taken = {"register_number": campus.students[0].register_number, "class_id": campus.klass.id,
             "section_id": campus.sec_a.id, "batch_id": campus.batch.id}
    assert admin.post(f"/api/admissions/{app_id}/admit", taken, format="json").status_code == 409
    assert StudentProfile.objects.count() == before
    assert admin.get(f"/api/admissions/{app_id}").data["application"]["stage"] == "ENQUIRY"

    # Rejected applications must be moved back before admitting.
    admin.patch(f"/api/admissions/{app_id}", {"stage": "REJECTED"}, format="json")
    ok_place = {**taken, "register_number": "REG-NEW-9"}
    assert admin.post(f"/api/admissions/{app_id}/admit", ok_place, format="json").status_code == 409
    # Not-yet-admitted applications can be deleted.
    assert admin.delete(f"/api/admissions/{app_id}").status_code == 200


def test_admission_roles_and_branch_isolation(campus, api):
    app_id = _apply(api(campus.admin)).data["application"]["id"]
    for user in (campus.teachers[0].user, campus.students[0].user, campus.parent, campus.floor):
        client = api(user)
        assert client.get("/api/admissions").status_code == 403
        assert _apply(client).status_code == 403
        assert client.patch(f"/api/admissions/{app_id}", {"stage": "APPLIED"}, format="json").status_code == 403
    # HOD (management) may work the pipeline.
    assert api(campus.hod).patch(f"/api/admissions/{app_id}", {"stage": "APPLIED"}, format="json").status_code == 200

    _, other_admin, _, _, _ = _other_branch_setup()
    other = api(other_admin)
    assert other.get("/api/admissions").data["applications"] == []
    assert other.get(f"/api/admissions/{app_id}").status_code == 404
    assert other.patch(f"/api/admissions/{app_id}", {"stage": "REJECTED"}, format="json").status_code == 404
    assert other.delete(f"/api/admissions/{app_id}").status_code == 404


def test_branch_meta_lists_sections_with_their_class(campus, api):
    # Create Test, Outpass and the Timetable Generator fill their dropdowns from this; it crashed once a section existed.
    res = api(campus.teachers[0].user).get(f"/api/branches/{campus.branch.id}/meta")
    assert res.status_code == 200
    assert {(s["id"], s["class_id"]) for s in res.data["sections"]} == {("sec-a", campus.klass.id), ("sec-b", campus.klass.id)}
    assert [c["id"] for c in res.data["classes"]] == [campus.klass.id]


def _new_dept(campus):
    from apps.core.models import Department

    return Department.objects.create(id="dept-bio", branch=campus.branch, name="Biology", code="BIO")


def test_department_needs_its_one_hod_before_other_staff(campus, api):
    from apps.accounts.models import User

    admin, dept = api(campus.admin), _new_dept(campus)
    teacher = {"name": "T One", "employee_id": "B-2", "department_id": dept.id, "designation": "Faculty"}
    helper = {"name": "Ravi Kumar", "staff_category": "Cleaning", "department_id": dept.id}
    users = User.objects.count()
    assert admin.post("/api/teachers", teacher, format="json").status_code == 409
    assert admin.post("/api/staff", helper, format="json").status_code == 409
    assert User.objects.count() == users  # nothing half-saved

    hod = {"name": "Dr Bio", "employee_id": "B-1", "department_id": dept.id, "is_hod": True}
    assert api(campus.hod).post("/api/teachers", hod, format="json").status_code == 403
    created = admin.post("/api/teachers", hod, format="json")
    assert created.status_code == 201
    dept.refresh_from_db()
    user = User.objects.get(id=created.data["userId"])
    assert dept.hod_user_id == user.id and user.role == "HOD" and user.teacher_profile.is_hod
    row = next(d for d in admin.get("/api/teachers/departments").data["departments"] if d["id"] == dept.id)
    assert row["hod_name"] == "Dr Bio"
    assert admin.post("/api/teachers", {**hod, "employee_id": "B-9"}, format="json").status_code == 409  # only one

    added = admin.post("/api/teachers", teacher, format="json")
    assert added.status_code == 201
    assert admin.post("/api/teachers", teacher, format="json").status_code == 409  # employee ID already used
    # Nobody else can be given the HOD title by the back door.
    title = {"designation": "Professor & HOD"}
    assert admin.post("/api/teachers", {**teacher, "employee_id": "B-3", **title}, format="json").status_code == 400
    assert admin.put(f"/api/teachers/{added.data['teacherId']}", title, format="json").status_code == 400

    first, second = (admin.post("/api/staff", helper, format="json") for _ in range(2))
    assert first.status_code == second.status_code == 201
    assert first.data["username"] != second.data["username"]  # same name, separate logins
    listed = {m["id"]: m["department_id"] for m in admin.get("/api/staff").data["staffMembers"]}
    assert listed[first.data["staffId"]] == dept.id and listed[campus.floor.id] is None


def test_hod_works_only_in_own_department(campus, api):
    admin, dept = api(campus.admin), _new_dept(campus)
    admin.post("/api/teachers", {"name": "Dr Bio", "employee_id": "B-1", "department_id": dept.id, "is_hod": True}, format="json")
    helper = {"name": "Helper", "staff_category": "Cleaning"}
    mine = admin.post("/api/staff", {**helper, "department_id": campus.dept.id}, format="json")
    admin.post("/api/staff", {**helper, "department_id": dept.id}, format="json")

    hod = api(campus.hod)  # Physics
    body = {"name": "New", "employee_id": "P-9", "designation": "Faculty"}
    assert hod.post("/api/teachers", {**body, "department_id": dept.id}, format="json").status_code == 403
    assert hod.post("/api/teachers", {**body, "department_id": campus.dept.id}, format="json").status_code == 201
    assert [m["id"] for m in hod.get("/api/staff").data["staffMembers"]] == [mine.data["staffId"]]


def _photo(image_format="PNG"):
    import io

    from django.core.files.uploadedfile import SimpleUploadedFile
    from PIL import Image

    buffer = io.BytesIO()
    Image.new("RGB", (4, 4), "red").save(buffer, image_format)
    return {"photo": SimpleUploadedFile("me.html", buffer.getvalue())}


def test_photo_upload_saves_for_the_right_people_only(campus, api, settings, tmp_path):
    from django.core.files.uploadedfile import SimpleUploadedFile

    settings.MEDIA_ROOT = tmp_path
    admin, teacher, student = api(campus.admin), campus.teachers[0], campus.students[0]

    done = admin.post(f"/api/teachers/{teacher.id}/photo", _photo(), format="multipart")
    assert done.status_code == 200 and done.data["photoUrl"].endswith(".png")  # named by content, not by the sender
    row = next(t for t in admin.get("/api/teachers").data["teachers"] if t["id"] == teacher.id)
    assert row["photo_url"] == row["avatar_url"] == done.data["photoUrl"]
    assert admin.post(f"/api/staff/{campus.floor.id}/photo", _photo("JPEG"), format="multipart").status_code == 200

    fake = {"photo": SimpleUploadedFile("x.png", b"<script>not an image</script>")}
    assert admin.post(f"/api/teachers/{teacher.id}/photo", fake, format="multipart").status_code == 400
    assert admin.post(f"/api/teachers/{teacher.id}/photo", {}, format="multipart").status_code == 400

    # A teacher: own photo and own section's students, nobody else. Section B is not theirs.
    t = api(teacher.user)
    assert t.post("/api/people/me/photo", _photo(), format="multipart").status_code == 200
    assert t.post(f"/api/students/{student.id}/photo", _photo(), format="multipart").status_code == 200
    assert t.post(f"/api/students/{campus.students[6].id}/photo", _photo(), format="multipart").status_code == 403
    assert t.post(f"/api/teachers/{campus.teachers[1].id}/photo", _photo(), format="multipart").status_code == 403
    # The staff address cannot be used to change an admin.
    assert admin.post(f"/api/staff/{campus.admin.id}/photo", _photo(), format="multipart").status_code == 403

    s = api(student.user)
    for path in ("people/me/photo", f"students/{student.id}/photo", f"teachers/{teacher.id}/photo"):
        assert s.post(f"/api/{path}", _photo(), format="multipart").status_code == 403
    _, other_admin, _, _, _ = _other_branch_setup()
    other_admin.role = "PRINCIPAL"
    other_admin.save()
    assert api(other_admin).post(f"/api/teachers/{teacher.id}/photo", _photo(), format="multipart").status_code == 403


@pytest.mark.django_db
def test_hostel_requests_list_only_students_ticked_for_hostel(campus, api):
    """The Hostel > Requests tab reads residence_status=RESIDENT, which the Add student checkbox sets."""
    admin = api(campus.admin)

    def add(reg, hostel):
        res = admin.post("/api/students", {
            "name": f"Student {reg}", "register_number": reg, "parent_name": "Parent", "parent_phone": "9876501234",
            "class_id": campus.klass.id, "section_id": campus.sec_a.id, "batch_id": campus.batch.id,
            "residence_status": "RESIDENT" if hostel else "NON_RESIDENT", "is_hostelite": hostel,
        }, format="json")
        assert res.status_code == 201, res.content
        return res.json()["id"]

    ticked, unticked = add("REG-HOS-1", True), add("REG-HOS-2", False)
    rows = {s["id"]: s for s in admin.get("/api/students?residence_status=RESIDENT").json()["students"]}
    assert ticked in rows and unticked not in rows
    assert rows[ticked]["is_active"] == 1 and rows[ticked]["hostel_bed_number"] is None
    assert admin.get(f"/api/students/{ticked}").json()["profile"]["parent_phone"] == "9876501234"
