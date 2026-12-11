import pytest

from apps.workers.engines.exam_allocation import CapacityError, allocate_seats


def test_every_student_gets_one_unique_seat():
    students = [(i, 1 if i <= 4 else 2, i) for i in range(1, 9)]
    seats = allocate_seats(students, rooms=[(10, 4), (11, 4)])
    assert len(seats) == 8
    assert len({(s.room_id, s.seat_number) for s in seats}) == 8
    assert {s.student_id for s in seats} == set(range(1, 9))


def test_neighbours_come_from_different_classes_when_possible():
    students = [(i, 1, i) for i in range(1, 4)] + [(i, 2, i) for i in range(4, 7)]
    seats = allocate_seats(students, rooms=[(10, 6)])
    class_of = {s[0]: s[1] for s in students}
    ordered = [class_of[s.student_id] for s in sorted(seats, key=lambda s: s.seat_number)]
    assert all(a != b for a, b in zip(ordered, ordered[1:]))


def test_raises_when_there_are_too_few_seats():
    with pytest.raises(CapacityError):
        allocate_seats([(1, 1, 1), (2, 1, 2), (3, 1, 3)], rooms=[(10, 2)])
