"""Test reports, made by themselves once a test has been conducted.

Nothing is created by hand: every test that has been conducted shows up as a report named after the test.
Tests that share a name and a date (for example "Grand Test 3", one test per subject) are put in one report with
a column per subject. Staff can enter or correct marks (offline tests have no other way to get marks in).
"""

from __future__ import annotations

from collections import defaultdict
from datetime import datetime

from django.db import transaction
from django.db.models import Q
from django.shortcuts import get_object_or_404
from django.utils import timezone
from rest_framework import status
from rest_framework.response import Response
from rest_framework.views import APIView

from rest_framework.permissions import IsAuthenticated

from apps.academics.models import StudentProfile
from apps.accounts.models import Role
from apps.online_tests.models import OnlineTest, OnlineTestQuestion, OnlineTestSubmission
from apps.online_tests.views import STAFF, effective_status, online_window


def conducted(test: OnlineTest, now: datetime) -> bool:
    """True once the exam has taken place: completed, an online window that has closed, or an offline date reached."""
    state = effective_status(test, now)
    if state == OnlineTest.Status.CANCELLED:
        return False
    if state == OnlineTest.Status.COMPLETED:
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
        tests = [t for t in OnlineTest.objects.select_related("school_class", "subject", "created_by").prefetch_related("extra_classes").all() if conducted(t, now)]

        groups: dict[tuple[str, str], list[OnlineTest]] = defaultdict(list)
        for t in tests:
            groups[(" ".join(t.title.lower().split()), t.scheduled_date.isoformat())].append(t)

        class_ids = {cid for t in tests for cid in t.class_ids()}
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
                for p in [p for cid in t.class_ids() for p in profiles.get(cid, [])]:
                    if p.id in seen:
                        continue
                    seen.add(p.id)
                    row_marks = {str(m.id): _num(marks.get((m.id, p.id))) for m in members if p.school_class_id in m.class_ids()}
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
                    "status": m.status, "total_marks": m.total_marks, "class_id": m.school_class_id, "class_ids": m.class_ids(),
                    "highest": max(vals) if vals else None, "average": round(sum(vals) / len(vals), 1) if vals else None,
                    "appeared": len(vals),
                })
            totals = [s["total"] for s in students if s["total"] is not None]
            first = members[0]
            sections = {c.id: c for m in members for c in m.classes()}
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
        valid = set(StudentProfile.objects.filter(school_class_id__in=test.class_ids()).values_list("id", flat=True))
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


def _group(test: OnlineTest) -> str:
    """Which tab a test belongs to: the exam its question paper was made for (NEET, JEE, KCET), else the class year of PU."""
    from .families import paper_families, title_family

    exam = paper_families([test.paper_id]).get(test.paper_id or "") or title_family(test.title)
    if exam:
        return exam
    name = test.school_class.name.strip()
    words = name.replace("-", " ").split()
    return "1st PU syllabus" if "11" in words else "2nd PU syllabus" if "12" in words else "Class tests"


