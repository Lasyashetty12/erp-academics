"""Rules for exam times and invigilator availability, kept free of HTTP so they are easy to test.

A teacher is busy during an exam when the live timetable gives them a lecture that overlaps the exam
hours (lectures of the classes writing the exam are cancelled, so those do not count), or when they
already invigilate another exam at an overlapping time.
"""

from datetime import datetime, time, timedelta

from apps.timetable.models import TimetableEntry

from .models import ExamDuty, ExamPlan

WEEKDAYS = ["Monday", "Tuesday", "Wednesday", "Thursday", "Friday", "Saturday", "Sunday"]


def parse_hhmm(value):
    """"9:00", "09:00", "09:00 AM" or "13:05:00" -> time, else None."""
    if isinstance(value, time):
        return value
    text = str(value or "").strip().upper()
    for fmt in ("%H:%M", "%I:%M %p", "%I:%M%p", "%H:%M:%S"):
        try:
            return datetime.strptime(text, fmt).time()
        except ValueError:
            continue
    return None


def window(plan_date, start, duration_min):
    begin = datetime.combine(plan_date, start)
    return begin, begin + timedelta(minutes=duration_min)


def overlaps(a_start, a_end, b_start, b_end):
    return a_start < b_end and b_start < a_end


def plan_window(plan: ExamPlan):
    return window(plan.date, plan.start_time, plan.duration_min)


def overlapping_plans(plan: ExamPlan):
    begin, end = plan_window(plan)
    return [
        other
        for other in ExamPlan.objects.filter(date=plan.date).exclude(pk=plan.pk)
        if overlaps(begin, end, *plan_window(other))
    ]


def teachers_on_other_duty(plan: ExamPlan) -> dict:
    """teacher_id -> the other exam's name."""
    others = overlapping_plans(plan)
    return {
        d.teacher_id: d.plan.name
        for d in ExamDuty.objects.filter(plan__in=others, teacher__isnull=False).select_related("plan")
    }


def teachers_in_class(plan: ExamPlan) -> dict:
    """teacher_id -> section name, for lectures in the live timetable during the exam hours."""
    from apps.campus.views_workspace import entry_times, period_times

    weekday = WEEKDAYS[plan.date.weekday()]
    begin, end = plan_window(plan)
    fixed, layouts = period_times()
    exam_sections = set(plan.sections.values_list("id", flat=True))
    busy = {}
    entries = TimetableEntry.objects.filter(day_of_week=weekday).exclude(school_class_id__in=exam_sections)
    for e in entries.select_related("school_class"):
        start, finish = (parse_hhmm(t) for t in entry_times(e, fixed, layouts))
        if start and finish and overlaps(begin, end, datetime.combine(plan.date, start), datetime.combine(plan.date, finish)):
            busy[e.teacher_id] = e.school_class.name
    return busy
