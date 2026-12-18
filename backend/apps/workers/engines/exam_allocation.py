"""Pure Python exam room, seating, and invigilator allocation engines ported from examAllocationEngine.ts."""
from __future__ import annotations

import math
from dataclasses import dataclass

BENCH_COLUMNS = 5


@dataclass
class RoomInfo:
    room_id: str
    room_number: str
    floor: int
    benches: int
    seats_per_bench: int
    is_available_for_exams: bool
    campus: str | None = None

    @property
    def capacity(self) -> int:
        return int(self.benches) * int(self.seats_per_bench)


@dataclass
class BatchInfo:
    class_id: str
    section_id: str
    label: str
    student_ids: list[str]


def select_rooms_automatic(
    batches: list[BatchInfo],
    priority_room_by_batch: dict[str, str],
    available_rooms: list[RoomInfo],
    already_used_room_ids: set[str],
) -> dict:
    """Two-pass priority room selection minimizing unused capacity."""
    rooms_by_id = {r.room_id: r for r in available_rooms}
    used_capacity: dict[str, int] = {}
    plan: list[dict] = []
    unallocated_students = 0
    exam_batch_room_ids = set(priority_room_by_batch.values())

    def remaining_capacity(room_id: str) -> int:
        room = rooms_by_id.get(room_id)
        if not room:
            return 0
        return room.capacity - used_capacity.get(room_id, 0)

    def commit_to_room(room_id: str, count: int, is_priority: bool, batch: BatchInfo) -> None:
        used_capacity[room_id] = used_capacity.get(room_id, 0) + count
        existing = next((p for p in plan if p["roomId"] == room_id), None)
        if existing is None:
            room = rooms_by_id[room_id]
            existing = {
                "roomId": room_id,
                "capacity": room.capacity,
                "isPriorityRoom": is_priority,
                "priorityClassId": batch.class_id if is_priority else None,
                "prioritySectionId": batch.section_id if is_priority else None,
                "studentsAssigned": 0,
            }
            plan.append(existing)
        elif is_priority and not existing["isPriorityRoom"]:
            existing["isPriorityRoom"] = True
            existing["priorityClassId"] = batch.class_id
            existing["prioritySectionId"] = batch.section_id
        existing["studentsAssigned"] += count

    def generic_pool() -> list[RoomInfo]:
        eligible = [
            r
            for r in available_rooms
            if r.is_available_for_exams and r.room_id not in already_used_room_ids
        ]
        return sorted(
            eligible,
            key=lambda r: (0 if r.room_id in exam_batch_room_ids else 1, r.capacity),
        )

    remaining_by_batch = [len(b.student_ids) for b in batches]

    # Pass 1: priority own-classrooms first
    for idx, batch in enumerate(batches):
        remaining = remaining_by_batch[idx]
        if remaining == 0:
            continue
        prio_room_id = priority_room_by_batch.get(f"{batch.class_id}:{batch.section_id}")
        if (
            prio_room_id
            and prio_room_id in rooms_by_id
            and prio_room_id not in already_used_room_ids
            and rooms_by_id[prio_room_id].is_available_for_exams
        ):
            free = remaining_capacity(prio_room_id)
            if free > 0:
                take = min(free, remaining)
                commit_to_room(prio_room_id, take, True, batch)
                remaining_by_batch[idx] = remaining - take

    # Pass 2: overflow into open plan rooms, then smallest-fit pool
    for idx, batch in enumerate(batches):
        remaining = remaining_by_batch[idx]
        while remaining > 0:
            open_rooms = sorted(
                (p for p in plan if (p["capacity"] - p["studentsAssigned"]) > 0),
                key=lambda p: p["capacity"] - p["studentsAssigned"],
            )
            if open_rooms:
                open_room = open_rooms[0]
                free = open_room["capacity"] - open_room["studentsAssigned"]
                take = min(free, remaining)
                used_capacity[open_room["roomId"]] = used_capacity.get(open_room["roomId"], 0) + take
                open_room["studentsAssigned"] += take
                remaining -= take
                continue

            planned_ids = {p["roomId"] for p in plan}
            candidate = next(
                (
                    r
                    for r in generic_pool()
                    if remaining_capacity(r.room_id) == r.capacity and r.room_id not in planned_ids
                ),
                None,
            )
            if candidate is None:
                unallocated_students += remaining
                break
            free = remaining_capacity(candidate.room_id)
            take = min(free, remaining)
            commit_to_room(candidate.room_id, take, False, batch)
            remaining -= take

    required_seats = sum(len(b.student_ids) for b in batches)
    selected_capacity = sum(p["capacity"] for p in plan)
    return {
        "plan": plan,
        "requiredSeats": required_seats,
        "selectedCapacity": selected_capacity,
        "unusedSeats": max(0, selected_capacity - required_seats + unallocated_students),
        "unallocatedStudents": unallocated_students,
    }


