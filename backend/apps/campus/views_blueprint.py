"""Blueprint: college and hostel campuses with their floors, rooms, benches and beds (/api/blueprint/*).

The response matches client/src/academic/campuses.ts. A college campus's rooms are the shared Room rows the
Classes, Timetable and Exam screens use; editing them here changes the room everywhere.
"""

from django.db import transaction
from rest_framework import status
from rest_framework.response import Response
from rest_framework.views import APIView

from apps.academics.models import Room, SchoolClass
from apps.accounts.models import Role
from apps.timetable.models import TimetableEntry

from .common import IsStaff, error, text, whole
from .hostel import place_everyone
from .models import Campus, CampusClassroom, HostelBed, HostelRoom

MAX_FLOORS = 12
MAX_ROOMS_PER_FLOOR = 100
MAX_BENCHES = 80
MAX_PER_BENCH = 3
MAX_BEDS = 8
MAX_ROWS, MAX_COLUMNS = 20, 10
DEFAULT_COLUMNS = 3


class BlueprintError(Exception):
    def __init__(self, message, code=status.HTTP_400_BAD_REQUEST):
        super().__init__(message)
        self.message, self.code = message, code


def _can_edit(user, kind):
    if user.role in (Role.ADMIN, Role.PRINCIPAL):
        return True
    return kind == Campus.Kind.HOSTEL and user.role in (Role.WARDEN, Role.HEAD_WARDEN)


def _clean(data, kind):
    name = str(data.get("name") or "").strip()
    if not name or len(name) > 80:
        raise BlueprintError("Enter a campus name of up to 80 characters.")
    hostel_type = data.get("hostel_type")
    if kind == Campus.Kind.HOSTEL and hostel_type not in Campus.HostelType.values:
        raise BlueprintError("Choose whether this is a boys or girls hostel.")
    try:
        floors = whole(data.get("floors"), "Total floors", 1, MAX_FLOORS)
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
            floor = whole(raw.get("floor"), f"Floor of {room_name}", 0, floors - 1)
            per_floor[floor] = per_floor.get(floor, 0) + 1
            if per_floor[floor] > MAX_ROOMS_PER_FLOOR:
                raise BlueprintError(f"A floor can have up to {MAX_ROOMS_PER_FLOOR} rooms.")
            rid = raw.get("id")
            room = {"id": int(rid) if str(rid or "").isdigit() else None, "name": room_name, "floor": floor}
            if kind == Campus.Kind.HOSTEL:
                room["beds"] = whole(raw.get("beds"), f"Beds in {room_name}", 1, MAX_BEDS)
            else:
                # Benches are set on the room's own page; a room sent without them keeps what it has (new rooms start empty).
                if raw.get("benches") is not None:
                    room["benches"] = whole(raw.get("benches"), f"Benches in {room_name}", 1, MAX_BENCHES)
                    room["per_bench"] = whole(raw.get("per_bench"), f"Students per bench in {room_name}", 1, MAX_PER_BENCH)
            rooms.append(room)
    except ValueError as exc:
        raise BlueprintError(str(exc)) from None
    ids = [r["id"] for r in rooms if r["id"]]
    if len(ids) != len(set(ids)):
        raise BlueprintError("The same room was sent twice.")
    return {
        "details": {
            "name": name,
            "landmark": text(data, "landmark", 255),
            "in_charge": text(data, "in_charge", 128),
            "phone": text(data, "phone", 16),
            "floors": floors,
        },
        "hostel_type": hostel_type if kind == Campus.Kind.HOSTEL else None,
        "rooms": rooms,
    }


def _refuse_if_classrooms_in_use(rooms):
    for room in rooms:
        if SchoolClass.objects.filter(room=room).exists():
            raise BlueprintError(f"Room {room.name} is a class's own room, so it cannot be removed.", status.HTTP_409_CONFLICT)
        if TimetableEntry.objects.filter(room=room).exists():
            raise BlueprintError(f"Room {room.name} is used in the timetable, so it cannot be removed.", status.HTTP_409_CONFLICT)
        from apps.exams.models import ExamPlanRoom

        if ExamPlanRoom.objects.filter(room=room).exists():
            raise BlueprintError(f"Room {room.name} is used by an exam, so it cannot be removed.", status.HTTP_409_CONFLICT)


