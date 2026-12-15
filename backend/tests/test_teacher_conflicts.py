from collections import Counter

from apps.workers.engines.timetable import DAYS, Need, generate_timetable


def _no_double_booking(placements):
    teacher = Counter((p.teacher_id, p.day, p.period_number) for p in placements)
    cls = Counter((p.school_class_id, p.day, p.period_number) for p in placements)
    room = Counter((p.room_id, p.day, p.period_number) for p in placements)
    assert max(teacher.values(), default=1) == 1
    assert max(cls.values(), default=1) == 1
    assert max(room.values(), default=1) == 1


def test_track2_teacher_never_double_booked_across_classes():
    # Teacher 7 is Track 2 for class 1 and Track 1 for class 2.
    needs = [
        Need(1, 10, 5, 4), Need(1, 10, 7, 4),
        Need(2, 20, 7, 6), Need(2, 21, 8, 6),
    ]
    result = generate_timetable(needs, room_ids=[1, 2], periods=range(1, 8))
    assert not result.unplaced
    _no_double_booking(result.placements)


def test_track2_periods_do_not_collide_with_track1_in_same_class():
    needs = [Need(1, 10, 5, 3), Need(1, 10, 6, 3)]
    result = generate_timetable(needs, room_ids=[1, 2], periods=range(1, 8))
    _no_double_booking(result.placements)
    assert len(result.placements) == 6
