"""Blueprint, hostel beds, gate pass, notice board, calendar, SMS, reported issues and fee (Chandrakala's
campus modules on this repo's models)."""

import pytest
from rest_framework.test import APIClient

from apps.academics.models import Room, SchoolClass, StudentProfile
from apps.accounts.models import Role
from apps.campus.models import CalendarEvent, Campus, HostelBed, Outpass, SmsLog

from .conftest import make_user


def client_for(user):
    c = APIClient()
    c.force_authenticate(user)
    return c


@pytest.fixture
def principal(db):
    return make_user("principal", Role.PRINCIPAL, first_name="Pri")


@pytest.fixture
def warden(db):
    return make_user("warden", Role.WARDEN, first_name="Ward")


@pytest.fixture
def head_warden(db):
    return make_user("headwarden", Role.HEAD_WARDEN, first_name="Head")


def college(rooms):
    return {"kind": "COLLEGE", "name": "Main campus", "floors": 2, "rooms": rooms}


def hostel(name="Boys Hostel A", beds=2, rooms=2, kind="BOYS"):
    return {
        "kind": "HOSTEL", "hostel_type": kind, "name": name, "floors": 1, "in_charge": "Mr Warden", "phone": "9000000000",
        "rooms": [{"name": str(100 + i), "floor": 0, "beds": beds} for i in range(rooms)],
    }


def resident(username, section, roll, gender="Male"):
    user = make_user(username, Role.STUDENT, first_name=username)
    return StudentProfile.objects.create(
        user=user, school_class=section, roll_number=roll, residence_status="RESIDENT", gender=gender, parent_phone="9800000000"
    )


# ---------- Blueprint ----------

@pytest.mark.django_db
def test_college_campus_rooms_are_the_shared_rooms(principal):
    c = client_for(principal)
    res = c.post("/api/blueprint/campuses", college([{"name": "101", "floor": 0, "benches": 10, "per_bench": 3}]), format="json")
    assert res.status_code == 201, res.content
    room = Room.objects.get(name="101")
    assert room.capacity == 30 and room.floor == 0
    data = res.json()["campus"]
    assert data["rooms"][0] == {"id": str(room.id), "name": "101", "floor": 0, "benches": 10, "per_bench": 3, "columns": 3, "damaged": []}
    # The Classes screen's room list shows it too.
    rooms = c.get("/api/classes/rooms").json()["rooms"]
    assert any(r["room_number"] == "101" for r in rooms)


@pytest.mark.django_db
def test_classroom_used_by_a_class_cannot_be_removed(principal):
    c = client_for(principal)
    made = c.post("/api/blueprint/campuses", college([
        {"name": "101", "floor": 0, "benches": 10, "per_bench": 3},
        {"name": "102", "floor": 0, "benches": 10, "per_bench": 3},
    ]), format="json").json()["campus"]
    SchoolClass.objects.create(name="11 A", code="11A", academic_year="2026-27", room=Room.objects.get(name="101"))
    keep = [r for r in made["rooms"] if r["name"] == "102"]
    res = c.put(f"/api/blueprint/campuses/{made['id']}", college(keep), format="json")
    assert res.status_code == 409
    assert "101" in res.json()["error"]


@pytest.mark.django_db
def test_warden_edits_hostels_but_not_college(warden):
    c = client_for(warden)
    assert c.post("/api/blueprint/campuses", college([{"name": "1", "floor": 0, "benches": 1, "per_bench": 1}]), format="json").status_code == 403
    assert c.post("/api/blueprint/campuses", hostel(), format="json").status_code == 201


@pytest.mark.django_db
def test_students_and_parents_cannot_read_blueprint(students):
    assert client_for(students[0].user).get("/api/blueprint/campuses").status_code == 403


@pytest.mark.django_db
def test_blueprint_validation_messages(principal):
    c = client_for(principal)
    res = c.post("/api/blueprint/campuses", {"kind": "HOSTEL", "name": "H", "floors": 1, "rooms": [{"name": "1", "floor": 0, "beds": 2}]}, format="json")
    assert res.status_code == 400 and "boys or girls" in res.json()["error"]
    res = c.post("/api/blueprint/campuses", college([{"name": "A", "floor": 5, "benches": 1, "per_bench": 1}]), format="json")
    assert res.status_code == 400 and "Floor of A" in res.json()["error"]


