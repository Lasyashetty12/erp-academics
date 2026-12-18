"""Pure Python constraint-solving timetable engine ported from timetableGeneratorEngine.ts."""
from __future__ import annotations

from collections import defaultdict
from dataclasses import dataclass, field


@dataclass
class PeriodSlot:
    period_number: int
    start_time: str
    end_time: str


@dataclass
class ConfigInput:
    working_days: list[str]
    college_start_time: str
    college_end_time: str
    period_duration_minutes: int
    breaks: list[dict] = field(default_factory=list)
    use_room_allocation: bool = True


@dataclass
class RequirementInput:
    id: str
    subject_id: str
    class_id: str
    section_id: str
    periods_per_week: int
    avoid_repeat_same_day: bool = True


@dataclass
class AssignmentInput:
    subject_id: str
    class_id: str
    section_id: str
    batch_id: str
    teacher_id: str


@dataclass
class AvailabilityInput:
    teacher_id: str
    available_days: list[str]
    max_hours_per_week: int = 40


@dataclass
class UnavailablePeriodInput:
    teacher_id: str
    day_of_week: str
    period_number: int


def _time_to_minutes(value: str) -> int:
    parts = value.split(":")
    hours = int(parts[0])
    mins = int(parts[1]) if len(parts) > 1 else 0
    return hours * 60 + mins


