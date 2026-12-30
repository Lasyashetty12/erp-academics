"""Online tests API, ported from the demo ERP's views_tests.py.

Staff (ADMIN, PRINCIPAL, TEACHER) create and manage tests. Students see only tests for their
own class, can submit an ONLINE test once inside its time window, and see their own result.
"""

from __future__ import annotations

from datetime import date, datetime, time, timedelta

from django.db import IntegrityError, transaction
from django.db.models import Count, Q, Sum
from django.utils import timezone
from rest_framework import status
from rest_framework.parsers import FormParser, MultiPartParser
from rest_framework.permissions import IsAuthenticated
from rest_framework.response import Response
from rest_framework.views import APIView

from apps.academics.models import StudentProfile
from apps.accounts.models import Role
from apps.common.permissions import roles
from apps.online_tests.models import OnlineTest, OnlineTestQuestion, OnlineTestSubmission

STAFF = roles(Role.ADMIN, Role.PRINCIPAL, Role.TEACHER)
OPTIONS = ("A", "B", "C", "D")
# Answers sent right as the countdown ends still count if they arrive within this margin.
SUBMIT_GRACE = timedelta(minutes=2)


def _student_profile(user):
    # Reverse one-to-one: returns None for non-students instead of raising.
    return getattr(user, "student_profile", None)


def _student_name(profile) -> str:
    user = profile.user
    return user.get_full_name().strip() or user.username


def online_window(test: OnlineTest):
    """When an online test opens and closes, in campus time.

    It opens on ``scheduled_date`` at ``start_time`` (midnight if unset) and closes
    ``duration_minutes`` later. Without a start time it stays open once it opens.
    """
    start = test.start_time or time(0, 0)
    opens = timezone.make_aware(datetime.combine(test.scheduled_date, start))
    closes = opens + timedelta(minutes=test.duration_minutes) if test.start_time else None
    return opens, closes


def effective_status(test: OnlineTest, now=None) -> str:
    """Where a test is, by the clock: Scheduled before it opens, Live while it is open, Completed after. Nobody sets it by hand.
    Only a test an old version marked Cancelled stays Cancelled."""
    if test.status == OnlineTest.Status.CANCELLED:
        return test.status
    now = now or timezone.now()
    today = timezone.localdate(now)
    if test.mode == OnlineTest.Mode.ONLINE:
        opens, closes = online_window(test)
        if now < opens:
            return OnlineTest.Status.SCHEDULED
        if closes:
            return OnlineTest.Status.COMPLETED if now > closes else OnlineTest.Status.LIVE
    if test.scheduled_date > today:
        return OnlineTest.Status.SCHEDULED
    return OnlineTest.Status.LIVE if test.scheduled_date == today else OnlineTest.Status.COMPLETED


def _student_block(test: OnlineTest, *, submitting: bool) -> str | None:
    """Why a student may not open (or submit) this test right now, or None if allowed."""
    if test.status == OnlineTest.Status.CANCELLED:
        return "This test was cancelled."
    opens, closes = online_window(test)
    now = timezone.now()
    if now < opens:
        return f"This test opens at {timezone.localtime(opens):%d %b %Y, %I:%M %p}."
    if submitting:
        if closes and now > closes + SUBMIT_GRACE:
            return "Time is over: this test no longer accepts answers."
    return None


def _parse_date(value) -> date | None:
    try:
        return date.fromisoformat(str(value).strip()[:10])
    except ValueError:
        return None


def _parse_time(value) -> time | None:
    if not value:
        return None
    text = str(value).strip()
    for fmt in ("%H:%M", "%H:%M:%S"):
        try:
            return datetime.strptime(text, fmt).time()
        except ValueError:
            continue
    return None


def _number(value, default: float) -> float:
    try:
        return float(value)
    except (TypeError, ValueError):
        return default