# ---------- hostel beds follow the student records ----------

def approve(user, student, **body):
    return client_for(user).post(f"/api/hostel/requests/{student.id}/approve", body, format="json")


@pytest.mark.django_db
def test_hostel_request_waits_for_the_warden_then_gets_a_bed_by_gender(principal, warden, school_class):
    boy = resident("boy", school_class, 1)
    girl = resident("girl", school_class, 2, gender="Female")
    c = client_for(principal)
    c.post("/api/blueprint/campuses", hostel(), format="json")
    c.post("/api/blueprint/campuses", hostel("Girls Hostel", kind="GIRLS"), format="json")
    # adding hostel rooms or students never seats anyone by itself
    assert not HostelBed.objects.filter(student__in=[boy, girl]).exists()
    # the principal cannot approve, only a warden can
    assert approve(principal, boy).status_code == 403
    res = approve(warden, boy)
    assert res.status_code == 200, res.content
    assert HostelBed.objects.get(student=boy).room.campus.hostel_type == "BOYS"
    assert approve(warden, boy).status_code == 400  # already has a bed
    assert approve(warden, girl).status_code == 200
    assert HostelBed.objects.get(student=girl).room.campus.hostel_type == "GIRLS"
    # a new resident waits again; one who moves out frees the bed
    late = resident("late", school_class, 3)
    assert not HostelBed.objects.filter(student=late).exists()
    boy.residence_status = "NON_RESIDENT"
    boy.save()
    assert not HostelBed.objects.filter(student=boy).exists()


@pytest.mark.django_db
def test_warden_can_choose_the_bed_or_reject(principal, warden, school_class):
    a, b = resident("a", school_class, 1), resident("b", school_class, 2)
    client_for(principal).post("/api/blueprint/campuses", hostel(beds=2, rooms=1), format="json")
    last = HostelBed.objects.order_by("-position").first()
    res = approve(warden, a, bed_id=str(last.id))
    assert res.status_code == 200 and HostelBed.objects.get(student=a).position == 1
    assert approve(warden, b, bed_id=str(last.id)).status_code == 400  # taken
    assert client_for(principal).post(f"/api/hostel/requests/{b.id}/reject").status_code == 403
    assert client_for(warden).post(f"/api/hostel/requests/{b.id}/reject").status_code == 200
    b.refresh_from_db()
    assert b.residence_status == "NON_RESIDENT"
    assert approve(warden, b).status_code == 400  # no request any more


@pytest.mark.django_db
def test_students_list_shows_hostel_bed_for_hostel_requests(principal, warden, school_class):
    sp = resident("boy", school_class, 1)
    client_for(principal).post("/api/blueprint/campuses", hostel(), format="json")
    row = client_for(warden).get("/api/students?residence_status=RESIDENT").json()["students"][0]
    assert row["id"] == str(sp.id) and not row["hostel_bed_number"]  # still waiting for approval
    approve(warden, sp)
    row = client_for(warden).get("/api/students?residence_status=RESIDENT").json()["students"][0]
    assert row["hostel_bed_number"] == "Boys Hostel A, Room 100, Bed 1"


@pytest.mark.django_db
def test_room_with_students_cannot_lose_beds(principal, warden, school_class):
    a, b = resident("a", school_class, 1), resident("b", school_class, 2)
    c = client_for(principal)
    made = c.post("/api/blueprint/campuses", hostel(rooms=1), format="json").json()["campus"]
    assert approve(warden, a).status_code == 200 and approve(warden, b).status_code == 200
    body = hostel(rooms=1, beds=1)
    body["rooms"][0]["id"] = made["rooms"][0]["id"]
    res = c.put(f"/api/blueprint/campuses/{made['id']}", body, format="json")
    assert res.status_code == 409


@pytest.mark.django_db
def test_room_shuffle_swaps_two_students(principal, warden, school_class):
    a, b = resident("a", school_class, 1), resident("b", school_class, 2)
    made = client_for(principal).post("/api/blueprint/campuses", hostel(beds=1), format="json").json()["campus"]
    r0, r1 = made["rooms"][0]["id"], made["rooms"][1]["id"]
    assert approve(warden, a).status_code == 200 and approve(warden, b).status_code == 200
    assert HostelBed.objects.get(student=a).room_id == int(r0)
    res = client_for(warden).post("/api/hostel/placements", {"placements": [
        {"student_id": str(a.id), "room_id": r1, "position": 0},
        {"student_id": str(b.id), "room_id": r0, "position": 0},
    ]}, format="json")
    assert res.status_code == 200, res.content
    assert HostelBed.objects.get(student=a).room_id == int(r1)
    assert HostelBed.objects.get(student=b).room_id == int(r0)


