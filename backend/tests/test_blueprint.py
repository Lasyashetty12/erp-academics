"""Blueprint API: college and hostel campuses with their rooms, benches and beds."""
from __future__ import annotations

import pytest

from apps.campus.models import HostelBed, HostelRoom
from apps.core.models import Branch, Campus, Room
from tests.conftest import make_user

URL = "/api/blueprint/campuses"
pytestmark = pytest.mark.django_db


def college(**extra):
    return {
        "kind": "COLLEGE", "name": "Main College", "landmark": "Near gate", "in_charge": "Ravi", "phone": "9876543210",
        "floors": 2,
        "rooms": [
            {"name": "Room 101", "floor": 0, "benches": 15, "per_bench": 3},
            {"name": "Room 102", "floor": 0, "benches": 10, "per_bench": 2},
            {"name": "Room 201", "floor": 1, "benches": 12, "per_bench": 3},
        ],
        **extra,
    }


def hostel(**extra):
    return {
        "kind": "HOSTEL", "hostel_type": "BOYS", "name": "Boys Hostel", "floors": 2,
        "rooms": [{"name": "Room 1", "floor": 0, "beds": 3}, {"name": "Room 2", "floor": 1, "beds": 2}],
        **extra,
    }


def create(client, body):
    res = client.post(URL, body, format="json")
    assert res.status_code == 201, res.content
    return res.json()["campus"]


def test_college_rooms_are_real_classrooms_with_benches(campus, api):
    admin = api(campus.admin)
    made = create(admin, college())
    assert [(r["name"], r["floor"], r["benches"], r["per_bench"]) for r in made["rooms"]] == [
        ("Room 101", 0, 15, 3), ("Room 102", 0, 10, 2), ("Room 201", 1, 12, 3),
    ]
    room = Room.objects.get(id=made["rooms"][1]["id"])
    assert (room.campus, room.capacity, room.exam_config.seats_per_bench) == ("Main College", 20, 2)

    # Rename one, take one out, add one: the kept room stays the same record.
    keep = {**made["rooms"][0], "name": "Physics Lab", "benches": 5}
    res = admin.put(f"{URL}/{made['id']}", college(rooms=[keep, {"name": "New", "floor": 1, "benches": 8, "per_bench": 1}]), format="json")
    assert res.status_code == 200, res.content
    assert {r["name"] for r in res.json()["campus"]["rooms"]} == {"Physics Lab", "New"}
    assert Room.objects.get(id=keep["id"]).capacity == 15
    assert not Room.objects.filter(id=room.id).exists()

    assert admin.delete(f"{URL}/{made['id']}").status_code == 200
    assert not Room.objects.filter(id=keep["id"]).exists()
    assert Room.objects.filter(id=campus.rooms[0].id).exists()  # rooms outside Blueprint are untouched


def test_classroom_in_use_cannot_be_removed(campus, api):
    admin = api(campus.admin)
    made = create(admin, college())
    campus.sec_b.room_id = made["rooms"][0]["id"]
    campus.sec_b.save()
    assert admin.put(f"{URL}/{made['id']}", college(name="Renamed", rooms=made["rooms"][1:]), format="json").status_code == 409
    assert admin.delete(f"{URL}/{made['id']}").status_code == 409
    # Nothing was half saved.
    assert Campus.objects.get(id=made["id"]).name == "Main College" and Room.objects.filter(campus="Main College").count() == 3


def test_hostel_rooms_get_beds_and_keep_their_students(campus, api):
    admin = api(campus.admin)
    made = create(admin, hostel())
    first, second = made["rooms"]
    assert HostelRoom.objects.get(id=first["id"]).beds.count() == 3
    hierarchy = admin.get("/api/hostel/hierarchy").json()
    assert len(hierarchy["beds"]) == 5 and hierarchy["hostels"][0]["name"] == "Boys Hostel"

    for student, bed in zip(campus.students[:2], HostelBed.objects.filter(room_id=first["id"]).order_by("bed_number")):
        assert admin.post(f"/api/hostel/beds/{bed.id}/allocate", {"student_id": student.id}, format="json").status_code == 200

    def put(beds, rooms=None):
        return admin.put(f"{URL}/{made['id']}", hostel(rooms=rooms or [{**first, "beds": beds}, second]), format="json")

    assert put(1).status_code == 409  # two students cannot share one bed
    assert put(3, [second]).status_code == 409
    assert admin.delete(f"{URL}/{made['id']}").status_code == 409
    assert put(2).status_code == 200
    assert HostelBed.objects.filter(room_id=first["id"], student__isnull=False).count() == 2
    grown = put(5).json()["campus"]["rooms"][0]
    assert grown["beds"] == 5 and grown["occupied"] == 2
    assert sorted(HostelBed.objects.filter(room_id=first["id"]).values_list("bed_number", flat=True)) == [f"Bed {n}" for n in range(1, 6)]


@pytest.mark.parametrize("body", [
    college(name=" "), college(floors=0), college(rooms=[]), college(kind="OTHER"),
    college(rooms=[{"name": "A", "floor": 0, "benches": 1, "per_bench": 1}, {"name": "a", "floor": 1, "benches": 1, "per_bench": 1}]),
    college(rooms=[{"name": "A", "floor": 5, "benches": 1, "per_bench": 1}]),
    college(rooms=[{"name": "A", "floor": 0, "benches": 0, "per_bench": 1}]),
    college(rooms=[{"name": "A", "floor": 0, "benches": 5, "per_bench": 4}]),
    hostel(hostel_type=None), hostel(rooms=[{"name": "A", "floor": 0, "beds": "x"}]),
])
def test_bad_input_is_refused(campus, api, body):
    assert api(campus.admin).post(URL, body, format="json").status_code == 400
    assert not Campus.objects.exists()


def test_permissions_and_branch_isolation(campus, api):
    admin = api(campus.admin)
    made = create(admin, college())
    assert admin.post(URL, college(name="main college"), format="json").status_code == 409

    assert api(campus.students[0].user).get(URL).status_code == 403
    teacher = api(campus.teachers[0].user)
    assert len(teacher.get(URL).json()["campuses"]) == 1
    assert teacher.post(URL, college(name="X"), format="json").status_code == 403

    warden = api(make_user("warden", "WARDEN", campus.branch))
    assert warden.post(URL, college(name="X"), format="json").status_code == 403
    assert warden.post(URL, hostel(), format="json").status_code == 201

    other = Branch.objects.create(id="b2", name="Other", code="O", city="", address="", phone="", email="", principal_name="")
    outsider = api(make_user("p2", "PRINCIPAL", other))
    assert outsider.get(f"{URL}?branch_id={campus.branch.id}").json()["campuses"] == []
    assert outsider.delete(f"{URL}/{made['id']}").status_code == 404
