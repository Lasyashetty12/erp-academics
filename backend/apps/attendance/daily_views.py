"""Daily attendance (P / A / L / H per student and per staff member per day).

These endpoints back the Attendance screens: college overview, the per-standard and
per-section breakdown, the "View list" dialogs and marking. Students never see them.
"""

from datetime import date as date_cls
from datetime import timedelta

from django.db import transaction
from django.db.models import Count, OuterRef, Q, Subquery
from django.utils import timezone
from rest_framework.exceptions import ValidationError
from rest_framework.response import Response
from rest_framework.views import APIView

from apps.accounts.models import Role
from apps.academics.models import SchoolClass, StaffType, StudentProfile, TeacherProfile
from apps.common.pagination import StandardPagination
from apps.common.permissions import roles

from .cache_utils import bump_attendance_version, cached_overview
from .models import DailyStaffAttendance, DailyStatus, DailyStudentAttendance

# The floor attender takes the daily roll for students and for teachers, like the admin screen.
VIEWERS = roles(Role.ADMIN, Role.PRINCIPAL, Role.TEACHER, Role.FLOOR_ATTENDER)
RANGE_DAYS = {"day": 1, "week": 7, "month": 30, "year": 365}
VALID_CODES = {choice for choice, _ in DailyStatus.choices}


def pct(part, whole):
    return round(100 * part / whole) if whole else 0


def parse_day(value):
    if not value:
        return timezone.localdate()
    try:
        return date_cls.fromisoformat(value)
    except ValueError:
        raise ValidationError({"date": "Use YYYY-MM-DD."})


def parse_entries(raw, key):
    """Validate [{key: id, status: "P"|"A"|"L"|"H"}, ...] and drop duplicates (last one wins)."""
    if not isinstance(raw, list) or not raw:
        raise ValidationError({"entries": "Send a non-empty list."})
    chosen = {}
    for item in raw:
        try:
            ident = int(item[key])
        except (KeyError, TypeError, ValueError):
            raise ValidationError({"entries": f"Each entry needs an integer '{key}'."})
        code = item.get("status")
        if code not in VALID_CODES:
            raise ValidationError({"entries": "status must be P, A, L or H."})
        chosen[ident] = code
    return chosen


class StudentDailyOverviewView(APIView):
    """College-wide student attendance for one day, plus the standard and section breakdown."""

    permission_classes = [VIEWERS]

    @cached_overview
    def get(self, request):
        day = parse_day(request.query_params.get("date"))
        total = StudentProfile.objects.count()
        by_code = {
            r["status"]: r["n"]
            for r in DailyStudentAttendance.objects.filter(date=day).values("status").annotate(n=Count("id"))
        }
        present = by_code.get(DailyStatus.PRESENT, 0)
        absent = by_code.get(DailyStatus.ABSENT, 0)
        leave = by_code.get(DailyStatus.LEAVE, 0)
        holiday = by_code.get(DailyStatus.HOLIDAY, 0)
        marked = present + absent + leave + holiday

        # Two cheap queries, combined in Python: one for the students in each section, one
        # for that day's marks grouped by section. Joining students to their attendance rows
        # would multiply the rows and slow down the screen.
        classes = list(SchoolClass.objects.order_by("standard", "stream", "section", "code"))
        student_counts = dict(
            StudentProfile.objects.values("school_class_id").annotate(n=Count("id")).values_list("school_class_id", "n")
        )
        marks = {
            r["student__school_class_id"]: r
            for r in DailyStudentAttendance.objects.filter(date=day)
            .values("student__school_class_id")
            .annotate(marked=Count("id"), present=Count("id", filter=Q(status="P")))
        }

        by_section = []
        by_standard = {}
        for c in classes:
            mk = marks.get(c.id, {})
            c.student_count = student_counts.get(c.id, 0)
            c.marked_count = mk.get("marked", 0)
            c.present_count = mk.get("present", 0)
            by_section.append(
                {
                    "class_id": c.id,
                    "code": c.code,
                    "name": c.name,
                    "standard": c.standard,
                    "stream": c.stream,
                    "section": c.section,
                    "students": c.student_count,
                    "marked": c.marked_count,
                    "present": c.present_count,
                    "percent_present": pct(c.present_count, c.marked_count),
                }
            )
            g = by_standard.setdefault(
                c.standard or "Unassigned",
                {"standard": c.standard or "Unassigned", "sections": 0, "students": 0, "marked": 0, "present": 0},
            )
            g["sections"] += 1
            g["students"] += c.student_count
            g["marked"] += c.marked_count
            g["present"] += c.present_count
        for g in by_standard.values():
            g["percent_present"] = pct(g["present"], g["marked"])

        return Response(
            {
                "date": day.isoformat(),
                "total_students": total,
                "present": present,
                "absent": absent,
                "leave": leave,
                "holiday": holiday,
                "not_marked": max(total - marked, 0),
                "percent_of_total": pct(present, total),
                "percent_of_marked": pct(present, marked),
                "by_standard": list(by_standard.values()),
                "by_section": by_section,
            }
        )