def _test_row(test: OnlineTest, **extra) -> dict:
    opens, closes = online_window(test) if test.mode == OnlineTest.Mode.ONLINE else (None, None)
    return {
        "id": test.id,
        "title": test.title,
        "mode": test.mode,
        "status": effective_status(test),
        "class_id": test.school_class_id,
        "class_name": ", ".join(c.name for c in test.classes()),
        "class_ids": test.class_ids(),
        "paper_id": test.paper_id,
        "subject_id": test.subject_id,
        "subject_name": test.subject.name if test.subject_id else None,
        "scheduled_date": test.scheduled_date.isoformat(),
        "start_time": test.start_time.strftime("%H:%M") if test.start_time else None,
        "duration_minutes": test.duration_minutes,
        "total_marks": test.total_marks,
        "question_paper_url": test.question_paper.url if test.question_paper else None,
        "opens_at": opens.isoformat() if opens else None,
        "closes_at": closes.isoformat() if closes else None,
        **extra,
    }


def _question_row(q: OnlineTestQuestion, *, with_answer: bool) -> dict:
    row = {
        "id": q.id,
        "question_text": q.question_text,
        "option_a": q.option_a,
        "option_b": q.option_b,
        "option_c": q.option_c,
        "option_d": q.option_d,
        "marks": q.marks,
        "sort_order": q.sort_order,
        "images": q.images or [],
        "option_images": q.option_images or [],
        "subject_name": q.subject_name,
        "chapter": q.chapter,
        "concept": q.concept,
    }
    if with_answer:
        row["correct_option"] = q.correct_option
        row["solution"] = q.solution
        row["solution_images"] = q.solution_images or []
    return row


def _sync_total(test: OnlineTest) -> None:
    """An online test is worth the sum of its questions' marks, so the score is always out of what was set."""
    total = test.questions.aggregate(t=Sum("marks"))["t"]
    if total and total != test.total_marks:
        OnlineTest.objects.filter(id=test.id).update(total_marks=total)


def _paths(value, limit: int = 12) -> list[str]:
    """A list of picture paths from the request, ignoring anything that is not a short string."""
    if not isinstance(value, list):
        return []
    return [v[:500] for v in value if isinstance(v, str) and v.strip()][:limit]


def _text(value, limit: int) -> str:
    return str(value or "").strip()[:limit]


def _submission_row(s: OnlineTestSubmission, *, with_answers: bool) -> dict:
    profile = s.student
    row = {
        "id": s.id,
        "test_id": s.test_id,
        "student_id": profile.id,
        "student_name": _student_name(profile),
        "roll_number": profile.roll_number,
        "marks_obtained": s.marks_obtained,
        "submitted_at": s.submitted_at.isoformat() if s.submitted_at else None,
    }
    if with_answers:
        row["answers"] = s.answers
    return row


# ---------------------------------------------------------------------------
# /api/online-tests/
# ---------------------------------------------------------------------------