@pytest.mark.django_db
def test_hostel_records_tab_allots_and_vacates(principal, warden, school_class):
    a = resident("a", school_class, 1)
    made = client_for(principal).post("/api/blueprint/campuses", hostel(beds=2, rooms=1), format="json").json()["campus"]
    w = client_for(warden)
    assert approve(warden, a).status_code == 200
    h = w.get("/api/hostel/hierarchy").json()
    assert [b["student_id"] for b in h["beds"]] == [str(a.id), None]
    assert h["rooms"][0]["block_id"] == made["id"] and h["beds"][0]["student_name"] == "a"
    res = w.post(f"/api/hostel/beds/{h['beds'][0]['id']}/vacate")
    assert res.status_code == 200
    a.refresh_from_db()
    assert a.residence_status == "NON_RESIDENT" and not HostelBed.objects.filter(student=a).exists()
    assert w.get("/api/hostel/unallocated-students").json()["students"] == []
    res = w.post(f"/api/hostel/beds/{h['beds'][1]['id']}/allocate", {"student_id": str(a.id)}, format="json")
    assert res.status_code == 200, res.content
    a.refresh_from_db()
    assert a.residence_status == "RESIDENT" and HostelBed.objects.get(student=a).position == 1
    res = w.post("/api/hostel/rooms", {"block_id": made["id"], "room_number": "200", "floor": 0, "capacity": 3}, format="json")
    assert res.status_code == 201, res.content
    assert HostelBed.objects.filter(room_id=int(res.json()["id"])).count() == 3
    girl = resident("g", school_class, 2, gender="Female")
    bed = HostelBed.objects.filter(room_id=int(res.json()["id"])).first()
    assert w.post(f"/api/hostel/beds/{bed.id}/allocate", {"student_id": str(girl.id)}, format="json").status_code == 400


# ---------- shared data for the in-browser screens ----------

@pytest.mark.django_db
def test_workspace_academics_has_real_people_and_ids(principal, teacher, maths, students):
    res = client_for(principal).get("/api/workspace/academics")
    assert res.status_code == 200
    data = res.json()
    assert {s["id"] for s in data["staff"]} >= {str(teacher.id)}
    assert any(s["id"] == str(maths.school_class_id) and "Mathematics" in s["subjects"] for s in data["sections"])
    assert {s["id"] for s in data["students"]} == {str(s.id) for s in students}


@pytest.mark.django_db
def test_workspace_academics_is_staff_only(students):
    assert client_for(students[0].user).get("/api/workspace/academics").status_code == 403


# ---------- gate pass ----------

def outpass(sp, number="OP-2026-0001"):
    return {"id": number, "studentId": str(sp.id), "reason": "Family function", "destination": "Home",
            "outAt": "2026-12-20T10:00", "returnBy": "2026-12-21T18:00", "guardian": "Dad", "guardianPhone": "9811111111",
            "parentPhone": "9800000000", "photo": "", "otpVerified": True, "status": "Pending", "seen": False}


@pytest.mark.django_db
def test_warden_makes_outpass_and_only_head_warden_decides(principal, warden, head_warden, school_class):
    sp = resident("boy", school_class, 1)
    res = client_for(warden).put("/api/gate-pass/outpasses", {"outpasses": [outpass(sp)]}, format="json")
    assert res.status_code == 200, res.content
    made = res.json()["outpasses"][0]
    assert made["status"] == "Pending" and made["name"] == "boy"
    made["status"] = "Approved"
    assert client_for(warden).put("/api/gate-pass/outpasses", {"outpasses": [made]}, format="json").status_code == 403
    res = client_for(head_warden).put("/api/gate-pass/outpasses", {"outpasses": [made]}, format="json")
    assert res.json()["outpasses"][0]["status"] == "Approved"
    assert Outpass.objects.get().decided_by.username == "headwarden"


