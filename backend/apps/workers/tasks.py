from celery import shared_task
from django.db import transaction
from django.utils import timezone

from apps.academics.models import Room, StudentProfile, Subject
from apps.exams.models import Exam, ExamSeat, ExamSubject
from apps.timetable.models import PeriodSlot, TimetableEntry

from .engines.exam_allocation import allocate_seats
from .engines.timetable import Need, Placement, generate_timetable


@shared_task(name="workers.generate_timetable")
def generate_timetable_task(school_class_id=None):
    """Rebuild the timetable for one class, or for every class that has teachers assigned.

    Slots already used by other classes are respected, so a teacher or room is never double-booked.
    """
    from apps.timetable.versions import is_blocked, record_version

    if is_blocked():
        return {"placed": 0, "unplaced": [], "error": "frozen"}

    subjects = Subject.objects.filter(teacher__isnull=False)
    if school_class_id:
        subjects = subjects.filter(school_class_id=school_class_id)
    subjects = list(subjects)
    in_scope = {s.school_class_id for s in subjects}

    # Track 1 and Track 2 are scheduled as separate needs, so each teacher is booked
    # only for their own periods. The engine blocks a teacher in any slot already taken.
    needs = []
    for s in subjects:
        needs.append(Need(s.school_class_id, s.id, s.teacher_id, s.weekly_periods))
        if s.teacher2_id and s.teacher2_id != s.teacher_id:
            needs.append(Need(s.school_class_id, s.id, s.teacher2_id, s.weekly_periods))
    periods = list(PeriodSlot.objects.values_list("number", flat=True))
    room_ids = list(Room.objects.order_by("name").values_list("id", flat=True))

    with transaction.atomic():
        others = TimetableEntry.objects.exclude(school_class_id__in=in_scope)
        existing = [
            Placement(e.school_class_id, e.subject_id, e.teacher_id, e.room_id, e.day_of_week, e.period_number)
            for e in others
        ]
        TimetableEntry.objects.filter(school_class_id__in=in_scope).delete()

        result = generate_timetable(needs, room_ids, periods, existing=existing)

        TimetableEntry.objects.bulk_create(
            [
                TimetableEntry(
                    school_class_id=p.school_class_id,
                    subject_id=p.subject_id,
                    teacher_id=p.teacher_id,
                    room_id=p.room_id,
                    day_of_week=p.day,
                    period_number=p.period_number,
                )
                for p in result.placements
            ]
        )

    from apps.timetable.views import bump_timetable_version

    record_version(label=f"Generated {timezone.localtime():%d %b %Y, %H:%M}")
    bump_timetable_version()
    return {
        "placed": len(result.placements),
        "unplaced": [
            {"school_class": n.school_class_id, "subject": n.subject_id, "missing_periods": missing}
            for n, missing in result.unplaced
        ],
    }


@shared_task(name="workers.allocate_exam_seating")
def allocate_exam_seating_task(exam_id):
    """Assign every student in the exam's classes to a room seat, replacing any earlier plan."""
    exam = Exam.objects.get(pk=exam_id)
    class_ids = ExamSubject.objects.filter(exam=exam).values_list("subject__school_class_id", flat=True)
    students = list(
        StudentProfile.objects.filter(school_class_id__in=set(class_ids)).values_list(
            "id", "school_class_id", "roll_number"
        )
    )
    rooms = list(Room.objects.order_by("name").values_list("id", "capacity"))

    seats = allocate_seats(students, rooms)  # raises CapacityError before anything is written

    with transaction.atomic():
        ExamSeat.objects.filter(exam=exam).delete()
        ExamSeat.objects.bulk_create(
            [
                ExamSeat(exam=exam, student_id=s.student_id, room_id=s.room_id, seat_number=s.seat_number)
                for s in seats
            ]
        )
    return {"seated": len(seats)}