class TestListCreateView(APIView):
    permission_classes = (IsAuthenticated,)

    def get_permissions(self):
        if self.request.method == "POST":
            return [STAFF()]
        return super().get_permissions()

    def get(self, request):
        qs = OnlineTest.objects.select_related("school_class", "subject").prefetch_related("extra_classes").annotate(
            question_count=Count("questions", distinct=True),
            submission_count=Count("submissions", distinct=True),
        )
        profile = _student_profile(request.user)
        if profile:
            qs = qs.filter(Q(school_class_id=profile.school_class_id) | Q(extra_classes=profile.school_class_id)).distinct()
        qp = request.query_params
        if qp.get("mode"):
            qs = qs.filter(mode=qp["mode"])
        if qp.get("class_id") and not profile:
            qs = qs.filter(Q(school_class_id=qp["class_id"]) | Q(extra_classes=qp["class_id"])).distinct()
        want_status = qp.get("status")

        # newest first: the test made last is on top
        tests = [t for t in qs.order_by("-created_at", "-id") if not want_status or effective_status(t) == want_status]
        mine = {}
        if profile:
            mine = {
                s.test_id: _submission_row(s, with_answers=False)
                for s in OnlineTestSubmission.objects.select_related("student__user").filter(
                    student=profile, test_id__in=[t.id for t in tests]
                )
            }
        rows = [
            _test_row(
                t,
                question_count=t.question_count,
                submission_count=t.submission_count,
                my_submission=mine.get(t.id),
            )
            for t in tests
        ]
        return Response({"tests": rows})

    def post(self, request):
        d = request.data
        title, mode = d.get("title"), d.get("mode")
        scheduled = _parse_date(d.get("scheduled_date"))
        raw_ids = d.get("class_ids") if isinstance(d.get("class_ids"), list) else [d.get("class_id")]
        class_ids = []
        for c in raw_ids:
            if c and str(c).isdigit() and int(c) not in class_ids:
                class_ids.append(int(c))
        if not title or not mode or not class_ids or not scheduled:
            return Response(
                {"error": "title, mode, class_id and scheduled_date (YYYY-MM-DD) are required."},
                status=status.HTTP_400_BAD_REQUEST,
            )
        if mode not in OnlineTest.Mode.values:
            return Response({"error": "mode must be ONLINE or OFFLINE."}, status=status.HTTP_400_BAD_REQUEST)

        test = OnlineTest.objects.create(
            title=title,
            mode=mode,
            school_class_id=class_ids[0],
            paper_id=str(d.get("paper_id") or "")[:40],
            subject_id=d.get("subject_id") or None,
            scheduled_date=scheduled,
            start_time=_parse_time(d.get("start_time")),
            duration_minutes=int(_number(d.get("duration_minutes"), 60)) or 60,
            total_marks=_number(d.get("total_marks"), 100) or 100,
            status=OnlineTest.Status.SCHEDULED,
            created_by=request.user,
        )
        if len(class_ids) > 1:
            test.extra_classes.set(class_ids[1:])
        label = "Online" if mode == OnlineTest.Mode.ONLINE else "Offline"
        from apps.campus.notify import notify, students_of

        notify(students_of(class_ids, exclude=request.user), f"{label} test scheduled: {test.title}",
               f"{scheduled:%d %b %Y}" + (f", {test.start_time:%H:%M}" if test.start_time else "") + f" · {test.duration_minutes} minutes.", "tests")
        return Response(
            {"success": True, "id": test.id, "message": f"{label} test created successfully."},
            status=status.HTTP_201_CREATED,
        )


class TestDetailView(APIView):
    permission_classes = (IsAuthenticated,)

    def get_permissions(self):
        if self.request.method in ("PUT", "DELETE"):
            return [STAFF()]
        return super().get_permissions()

    def get(self, request, test_id: int):
        test = OnlineTest.objects.select_related("school_class", "subject").filter(id=test_id).first()
        if not test:
            return Response({"error": "Test not found."}, status=status.HTTP_404_NOT_FOUND)

        profile = _student_profile(request.user)
        questions: list[dict] = []
        if profile and profile.school_class_id not in test.class_ids():
            return Response({"error": "This test is not for your class."}, status=status.HTTP_403_FORBIDDEN)
        if test.mode == OnlineTest.Mode.ONLINE:
            if profile:
                blocked = _student_block(test, submitting=False)
                if blocked:
                    opens, _ = online_window(test)
                    if test.status != OnlineTest.Status.CANCELLED and timezone.now() < opens:
                        # not open yet: the student gets the test's details (no questions) to show instructions and a countdown
                        return Response({
                            "test": _test_row(test, question_count=test.questions.count()),
                            "questions": [], "locked": True, "server_time": timezone.now().isoformat(),
                        })
                    return Response({"error": blocked}, status=status.HTTP_403_FORBIDDEN)
            if profile and not OnlineTestSubmission.objects.filter(test=test, student=profile).exists():
                _, closes = online_window(test)
                if closes and timezone.now() > closes + SUBMIT_GRACE:
                    return Response({"error": "This test is closed. The time to write it is over."}, status=status.HTTP_403_FORBIDDEN)
            with_answer = not profile
            questions = [
                _question_row(q, with_answer=with_answer)
                for q in test.questions.all()
            ]
        elif not profile and test.questions.exists():
            # an offline test made from a question paper: staff see its questions and answer key
            questions = [_question_row(q, with_answer=True) for q in test.questions.all()]
        # server_time lets the countdown ignore a wrong clock on the student's device.
        return Response({
            "test": _test_row(test),
            "questions": questions,
            "server_time": timezone.now().isoformat(),
        })

    def put(self, request, test_id: int):
        test = OnlineTest.objects.filter(id=test_id).first()
        if not test:
            return Response({"error": "Test not found."}, status=status.HTTP_404_NOT_FOUND)
        d = request.data
        if d.get("title") is not None:
            test.title = str(d["title"]).strip() or test.title
        if d.get("scheduled_date") is not None:
            parsed = _parse_date(d["scheduled_date"])
            if not parsed:
                return Response({"error": "scheduled_date must be YYYY-MM-DD."}, status=status.HTTP_400_BAD_REQUEST)
            test.scheduled_date = parsed
        if "start_time" in d:
            test.start_time = _parse_time(d.get("start_time"))
        if d.get("duration_minutes") is not None:
            test.duration_minutes = int(_number(d["duration_minutes"], test.duration_minutes)) or test.duration_minutes
        if d.get("total_marks") is not None:
            test.total_marks = _number(d["total_marks"], test.total_marks)
        if "subject_id" in d:
            test.subject_id = d.get("subject_id") or None
        test.save()
        return Response({"success": True, "message": "Test updated successfully."})

    def delete(self, request, test_id: int):
        OnlineTest.objects.filter(id=test_id).delete()
        return Response({"success": True, "message": "Test deleted successfully."})