def _save_classrooms(campus, wanted):
    existing = {p.room_id: p for p in campus.classrooms.select_related("room")}
    sent = {r["id"] for r in wanted if r["id"]}
    if sent - existing.keys():
        raise BlueprintError("This campus was changed by someone else. Open it again and retry.", status.HTTP_409_CONFLICT)
    removed = [p.room for rid, p in existing.items() if rid not in sent]
    _refuse_if_classrooms_in_use(removed)
    for room in removed:
        room.delete()
    for item in wanted:
        place = existing.get(item["id"])
        room = place.room if place else None
        clash = Room.objects.filter(name__iexact=item["name"]).exclude(pk=room.pk if room else None).first()
        if clash:
            other = getattr(getattr(clash, "campus_place", None), "campus", None)
            where = f" in {other.name}" if other else ""
            if place is None and other is None:
                # A room made before Blueprint existed (Classes screen): put it on this campus.
                room = clash
            else:
                raise BlueprintError(f"A room named {item['name']} already exists{where}.", status.HTTP_409_CONFLICT)
        if room is None:
            room = Room(name=item["name"])
        room.name, room.floor = item["name"], item["floor"]
        benches = item.get("benches", place.benches if place else 0)
        per_bench = item.get("per_bench", place.per_bench if place else 0)
        kept = [n for n in (place.damaged if place else []) if n <= benches]
        room.capacity = (benches - len(kept)) * per_bench
        room.save()
        CampusClassroom.objects.update_or_create(
            room=room, defaults={"campus": campus, "benches": benches, "per_bench": per_bench, "damaged": kept}
        )


def _save_hostel_rooms(campus, wanted):
    existing = {r.id: r for r in campus.hostel_rooms.all()}
    sent = {r["id"] for r in wanted if r["id"]}
    if sent - existing.keys():
        raise BlueprintError("This campus was changed by someone else. Open it again and retry.", status.HTTP_409_CONFLICT)
    for rid, room in existing.items():
        if rid not in sent and room.bed_rows.filter(student__isnull=False).exists():
            raise BlueprintError(f"Room {room.name} has students staying in it, so it cannot be removed.", status.HTTP_409_CONFLICT)
    HostelRoom.objects.filter(id__in=[rid for rid in existing if rid not in sent]).delete()
    for item in wanted:
        room = existing.get(item["id"]) or HostelRoom(campus=campus)
        room.name, room.floor, room.beds = item["name"], item["floor"], item["beds"]
        room.save()
        beds = list(room.bed_rows.all())
        if len(beds) > room.beds:
            extra = beds[room.beds:]
            if any(b.student_id for b in extra):
                taken = sum(1 for b in beds if b.student_id)
                raise BlueprintError(
                    f"Room {room.name} has {taken} students, so it cannot have only {room.beds} beds.",
                    status.HTTP_409_CONFLICT,
                )
            HostelBed.objects.filter(id__in=[b.id for b in extra]).delete()
        else:
            HostelBed.objects.bulk_create([HostelBed(room=room, position=p) for p in range(len(beds), room.beds)])


def _save(campus, data):
    for field, value in data["details"].items():
        setattr(campus, field, value)
    campus.hostel_type = data["hostel_type"]
    if Campus.objects.filter(kind=campus.kind, name__iexact=campus.name).exclude(pk=campus.pk).exists():
        raise BlueprintError(f"{campus.name} has already been added.", status.HTTP_409_CONFLICT)
    campus.save()
    if campus.kind == Campus.Kind.HOSTEL:
        _save_hostel_rooms(campus, data["rooms"])
    else:
        _save_classrooms(campus, data["rooms"])


def serialize_campus(c):
    if c.kind == Campus.Kind.HOSTEL:
        rooms = [
            {
                "id": str(r.id), "name": r.name, "floor": r.floor, "beds": r.beds,
                "occupied": sum(1 for b in r.bed_rows.all() if b.student_id),
            }
            for r in c.hostel_rooms.all()
        ]
    else:
        rooms = [
            {
                "id": str(p.room.id), "name": p.room.name, "floor": p.room.floor, "benches": p.benches, "per_bench": p.per_bench,
                "columns": p.columns or DEFAULT_COLUMNS, "damaged": sorted(p.damaged or []),
            }
            for p in c.classrooms.all()
        ]
    rooms.sort(key=lambda r: (r["floor"], len(r["name"]), r["name"].lower()))
    return {
        "id": str(c.id), "branch_id": "branch-default", "kind": c.kind, "hostel_type": c.hostel_type, "name": c.name,
        "landmark": c.landmark, "in_charge": c.in_charge, "phone": c.phone, "floors": c.floors, "rooms": rooms,
    }


def campuses_queryset():
    return Campus.objects.prefetch_related("classrooms__room", "hostel_rooms__bed_rows")