def _minutes_to_time(total_minutes: int) -> str:
    hours = (total_minutes // 60) % 24
    mins = total_minutes % 60
    return f"{hours:02d}:{mins:02d}"


def build_periods(config: ConfigInput) -> list[dict]:
    """Build daily teaching slots skipping break slots."""
    start = _time_to_minutes(config.college_start_time)
    end = _time_to_minutes(config.college_end_time)
    dur = max(1, int(config.period_duration_minutes))
    total_slots = max(0, (end - start) // dur)
    break_after = {int(b.get("after_period", -1)) for b in (config.breaks or []) if b.get("after_period") is not None}

    periods: list[dict] = []
    teaching_count = 0
    for slot in range(total_slots):
        slot_start = start + slot * dur
        if teaching_count in break_after:
            break_after.remove(teaching_count)
            continue
        teaching_count += 1
        periods.append(
            {
                "period_number": teaching_count,
                "start_time": _minutes_to_time(slot_start),
                "end_time": _minutes_to_time(slot_start + dur),
            }
        )
    return periods


def generate_draft_entries(
    config: ConfigInput,
    requirements: list[RequirementInput],
    assignments: list[AssignmentInput],
    availability: list[AvailabilityInput],
    unavailable_periods: list[UnavailablePeriodInput],
    room_ids: list[str],
) -> tuple[list[dict], list[dict]]:
    """Greedy most-constrained-first solver respecting teacher, class, room, and daily spread rules."""
    periods = build_periods(config)
    working_days = list(config.working_days)
    entries: list[dict] = []
    issues: list[dict] = []

    availability_map = {a.teacher_id: a for a in availability}
    unavailable_set = {(u.teacher_id, u.day_of_week, int(u.period_number)) for u in unavailable_periods}

    units: list[dict] = []
    for req in requirements:
        matches = [
            a
            for a in assignments
            if a.subject_id == req.subject_id
            and a.class_id == req.class_id
            and a.section_id == req.section_id
        ]
        if not matches:
            issues.append(
                {
                    "type": "MISSING_TEACHER",
                    "requirement_id": req.id,
                    "subject_id": req.subject_id,
                    "class_id": req.class_id,
                    "section_id": req.section_id,
                    "message": "No teacher is assigned to this subject for this class/section yet.",
                }
            )
            continue
        for match in matches:
            units.append(
                {
                    "requirement_id": req.id,
                    "subject_id": req.subject_id,
                    "class_id": req.class_id,
                    "section_id": req.section_id,
                    "batch_id": match.batch_id,
                    "teacher_id": match.teacher_id,
                    "periods_needed": int(req.periods_per_week),
                    "avoid_repeat_same_day": bool(req.avoid_repeat_same_day),
                }
            )

    def available_days_for(teacher_id: str) -> list[str]:
        avail = availability_map.get(teacher_id)
        if avail:
            allowed = [d for d in avail.available_days if d in working_days]
            if allowed:
                return allowed
        return working_days

    units.sort(
        key=lambda u: (len(available_days_for(u["teacher_id"])), -u["periods_needed"])
    )

    teacher_hours_used: dict[str, int] = defaultdict(int)
    teacher_day_period_used: set[tuple[str, str, int]] = set()
    class_day_period_used: set[tuple[str, str, str, str, int]] = set()
    room_day_period_used: set[tuple[str, str, int]] = set()
    subject_class_day_used: set[tuple[str, str, str, str, str]] = set()
    teacher_day_periods: dict[tuple[str, str], list[int]] = defaultdict(list)

    def try_place(unit: dict) -> bool:
        days = available_days_for(unit["teacher_id"])
        day_order = sorted(
            days,
            key=lambda d: 1
            if (unit["subject_id"], unit["class_id"], unit["section_id"], unit["batch_id"], d)
            in subject_class_day_used
            else 0,
        )
        max_hours = availability_map[unit["teacher_id"]].max_hours_per_week if unit["teacher_id"] in availability_map else 40

        for day in day_order:
            subj_day_key = (
                unit["subject_id"],
                unit["class_id"],
                unit["section_id"],
                unit["batch_id"],
                day,
            )
            repeats_today = subj_day_key in subject_class_day_used
            has_unused_day = any(
                (unit["subject_id"], unit["class_id"], unit["section_id"], unit["batch_id"], d)
                not in subject_class_day_used
                for d in day_order
            )
            if unit["avoid_repeat_same_day"] and repeats_today and has_unused_day:
                continue

            used_today = teacher_day_periods[(unit["teacher_id"], day)]
            period_order = sorted(
                periods,
                key=lambda p: 0
                if not used_today
                else min(abs(u - p["period_number"]) for u in used_today),
            )

            for p in period_order:
                pno = p["period_number"]
                if teacher_hours_used[unit["teacher_id"]] + 1 > max_hours:
                    break
                if (unit["teacher_id"], day, pno) in unavailable_set:
                    continue
                if (unit["teacher_id"], day, pno) in teacher_day_period_used:
                    continue
                class_key = (unit["class_id"], unit["section_id"], unit["batch_id"], day, pno)
                if class_key in class_day_period_used:
                    continue

                assigned_room: str | None = None
                if config.use_room_allocation and room_ids:
                    assigned_room = next(
                        (rid for rid in room_ids if (rid, day, pno) not in room_day_period_used),
                        None,
                    )
                    if assigned_room is None:
                        continue

                entries.append(
                    {
                        "day_of_week": day,
                        "period_number": pno,
                        "start_time": p["start_time"],
                        "end_time": p["end_time"],
                        "subject_id": unit["subject_id"],
                        "class_id": unit["class_id"],
                        "section_id": unit["section_id"],
                        "batch_id": unit["batch_id"],
                        "room_id": assigned_room,
                        "teacher_id": unit["teacher_id"],
                        "requirement_id": unit["requirement_id"],
                    }
                )
                teacher_hours_used[unit["teacher_id"]] += 1
                teacher_day_period_used.add((unit["teacher_id"], day, pno))
                class_day_period_used.add(class_key)
                if assigned_room:
                    room_day_period_used.add((assigned_room, day, pno))
                subject_class_day_used.add(subj_day_key)
                teacher_day_periods[(unit["teacher_id"], day)].append(pno)
                return True
        return False

    for unit in units:
        placed = 0
        for _ in range(unit["periods_needed"]):
            if try_place(unit):
                placed += 1
        if placed < unit["periods_needed"]:
            issues.append(
                {
                    "type": "UNFULFILLED_SUBJECT_HOURS",
                    "requirement_id": unit["requirement_id"],
                    "subject_id": unit["subject_id"],
                    "class_id": unit["class_id"],
                    "section_id": unit["section_id"],
                    "batch_id": unit["batch_id"],
                    "teacher_id": unit["teacher_id"],
                    "periods_short": unit["periods_needed"] - placed,
                    "message": (
                        f"Could only place {placed} of {unit['periods_needed']} required periods/week"
                        " — teacher availability, hour cap, or free slots ran out."
                    ),
                }
            )

    return entries, issues


def compute_conflicts(entries: list[dict]) -> list[dict]:
    """Detect teacher, class/section/batch, and room collisions across draft entries."""
    by_teacher: dict[tuple, list[dict]] = defaultdict(list)
    by_class: dict[tuple, list[dict]] = defaultdict(list)
    by_room: dict[tuple, list[dict]] = defaultdict(list)

    for entry in entries:
        by_teacher[(entry["teacher_id"], entry["day_of_week"], entry["period_number"])].append(entry)
        by_class[
            (
                entry["class_id"],
                entry["section_id"],
                entry["batch_id"],
                entry["day_of_week"],
                entry["period_number"],
            )
        ].append(entry)
        if entry.get("room_id"):
            by_room[(entry["room_id"], entry["day_of_week"], entry["period_number"])].append(entry)

    conflicts: list[dict] = []
    for (teacher_id, day, pno), group in by_teacher.items():
        if len(group) > 1:
            conflicts.append(
                {
                    "type": "TEACHER_CONFLICT",
                    "day_of_week": day,
                    "period_number": pno,
                    "key_id": teacher_id,
                    "entries": group,
                }
            )
    for (cls_id, sec_id, batch_id, day, pno), group in by_class.items():
        if len(group) > 1:
            conflicts.append(
                {
                    "type": "CLASS_CONFLICT",
                    "day_of_week": day,
                    "period_number": pno,
                    "key_id": f"{cls_id}|{sec_id}|{batch_id}",
                    "entries": group,
                }
            )
    for (room_id, day, pno), group in by_room.items():
        if len(group) > 1:
            conflicts.append(
                {
                    "type": "ROOM_CONFLICT",
                    "day_of_week": day,
                    "period_number": pno,
                    "key_id": room_id,
                    "entries": group,
                }
            )
    return conflicts


def compute_workload(
    requirements: list[RequirementInput],
    assignments: list[AssignmentInput],
    entries: list[dict],
) -> list[dict]:
    """Summarize required vs assigned weekly hours per teacher."""
    required_by_teacher: dict[str, int] = defaultdict(int)
    for req in requirements:
        matches = [
            a
            for a in assignments
            if a.subject_id == req.subject_id
            and a.class_id == req.class_id
            and a.section_id == req.section_id
        ]
        for match in matches:
            required_by_teacher[match.teacher_id] += int(req.periods_per_week)

    assigned_by_teacher: dict[str, int] = defaultdict(int)
    for entry in entries:
        assigned_by_teacher[entry["teacher_id"]] += 1

    teacher_ids = sorted(set(required_by_teacher.keys()) | set(assigned_by_teacher.keys()))
    rows: list[dict] = []
    for tid in teacher_ids:
        req_hrs = required_by_teacher.get(tid, 0)
        asg_hrs = assigned_by_teacher.get(tid, 0)
        rows.append(
            {
                "teacher_id": tid,
                "required_hours": req_hrs,
                "assigned_hours": asg_hrs,
                "remaining_hours": max(0, req_hrs - asg_hrs),
                "status": "Complete" if asg_hrs >= req_hrs else "Pending",
            }
        )
    return rows