class TestPaperUploadView(APIView):
    permission_classes = (STAFF,)
    parser_classes = (MultiPartParser, FormParser)

    def post(self, request, test_id: int):
        test = OnlineTest.objects.filter(id=test_id).first()
        if not test:
            return Response({"error": "Test not found."}, status=status.HTTP_404_NOT_FOUND)
        upload = request.FILES.get("paper")
        if not upload:
            return Response({"error": "paper file is required."}, status=status.HTTP_400_BAD_REQUEST)
        test.question_paper.save(upload.name, upload, save=True)
        return Response({
            "success": True,
            "question_paper_url": test.question_paper.url,
            "message": "Question paper uploaded successfully.",
        })


class TestQuestionCreateView(APIView):
    permission_classes = (STAFF,)

    def post(self, request, test_id: int):
        test = OnlineTest.objects.filter(id=test_id).only("id", "mode", "paper_id").first()
        if not test:
            return Response({"error": "Test not found."}, status=status.HTTP_404_NOT_FOUND)
        if test.mode != OnlineTest.Mode.ONLINE and not test.paper_id:
            return Response(
                {"error": "Questions can only be added to ONLINE tests or to tests made from a question paper."},
                status=status.HTTP_400_BAD_REQUEST,
            )
        d = request.data
        required = ("question_text", "option_a", "option_b", "option_c", "option_d", "correct_option")
        if not all(d.get(k) for k in required):
            return Response(
                {"error": "question_text, all four options and correct_option are required."},
                status=status.HTTP_400_BAD_REQUEST,
            )
        if d["correct_option"] not in OPTIONS:
            return Response({"error": "correct_option must be A, B, C or D."}, status=status.HTTP_400_BAD_REQUEST)

        question = OnlineTestQuestion.objects.create(
            test=test,
            question_text=d["question_text"],
            option_a=d["option_a"],
            option_b=d["option_b"],
            option_c=d["option_c"],
            option_d=d["option_d"],
            correct_option=d["correct_option"],
            marks=_number(d.get("marks"), 1) or 1,
            sort_order=OnlineTestQuestion.objects.filter(test=test).count(),
            images=_paths(d.get("images")),
            option_images=[_paths(x, 4) for x in (d.get("option_images") or [])[:4]] if isinstance(d.get("option_images"), list) else [],
            subject_name=_text(d.get("subject_name"), 100),
            chapter=_text(d.get("chapter"), 200),
            concept=_text(d.get("concept"), 200),
            solution=_text(d.get("solution"), 20000),
            solution_images=_paths(d.get("solution_images")),
        )
        _sync_total(test)
        return Response(
            {"success": True, "id": question.id, "message": "Question added successfully."},
            status=status.HTTP_201_CREATED,
        )