@pytest.mark.django_db
def test_outpass_numbers_do_not_clash_between_devices(warden, school_class):
    a, b = resident("a", school_class, 1), resident("b", school_class, 2)
    c = client_for(warden)
    c.put("/api/gate-pass/outpasses", {"outpasses": [outpass(a)]}, format="json")
    res = c.put("/api/gate-pass/outpasses", {"outpasses": [outpass(b)]}, format="json")
    numbers = sorted(o["id"] for o in res.json()["outpasses"])
    assert len(set(numbers)) == 2


@pytest.mark.django_db
def test_outpass_only_for_residents(warden, students):
    res = client_for(warden).put("/api/gate-pass/outpasses", {"outpasses": [outpass(students[0])]}, format="json")
    assert res.status_code == 400


# ---------- notice board ----------

@pytest.mark.django_db
def test_notices_reach_only_their_roles(principal, teacher, students):
    c = client_for(principal)
    c.post("/api/announcements", {"title": "Staff meeting", "content": "4 pm", "target_roles": ["TEACHER"]}, format="json")
    c.post("/api/announcements", {"title": "Holiday", "content": "Monday", "is_pinned": True}, format="json")
    seen_by_student = [a["title"] for a in client_for(students[0].user).get("/api/announcements").json()["announcements"]]
    seen_by_teacher = [a["title"] for a in client_for(teacher.user).get("/api/announcements").json()["announcements"]]
    assert seen_by_student == ["Holiday"]
    assert seen_by_teacher == ["Holiday", "Staff meeting"]  # pinned first


@pytest.mark.django_db
def test_students_cannot_post_and_only_poster_deletes(principal, teacher, students):
    assert client_for(students[0].user).post("/api/announcements", {"title": "x", "content": "y"}, format="json").status_code == 403
    nid = client_for(principal).post("/api/announcements", {"title": "x", "content": "y"}, format="json").json()["announcement"]["id"]
    assert client_for(teacher.user).delete(f"/api/announcements/{nid}").status_code == 403
    assert client_for(principal).delete(f"/api/announcements/{nid}").status_code == 204


# ---------- calendar ----------

@pytest.mark.django_db
def test_calendar_add_and_delete(principal, teacher):
    c = client_for(principal)
    res = c.post("/api/calendar", {"title": "Sports day", "event_date": "2027-01-10", "event_type": "EVENT"}, format="json")
    assert res.status_code == 201
    assert client_for(teacher.user).get("/api/calendar").json()["events"][0]["title"] == "Sports day"
    assert client_for(teacher.user).post("/api/calendar", {"title": "x", "event_date": "2027-01-10"}, format="json").status_code == 403
    assert c.post("/api/calendar", {"title": "x", "event_date": "2027-01-10", "end_date": "2027-01-01"}, format="json").status_code == 400
    assert c.delete(f"/api/calendar/{res.json()['event']['id']}").status_code == 204


# ---------- SMS ----------

@pytest.mark.django_db
def test_sms_to_a_class_logs_each_parent(principal, school_class, students):
    for sp in students:
        sp.parent_phone = "9800000000"
        sp.save()
    c = client_for(principal)
    res = c.post("/api/sms/send", {"to": "CLASS", "section_id": str(school_class.id), "message": "PTM on Saturday"}, format="json")
    assert res.status_code == 200
    assert res.json() == {"sent": 3, "recipientsTargeted": 3}
    assert SmsLog.objects.count() == 3
    logs = c.get("/api/sms/logs?limit=10").json()["logs"]
    assert logs[0]["message"] == "PTM on Saturday" and logs[0]["status"] == "SENT"
    wf = c.get("/api/sms/workflows").json()["workflows"]
    key = wf[0]["trigger_key"]
    assert c.put(f"/api/sms/workflows/{key}", {"is_enabled": False}, format="json").json()["is_enabled"] is False


@pytest.mark.django_db
def test_sms_is_office_only(teacher):
    assert client_for(teacher.user).post("/api/sms/send", {"to": "CUSTOM", "phone": "9800000000", "message": "x"}, format="json").status_code == 403


# ---------- reported issues ----------