class StudentDailyListView(APIView):
    """Students with their status for one day. Filter with status, q, standard, school_class."""

    permission_classes = [VIEWERS]

    def get(self, request):
        day = parse_day(request.query_params.get("date"))
        code = request.query_params.get("status", "")
        q = request.query_params.get("q", "").strip()
        qs = StudentProfile.objects.select_related("user", "school_class").annotate(
            today_status=Subquery(
                DailyStudentAttendance.objects.filter(student=OuterRef("pk"), date=day).values("status")[:1]
            )
        )
        if code:
            if code not in VALID_CODES:
                raise ValidationError({"status": "Use P, A, L or H."})
            qs = qs.filter(today_status=code)
        if q:
            qs = qs.filter(
                Q(user__first_name__icontains=q) | Q(user__last_name__icontains=q) | Q(user__username__icontains=q)
            )
        if request.query_params.get("standard"):
            qs = qs.filter(school_class__standard=request.query_params["standard"])
        if request.query_params.get("school_class"):
            qs = qs.filter(school_class_id=request.query_params["school_class"])
        qs = qs.order_by("school_class__standard", "school_class__code", "roll_number")

        paginator = StandardPagination()
        page = paginator.paginate_queryset(qs, request, view=self)
        data = [
            {
                "id": s.id,
                "name": s.user.full_name,
                "class_id": s.school_class_id,
                "class_code": s.school_class.code,
                "class_name": s.school_class.name,
                "roll_number": s.roll_number,
                "status": s.today_status,
            }
            for s in page
        ]
        return paginator.get_paginated_response(data)


class StudentDailyMarkView(APIView):
    """Save P / A / L / H for students on one date. Body: {"date", "entries": [{"student", "status"}]}."""

    permission_classes = [VIEWERS]

    def put(self, request):
        day = parse_day(request.data.get("date"))
        chosen = parse_entries(request.data.get("entries"), "student")
        existing = set(StudentProfile.objects.filter(id__in=chosen).values_list("id", flat=True))
        unknown = set(chosen) - existing
        if unknown:
            raise ValidationError({"entries": f"Unknown student ids: {sorted(unknown)}"})
        rows = [
            DailyStudentAttendance(student_id=sid, date=day, status=code, marked_by=request.user)
            for sid, code in chosen.items()
        ]
        with transaction.atomic():
            DailyStudentAttendance.objects.bulk_create(
                rows,
                update_conflicts=True,
                unique_fields=["student", "date"],
                update_fields=["status", "marked_by", "updated_at"],
            )
        bump_attendance_version()
        return Response({"date": day.isoformat(), "saved": len(rows)})


