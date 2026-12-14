"""Student attendance leaderboard for a date range, and CSV downloads.

One grouped query returns every student's counts, so the page does not page through each day.
"""

import csv
from datetime import timedelta
from io import StringIO

from django.db.models import Count, Q
from django.http import Http404, HttpResponse
from rest_framework.exceptions import ValidationError
from rest_framework.response import Response
from rest_framework.views import APIView

from apps.academics.models import StudentProfile

from .daily_views import VIEWERS, parse_day, pct
from .models import DailyStudentAttendance

STATUS_LABEL = {"P": "Present", "A": "Absent", "L": "Leave", "H": "Holiday"}


def _range(request):
    end = parse_day(request.query_params.get("to"))
    start = parse_day(request.query_params.get("from")) if request.query_params.get("from") else end - timedelta(days=30)
    if start > end:
        raise ValidationError({"from": "The start date must be before the end date."})
    return start, end


def _csv_response(rows, filename):
    buf = StringIO()
    csv.writer(buf).writerows(rows)
    response = HttpResponse(buf.getvalue(), content_type="text/csv; charset=utf-8")
    response["Content-Disposition"] = f'attachment; filename="{filename}"'
    return response


class StudentLeaderboardView(APIView):
    """GET ?from=YYYY-MM-DD&to=YYYY-MM-DD[&school_class=ID|standard=N][&format=csv]
    GET ?student=ID&from=...&to=...&format=csv  downloads one student's day-by-day record."""

    permission_classes = [VIEWERS]

    def get(self, request):
        start, end = _range(request)
        params = request.query_params
        if params.get("student"):
            return self._student_csv(params["student"], start, end)

        in_range = Q(daily_attendance__date__range=(start, end))
        qs = StudentProfile.objects.select_related("user", "school_class").annotate(
            present=Count("daily_attendance", filter=in_range & Q(daily_attendance__status="P")),
            leave=Count("daily_attendance", filter=in_range & Q(daily_attendance__status="L")),
            absent=Count("daily_attendance", filter=in_range & Q(daily_attendance__status="A")),
            marked=Count("daily_attendance", filter=in_range),
        )
        if params.get("school_class"):
            qs = qs.filter(school_class_id=params["school_class"])
        if params.get("standard"):
            qs = qs.filter(school_class__standard=params["standard"])

        rows = [
            {
                "id": s.id,
                "name": s.user.full_name,
                "class_code": s.school_class.code,
                "roll_number": s.roll_number,
                "present": s.present,
                "leave": s.leave,
                "absent": s.absent,
                "marked": s.marked,
                "percent_present": pct(s.present, s.marked),
            }
            for s in qs
        ]
        rows.sort(key=lambda r: (-r["percent_present"], -r["present"], r["name"]))
        for i, r in enumerate(rows, start=1):
            r["rank"] = i

        if params.get("format") == "csv":
            header = ["Rank", "Name", "Class", "Roll", "Present", "Leave", "Absent", "Marked days", "Attendance %"]
            body = [[r["rank"], r["name"], r["class_code"], r["roll_number"], r["present"], r["leave"],
                     r["absent"], r["marked"], r["percent_present"]] for r in rows]
            return _csv_response([header, *body], f"attendance-leaderboard-{start}-to-{end}.csv")

        return Response({"from": start.isoformat(), "to": end.isoformat(), "students": rows})

    def _student_csv(self, student_id, start, end):
        try:
            student = StudentProfile.objects.select_related("user", "school_class").get(pk=student_id)
        except (StudentProfile.DoesNotExist, ValueError):
            raise Http404("No such student.")
        records = (
            DailyStudentAttendance.objects.filter(student=student, date__range=(start, end))
            .order_by("date")
            .values_list("date", "status")
        )
        header = ["Date", "Status"]
        body = [[d.isoformat(), STATUS_LABEL.get(code, code)] for d, code in records]
        safe_name = "".join(c if c.isalnum() else "-" for c in student.user.full_name).strip("-") or "student"
        return _csv_response(
            [["Name", student.user.full_name], ["Class", student.school_class.code], ["Roll", student.roll_number], [], header, *body],
            f"attendance-{safe_name}-{start}-to-{end}.csv",
        )
