"""Blueprint: college and hostel campuses with their floors, rooms, benches and beds (/api/blueprint/*)."""
from __future__ import annotations

from django.db import transaction
from drf_spectacular.utils import extend_schema
from rest_framework import serializers, status
from rest_framework.permissions import IsAuthenticated
from rest_framework.response import Response
from rest_framework.views import APIView

from apps.academics.models import LectureSession, Section, TimetableDraftEntry, TimetableEntry
from apps.attendance.models import HostelAttendance
from apps.campus.models import Hostel, HostelBed, HostelBlock, HostelMaintenanceRequest, HostelRoom
from apps.common.audit import log_audit
from apps.common.permissions import ALL_ROLES, branch_for, make_role_permission
from apps.core.models import Branch, Campus, Room
from apps.exams.models import ExamInvigilatorAssignment, ExamRoomAllocation, ExamRoomConfig, ExamStudentAllocation

IsStaff = make_role_permission(*(r for r in ALL_ROLES if r not in ("STUDENT", "PARENT")))

MAX_FLOORS = 12
MAX_ROOMS_PER_FLOOR = 100
MAX_BENCHES = 80
MAX_PER_BENCH = 3  # exam seating places at most left, middle and right
MAX_BEDS = 8


class BlueprintError(Exception):
    """A problem to show the user. Raising it inside the transaction undoes everything saved so far."""

    def __init__(self, message: str, code: int = status.HTTP_400_BAD_REQUEST):
        super().__init__(message)
        self.message, self.code = message, code


def _can_edit(user, kind: str) -> bool:
    if user.role in ("ADMIN", "PRINCIPAL"):
        return True
    return kind == Campus.Kind.HOSTEL and user.role in ("WARDEN", "HEAD_WARDEN")


def _whole(value, label: str, low: int, high: int) -> int:
    if isinstance(value, bool) or not isinstance(value, (int, str)):
        raise BlueprintError(f"{label} must be a whole number.")
    try:
        number = int(value)
    except ValueError:
        raise BlueprintError(f"{label} must be a whole number.") from None
    if not low <= number <= high:
        raise BlueprintError(f"{label} must be between {low} and {high}.")
    return number


def _text(data, key: str, limit: int) -> str:
    return str(data.get(key) or "").strip()[:limit]


def _clean(data, kind: str) -> dict:
    """Validate the whole form: details, floors and every room."""
    name = str(data.get("name") or "").strip()
    if not name or len(name) > 80:
        raise BlueprintError("Enter a campus name of up to 80 characters.")
    hostel_type = data.get("hostel_type")
    if kind == Campus.Kind.HOSTEL and hostel_type not in Hostel.HostelType.values:
        raise BlueprintError("Choose whether this is a boys or girls hostel.")
    floors = _whole(data.get("floors"), "Total floors", 1, MAX_FLOORS)

    raw_rooms = data.get("rooms")
    if not isinstance(raw_rooms, list) or not raw_rooms:
        raise BlueprintError("Add at least one room.")
    rooms, names, per_floor = [], set(), {}
    for raw in raw_rooms:
        if not isinstance(raw, dict):
            raise BlueprintError("Each room must have a name, a floor and a capacity.")
        room_name = str(raw.get("name") or "").strip()
        if not room_name or len(room_name) > 64:
            raise BlueprintError("Every room needs a name of up to 64 characters.")
        if room_name.lower() in names:
            raise BlueprintError(f"Two rooms are named {room_name}. Give each room its own name.")
        names.add(room_name.lower())
        floor = _whole(raw.get("floor"), f"Floor of {room_name}", 0, floors - 1)
        per_floor[floor] = per_floor.get(floor, 0) + 1
        if per_floor[floor] > MAX_ROOMS_PER_FLOOR:
            raise BlueprintError(f"A floor can have up to {MAX_ROOMS_PER_FLOOR} rooms.")
        room = {"id": raw.get("id") or None, "name": room_name, "floor": floor}
        if kind == Campus.Kind.HOSTEL:
            room["beds"] = _whole(raw.get("beds"), f"Beds in {room_name}", 1, MAX_BEDS)
        else:
            room["benches"] = _whole(raw.get("benches"), f"Benches in {room_name}", 1, MAX_BENCHES)
            room["per_bench"] = _whole(raw.get("per_bench"), f"Students per bench in {room_name}", 1, MAX_PER_BENCH)
        rooms.append(room)
    ids = [r["id"] for r in rooms if r["id"]]
    if len(ids) != len(set(ids)):
        raise BlueprintError("The same room was sent twice.")
    return {
        "details": {
            "name": name,
            "landmark": _text(data, "landmark", 255),
            "in_charge": _text(data, "in_charge", 128),
            "phone": _text(data, "phone", 16),
            "floors": floors,
        },
        "hostel_type": hostel_type,
        "rooms": rooms,
    }


