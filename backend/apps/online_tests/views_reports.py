"""Test reports, made by themselves once a test has been conducted.

Nothing is created by hand: every test that has been conducted shows up as a report named after the test.
Tests that share a name and a date (for example "Grand Test 3", one test per subject) are put in one report with
a column per subject. Staff can enter or correct marks (offline tests have no other way to get marks in).
"""

from __future__ import annotations

from collections import defaultdict
from datetime import datetime

from django.db import transaction
from django.shortcuts import get_object_or_404
from django.utils import timezone
from rest_framework import status
from rest_framework.response import Response
from rest_framework.views import APIView

from apps.academics.models import StudentProfile
from apps.online_tests.models import OnlineTest, OnlineTestSubmission
from apps.online_tests.views import STAFF, online_window


def conducted(test: OnlineTest, now: datetime) -> bool:
    """True once the exam has taken place: completed, an online window that has closed, or an offline date reached."""
    if test.status == OnlineTest.Status.CANCELLED:
        return False
    if test.status == OnlineTest.Status.COMPLETED:
        return True
    today = timezone.localdate(now)
    if test.mode == OnlineTest.Mode.ONLINE:
        _, closes = online_window(test)
        return now >= closes if closes else test.scheduled_date < today
    return test.scheduled_date <= today


def _name(profile: StudentProfile) -> str:
    return profile.user.get_full_name().strip() or profile.user.username


def _num(value):
    return None if value is None else round(float(value), 2)


class TestReportsView(APIView):
    permission_classes = (STAFF,)

    def get(self, request):
        now = timezone.now()
        tests = [t for t in OnlineTest.objects.select_related("school_class", "subject", "created_by").all() if conducted(t, now)]

        groups: dict[tuple[str, str], list[OnlineTest]] = defaultdict(list)
        for t in tests:
            groups[(" ".join(t.title.lower().split()), t.scheduled_date.isoformat())].append(t)

        class_ids = {t.school_class_id for t in tests}
        profiles = {}
        for p in StudentProfile.objects.select_related("user", "school_class").filter(school_class_id__in=class_ids, user__is_active=True):
            profiles.setdefault(p.school_class_id, []).append(p)
        marks = {(s.test_id, s.student_id): s.marks_obtained for s in OnlineTestSubmission.objects.filter(test__in=tests)}

        reports = []
        for (norm, day), members in groups.items():
            members.sort(key=lambda t: (t.subject.name if t.subject_id else "", t.id))
            full = sum(t.total_marks for t in members)
            seen, students = set(), []
            for t in members:
                for p in profiles.get(t.school_class_id, []):
                    if p.id in seen:
                        continue
                    seen.add(p.id)
                    row_marks = {str(m.id): _num(marks.get((m.id, p.id))) for m in members if m.school_class_id == p.school_class_id}
                    got = [v for v in row_marks.values() if v is not None]
                    students.append({
                        "student_id": p.id, "name": _name(p), "roll_number": p.roll_number, "photo_url": p.photo_url,
                        "section_id": p.school_class_id, "section": p.school_class.section or p.school_class.name,
                        "marks": row_marks, "total": round(sum(got), 2) if got else None,
                    })
            ranked = sorted((s for s in students if s["total"] is not None), key=lambda s: -s["total"])
            for i, s in enumerate(ranked):
                s["rank"] = 1 + next(j for j, o in enumerate(ranked) if o["total"] == s["total"])
            for s in students:
                s.setdefault("rank", None)
            students.sort(key=lambda s: (s["rank"] is None, s["rank"] or 0, s["section"], s["roll_number"]))

            test_cols = []
            for m in members:
                vals = [s["marks"][str(m.id)] for s in students if s["marks"].get(str(m.id)) is not None]
                test_cols.append({
                    "id": m.id, "title": m.title, "subject": m.subject.name if m.subject_id else "", "mode": m.mode,
                    "status": m.status, "total_marks": m.total_marks, "class_id": m.school_class_id,
                    "highest": max(vals) if vals else None, "average": round(sum(vals) / len(vals), 1) if vals else None,
                    "appeared": len(vals),
                })
            totals = [s["total"] for s in students if s["total"] is not None]
            first = members[0]
            sections = {m.school_class_id: m.school_class for m in members}
            reports.append({
                "key": f"{day}:{norm}", "name": first.title, "date": day,
                "staff": (first.created_by.get_full_name().strip() or first.created_by.username) if first.created_by_id else "",
                "sections": [{"id": c.id, "name": c.section or c.name} for c in sections.values()],
                "tests": test_cols, "full_marks": full, "students": students,
                "highest": max(totals) if totals else None, "average": round(sum(totals) / len(totals), 1) if totals else None,
                "appeared": len(totals),
            })
        reports.sort(key=lambda r: (r["date"], r["name"]), reverse=True)
        return Response({"reports": reports})


class TestMarksView(APIView):
    """PUT {"marks": {"<student id>": 42.5 | null}}: enter or correct the marks of one test."""

    permission_classes = (STAFF,)

    def put(self, request, test_id: int):
        test = get_object_or_404(OnlineTest, pk=test_id)
        raw = request.data.get("marks")
        if not isinstance(raw, dict):
            return Response({"error": "Send marks as an object of student id to marks."}, status=status.HTTP_400_BAD_REQUEST)
        valid = set(StudentProfile.objects.filter(school_class_id=test.school_class_id).values_list("id", flat=True))
        clean: dict[int, float | None] = {}
        for k, v in raw.items():
            try:
                sid = int(k)
            except (TypeError, ValueError):
                return Response({"error": f"Unknown student {k}."}, status=status.HTTP_400_BAD_REQUEST)
            if sid not in valid:
                return Response({"error": f"Student {sid} is not in this test's class."}, status=status.HTTP_400_BAD_REQUEST)
            if v in (None, ""):
                clean[sid] = None
                continue
            try:
                num = float(v)
            except (TypeError, ValueError):
                return Response({"error": f"Marks for student {sid} must be a number."}, status=status.HTTP_400_BAD_REQUEST)
            if not -test.total_marks <= num <= test.total_marks:
                return Response({"error": f"Marks for student {sid} must be between {-test.total_marks:g} and {test.total_marks:g}."},
                                status=status.HTTP_400_BAD_REQUEST)
            clean[sid] = num
        with transaction.atomic():
            for sid, num in clean.items():
                if num is None:
                    OnlineTestSubmission.objects.filter(test=test, student_id=sid).update(marks_obtained=None)
                    continue
                sub, _ = OnlineTestSubmission.objects.get_or_create(test=test, student_id=sid, defaults={"submitted_at": timezone.now()})
                sub.marks_obtained = num
                sub.save(update_fields=["marks_obtained"])
            if test.mode == OnlineTest.Mode.OFFLINE and test.status != OnlineTest.Status.COMPLETED and any(v is not None for v in clean.values()):
                test.status = OnlineTest.Status.COMPLETED
                test.save(update_fields=["status"])
        return Response({"updated": len(clean)})