class StudentAnalysisView(APIView):
    """One student's tests with every answer, for the Test Analysis tab of the student profile.

    Staff may open any student; a student only their own. Tests of one name and date (one per subject) are one test
    with a row per subject. Online tests carry the answer sheet; offline tests carry only marks.
    """

    permission_classes = (IsAuthenticated,)

    def get(self, request, student_id: int):
        student = get_object_or_404(StudentProfile.objects.select_related("user", "school_class"), id=student_id)
        own = getattr(request.user, "student_profile", None)
        is_parent = request.user.role == Role.PARENT and student.parent_user_id == request.user.id
        if request.user.role not in (Role.ADMIN, Role.PRINCIPAL, Role.TEACHER) and not (own and own.id == student.id) and not is_parent:
            return Response({"error": "You can only open your own analysis."}, status=status.HTTP_403_FORBIDDEN)

        now = timezone.now()
        # A test the student has already submitted counts at once: they should not wait for the window to close.
        mine_done = set(OnlineTestSubmission.objects.filter(student=student, submitted_at__isnull=False).values_list("test_id", flat=True))
        tests = [
            t for t in OnlineTest.objects.select_related("subject", "school_class").filter(Q(school_class_id=student.school_class_id) | Q(extra_classes=student.school_class_id)).distinct()
            if conducted(t, now) or t.id in mine_done
        ]
        subs = {
            (s.test_id, s.student_id): s
            for s in OnlineTestSubmission.objects.filter(test__in=tests, marks_obtained__isnull=False)
        }
        questions = defaultdict(list)
        for q in OnlineTestQuestion.objects.filter(test__in=tests):
            questions[q.test_id].append(q)

        groups: dict[tuple[str, str], list[OnlineTest]] = defaultdict(list)
        for t in tests:
            groups[(" ".join(t.title.lower().split()), t.scheduled_date.isoformat())].append(t)

        # Everyone's total per group, for the rank.
        class_subs = defaultdict(lambda: defaultdict(float))
        for s in OnlineTestSubmission.objects.filter(test__in=tests, marks_obtained__isnull=False):
            class_subs[s.test_id][s.student_id] = s.marks_obtained

        out = []
        for (_, day), members in groups.items():
            members.sort(key=lambda t: (t.subject.name if t.subject_id else "", t.id))
            mine = [t for t in members if (t.id, student.id) in subs]
            if not mine:
                continue
            totals = defaultdict(float)
            for t in members:
                for sid, m in class_subs[t.id].items():
                    totals[sid] += m
            ordered = sorted(totals.values(), reverse=True)
            my_total = totals[student.id]
            rank = 1 + sum(1 for v in ordered if v > my_total)
            subjects = []
            for t in mine:
                sub = subs[(t.id, student.id)]
                answers = sub.answers or {}
                stats = sub.stats or {}
                by_subject = defaultdict(list)
                for i, q in enumerate(questions.get(t.id, []), start=1):
                    given = str(answers.get(str(q.id), "") or "")
                    st = stats.get(str(q.id)) or {}
                    by_subject[q.subject_name or (t.subject.name if t.subject_id else "General")].append({
                        "n": i, "text": q.question_text, "options": {"A": q.option_a, "B": q.option_b, "C": q.option_c, "D": q.option_d},
                        "key": q.correct_option, "marked": given or "-", "marks": q.marks,
                        "status": "skipped" if not given else ("correct" if given == q.correct_option else "wrong"),
                        "chapter": q.chapter, "concept": q.concept, "secs": int(st.get("secs") or 0),
                        "visited": bool(st.get("visited")) or bool(given), "flagged": bool(st.get("marked")),
                        "images": q.images or [], "option_images": q.option_images or [],
                        "solution": q.solution, "solution_images": q.solution_images or [],
                    })
                if by_subject:
                    # one row per subject of the paper; marks and full marks come from the questions themselves
                    for name, qrows in by_subject.items():
                        subjects.append({
                            "subject": name, "marks": round(sum(r["marks"] for r in qrows if r["status"] == "correct"), 2),
                            "max": round(sum(r["marks"] for r in qrows), 2), "questions": qrows,
                        })
                else:
                    subjects.append({
                        "subject": t.subject.name if t.subject_id else "General", "marks": round(sub.marks_obtained, 2),
                        "max": t.total_marks, "questions": [],
                    })
            out.append({
                "id": str(mine[0].id), "name": mine[0].title, "date": day, "mode": mine[0].mode, "group": _group(mine[0]),
                "marks": round(my_total, 2), "max": round(sum(x["max"] for x in subjects), 2), "rank": rank, "class_size": len(totals),
                "class_avg": round(sum(totals.values()) / len(totals), 2), "top": round(ordered[0], 2),
                "subjects": subjects,
            })
        out.sort(key=lambda r: r["date"])
        return Response({"tests": out})