def _refuse_if_classrooms_in_use(room_ids) -> None:
    for model, use in (
        (Section, "assigned to a class"),
        (TimetableEntry, "used in the timetable"),
        (TimetableDraftEntry, "used in a draft timetable"),
        (LectureSession, "used by recorded lectures"),
        (ExamRoomAllocation, "used by an exam"),
        (ExamStudentAllocation, "used by an exam"),
        (ExamInvigilatorAssignment, "used by an exam"),
    ):
        row = model.objects.select_related("room").filter(room_id__in=room_ids).first()
        if row:
            raise BlueprintError(f"Room {row.room.room_number} is {use}, so it cannot be removed.", status.HTTP_409_CONFLICT)


def _refuse_if_hostel_rooms_in_use(room_ids) -> None:
    for rows, use in (
        (HostelBed.objects.filter(student__isnull=False), "has students staying in it"),
        (HostelAttendance.objects.all(), "has attendance records"),
        (HostelMaintenanceRequest.objects.all(), "has maintenance requests"),
    ):
        row = rows.select_related("room").filter(room_id__in=room_ids).first()
        if row:
            raise BlueprintError(f"Room {row.room.room_number} {use}, so it cannot be removed.", status.HTTP_409_CONFLICT)


def _match_rooms(existing: dict, wanted: list[dict]) -> list[str]:
    """Check the sent ids belong to this campus; return the ids of rooms that were taken out."""
    sent = {r["id"] for r in wanted if r["id"]}
    if sent - existing.keys():
        raise BlueprintError("This campus was changed by someone else. Open it again and retry.", status.HTTP_409_CONFLICT)
    return [room_id for room_id in existing if room_id not in sent]


def _save_classrooms(campus: Campus, wanted: list[dict]) -> None:
    existing = {r.id: r for r in campus.rooms.all()}
    removed = _match_rooms(existing, wanted)
    _refuse_if_classrooms_in_use(removed)
    Room.objects.filter(id__in=removed).delete()
    for item in wanted:
        room = existing.get(item["id"]) or Room(branch_id=campus.branch_id, blueprint=campus)
        room.room_number, room.floor = item["name"], item["floor"]
        room.building = room.campus = campus.name
        room.capacity = item["benches"] * item["per_bench"]
        room.save()
        ExamRoomConfig.objects.update_or_create(
            room=room, defaults={"benches": item["benches"], "seats_per_bench": item["per_bench"]}
        )


def _resize_beds(room: HostelRoom, size: int) -> None:
    beds = list(room.beds.all())
    if len(beds) > size:
        extra = len(beds) - size
        vacant = sorted((b for b in beds if not b.student_id), key=lambda b: (len(b.bed_number), b.bed_number), reverse=True)
        if len(vacant) < extra:
            raise BlueprintError(
                f"Room {room.room_number} has {len(beds) - len(vacant)} students, so it cannot have only {size} beds.",
                status.HTTP_409_CONFLICT,
            )
        HostelBed.objects.filter(id__in=[b.id for b in vacant[:extra]]).delete()
        return
    used = {b.bed_number for b in beds}
    free = (f"Bed {n}" for n in range(1, size + len(beds) + 1) if f"Bed {n}" not in used)
    HostelBed.objects.bulk_create([HostelBed(room=room, bed_number=next(free)) for _ in range(size - len(beds))])


def _save_hostel_rooms(campus: Campus, hostel_type: str, wanted: list[dict]) -> None:
    hostel, _ = Hostel.objects.update_or_create(
        blueprint=campus, defaults={"branch_id": campus.branch_id, "name": campus.name, "type": hostel_type}
    )
    block = hostel.blocks.first() or HostelBlock(hostel=hostel)
    block.name = campus.name
    block.save()
    existing = {r.id: r for r in HostelRoom.objects.filter(block__hostel=hostel)}
    removed = _match_rooms(existing, wanted)
    _refuse_if_hostel_rooms_in_use(removed)
    HostelRoom.objects.filter(id__in=removed).delete()
    for item in wanted:
        room = existing.get(item["id"]) or HostelRoom(block=block)
        room.room_number, room.floor, room.capacity = item["name"], item["floor"], item["beds"]
        room.save()
        _resize_beds(room, item["beds"])


def _save(campus: Campus, data: dict) -> None:
    for field, value in data["details"].items():
        setattr(campus, field, value)
    twin = Campus.objects.filter(branch_id=campus.branch_id, kind=campus.kind, name__iexact=campus.name).exclude(id=campus.id)
    if twin.exists():
        raise BlueprintError(f"{campus.name} has already been added.", status.HTTP_409_CONFLICT)
    campus.save()
    if campus.kind == Campus.Kind.HOSTEL:
        _save_hostel_rooms(campus, data["hostel_type"], data["rooms"])
    else:
        _save_classrooms(campus, data["rooms"])