def generate_room_seat_slots(benches: int, seats_per_bench: int, layout: str = "ZIGZAG") -> list[dict]:
    """Generate deterministic ZIGZAG or USHAPE ordered seat slots for an exam room."""
    rows = math.ceil(benches / BENCH_COLUMNS) if benches > 0 else 0
    bench_grid: list[list[int]] = []
    bench_counter = 1
    for _ in range(rows):
        row = []
        for _ in range(BENCH_COLUMNS):
            if bench_counter <= benches:
                row.append(bench_counter)
                bench_counter += 1
            else:
                row.append(0)
        bench_grid.append(row)

    ordered_cells: list[tuple[int, int]] = []
    if layout == "ZIGZAG":
        for r in range(rows):
            cols = list(range(BENCH_COLUMNS)) if r % 2 == 0 else list(reversed(range(BENCH_COLUMNS)))
            for c in cols:
                bench = bench_grid[r][c]
                if bench:
                    ordered_cells.append((bench, r + 1))
    else:
        visited: set[tuple[int, int]] = set()
        last_row = rows - 1
        last_col = BENCH_COLUMNS - 1

        def add_cell(r: int, c: int) -> None:
            if r < 0 or r >= rows or c < 0 or c > last_col or (r, c) in visited:
                return
            bench = bench_grid[r][c]
            if not bench:
                return
            visited.add((r, c))
            ordered_cells.append((bench, r + 1))

        for r in range(rows):
            add_cell(r, 0)
        for c in range(1, last_col + 1):
            add_cell(last_row, c)
        for r in range(last_row - 1, -1, -1):
            add_cell(r, last_col)
        for r in range(rows):
            for c in range(BENCH_COLUMNS):
                add_cell(r, c)

    slots: list[dict] = []
    seat_number = 1
    for bench, row_num in ordered_cells:
        for seat_in_bench in range(1, seats_per_bench + 1):
            slots.append(
                {
                    "bench": bench,
                    "seatInBench": seat_in_bench,
                    "seatNumber": seat_number,
                    "row": row_num,
                }
            )
            seat_number += 1
    return slots


def assign_seats_in_room(
    slots: list[dict],
    groups: list[BatchInfo],
    separate_same_class: bool,
) -> tuple[list[dict], list[str]]:
    """Fill seat slots, alternating classes round-robin when separate_same_class is enabled."""
    queues = [
        {"class_id": g.class_id, "section_id": g.section_id, "remaining": list(g.student_ids)}
        for g in groups
        if g.student_ids
    ]
    seated: list[dict] = []
    last_key: str | None = None

    for slot in slots:
        if not queues:
            break
        chosen = None
        if separate_same_class and len(queues) > 1:
            chosen = next(
                (q for q in queues if f"{q['class_id']}:{q['section_id']}" != last_key and q["remaining"]),
                None,
            )
        if chosen is None:
            chosen = next((q for q in queues if q["remaining"]), None)
        if chosen is None:
            break

        student_id = chosen["remaining"].pop(0)
        seated.append(
            {
                "studentId": student_id,
                "classId": chosen["class_id"],
                "sectionId": chosen["section_id"],
                "bench": slot["bench"],
                "seatNumber": slot["seatNumber"],
                "row": slot["row"],
            }
        )
        last_key = f"{chosen['class_id']}:{chosen['section_id']}"
        queues = [q for q in queues if q["remaining"]]

    overflow = [sid for q in queues for sid in q["remaining"]]
    return seated, overflow


def select_invigilators_automatic(rooms: list[dict], available_teachers: list[dict]) -> tuple[list[dict], list[str]]:
    """Assign least-loaded available invigilator per room."""
    pool = sorted(
        [dict(t) for t in available_teachers if t.get("isAvailable")],
        key=lambda t: t.get("currentInvigilationCount", 0),
    )
    plan: list[dict] = []
    unfilled: list[str] = []
    used: set[str] = set()

    for room in rooms:
        candidate = next((t for t in pool if t["teacherId"] not in used), None)
        if candidate is None:
            unfilled.append(room["roomId"])
            continue
        plan.append({"roomId": room["roomId"], "teacherId": candidate["teacherId"]})
        used.add(candidate["teacherId"])
        candidate["currentInvigilationCount"] = candidate.get("currentInvigilationCount", 0) + 1
        pool.sort(key=lambda t: t.get("currentInvigilationCount", 0))

    return plan, unfilled


def time_ranges_overlap(start_a: str, end_a: str, start_b: str, end_b: str) -> bool:
    return start_a < end_b and end_a > start_b


def summarize_allocation(expected_student_ids: list[str], allocations: list[dict]) -> dict:
    """Validate duplicate seats/students and count allocation coverage."""
    conflicts: list[str] = []
    seat_seen: set[tuple[str, int]] = set()
    student_seen: set[str] = set()

    for a in allocations:
        seat_key = (a["roomId"], int(a["seatNumber"]))
        if seat_key in seat_seen:
            conflicts.append(f"Duplicate seat {a['seatNumber']} in room {a['roomId']}")
        seat_seen.add(seat_key)
        if a["studentId"] in student_seen:
            conflicts.append(f"Student {a['studentId']} allocated more than one seat")
        student_seen.add(a["studentId"])

    allocated_ids = {a["studentId"] for a in allocations}
    unallocated = [sid for sid in expected_student_ids if sid not in allocated_ids]
    return {
        "totalStudents": len(expected_student_ids),
        "allocated": len(allocated_ids),
        "unallocated": len(unallocated),
        "roomsUsed": len({a["roomId"] for a in allocations}),
        "seatsUsed": len(allocations),
        "conflicts": conflicts,
    }