class StaffDailyOverviewView(APIView):
    """Staff attendance by range (day, week, month, year), per category, with the last 7 days."""

    permission_classes = [VIEWERS]

    @cached_overview
    def get(self, request):
        day = parse_day(request.query_params.get("date"))
        rng = request.query_params.get("range", "day")
        if rng not in RANGE_DAYS:
            raise ValidationError({"range": "Use day, week, month or year."})
        category = request.query_params.get("staff_type", StaffType.TEACHING)
        if category not in StaffType.values:
            raise ValidationError({"staff_type": "Use TEACHING or NON_TEACHING."})

        start = day - timedelta(days=RANGE_DAYS[rng] - 1)
        staff = TeacherProfile.objects.filter(staff_type=category)
        in_range = Q(daily_attendance__date__range=(start, day))
        totals = DailyStaffAttendance.objects.filter(teacher__in=staff, date__range=(start, day))
        by_code = {r["status"]: r["n"] for r in totals.values("status").annotate(n=Count("id"))}
        present = by_code.get(DailyStatus.PRESENT, 0)
        leave = by_code.get(DailyStatus.LEAVE, 0)
        absent = by_code.get(DailyStatus.ABSENT, 0)
        marked = present + leave + absent

        week_start = day - timedelta(days=6)
        series_rows = (
            DailyStaffAttendance.objects.filter(teacher__in=staff, date__range=(week_start, day))
            .values("date", "status")
            .annotate(n=Count("id"))
        )
        series = {}
        for d in (week_start + timedelta(days=i) for i in range(7)):
            series[d] = {"date": d.isoformat(), "present": 0, "leave": 0, "absent": 0}
        keys = {"P": "present", "L": "leave", "A": "absent"}
        for row in series_rows:
            if row["status"] in keys:
                series[row["date"]][keys[row["status"]]] = row["n"]

        people = (
            staff.select_related("user")
            .annotate(
                present=Count("daily_attendance", filter=in_range & Q(daily_attendance__status="P")),
                leave=Count("daily_attendance", filter=in_range & Q(daily_attendance__status="L")),
                absent=Count("daily_attendance", filter=in_range & Q(daily_attendance__status="A")),
            )
            .order_by("employee_code")
        )
        return Response(
            {
                "date": day.isoformat(),
                "range": rng,
                "start": start.isoformat(),
                "staff_type": category,
                "total_staff": staff.count(),
                "average_percent_present": pct(present, marked),
                "present": present,
                "leave": leave,
                "absent": absent,
                "last_7_days": list(series.values()),
                "staff": [
                    {
                        "id": t.id,
                        "name": t.user.full_name,
                        "employee_code": t.employee_code,
                        "department": t.department,
                        "present": t.present,
                        "leave": t.leave,
                        "absent": t.absent,
                        "percent_present": pct(t.present, t.present + t.leave + t.absent),
                    }
                    for t in people
                ],
            }
        )


class StaffDailyListView(APIView):
    """Staff with their status for one day. Filter with status and staff_type."""

    permission_classes = [VIEWERS]

    def get(self, request):
        day = parse_day(request.query_params.get("date"))
        code = request.query_params.get("status", "")
        category = request.query_params.get("staff_type", "")
        qs = TeacherProfile.objects.select_related("user").annotate(
            today_status=Subquery(
                DailyStaffAttendance.objects.filter(teacher=OuterRef("pk"), date=day).values("status")[:1]
            )
        )
        if category:
            if category not in StaffType.values:
                raise ValidationError({"staff_type": "Use TEACHING or NON_TEACHING."})
            qs = qs.filter(staff_type=category)
        if code:
            if code not in VALID_CODES:
                raise ValidationError({"status": "Use P, A, L or H."})
            qs = qs.filter(today_status=code)
        qs = qs.order_by("employee_code")
        paginator = StandardPagination()
        page = paginator.paginate_queryset(qs, request, view=self)
        data = [
            {
                "id": t.id,
                "name": t.user.full_name,
                "employee_code": t.employee_code,
                "department": t.department,
                "staff_type": t.staff_type,
                "status": t.today_status,
            }
            for t in page
        ]
        return paginator.get_paginated_response(data)


class StaffDailyMarkView(APIView):
    """Save P / A / L / H for staff on one date. Body: {"date", "entries": [{"teacher", "status"}]}."""

    permission_classes = [VIEWERS]

    def put(self, request):
        day = parse_day(request.data.get("date"))
        chosen = parse_entries(request.data.get("entries"), "teacher")
        existing = set(TeacherProfile.objects.filter(id__in=chosen).values_list("id", flat=True))
        unknown = set(chosen) - existing
        if unknown:
            raise ValidationError({"entries": f"Unknown staff ids: {sorted(unknown)}"})
        rows = [
            DailyStaffAttendance(teacher_id=tid, date=day, status=code, marked_by=request.user)
            for tid, code in chosen.items()
        ]
        with transaction.atomic():
            DailyStaffAttendance.objects.bulk_create(
                rows,
                update_conflicts=True,
                unique_fields=["teacher", "date"],
                update_fields=["status", "marked_by", "updated_at"],
            )
        bump_attendance_version()
        return Response({"date": day.isoformat(), "saved": len(rows)})