class CampusListView(APIView):
    permission_classes = [IsStaff]

    def get(self, request):
        return Response({"campuses": [serialize_campus(c) for c in campuses_queryset()]})

    def post(self, request):
        data = request.data or {}
        kind = data.get("kind")
        if kind not in Campus.Kind.values:
            return error("Choose whether this is a college campus or a hostel.")
        if not _can_edit(request.user, kind):
            return error("Your role cannot change the Blueprint.", status.HTTP_403_FORBIDDEN)
        try:
            cleaned = _clean(data, kind)
            with transaction.atomic():
                campus = Campus(kind=kind)
                _save(campus, cleaned)
        except BlueprintError as exc:
            return error(exc.message, exc.code)
        if kind == Campus.Kind.HOSTEL:
            place_everyone()
        return Response({"campus": serialize_campus(campuses_queryset().get(pk=campus.pk))}, status=status.HTTP_201_CREATED)


class CampusDetailView(APIView):
    permission_classes = [IsStaff]

    def put(self, request, pk):
        campus = Campus.objects.filter(pk=pk).first()
        if campus is None:
            return error("Campus not found.", status.HTTP_404_NOT_FOUND)
        if not _can_edit(request.user, campus.kind):
            return error("Your role cannot change the Blueprint.", status.HTTP_403_FORBIDDEN)
        try:
            cleaned = _clean(request.data or {}, campus.kind)
            with transaction.atomic():
                _save(campus, cleaned)
        except BlueprintError as exc:
            return error(exc.message, exc.code)
        if campus.kind == Campus.Kind.HOSTEL:
            place_everyone()
        return Response({"campus": serialize_campus(campuses_queryset().get(pk=campus.pk))})

    def delete(self, request, pk):
        campus = Campus.objects.filter(pk=pk).first()
        if campus is None:
            return error("Campus not found.", status.HTTP_404_NOT_FOUND)
        if not _can_edit(request.user, campus.kind):
            return error("Your role cannot change the Blueprint.", status.HTTP_403_FORBIDDEN)
        try:
            with transaction.atomic():
                if campus.kind == Campus.Kind.HOSTEL:
                    if HostelBed.objects.filter(room__campus=campus, student__isnull=False).exists():
                        raise BlueprintError(f"{campus.name} has students staying in it, so it cannot be deleted.", status.HTTP_409_CONFLICT)
                else:
                    rooms = [p.room for p in campus.classrooms.select_related("room")]
                    _refuse_if_classrooms_in_use(rooms)
                    for room in rooms:
                        room.delete()
                campus.delete()
        except BlueprintError as exc:
            return error(exc.message, exc.code)
        return Response(status=status.HTTP_204_NO_CONTENT)


class RoomBenchesView(APIView):
    """Set one classroom's rows, columns and students per bench, and which benches are damaged."""

    permission_classes = [IsStaff]

    def put(self, request, room_id):
        place = CampusClassroom.objects.select_related("room", "campus").filter(room_id=room_id).first()
        if place is None:
            return error("Room not found.", status.HTTP_404_NOT_FOUND)
        if not _can_edit(request.user, Campus.Kind.COLLEGE):
            return error("Your role cannot change the Blueprint.", status.HTTP_403_FORBIDDEN)
        data = request.data or {}
        try:
            rows = whole(data.get("rows"), "Rows", 1, MAX_ROWS)
            columns = whole(data.get("columns"), "Columns", 1, MAX_COLUMNS)
            per_bench = whole(data.get("per_bench"), "Students per bench", 1, MAX_PER_BENCH)
            benches = rows * columns
            if benches > MAX_BENCHES:
                raise ValueError(f"A room can have up to {MAX_BENCHES} benches. Use fewer rows or columns.")
            raw = data.get("damaged")
            if raw is None:
                raw = []
            if not isinstance(raw, list) or any(isinstance(n, bool) or not isinstance(n, int) for n in raw):
                raise ValueError("Damaged benches must be a list of bench numbers.")
            damaged = sorted(set(raw))
            if damaged and (damaged[0] < 1 or damaged[-1] > benches):
                raise ValueError("A damaged bench is outside this room.")
        except ValueError as exc:
            return error(str(exc))
        from apps.exams.models import ExamPlanSeat

        # A bench that already has a student seated for an exam cannot be shrunk away or marked damaged.
        seated = ExamPlanSeat.objects.filter(room=place.room)
        blocked = sorted({s.bench for s in seated if s.bench in damaged or s.bench > benches})
        if blocked:
            return error(
                f"Bench {blocked[0]} has a student seated for an exam, so it cannot be removed or marked damaged. Re-seat that exam first.",
                status.HTTP_409_CONFLICT,
            )
        with transaction.atomic():
            place.benches, place.columns, place.per_bench, place.damaged = benches, columns, per_bench, damaged
            place.save()
            room = place.room
            room.capacity = (benches - len(damaged)) * per_bench
            room.save(update_fields=["capacity"])
        return Response({"campus": serialize_campus(campuses_queryset().get(pk=place.campus_id))})
