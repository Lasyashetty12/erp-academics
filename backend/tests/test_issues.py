"""Reported issues: raising, seeing, forwarding and solving them."""
from __future__ import annotations

from io import BytesIO

import pytest
from django.core.files.uploadedfile import SimpleUploadedFile
from django.core.management import call_command
from PIL import Image

from apps.academics.models import FloorIssue
from apps.campus.models import Grievance, Hostel, HostelBed, HostelBlock, HostelMaintenanceRequest, HostelRoom
from apps.core.models import Branch, Notification
from tests.conftest import make_user

URL = "/api/floor-issues"
pytestmark = pytest.mark.django_db


@pytest.fixture(autouse=True)
def media(settings, tmp_path):
    settings.MEDIA_ROOT = tmp_path


def photo():
    out = BytesIO()
    Image.new("RGB", (20, 20), "red").save(out, "PNG")
    return SimpleUploadedFile("fan.png", out.getvalue(), content_type="image/png")


def report(client, **extra):
    res = client.post(URL, {"title": "Fan broken", "description": "It does not turn.", **extra}, format="multipart")
    assert res.status_code == 201, res.content
    return res.json()["issue"]


def listed(client):
    return [i["id"] for i in client.get(URL).json()["issues"]]


def test_everyone_can_report_and_the_admin_sees_who_it_is_from(campus, api):
    warden = make_user("warden", "WARDEN", campus.branch)
    reporters = {
        "STUDENT": campus.students[0].user, "PARENT": campus.parent, "TEACHING": campus.teachers[0].user,
        "NON_TEACHING": campus.floor, "HOSTEL": warden, "EXAM": campus.exam_dept,
    }
    for user in reporters.values():
        report(api(user))
    issues = {i["reporter_group"]: i for i in api(campus.admin).get(URL).json()["issues"]}
    assert issues.keys() == reporters.keys()
    assert issues["STUDENT"]["reporter_detail"] == "2 PU - A" and issues["STUDENT"]["reporter_name"] == campus.students[0].user.name
    assert issues["PARENT"]["reporter_detail"] == "Parent of Student 0"
    assert issues["TEACHING"]["reporter_detail"] == "Teacher, Physics"
    assert Notification.objects.filter(user=campus.admin, link_tab="floor-issues").count() == 6


def test_photo_is_saved_and_checked(campus, api):
    student = api(campus.students[0].user)
    assert report(student, photo=photo())["photo_url"].endswith(".png")
    bad = SimpleUploadedFile("x.png", b"not a picture", content_type="image/png")
    assert student.post(URL, {"title": "a", "description": "b", "photo": bad}, format="multipart").status_code == 400
    assert student.post(URL, {"title": "", "description": "b"}, format="json").status_code == 400
    assert student.post(URL, {"title": "a", "description": " "}, format="json").status_code == 400


def test_only_own_or_forwarded_issues_are_visible(campus, api):
    issue = report(api(campus.students[0].user))
    other, teacher = api(campus.students[1].user), api(campus.teachers[0].user)
    for client in (other, teacher):
        assert listed(client) == []
        assert client.get(f"{URL}/{issue['id']}").status_code == 404
    assert listed(api(campus.students[0].user)) == [issue["id"]]

    branch = Branch.objects.create(id="b2", name="Other", code="O", city="", address="", phone="", email="", principal_name="")
    outsider = api(make_user("p2", "PRINCIPAL", branch))
    assert outsider.get(f"{URL}?branch_id={campus.branch.id}").json()["issues"] == []
    assert outsider.put(f"{URL}/{issue['id']}", {"status": "RESOLVED"}, format="json").status_code == 404