def _serialize(campuses) -> list[dict]:
    campuses = campuses.select_related("hostel").prefetch_related("rooms__exam_config", "hostel__blocks__rooms__beds")
    result = []
    for c in campuses:
        hostel = getattr(c, "hostel", None)
        if c.kind == Campus.Kind.HOSTEL:
            rooms = [
                {
                    "id": r.id, "name": r.room_number, "floor": r.floor, "beds": r.capacity,
                    "occupied": sum(1 for b in r.beds.all() if b.student_id),
                }
                for block in (hostel.blocks.all() if hostel else [])
                for r in block.rooms.all()
            ]
        else:
            rooms = []
            for r in c.rooms.all():
                config = getattr(r, "exam_config", None)
                rooms.append({
                    "id": r.id, "name": r.room_number, "floor": r.floor,
                    "benches": config.benches if config else 0, "per_bench": config.seats_per_bench if config else 0,
                })
        # Room 2 before Room 10.
        rooms.sort(key=lambda r: (r["floor"], len(r["name"]), r["name"].lower()))
        result.append({
            "id": c.id, "branch_id": c.branch_id, "kind": c.kind, "name": c.name, "landmark": c.landmark,
            "in_charge": c.in_charge, "phone": c.phone, "hostel_type": hostel.type if hostel else None,
            # Rooms can also be added from the Hostel screen, possibly on a higher floor.
            "floors": max([c.floors, *(r["floor"] + 1 for r in rooms)]),
            "rooms": rooms,
        })
    return result


def _error(exc: BlueprintError) -> Response:
    return Response({"error": exc.message}, status=exc.code)


class BlueprintCampusListCreateView(APIView):
    permission_classes = (IsAuthenticated, IsStaff)

    @extend_schema(responses={"200": serializers.DictField()}, tags=["blueprint"])
    def get(self, request):
        branch_id = branch_for(request.user, request.query_params.get("branch_id"))
        return Response({"campuses": _serialize(Campus.objects.filter(branch_id=branch_id))})

    @extend_schema(responses={"201": serializers.DictField()}, tags=["blueprint"])
    def post(self, request):
        data = request.data or {}
        kind = data.get("kind")
        try:
            if kind not in Campus.Kind.values:
                raise BlueprintError("Choose whether this campus is a college or a hostel.")
            if not _can_edit(request.user, kind):
                raise BlueprintError("You are not allowed to add this campus.", status.HTTP_403_FORBIDDEN)
            branch_id = branch_for(request.user, data.get("branch_id"))
            if not Branch.objects.filter(id=branch_id).exists():
                raise BlueprintError("Branch not found.", status.HTTP_404_NOT_FOUND)
            cleaned = _clean(data, kind)
            campus = Campus(branch_id=branch_id, kind=kind)
            with transaction.atomic():
                _save(campus, cleaned)
        except BlueprintError as exc:
            return _error(exc)
        log_audit(request, "CAMPUS_CREATED", "campuses", campus.id, {"name": campus.name, "kind": kind, "rooms": len(cleaned["rooms"])})
        return Response({"campus": _serialize(Campus.objects.filter(id=campus.id))[0]}, status=status.HTTP_201_CREATED)


class BlueprintCampusDetailView(APIView):
    permission_classes = (IsAuthenticated, IsStaff)

    @staticmethod
    def _find(request, campus_id: str) -> Campus:
        campus = Campus.objects.filter(id=campus_id).first()
        if not campus or branch_for(request.user, campus.branch_id) != campus.branch_id:
            raise BlueprintError("Campus not found.", status.HTTP_404_NOT_FOUND)
        if not _can_edit(request.user, campus.kind):
            raise BlueprintError("You are not allowed to change this campus.", status.HTTP_403_FORBIDDEN)
        return campus

    @extend_schema(responses={"200": serializers.DictField()}, tags=["blueprint"])
    def put(self, request, campus_id: str):
        try:
            campus = self._find(request, campus_id)
            cleaned = _clean(request.data or {}, campus.kind)
            with transaction.atomic():
                _save(campus, cleaned)
        except BlueprintError as exc:
            return _error(exc)
        log_audit(request, "CAMPUS_UPDATED", "campuses", campus.id, {"name": campus.name, "rooms": len(cleaned["rooms"])})
        return Response({"campus": _serialize(Campus.objects.filter(id=campus.id))[0]})

    @extend_schema(responses={"200": serializers.DictField()}, tags=["blueprint"])
    def delete(self, request, campus_id: str):
        try:
            campus = self._find(request, campus_id)
            with transaction.atomic():
                _refuse_if_classrooms_in_use(campus.rooms.values_list("id", flat=True))
                _refuse_if_hostel_rooms_in_use(
                    HostelRoom.objects.filter(block__hostel__blueprint=campus).values_list("id", flat=True)
                )
                campus.delete()
        except BlueprintError as exc:
            return _error(exc)
        log_audit(request, "CAMPUS_DELETED", "campuses", campus_id, {"name": campus.name, "kind": campus.kind})
        return Response({"success": True})
