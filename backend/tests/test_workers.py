from apps.academics.models import Room, Subject, TeacherProfile
from apps.exams.models import Exam, ExamSeat, ExamSubject
from apps.timetable.models import PeriodSlot, TimetableEntry
from apps.workers.tasks import allocate_exam_seating_task, generate_timetable_task


def test_generate_timetable_task_writes_entries(db, teacher, maths, school_class, rooms):
    for n in range(1, 6):
        PeriodSlot.objects.create(number=n, start_time="08:00", end_time="08:45")
    result = generate_timetable_task.delay(school_class.id).get()
    assert result["placed"] == maths.weekly_periods
    assert result["unplaced"] == []
    assert TimetableEntry.objects.filter(school_class=school_class, subject=maths).count() == maths.weekly_periods


def test_regenerating_replaces_the_old_timetable(db, teacher, maths, school_class, rooms):
    PeriodSlot.objects.create(number=1, start_time="08:00", end_time="08:45")
    generate_timetable_task.delay(school_class.id).get()
    generate_timetable_task.delay(school_class.id).get()
    # One period slot per day gives six slots, which is enough for the five weekly periods.
    assert TimetableEntry.objects.filter(school_class=school_class).count() == maths.weekly_periods


def test_seating_task_seats_students_of_exam_classes(db, school_class, students, maths, rooms, admin):
    exam = Exam.objects.create(
        name="Unit Test 1",
        exam_type="Unit Test",
        academic_year="2026-27",
        start_date="2026-12-20",
        end_date="2026-12-22",
    )
    ExamSubject.objects.create(exam=exam, subject=maths, max_marks=50, passing_marks=18)
    result = allocate_exam_seating_task.delay(exam.id).get()
    in_class = [s for s in students if s.school_class_id == school_class.id]
    assert result["seated"] == len(in_class)
    assert ExamSeat.objects.filter(exam=exam).count() == len(in_class)
