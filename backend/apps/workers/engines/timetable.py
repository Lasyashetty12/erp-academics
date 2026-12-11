"""Timetable engine: a greedy, constraint-checked placement of weekly periods.

Pure Python with no database access, so it can be unit-tested and run in a Celery worker.
Constraints: a class, a teacher and a room can each hold one period per slot. A subject is
spread across days (the engine prefers the day where the class has the fewest of that subject).
Periods it cannot place are returned as unplaced, never silently dropped.
"""

from collections import defaultdict
from dataclasses import dataclass, field

DAYS = ("Monday", "Tuesday", "Wednesday", "Thursday", "Friday", "Saturday")


@dataclass(frozen=True)
class Need:
    school_class_id: int
    subject_id: int
    teacher_id: int
    weekly_periods: int


@dataclass(frozen=True)
class Placement:
    school_class_id: int
    subject_id: int
    teacher_id: int
    room_id: int
    day: str
    period_number: int


@dataclass
class TimetableResult:
    placements: list = field(default_factory=list)
    unplaced: list = field(default_factory=list)  # (Need, number_not_placed)


def generate_timetable(needs, room_ids, periods, existing=(), days=DAYS):
    class_busy, teacher_busy, room_busy = set(), set(), set()
    subject_per_day = defaultdict(int)

    # Slots already taken by timetables outside this run (for example other classes).
    for p in existing:
        class_busy.add((p.school_class_id, p.day, p.period_number))
        teacher_busy.add((p.teacher_id, p.day, p.period_number))
        room_busy.add((p.room_id, p.day, p.period_number))
        subject_per_day[(p.school_class_id, p.subject_id, p.day)] += 1

    result = TimetableResult()
    # Place the heaviest subjects first, so they are not left with no free slot.
    ordered = sorted(needs, key=lambda n: (-n.weekly_periods, n.school_class_id, n.subject_id))

    for need in ordered:
        placed = 0
        for _ in range(need.weekly_periods):
            slot = _find_slot(need, room_ids, periods, days, class_busy, teacher_busy, room_busy, subject_per_day)
            if slot is None:
                continue
            day, period, room_id = slot
            class_busy.add((need.school_class_id, day, period))
            teacher_busy.add((need.teacher_id, day, period))
            room_busy.add((room_id, day, period))
            subject_per_day[(need.school_class_id, need.subject_id, day)] += 1
            result.placements.append(
                Placement(need.school_class_id, need.subject_id, need.teacher_id, room_id, day, period)
            )
            placed += 1
        if placed < need.weekly_periods:
            result.unplaced.append((need, need.weekly_periods - placed))
    return result


def _find_slot(need, room_ids, periods, days, class_busy, teacher_busy, room_busy, subject_per_day):
    candidates = sorted(
        (subject_per_day[(need.school_class_id, need.subject_id, day)], day_index, period, day)
        for day_index, day in enumerate(days)
        for period in periods
    )
    for _, _, period, day in candidates:
        if (need.school_class_id, day, period) in class_busy:
            continue
        if (need.teacher_id, day, period) in teacher_busy:
            continue
        room_id = next((r for r in room_ids if (r, day, period) not in room_busy), None)
        if room_id is not None:
            return day, period, room_id
    return None