class TestQuestionDetailView(APIView):
    permission_classes = (STAFF,)

    def put(self, request, question_id: int):
        question = OnlineTestQuestion.objects.filter(id=question_id).first()
        if not question:
            return Response({"error": "Question not found."}, status=status.HTTP_404_NOT_FOUND)
        d = request.data
        if d.get("correct_option") is not None and d["correct_option"] not in OPTIONS:
            return Response({"error": "correct_option must be A, B, C or D."}, status=status.HTTP_400_BAD_REQUEST)
        for field in ("question_text", "option_a", "option_b", "option_c", "option_d", "correct_option"):
            if d.get(field) is not None:
                setattr(question, field, d[field])
        if d.get("marks") is not None:
            question.marks = _number(d["marks"], question.marks)
        question.save()
        _sync_total(question.test)
        return Response({"success": True, "message": "Question updated successfully."})

    def delete(self, request, question_id: int):
        question = OnlineTestQuestion.objects.select_related("test").filter(id=question_id).first()
        if question:
            test = question.test
            question.delete()
            _sync_total(test)
        return Response({"success": True, "message": "Question removed successfully."})


class TestSubmitView(APIView):
    permission_classes = (IsAuthenticated,)

    def post(self, request, test_id: int):
        profile = _student_profile(request.user)
        is_staff = request.user.role in (Role.ADMIN, Role.PRINCIPAL, Role.TEACHER)
        if not profile and not is_staff:
            return Response(
                {"error": "Only students and teaching staff can submit tests."},
                status=status.HTTP_403_FORBIDDEN,
            )

        test = OnlineTest.objects.filter(id=test_id).first()
        if not test:
            return Response({"error": "Test not found."}, status=status.HTTP_404_NOT_FOUND)
        if test.mode != OnlineTest.Mode.ONLINE:
            return Response(
                {"error": "Only ONLINE tests accept digital submissions."},
                status=status.HTTP_400_BAD_REQUEST,
            )

        if profile:
            # A student may only submit for themselves, and only for their own class.
            target = profile
            if profile.school_class_id not in test.class_ids():
                return Response({"error": "This test is not for your class."}, status=status.HTTP_403_FORBIDDEN)
            blocked = _student_block(test, submitting=True)
            if blocked:
                return Response({"error": blocked}, status=status.HTTP_403_FORBIDDEN)
        else:
            student_id = request.data.get("student_id")
            if not student_id:
                return Response({"error": "student_id is required."}, status=status.HTTP_400_BAD_REQUEST)
            target = StudentProfile.objects.filter(id=student_id).first()
            if not target or target.school_class_id not in test.class_ids():
                return Response({"error": "Student not found in this class."}, status=status.HTTP_404_NOT_FOUND)

        answers = request.data.get("answers") or {}
        if not isinstance(answers, dict):
            answers = {}
        # Answers arrive keyed by question id; JSON keys are strings, so compare as strings.
        marks_obtained = sum(
            float(q.marks)
            for q in test.questions.all()
            if str(answers.get(str(q.id), "")) == q.correct_option
        )
        # Time on each question, kept to the questions of this test and to sensible numbers.
        raw_stats = request.data.get("stats")
        stats: dict = {}
        if isinstance(raw_stats, dict):
            for q in test.questions.all():
                one = raw_stats.get(str(q.id))
                if isinstance(one, dict):
                    try:
                        secs = max(0, min(int(float(one.get("secs") or 0)), 86400))
                    except (TypeError, ValueError):
                        secs = 0
                    stats[str(q.id)] = {"secs": secs, "visited": bool(one.get("visited")), "marked": bool(one.get("marked"))}
        fields = {
            "marks_obtained": marks_obtained,
            "answers": answers,
            "stats": stats,
            "submitted_at": timezone.now(),
        }
        if profile:
            # One attempt per student. The unique constraint also stops a double-click race.
            try:
                with transaction.atomic():
                    submission = OnlineTestSubmission.objects.create(test=test, student=target, **fields)
            except IntegrityError:
                return Response({"error": "You have already submitted this test."}, status=status.HTTP_409_CONFLICT)
        else:
            # Staff may record or correct a student's answer sheet.
            submission, _ = OnlineTestSubmission.objects.update_or_create(
                test=test, student=target, defaults=fields
            )
        return Response({
            "success": True,
            "marks_obtained": marks_obtained,
            "total_marks": test.total_marks,
            "message": "Test submitted and auto-graded successfully.",
        })


