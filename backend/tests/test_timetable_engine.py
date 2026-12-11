from collections import Counter

from apps.workers.engines.timetable import DAYS, Need, Placement, generate_timetable


def _no_double_booking(placements):
    classes = Counter((p.school_class_id, p.day, p.period_number) for p in placements)
    teachers = Counter((p.teacher_id, p.day, p.period_number) for p in placements)
    rooms = Counter((p.room_id, p.day, p.period_number) for p in placements)
    return all(c == 1 for c in classes.values()) and all(c == 1 for c in teachers.values()) and all(
        c == 1 for c in rooms.values()
    )


def test_places_every_period_when_capacity_allows():
    needs = [Need(1, 10, 100, 5), Need(1, 11, 101, 4), Need(2, 20, 100, 3)]
    result = generate_timetable(needs, room_ids=[1, 2], periods=[1, 2, 3, 4, 5])
    assert result.unplaced == []
    assert len(result.placements) == 12
    assert _no_double_booking(result.placements)


def test_spreads_a_subject_across_days():
    result = generate_timetable([Need(1, 10, 100, 5)], room_ids=[1], periods=[1, 2, 3])
    days = Counter(p.day for p in result.placements)
    assert len(days) == 5
    assert max(days.values()) == 1


def test_reports_unplaced_periods_instead_of_dropping_them():
    # One room and one period per day means one lecture a day for the whole class.
    result = generate_timetable([Need(1, 10, 100, 8)], room_ids=[1], periods=[1])
    assert len(result.placements) == len(DAYS)
    assert result.unplaced == [(Need(1, 10, 100, 8), 8 - len(DAYS))]


def test_respects_slots_already_taken_by_other_classes():
    taken = [Placement(school_class_id=9, subject_id=1, teacher_id=100, room_id=1, day="Monday", period_number=1)]
    result = generate_timetable([Need(1, 10, 100, 1)], room_ids=[1], periods=[1], existing=taken)
    assert all(not (p.day == "Monday" and p.period_number == 1) for p in result.placements)


def test_teacher_is_never_in_two_places_at_once():
    needs = [Need(1, 10, 100, 3), Need(2, 20, 100, 3)]
    result = generate_timetable(needs, room_ids=[1, 2], periods=[1, 2, 3])
    assert _no_double_booking(result.placements)