@pytest.mark.django_db
def test_issue_flow_report_forward_solve(principal, teacher, students):
    stu = client_for(students[0].user)
    res = stu.post("/api/floor-issues", {"title": "Fan not working", "description": "Room 101 fan", "category": "ELECTRICAL"}, format="json")
    assert res.status_code == 201, res.content
    iid = res.json()["issue"]["id"]
    # A student cannot send it to a person, and others cannot see it.
    assert stu.post("/api/floor-issues", {"title": "x", "description": "y", "assigned_to": str(teacher.user.id)}, format="json").status_code == 403
    assert client_for(teacher.user).get(f"/api/floor-issues/{iid}").status_code == 404
    office = client_for(principal)
    people = office.get("/api/floor-issues/recipients?group=TEACHING").json()["people"]
    assert [p["id"] for p in people] == [str(teacher.user.id)]
    res = office.post(f"/api/floor-issues/{iid}/forward", {"to": str(teacher.user.id), "note": "Please check"}, format="json")
    assert res.json()["issue"]["assigned_to_name"] == "Asha Rao"
    res = client_for(teacher.user).put(f"/api/floor-issues/{iid}", {"status": "RESOLVED"}, format="json")
    issue = res.json()["issue"]
    assert issue["status"] == "RESOLVED" and [h["action"] for h in issue["history"]] == ["REPORTED", "FORWARDED", "RESOLVED"]
    assert stu.get("/api/floor-issues").json()["issues"][0]["status"] == "RESOLVED"


# ---------- fee ----------

@pytest.mark.django_db
def test_fee_heads_apply_by_standard_and_residence(principal, school_class, students):
    school_class.standard = "11"
    school_class.save()
    c = client_for(principal)
    assert c.post("/api/fee/heads", {"standard": "11", "name": "Tuition", "amount": "50000"}, format="json").status_code == 201
    hostel_head = c.post("/api/fee/heads", {"standard": "11", "name": "Hostel", "amount": 30000, "residents_only": True}, format="json").json()["head"]
    c.post("/api/fee/heads", {"standard": "12", "name": "Other", "amount": 1}, format="json")
    sp = students[0]
    summary = c.get(f"/api/fee/students/{sp.id}").json()["summary"]
    assert summary["total"] == 50000 and [h["name"] for h in summary["heads"]] == ["Tuition"]
    res = c.post("/api/fee/payments", {"student_id": str(sp.id), "amount": 20000, "mode": "UPI"}, format="json")
    assert res.status_code == 201
    assert res.json()["summary"]["due"] == 30000
    # The student sees their own fee and receipts, not anyone else's.
    me = client_for(sp.user)
    assert me.get("/api/fee/me").json()["summary"]["paid"] == 20000
    assert me.get(f"/api/fee/students/{students[1].id}").status_code == 403
    # A head with payments cannot be deleted; one without can.
    head_id = summary["heads"][0]["id"]
    c.post("/api/fee/payments", {"student_id": str(sp.id), "amount": 100, "head_id": head_id}, format="json")
    assert c.delete(f"/api/fee/heads/{head_id}").status_code == 409
    assert c.delete(f"/api/fee/heads/{hostel_head['id']}").status_code == 204
    rows = c.get(f"/api/fee/students?section_id={school_class.id}").json()["students"]
    assert rows[0]["student_id"] == str(sp.id) and rows[0]["paid"] == 20100


@pytest.mark.django_db
def test_fee_validation_and_access(principal, teacher):
    c = client_for(principal)
    assert c.post("/api/fee/heads", {"standard": "9", "name": "x", "amount": 1}, format="json").status_code == 400
    assert c.post("/api/fee/heads", {"standard": "11", "name": "x", "amount": -5}, format="json").status_code == 400
    assert client_for(teacher.user).get("/api/fee/heads").status_code == 403


@pytest.mark.django_db
def test_new_roles_exist_and_me_has_staff_id(teacher):
    res = client_for(teacher.user).get("/api/auth/me")
    assert res.json()["staff_id"] == str(teacher.id) and res.json()["student_id"] is None
    assert {"WARDEN", "HEAD_WARDEN", "EXAM_DEPARTMENT", "FLOOR_ATTENDER", "GATE_STAFF"} <= set(Role.values)
    assert CalendarEvent.objects.count() == 0 and Campus.objects.count() == 0


