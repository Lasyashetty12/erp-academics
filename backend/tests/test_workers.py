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


def test_exam_subjects_list_is_filtered_by_exam(db, maths, admin):
    from tests.conftest import login_client

    exam = Exam.objects.create(
        name="Mid Term", exam_type="Mid Term", academic_year="2026-27", start_date="2026-12-20", end_date="2026-12-22"
    )
    ExamSubject.objects.create(exam=exam, subject=maths, max_marks=100, passing_marks=35)
    client = login_client(admin)
    rows = client.get(f"/api/exams/subjects?exam={exam.id}").json()["results"]
    assert len(rows) == 1
    assert rows[0]["subject"] == maths.id
    assert client.get("/api/exams/subjects?exam=999999").json()["results"] == []


def test_timetable_cache_is_refreshed_after_a_rebuild(db, teacher, maths, school_class, rooms, students):
    from apps.timetable.views import bump_timetable_version
    from tests.conftest import login_client

    PeriodSlot.objects.create(number=1, start_time="08:00", end_time="08:45")
    student_client = login_client(students[0].user)
    assert student_client.get("/api/timetable/").json()["count"] == 0

    generate_timetable_task.delay(school_class.id).get()  # calls bump_timetable_version itself
    assert student_client.get("/api/timetable/").json()["count"] == maths.weekly_periods

    bump_timetable_version()
    assert student_client.get("/api/timetable/").json()["count"] == maths.weekly_periods
