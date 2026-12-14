"""Cumulative leaderboard: every student's marks across all exams, ranked by percentage.

Only entered marks count. A student with no marks yet is not ranked."""

from decimal import Decimal

from django.db.models import Count, Sum
from rest_framework.response import Response
from rest_framework.views import APIView

from apps.academics.models import StudentProfile
from apps.accounts.models import Role
from apps.common.permissions import roles

from .models import StudentMark

VIEWERS = roles(Role.ADMIN, Role.PRINCIPAL, Role.TEACHER)


class ExamLeaderboardView(APIView):
    """GET ?standard=11&stream=PCMB&school_class=ID (all optional)."""

    permission_classes = [VIEWERS]

    def get(self, request):
        params = request.query_params
        marks = StudentMark.objects.filter(marks__isnull=False, is_absent=False)
        if params.get("standard"):
            marks = marks.filter(student__school_class__standard=params["standard"])
        if params.get("stream"):
            marks = marks.filter(student__school_class__stream=params["stream"])
        if params.get("school_class"):
            marks = marks.filter(student__school_class_id=params["school_class"])

        totals = (
            marks.values("student_id")
            .annotate(
                total=Sum("marks"),
                max_total=Sum("exam_subject__max_marks"),
                tests=Count("exam_subject__exam", distinct=True),
            )
        )
        totals = [t for t in totals if t["max_total"]]
        profiles = {
            p.id: p
            for p in StudentProfile.objects.select_related("user", "school_class").filter(
                id__in=[t["student_id"] for t in totals]
            )
        }

        rows = []
        for t in totals:
            p = profiles.get(t["student_id"])
            if p is None:
                continue
            total = Decimal(t["total"] or 0)
            max_total = Decimal(t["max_total"])
            rows.append({
                "id": p.id,
                "name": p.user.full_name,
                "class_code": p.school_class.code,
                "section": p.school_class.section,
                "stream": p.school_class.stream,
                "roll_number": p.roll_number,
                "marks": float(total),
                "max_marks": float(max_total),
                "tests": t["tests"],
                "percent": round(float(100 * total / max_total), 2),
            })

        rows.sort(key=lambda r: (-r["percent"], -r["marks"], r["name"]))
        n = len(rows)
        for i, r in enumerate(rows):
            r["rank"] = i + 1
            # Share of ranked students this student is ahead of, as a percentile.
            r["percentile"] = round(100 * (n - r["rank"]) / (n - 1), 1) if n > 1 else 100.0
        return Response({"students": rows, "count": n})