def test_room_benches_columns_and_damaged(principal, warden):
    c = client_for(principal)
    made = c.post("/api/blueprint/campuses", college([{"name": "101", "floor": 0, "benches": 15, "per_bench": 3}]), format="json").json()["campus"]
    room = made["rooms"][0]
    assert room["columns"] == 3 and room["damaged"] == []
    r = c.put(f"/api/blueprint/rooms/{room['id']}", {"rows": 4, "columns": 5, "per_bench": 2, "damaged": [3, 7]}, format="json")
    assert r.status_code == 200
    saved = r.json()["campus"]["rooms"][0]
    assert (saved["benches"], saved["columns"], saved["per_bench"], saved["damaged"]) == (20, 5, 2, [3, 7])
    assert Room.objects.get(pk=room["id"]).capacity == (20 - 2) * 2
    # a bench outside the room, too many benches and a role that cannot edit colleges are refused
    assert c.put(f"/api/blueprint/rooms/{room['id']}", {"rows": 2, "columns": 2, "per_bench": 3, "damaged": [9]}, format="json").status_code == 400
    assert c.put(f"/api/blueprint/rooms/{room['id']}", {"rows": 20, "columns": 10, "per_bench": 3, "damaged": []}, format="json").status_code == 400
    assert client_for(warden).put(f"/api/blueprint/rooms/{room['id']}", {"rows": 1, "columns": 1, "per_bench": 1}, format="json").status_code == 403
    # saving the campus form again keeps the columns and the damaged benches that still exist
    again = c.put(f"/api/blueprint/campuses/{made['id']}", college([{"id": room["id"], "name": "101", "floor": 0, "benches": 10, "per_bench": 2}]), format="json").json()["campus"]["rooms"][0]
    assert again["columns"] == 5 and again["damaged"] == [3, 7]


def test_college_rooms_can_be_added_without_benches(principal):
    c = client_for(principal)
    made = c.post("/api/blueprint/campuses", college([{"name": "301", "floor": 0}]), format="json")
    assert made.status_code == 201, made.content
    room = made.json()["campus"]["rooms"][0]
    assert room["benches"] == 0 and room["per_bench"] == 0
    c.put(f"/api/blueprint/rooms/{room['id']}", {"rows": 3, "columns": 3, "per_bench": 3, "damaged": []}, format="json")
    # editing the campus again without benches keeps the ones set on the room page
    again = c.put(f"/api/blueprint/campuses/{made.json()['campus']['id']}", college([{"id": room["id"], "name": "301", "floor": 0}]), format="json").json()["campus"]["rooms"][0]
    assert again["benches"] == 9 and again["per_bench"] == 3


@pytest.mark.django_db
def test_a_parent_asks_for_an_outpass_for_their_own_hostel_child_and_the_pickup_needs_photo_and_otp(settings, warden, head_warden, school_class):
    from apps.campus.models import Notification

    settings.DEBUG, settings.OTP_API_KEY = True, ""  # the stand-in code, no OTP service in tests

    mine, other = resident("mine", school_class, 1), resident("other", school_class, 2)
    parent = make_user("mum", Role.PARENT)
    mine.parent_user = parent
    mine.parent_phone = "9800000001"
    mine.save()
    p = client_for(parent)
    ask = {"id": "", "studentId": str(mine.id), "reason": "Family function", "outAt": "2026-12-26T10:00", "returnBy": "2026-12-27T18:00"}
    assert p.put("/api/gate-pass/outpasses", {"outpasses": [{**ask, "studentId": str(other.id)}]}, format="json").status_code == 403
    res = p.put("/api/gate-pass/outpasses", {"outpasses": [ask]}, format="json")
    assert res.status_code == 200, res.content
    made = res.json()["outpasses"][0]
    assert made["status"] == "Pending" and made["byParent"] and made["destination"] == ""
    assert Notification.objects.filter(user=head_warden, title__startswith="Outpass request").count() == 1
    # a parent sees only their own child's passes
    assert len(client_for(make_user("dad", Role.PARENT)).get("/api/gate-pass/outpasses").json()["outpasses"]) == 0
    # nothing can be picked up before the head warden approves
    w = client_for(warden)
    assert w.post(f"/api/gate-pass/outpasses/{made['id']}/otp").status_code == 409
    made["status"] = "Approved"
    client_for(head_warden).put("/api/gate-pass/outpasses", {"outpasses": [made]}, format="json")
    assert Notification.objects.filter(user=parent, title__startswith="Outpass approved").count() == 1
    # the warden sends the OTP from the hub; the parent says it; the photo is needed too
    sent = w.post(f"/api/gate-pass/outpasses/{made['id']}/otp")
    assert sent.status_code == 200, sent.content
    code = sent.json()["devCode"]
    assert w.post(f"/api/gate-pass/outpasses/{made['id']}/release", {"code": code, "photo": ""}, format="json").status_code == 400
    assert w.post(f"/api/gate-pass/outpasses/{made['id']}/release", {"code": "000000", "photo": "x"}, format="json").status_code == 400
    done = w.post(f"/api/gate-pass/outpasses/{made['id']}/release", {"code": code, "photo": "data:image/jpeg;base64,xx"}, format="json")
    assert done.status_code == 200 and done.json()["outpass"]["released"] and done.json()["outpass"]["otpVerified"]
    assert w.post(f"/api/gate-pass/outpasses/{made['id']}/otp").status_code == 409  # already left