def test_forward_then_solve(campus, api):
    reporter, helper = campus.students[0].user, campus.floor
    admin, issue = api(campus.admin), report(api(reporter))
    url = f"{URL}/{issue['id']}"
    res = admin.post(f"{url}/forward", {"to": helper.id, "note": "Please check today"}, format="json")
    assert res.status_code == 200 and res.json()["issue"]["assigned_to_name"] == helper.name
    assert admin.post(f"{url}/forward", {"to": helper.id}, format="json").status_code == 409
    assert admin.post(f"{url}/forward", {"to": "nobody"}, format="json").status_code == 400
    assert Notification.objects.filter(user=helper, title="Issue forwarded to you").count() == 1

    # The reporter can follow it but not change it; the person it was forwarded to can.
    assert api(reporter).put(url, {"status": "RESOLVED"}, format="json").status_code == 403
    assert api(reporter).post(f"{url}/forward", {"to": helper.id}, format="json").status_code == 403
    assert api(helper).post(f"{url}/forward", {"to": campus.hod.id}, format="json").status_code == 403
    assert api(helper).put(url, {"status": "DONE"}, format="json").status_code == 400
    done = api(helper).put(url, {"status": "RESOLVED"}, format="json").json()["issue"]
    assert done["status"] == "RESOLVED" and done["resolved_at"]
    assert [h["action"] for h in done["history"]] == ["REPORTED", "FORWARDED", "RESOLVED"]
    assert done["history"][1]["note"] == "Please check today"
    assert Notification.objects.filter(user=reporter, title="Update on your issue").count() == 1

    assert admin.post(f"{url}/forward", {"to": campus.hod.id}, format="json").status_code == 409
    assert admin.put(url, {"status": "OPEN"}, format="json").json()["issue"]["resolved_at"] is None


def test_admin_chooses_who_gets_the_issue(campus, api):
    admin = api(campus.admin)
    people = admin.get(f"{URL}/recipients?group=TEACHING").json()["people"]
    assert {p["name"] for p in people} == {"Hod", "Teacher0", "Teacher1", "Teacher2"}
    assert [p["name"] for p in admin.get(f"{URL}/recipients?search=teacher1").json()["people"]] == ["Teacher1"]
    assert api(campus.students[0].user).get(f"{URL}/recipients").status_code == 403

    issue = report(admin, assigned_to=campus.hod.id)
    assert issue["assigned_to_name"] == "Hod" and issue["is_mine"]
    assert listed(api(campus.hod)) == [issue["id"]]
    refused = api(campus.students[0].user).post(URL, {"title": "a", "description": "b", "assigned_to": campus.hod.id}, format="json")
    assert refused.status_code == 403


def test_hostel_complaints_and_repairs_show_up_and_stay_in_step(campus, api):
    sp = campus.students[0]
    block = HostelBlock.objects.create(hostel=Hostel.objects.create(branch=campus.branch, name="H", type="BOYS"), name="A")
    room = HostelRoom.objects.create(block=block, room_number="101", floor=0)
    HostelBed.objects.create(room=room, bed_number="Bed 1", student=sp)
    sp.residence_status = "RESIDENT"
    sp.save()
    student, admin = api(sp.user), api(campus.admin)
    assert student.post("/api/grievances", {"subject": "Food", "description": "Cold dinner"}, format="json").status_code == 201
    assert student.post("/api/hostel/maintenance", {"category": "PLUMBING", "description": "Tap leaks"}, format="json").status_code == 201
    issues = {i["title"]: i for i in admin.get(URL).json()["issues"]}
    assert issues.keys() == {"Food", "Plumbing in hostel room"}
    assert issues["Food"]["reporter_detail"] == "2 PU - A, hostel resident"

    for issue in issues.values():
        assert admin.put(f"{URL}/{issue['id']}", {"status": "RESOLVED"}, format="json").status_code == 200
    assert Grievance.objects.get().status == HostelMaintenanceRequest.objects.get().status == "RESOLVED"

    # And the other way round, from the hostel endpoints.
    warden = api(make_user("warden", "WARDEN", campus.branch))
    warden.put(f"/api/grievances/{Grievance.objects.get().id}/respond", {"status": "IN_PROGRESS"}, format="json")
    warden.put(f"/api/hostel/maintenance/{HostelMaintenanceRequest.objects.get().id}", {"status": "OPEN"}, format="json")
    assert FloorIssue.objects.get(title="Food").status == "IN_PROGRESS"
    assert FloorIssue.objects.get(title="Plumbing in hostel room").status == "OPEN"


def test_sample_issues_can_be_added_and_removed(campus, api):
    real = report(api(campus.students[0].user))
    call_command("seed_demo_issues")
    call_command("seed_demo_issues")
    issues = api(campus.admin).get(URL).json()["issues"]
    assert len(issues) == 10
    assert {i["reporter_group"] for i in issues if i["is_demo"]} == {"STUDENT", "PARENT", "TEACHING", "NON_TEACHING", "HOSTEL", "EXAM"}
    call_command("seed_demo_issues", "--clear")
    assert listed(api(campus.admin)) == [real["id"]]