class TestResultsView(APIView):
    permission_classes = (STAFF,)

    def get(self, request, test_id: int):
        qs = (
            OnlineTestSubmission.objects.select_related("student__user")
            .filter(test_id=test_id)
            .order_by("-marks_obtained", "student__roll_number")
        )
        return Response({"results": [_submission_row(s, with_answers=False) for s in qs]})


class TestMySubmissionView(APIView):
    permission_classes = (IsAuthenticated,)

    def get(self, request, test_id: int):
        profile = _student_profile(request.user)
        if profile:
            target = profile
        else:
            student_id = request.query_params.get("student_id")
            if request.user.role not in (Role.ADMIN, Role.PRINCIPAL, Role.TEACHER):
                return Response({"error": "Access denied."}, status=status.HTTP_403_FORBIDDEN)
            if not student_id:
                return Response({"error": "student_id is required."}, status=status.HTTP_400_BAD_REQUEST)
            target = StudentProfile.objects.filter(id=student_id).first()
            if not target:
                return Response({"submission": None})
        submission = (
            OnlineTestSubmission.objects.select_related("student__user")
            .filter(test_id=test_id, student=target)
            .first()
        )
        return Response({
            "submission": _submission_row(submission, with_answers=True) if submission else None,
        })


class TestMyAnalysisView(APIView):
    """Everything about one submitted test for the analysis page: each question with the answer given, the right
    answer, the solution, the time spent, and how the rest of the class did. A student sees only their own."""

    permission_classes = (IsAuthenticated,)

    def get(self, request, test_id: int):
        profile = _student_profile(request.user)
        if profile:
            target = profile
        else:
            if request.user.role not in (Role.ADMIN, Role.PRINCIPAL, Role.TEACHER):
                return Response({"error": "Access denied."}, status=status.HTTP_403_FORBIDDEN)
            target = StudentProfile.objects.filter(id=request.query_params.get("student_id")).first()
            if not target:
                return Response({"error": "student_id is required."}, status=status.HTTP_400_BAD_REQUEST)
        test = OnlineTest.objects.select_related("subject").filter(id=test_id).first()
        if not test or target.school_class_id not in test.class_ids():
            return Response({"error": "Test not found."}, status=status.HTTP_404_NOT_FOUND)
        mine = OnlineTestSubmission.objects.filter(test=test, student=target).first()
        if not mine or not mine.submitted_at:
            return Response({"error": "Submit the test to see the analysis."}, status=status.HTTP_404_NOT_FOUND)

        everyone = list(OnlineTestSubmission.objects.filter(test=test, submitted_at__isnull=False))
        rows = []
        for n, q in enumerate(test.questions.all(), start=1):
            qid = str(q.id)
            given = str((mine.answers or {}).get(qid, "") or "")
            st = (mine.stats or {}).get(qid, {})
            right = sum(1 for s in everyone if str((s.answers or {}).get(qid, "") or "") == q.correct_option)
            times = [int(((s.stats or {}).get(qid) or {}).get("secs") or 0) for s in everyone]
            rows.append({
                "n": n, "id": q.id, "text": q.question_text,
                "options": {"A": q.option_a, "B": q.option_b, "C": q.option_c, "D": q.option_d},
                "images": q.images or [], "option_images": q.option_images or [],
                "subject": q.subject_name or (test.subject.name if test.subject_id else "General"),
                "chapter": q.chapter, "concept": q.concept,
                "key": q.correct_option, "solution": q.solution, "solution_images": q.solution_images or [],
                "marks": q.marks, "marked": given or "-",
                "status": "skipped" if not given else ("correct" if given == q.correct_option else "wrong"),
                "secs": int(st.get("secs") or 0), "visited": bool(st.get("visited")) or bool(given) or test.mode == OnlineTest.Mode.OFFLINE,
                "flagged": bool(st.get("marked")),
                "batch_right_pct": round(100 * right / len(everyone), 1) if everyone else 0,
                "batch_avg_secs": round(sum(times) / len(times)) if times else 0,
            })
        return Response({
            "test": {"id": test.id, "title": test.title, "duration_minutes": test.duration_minutes, "total_marks": sum(r["marks"] for r in rows) or test.total_marks},
            "marks_obtained": mine.marks_obtained,
            "time_used_secs": sum(r["secs"] for r in rows),
            "class_size": len(everyone),
            "questions": rows,
        })