@pytest.mark.django_db
def test_only_the_head_warden_links_a_parent_account_to_a_student(head_warden, warden, school_class):
    sp = resident("kid", school_class, 1)
    make_user("mum2", Role.PARENT)
    assert client_for(warden).post(f"/api/hostel/students/{sp.id}/parent", {"username": "mum2"}, format="json").status_code == 403
    assert client_for(head_warden).post(f"/api/hostel/students/{sp.id}/parent", {"username": "nobody"}, format="json").status_code == 400
    assert client_for(head_warden).post(f"/api/hostel/students/{sp.id}/parent", {"username": "mum2"}, format="json").json()["parent"] == "mum2"


@pytest.mark.django_db
def test_sending_the_pickup_otp_makes_the_parent_login_from_the_phone_number_if_there_is_none(settings, head_warden, warden, school_class):
    from apps.accounts.models import User

    settings.DEBUG, settings.OTP_API_KEY = True, ""
    sp = resident("kid3", school_class, 3)
    sp.parent_phone = "98450 12345"
    sp.save()
    made = client_for(head_warden).put("/api/gate-pass/outpasses", {"outpasses": [outpass(sp)]}, format="json").json()["outpasses"][0]
    made["status"] = "Approved"
    client_for(head_warden).put("/api/gate-pass/outpasses", {"outpasses": [made]}, format="json")
    assert client_for(warden).post(f"/api/gate-pass/outpasses/{made['id']}/otp").status_code == 200
    sp.refresh_from_db()
    assert sp.parent_user.username == "9845012345" and User.objects.get(username="9845012345").role == "PARENT"


@pytest.mark.django_db
def test_a_parent_reads_only_their_childs_attendance_and_results_and_a_cancelled_pickup_code_is_refused(settings, head_warden, warden, school_class):
    settings.DEBUG, settings.OTP_API_KEY = True, ""
    mine, other = resident("kid4", school_class, 4), resident("kid5", school_class, 5)
    parent = make_user("mum4", Role.PARENT)
    mine.parent_user = parent
    mine.save()
    p = client_for(parent)
    assert p.get(f"/api/attendance/student/{mine.id}/calendar?month=2026-12").status_code == 200
    assert p.get(f"/api/attendance/student/{other.id}/calendar?month=2026-12").status_code == 403
    assert p.get(f"/api/online-tests/student/{mine.id}/analysis/").status_code == 200
    assert p.get(f"/api/online-tests/student/{other.id}/analysis/").status_code == 403
    made = client_for(head_warden).put("/api/gate-pass/outpasses", {"outpasses": [outpass(mine)]}, format="json").json()["outpasses"][0]
    made["status"] = "Approved"
    client_for(head_warden).put("/api/gate-pass/outpasses", {"outpasses": [made]}, format="json")
    w = client_for(warden)
    sent = w.post(f"/api/gate-pass/outpasses/{made['id']}/otp").json()
    assert sent["expiresIn"] == 600
    assert w.post(f"/api/gate-pass/outpasses/{made['id']}/otp/cancel").json()["cancelled"] is True
    res = w.post(f"/api/gate-pass/outpasses/{made['id']}/release", {"code": sent["devCode"], "photo": "x"}, format="json")
    assert res.status_code == 400  # the cancelled code is not accepted
