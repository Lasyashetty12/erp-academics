"""Cumulative leaderboard: every student's marks across all exams and tests, ranked by percentage.

Only entered or submitted marks count. A student with no marks yet is not ranked."""

from decimal import Decimal

from django.db.models import Q, Sum
from rest_framework.response import Response
from rest_framework.views import APIView

from apps.academics.models import StudentProfile
from apps.accounts.models import Role
from apps.common.permissions import roles

from apps.online_tests.families import paper_families, title_family
from apps.online_tests.models import OnlineTest, OnlineTestQuestion, OnlineTestSubmission

from .models import StudentMark

VIEWERS = roles(Role.ADMIN, Role.PRINCIPAL, Role.TEACHER)


class ExamLeaderboardView(APIView):
    """GET ?standard=11&stream=PCMB&school_class=ID&exam=NEET (all optional).

    exam=NEET / JEE / KCET keeps only the exams and tests with that name in their title, so those boards rank the
    students who sat them by their marks in those tests alone."""

    permission_classes = [VIEWERS]

    def get(self, request):
        params = request.query_params
        marks = StudentMark.objects.filter(marks__isnull=False, is_absent=False)
        exam = (params.get("exam") or "").strip()
        if exam:
            marks = marks.filter(exam_subject__exam__name__icontains=exam)
        if params.get("standard"):
            marks = marks.filter(student__school_class__standard=params["standard"])
        if params.get("stream"):
            marks = marks.filter(student__school_class__stream=params["stream"])
        if params.get("school_class"):
            marks = marks.filter(student__school_class_id=params["school_class"])

        # Everything the student actually scored: marks entered for exams, plus every submitted online test and every
        # offline test with marks entered. Each is counted once, with its own full marks.
        per: dict[int, dict] = {}

        def entry(student_id):
            return per.setdefault(student_id, {"total": Decimal(0), "max": Decimal(0), "tests": set(), "right": 0, "tried": 0, "secs": 0})

        for t in (
            marks.values("student_id")
            .annotate(total=Sum("marks"), max_total=Sum("exam_subject__max_marks"))
            .filter(max_total__gt=0)
        ):
            e = entry(t["student_id"])
            e["total"] += Decimal(t["total"] or 0)
            e["max"] += Decimal(t["max_total"])
        for sid, exam_id in marks.values_list("student_id", "exam_subject__exam_id").distinct():
            if sid in per:
                per[sid]["tests"].add(("exam", exam_id))

        subs = OnlineTestSubmission.objects.filter(marks_obtained__isnull=False).select_related("test")
        subs = subs.filter(Q(submitted_at__isnull=False) | Q(test__mode=OnlineTest.Mode.OFFLINE))
        if exam:
            # decided by the question paper each test was made from; tests without a paper use their title
            wanted = exam.upper()
            candidates = list(OnlineTest.objects.values_list("id", "paper_id", "title"))
            by_paper = paper_families(p for _, p, _ in candidates)
            ids = [i for i, p, t in candidates if (by_paper.get(p or "") or title_family(t)) == wanted]
            subs = subs.filter(test_id__in=ids)
        if params.get("standard"):
            subs = subs.filter(student__school_class__standard=params["standard"])
        if params.get("stream"):
            subs = subs.filter(student__school_class__stream=params["stream"])
        if params.get("school_class"):
            subs = subs.filter(student__school_class_id=params["school_class"])
        subs = list(subs)
        keys = {}
        for q in OnlineTestQuestion.objects.filter(test_id__in={x.test_id for x in subs}).values("id", "test_id", "correct_option"):
            keys.setdefault(q["test_id"], {})[str(q["id"])] = q["correct_option"]
        for sub in subs:
            if not sub.test.total_marks:
                continue
            e = entry(sub.student_id)
            e["total"] += Decimal(str(sub.marks_obtained))
            e["max"] += Decimal(str(sub.test.total_marks))
            e["tests"].add(("test", sub.test_id))
            answers = sub.answers or {}
            for qid, given in answers.items():
                if given:
                    e["tried"] += 1
                    e["right"] += 1 if keys.get(sub.test_id, {}).get(str(qid)) == given else 0
            e["secs"] += sum(int((v or {}).get("secs") or 0) for v in (sub.stats or {}).values())

        totals = [{"student_id": sid, **v} for sid, v in per.items() if v["max"]]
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
            total, max_total = t["total"], t["max"]
            rows.append({
                "id": p.id,
                "name": p.user.full_name,
                "class_code": p.school_class.code,
                "section": p.school_class.section,
                "stream": p.school_class.stream,
                "roll_number": p.roll_number,
                "marks": float(total),
                "max_marks": float(max_total),
                "tests": len(t["tests"]),
                "percent": round(float(100 * total / max_total), 2),
                # from the questions answered in online tests; empty when the marks were only entered by hand
                "accuracy": round(100 * t["right"] / t["tried"], 1) if t["tried"] else None,
                "speed": round(t["tried"] / (t["secs"] / 3600)) if t["tried"] and t["secs"] else None,
            })

        rows.sort(key=lambda r: (-r["percent"], -r["marks"], r["name"]))
        n = len(rows)
        for i, r in enumerate(rows):
            r["rank"] = i + 1
            # Share of ranked students this student is ahead of, as a percentile.
            r["percentile"] = round(100 * (n - r["rank"]) / (n - 1), 1) if n > 1 else 100.0
        return Response({"students": rows, "count": n})
