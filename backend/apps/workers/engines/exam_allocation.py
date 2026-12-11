"""Exam seating engine: spreads students so neighbours are, where possible, from different classes.

Pure Python, no database access. Students are interleaved class by class (round robin), then
seated room by room in order. Raises CapacityError when there are more students than seats.
"""

from dataclasses import dataclass


class CapacityError(Exception):
    pass


@dataclass(frozen=True)
class Seat:
    student_id: int
    room_id: int
    seat_number: int


def allocate_seats(students, rooms):
    """students: iterable of (student_id, class_id, roll_number)
    rooms: ordered iterable of (room_id, capacity)
    """
    students = list(students)
    rooms = list(rooms)
    capacity = sum(cap for _, cap in rooms)
    if len(students) > capacity:
        raise CapacityError(f"{len(students)} students but only {capacity} seats across the rooms.")

    by_class = {}
    for student_id, class_id, roll in sorted(students, key=lambda s: (s[1], s[2], s[0])):
        by_class.setdefault(class_id, []).append(student_id)

    queues = [list(ids) for _, ids in sorted(by_class.items())]
    interleaved = []
    while any(queues):
        for queue in queues:
            if queue:
                interleaved.append(queue.pop(0))

    seats = []
    iterator = iter(interleaved)
    for room_id, room_capacity in rooms:
        for seat_number in range(1, room_capacity + 1):
            student_id = next(iterator, None)
            if student_id is None:
                return seats
            seats.append(Seat(student_id, room_id, seat_number))
    return seats
