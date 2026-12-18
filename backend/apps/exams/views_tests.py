"""Class tests (/api/tests/*) and board-exam marks (/api/board-marks/*) endpoints."""
from __future__ import annotations

import json
from datetime import date, datetime, time, timedelta

from django.db import IntegrityError, transaction
from django.db.models import Count, F
from django.utils import timezone
from drf_spectacular.utils import extend_schema
from rest_framework import serializers, status
from rest_framework.parsers import FormParser, JSONParser, MultiPartParser
from rest_framework.permissions import IsAuthenticated
from rest_framework.response import Response
from rest_framework.views import APIView

from apps.academics.models import StudentProfile
from apps.academics.utils import resolve_hod_department_id
from apps.common.audit import log_audit
from apps.common.permissions import IsTeachingStaff
from apps.common.storage import save_uploaded_media
from apps.exams.models import EvaluatedPaper, Exam, ExamSubject, StudentMark, Test, TestQuestion, TestSubmission
from apps.exams.utils import as_row, competition_rank, prefixed_id, to_number, user_student_id

DICT_SCHEMA = {"200": serializers.DictField()}
BOARD_EXAM_TYPE = "Board Exam"
TEST_QUESTION_PUBLIC_FIELDS = ("id", "question_text", "option_a", "option_b", "option_c", "option_d", "marks", "sort_order")
# Answers sent right as the countdown ends still count if they arrive within this margin.
SUBMIT_GRACE = timedelta(minutes=2)


def _parse_clock(value: str | None) -> time | None:
    text = (value or "").strip().upper()
    for fmt in ("%H:%M", "%H:%M:%S", "%I:%M %p", "%I:%M%p"):
        try:
            return datetime.strptime(text, fmt).time()
        except ValueError:
            continue
    return None


def online_window(test: Test) -> tuple[datetime | None, datetime | None]:
    """When an online test opens and closes, in campus time.

    It opens on ``scheduled_date`` at ``start_time`` (midnight if no start time is set) and closes
    ``duration_minutes`` after ``start_time``; without a start time it stays open once it opens.
    An unreadable date gives ``(None, None)``: no time limits, as before this rule existed.
    """
    try:
        day = date.fromisoformat(str(test.scheduled_date).strip()[:10])
    except ValueError:
        return None, None
    start = _parse_clock(test.start_time)
    opens = timezone.make_aware(datetime.combine(day, start or time(0, 0)))
    closes = opens + timedelta(minutes=test.duration_minutes or 0) if start else None
    return opens, closes


def _student_test_block(test: Test, *, submitting: bool) -> str | None:
    """Why a student may not open (or submit) this online test right now, or None if allowed."""
    if test.status == Test.Status.CANCELLED:
        return "This test was cancelled."
    opens, closes = online_window(test)
    now = timezone.now()
    if opens and now < opens:
        return f"This test opens at {timezone.localtime(opens):%d %b %Y, %I:%M %p}."
    if submitting:
        if test.status == Test.Status.COMPLETED:
            return "This test is closed."
        if closes and now > closes + SUBMIT_GRACE:
            return "Time is over: this test no longer accepts answers."
    return None


def _test_row(test: Test, **extra) -> dict:
    opens, closes = online_window(test) if test.mode == Test.Mode.ONLINE else (None, None)
    return as_row(
        test,
        class_name=test.class_ref.name,
        batch_name=test.batch.name,
        subject_name=test.subject.name if test.subject_id else None,
        opens_at=opens.isoformat() if opens else None,
        closes_at=closes.isoformat() if closes else None,
        **extra,
    )


# ---------------------------------------------------------------------------
# /api/tests/*
# ---------------------------------------------------------------------------


class TestListCreateView(APIView):
    permission_classes = (IsAuthenticated,)

    def get_permissions(self):
        if self.request.method == "POST":
            return [IsTeachingStaff()]
        return super().get_permissions()

    @extend_schema(responses=DICT_SCHEMA, tags=["tests"])
    def get(self, request):
        qp = request.query_params
        qs = (
            Test.objects.select_related("class_ref", "batch", "subject")
            .filter(branch_id=qp.get("branch_id") or request.user.branch_id)
            .annotate(questionCount=Count("questions", distinct=True), submissionCount=Count("submissions", distinct=True))
        )
        if qp.get("mode"):
            qs = qs.filter(mode=qp["mode"])
        if qp.get("class_id"):
            qs = qs.filter(class_ref_id=qp["class_id"])
        if qp.get("batch_id"):
            qs = qs.filter(batch_id=qp["batch_id"])
        if qp.get("status"):
            qs = qs.filter(status=qp["status"])
        hod_dept = resolve_hod_department_id(request.user)
        if hod_dept:
            qs = qs.filter(subject__department_id=hod_dept)
        rows = list(qs.order_by("-scheduled_date"))
        extra: dict[str, dict] = {t.id: {} for t in rows}
        student_id = user_student_id(request.user)
        if student_id:
            # One query instead of one /my-submission request per test from every student's browser.
            mine = {
                s.test_id: as_row(s)
                for s in TestSubmission.objects.filter(student_id=student_id, test_id__in=list(extra))
            }
            for test_id in extra:
                extra[test_id]["my_submission"] = mine.get(test_id)
        tests = [
            _test_row(t, questionCount=t.questionCount, submissionCount=t.submissionCount, **extra[t.id])
            for t in rows
        ]
        return Response({"tests": tests})

    @extend_schema(request=serializers.DictField(), responses=DICT_SCHEMA, tags=["tests"])
    def post(self, request):
        d = request.data
        title, mode = d.get("title"), d.get("mode")
        if not title or not mode or not d.get("class_id") or not d.get("batch_id") or not d.get("scheduled_date"):
            return Response(
                {"error": "title, mode, class_id, batch_id and scheduled_date are required."},
                status=status.HTTP_400_BAD_REQUEST,
            )
        if mode not in ("ONLINE", "OFFLINE"):
            return Response({"error": "mode must be ONLINE or OFFLINE."}, status=status.HTTP_400_BAD_REQUEST)

        test = Test.objects.create(
            id=prefixed_id("test"),
            branch_id=d.get("branch_id") or request.user.branch_id,
            title=title,
            mode=mode,
            class_ref_id=d["class_id"],
            batch_id=d["batch_id"],
            subject_id=d.get("subject_id") or None,
            scheduled_date=d["scheduled_date"],
            start_time=d.get("start_time") or None,
            duration_minutes=int(to_number(d.get("duration_minutes"), 60) or 60),
            total_marks=to_number(d.get("total_marks"), 100) or 100,
            status=Test.Status.SCHEDULED,
            created_by=request.user,
        )
        log_audit(request, "TEST_CREATED", "tests", test.id, {
            "title": title, "mode": mode, "class_id": d["class_id"], "batch_id": d["batch_id"],
            "scheduled_date": d["scheduled_date"],
        })
        label = "Online" if mode == "ONLINE" else "Offline"
        return Response(
            {"success": True, "id": test.id, "message": f"{label} test created successfully."},
            status=status.HTTP_201_CREATED,
        )


class TestDetailView(APIView):
    permission_classes = (IsAuthenticated,)

    def get_permissions(self):
        if self.request.method in ("PUT", "DELETE"):
            return [IsTeachingStaff()]
        return super().get_permissions()

    @extend_schema(responses=DICT_SCHEMA, tags=["tests"])
    def get(self, request, test_id: str):
        test = Test.objects.select_related("class_ref", "batch", "subject").filter(id=test_id).first()
        if not test:
            return Response({"error": "Test not found."}, status=status.HTTP_404_NOT_FOUND)
        questions: list[dict] = []
        if test.mode == Test.Mode.ONLINE:
            if request.user.role == "STUDENT":
                blocked = _student_test_block(test, submitting=False)
                if blocked:
                    return Response({"error": blocked}, status=status.HTTP_403_FORBIDDEN)
            fields = list(TEST_QUESTION_PUBLIC_FIELDS)
            if request.user.role != "STUDENT":
                fields.append("correct_option")
            questions = list(TestQuestion.objects.filter(test_id=test_id).order_by("sort_order").values(*fields))
        # server_time lets the browser's countdown ignore a wrong clock on the student's device.
        return Response({"test": _test_row(test), "questions": questions, "server_time": timezone.now().isoformat()})

    @extend_schema(request=serializers.DictField(), responses=DICT_SCHEMA, tags=["tests"])
    def put(self, request, test_id: str):
        test = Test.objects.filter(id=test_id).first()
        if not test:
            return Response({"error": "Test not found."}, status=status.HTTP_404_NOT_FOUND)
        d = request.data
        for field in ("title", "scheduled_date", "start_time", "status"):
            if d.get(field) is not None:
                setattr(test, field, d[field])
        if d.get("duration_minutes") is not None:
            test.duration_minutes = int(to_number(d["duration_minutes"], test.duration_minutes))
        if d.get("total_marks") is not None:
            test.total_marks = to_number(d["total_marks"], test.total_marks)
        test.save()
        log_audit(request, "TEST_UPDATED", "tests", test_id, {"title": d.get("title"), "status": d.get("status")})
        return Response({"success": True, "message": "Test updated successfully."})

    @extend_schema(responses=DICT_SCHEMA, tags=["tests"])
    def delete(self, request, test_id: str):
        Test.objects.filter(id=test_id).delete()
        log_audit(request, "TEST_DELETED", "tests", test_id, {})
        return Response({"success": True, "message": "Test deleted successfully."})


class TestPaperUploadView(APIView):
    permission_classes = (IsTeachingStaff,)
    parser_classes = (MultiPartParser, FormParser)

    @extend_schema(request=None, responses=DICT_SCHEMA, tags=["tests"])
    def post(self, request, test_id: str):
        upload = request.FILES.get("paper")
        if not upload:
            return Response({"error": "paper file is required."}, status=status.HTTP_400_BAD_REQUEST)
        file_url = save_uploaded_media("question_papers", upload.name, upload)
        Test.objects.filter(id=test_id).update(question_paper_url=file_url)
        log_audit(request, "TEST_PAPER_UPLOADED", "tests", test_id, {"fileUrl": file_url})
        return Response({"success": True, "fileUrl": file_url, "message": "Question paper uploaded successfully."})


class TestQuestionCreateView(APIView):
    permission_classes = (IsTeachingStaff,)

    @extend_schema(request=serializers.DictField(), responses=DICT_SCHEMA, tags=["tests"])
    def post(self, request, test_id: str):
        test = Test.objects.filter(id=test_id).only("mode").first()
        if not test:
            return Response({"error": "Test not found."}, status=status.HTTP_404_NOT_FOUND)
        if test.mode != Test.Mode.ONLINE:
            return Response({"error": "Questions can only be added to ONLINE tests."}, status=status.HTTP_400_BAD_REQUEST)
        d = request.data
        required = ("question_text", "option_a", "option_b", "option_c", "option_d", "correct_option")
        if not all(d.get(k) for k in required):
            return Response(
                {"error": "question_text, all four options and correct_option are required."},
                status=status.HTTP_400_BAD_REQUEST,
            )
        if d["correct_option"] not in ("A", "B", "C", "D"):
            return Response({"error": "correct_option must be A, B, C or D."}, status=status.HTTP_400_BAD_REQUEST)

        question = TestQuestion.objects.create(
            id=prefixed_id("tq"),
            test_id=test_id,
            question_text=d["question_text"],
            option_a=d["option_a"],
            option_b=d["option_b"],
            option_c=d["option_c"],
            option_d=d["option_d"],
            correct_option=d["correct_option"],
            marks=to_number(d.get("marks"), 1) or 1,
            sort_order=TestQuestion.objects.filter(test_id=test_id).count(),
        )
        log_audit(request, "TEST_QUESTION_ADDED", "test_questions", question.id, {"test_id": test_id})
        return Response(
            {"success": True, "id": question.id, "message": "Question added successfully."},
            status=status.HTTP_201_CREATED,
        )


class TestQuestionDetailView(APIView):
    permission_classes = (IsTeachingStaff,)

    @extend_schema(request=serializers.DictField(), responses=DICT_SCHEMA, tags=["tests"])
    def put(self, request, question_id: str):
        d = request.data
        updates = {
            k: d[k]
            for k in ("question_text", "option_a", "option_b", "option_c", "option_d", "correct_option")
            if d.get(k) is not None
        }
        if d.get("marks") is not None:
            updates["marks"] = to_number(d["marks"], 1)
        if updates.get("correct_option") and updates["correct_option"] not in ("A", "B", "C", "D"):
            return Response({"error": "correct_option must be A, B, C or D."}, status=status.HTTP_400_BAD_REQUEST)
        if updates:
            TestQuestion.objects.filter(id=question_id).update(**updates)
        log_audit(request, "TEST_QUESTION_UPDATED", "test_questions", question_id, {})
        return Response({"success": True, "message": "Question updated successfully."})

    @extend_schema(responses=DICT_SCHEMA, tags=["tests"])
    def delete(self, request, question_id: str):
        TestQuestion.objects.filter(id=question_id).delete()
        log_audit(request, "TEST_QUESTION_DELETED", "test_questions", question_id, {})
        return Response({"success": True, "message": "Question removed successfully."})


class TestSubmitView(APIView):
    permission_classes = (IsAuthenticated,)

    @extend_schema(request=serializers.DictField(), responses=DICT_SCHEMA, tags=["tests"])
    def post(self, request, test_id: str):
        is_student = request.user.role == "STUDENT"
        if not is_student and not IsTeachingStaff().has_permission(request, self):
            return Response(
                {"error": "Only students and teaching staff can submit tests."},
                status=status.HTTP_403_FORBIDDEN,
            )
        own_student_id = user_student_id(request.user)
        target_student_id = request.data.get("student_id") or own_student_id
        if not target_student_id:
            return Response({"error": "student_id is required."}, status=status.HTTP_400_BAD_REQUEST)
        if is_student and own_student_id != target_student_id:
            return Response(
                {"error": "Access denied: you can only submit your own test."},
                status=status.HTTP_403_FORBIDDEN,
            )
        test = Test.objects.filter(id=test_id).first()
        if not test:
            return Response({"error": "Test not found."}, status=status.HTTP_404_NOT_FOUND)
        if test.mode != Test.Mode.ONLINE:
            return Response({"error": "Only ONLINE tests accept digital submissions."}, status=status.HTTP_400_BAD_REQUEST)
        if is_student:
            blocked = _student_test_block(test, submitting=True)
            if blocked:
                return Response({"error": blocked}, status=status.HTTP_403_FORBIDDEN)
            if TestSubmission.objects.filter(test_id=test_id, student_id=target_student_id).exists():
                return Response({"error": "You have already submitted this test."}, status=status.HTTP_409_CONFLICT)

        answers = request.data.get("answers") or {}
        if not isinstance(answers, dict):
            answers = {}
        marks_obtained = sum(
            float(q.marks)
            for q in TestQuestion.objects.filter(test_id=test_id).only("id", "correct_option", "marks")
            if answers.get(q.id) == q.correct_option
        )
        fields = {
            "marks_obtained": marks_obtained,
            "answers_json": json.dumps(answers),
            "submitted_at": timezone.now(),
        }
        if is_student:
            # One attempt per student. The unique (test, student) constraint also stops a double-click race.
            try:
                with transaction.atomic():
                    submission = TestSubmission.objects.create(
                        id=prefixed_id("tsub"), test_id=test_id, student_id=target_student_id, **fields
                    )
            except IntegrityError:
                return Response({"error": "You have already submitted this test."}, status=status.HTTP_409_CONFLICT)
        else:
            # Teaching staff may record or correct a student's answer sheet.
            submission, _ = TestSubmission.objects.update_or_create(
                test_id=test_id,
                student_id=target_student_id,
                defaults=fields,
                create_defaults={"id": prefixed_id("tsub"), **fields},
            )
        log_audit(request, "TEST_SUBMITTED", "test_submissions", submission.id, {
            "test_id": test_id, "student_id": target_student_id, "marksObtained": marks_obtained,
        })
        return Response({
            "success": True,
            "marksObtained": marks_obtained,
            "totalMarks": test.total_marks,
            "message": "Test submitted and auto-graded successfully.",
        })


class TestResultsView(APIView):
    permission_classes = (IsAuthenticated,)

    @extend_schema(responses=DICT_SCHEMA, tags=["tests"])
    def get(self, request, test_id: str):
        qs = TestSubmission.objects.select_related("student").filter(test_id=test_id).order_by(
            F("marks_obtained").desc(nulls_last=True)
        )
        results = [
            as_row(s, student_name=s.student.name, register_number=s.student.register_number) for s in qs
        ]
        return Response({"results": results})


class TestMySubmissionView(APIView):
    permission_classes = (IsAuthenticated,)

    @extend_schema(responses=DICT_SCHEMA, tags=["tests"])
    def get(self, request, test_id: str):
        own_student_id = user_student_id(request.user)
        student_id = request.query_params.get("student_id") or own_student_id
        if not student_id:
            return Response({"error": "student_id could not be resolved."}, status=status.HTTP_400_BAD_REQUEST)
        if request.user.role == "STUDENT" and own_student_id != student_id:
            return Response(
                {"error": "Access denied: you can only view your own submission."},
                status=status.HTTP_403_FORBIDDEN,
            )
        submission = TestSubmission.objects.filter(test_id=test_id, student_id=student_id).first()
        return Response({"submission": as_row(submission) if submission else None})


# ---------------------------------------------------------------------------
# /api/board-marks/*
# ---------------------------------------------------------------------------

IsBoardCycleEditor = IsTeachingStaff  # TEACHER, HOD, ADMIN, PRINCIPAL


class BoardMarksEditorPermission(IsAuthenticated):
    """TEACHER, HOD, ADMIN (Express excluded PRINCIPAL for marks entry)."""

    def has_permission(self, request, view) -> bool:
        return super().has_permission(request, view) and request.user.role in ("TEACHER", "HOD", "ADMIN")


class BoardCycleListCreateView(APIView):
    permission_classes = (IsAuthenticated,)

    def get_permissions(self):
        if self.request.method == "POST":
            return [IsBoardCycleEditor()]
        return super().get_permissions()

    @extend_schema(responses=DICT_SCHEMA, tags=["board-marks"])
    def get(self, request):
        qs = Exam.objects.filter(
            branch_id=request.query_params.get("branch_id") or request.user.branch_id,
            exam_type=BOARD_EXAM_TYPE,
        )
        if request.query_params.get("academic_year"):
            qs = qs.filter(academic_year=request.query_params["academic_year"])
        return Response({"cycles": [as_row(e) for e in qs.order_by("-start_date")]})

    @extend_schema(request=serializers.DictField(), responses=DICT_SCHEMA, tags=["board-marks"])
    def post(self, request):
        d = request.data
        if not all(d.get(k) for k in ("name", "academic_year", "start_date", "end_date")):
            return Response(
                {"error": 'name (e.g. "Cycle 1"), academic_year, start_date and end_date are required.'},
                status=status.HTTP_400_BAD_REQUEST,
            )
        exam = Exam.objects.create(
            id=prefixed_id("exam-board"),
            branch_id=d.get("branch_id") or request.user.branch_id,
            name=d["name"],
            exam_type=BOARD_EXAM_TYPE,
            academic_year=d["academic_year"],
            start_date=d["start_date"],
            end_date=d["end_date"],
        )
        log_audit(request, "BOARD_CYCLE_CREATED", "exams", exam.id, {"name": d["name"], "academic_year": d["academic_year"]})
        return Response(
            {"success": True, "id": exam.id, "message": "Board exam cycle created successfully."},
            status=status.HTTP_201_CREATED,
        )


class BoardCycleDetailView(APIView):
    permission_classes = (IsBoardCycleEditor,)

    @extend_schema(request=serializers.DictField(), responses=DICT_SCHEMA, tags=["board-marks"])
    def put(self, request, exam_id: str):
        d = request.data
        name = str(d.get("name") or "").strip()
        start_date, end_date = d.get("start_date"), d.get("end_date")
        if not name or not start_date or not end_date:
            return Response({"error": "name, start_date and end_date are required."}, status=status.HTTP_400_BAD_REQUEST)
        if str(end_date) < str(start_date):
            return Response({"error": "End date cannot be before the start date."}, status=status.HTTP_400_BAD_REQUEST)
        updates = {"name": name, "start_date": start_date, "end_date": end_date}
        if d.get("academic_year"):
            updates["academic_year"] = d["academic_year"]
        Exam.objects.filter(id=exam_id, exam_type=BOARD_EXAM_TYPE).update(**updates)
        log_audit(request, "BOARD_CYCLE_UPDATED", "exams", exam_id, {"name": name, "start_date": start_date, "end_date": end_date})
        return Response({"success": True})


class BoardCycleSubjectsView(APIView):
    permission_classes = (IsAuthenticated,)

    def get_permissions(self):
        if self.request.method == "POST":
            return [BoardMarksEditorPermission()]
        return super().get_permissions()

    @extend_schema(responses=DICT_SCHEMA, tags=["board-marks"])
    def get(self, request, exam_id: str):
        qs = ExamSubject.objects.select_related("subject", "class_ref").filter(exam_id=exam_id).order_by("subject__name")
        subjects = [
            as_row(es, subject_name=es.subject.name, subject_code=es.subject.code, class_name=es.class_ref.name)
            for es in qs
        ]
        return Response({"subjects": subjects})

    @extend_schema(request=serializers.DictField(), responses=DICT_SCHEMA, tags=["board-marks"])
    def post(self, request, exam_id: str):
        d = request.data
        if not d.get("subject_id") or not d.get("class_id"):
            return Response({"error": "subject_id and class_id are required."}, status=status.HTTP_400_BAD_REQUEST)
        es = ExamSubject.objects.create(
            id=prefixed_id("es-board"),
            exam_id=exam_id,
            subject_id=d["subject_id"],
            class_ref_id=d["class_id"],
            max_marks=to_number(d.get("max_marks"), 100) or 100,
            passing_marks=to_number(d.get("passing_marks"), 35) or 35,
            exam_date=d.get("exam_date") or None,
        )
        log_audit(request, "BOARD_CYCLE_SUBJECT_ADDED", "exam_subjects", es.id, {
            "examId": exam_id, "subject_id": d["subject_id"], "class_id": d["class_id"],
        })
        return Response(
            {"success": True, "id": es.id, "message": "Subject added to cycle successfully."},
            status=status.HTTP_201_CREATED,
        )


class BoardCycleSubjectDetailView(APIView):
    permission_classes = (BoardMarksEditorPermission,)

    @extend_schema(request=serializers.DictField(), responses=DICT_SCHEMA, tags=["board-marks"])
    def put(self, request, exam_id: str, exam_subject_id: str):
        d = request.data
        updates: dict = {"exam_date": d.get("exam_date") or None}
        if to_number(d.get("max_marks")):
            updates["max_marks"] = to_number(d["max_marks"])
        if to_number(d.get("passing_marks")):
            updates["passing_marks"] = to_number(d["passing_marks"])
        ExamSubject.objects.filter(id=exam_subject_id, exam_id=exam_id).update(**updates)
        log_audit(request, "BOARD_CYCLE_SUBJECT_UPDATED", "exam_subjects", exam_subject_id, {
            "exam_date": d.get("exam_date"), "max_marks": d.get("max_marks"),
        })
        return Response({"success": True})


def _recompute_class_ranks(exam_subject_id: str) -> None:
    marks = list(StudentMark.objects.filter(exam_subject_id=exam_subject_id).only("id", "marks_obtained"))
    ranks = competition_rank([float(m.marks_obtained or 0) for m in marks])
    for mark, rank in zip(marks, ranks):
        mark.rank_in_class = rank
    StudentMark.objects.bulk_update(marks, ["rank_in_class"])


class BoardMarksEntryView(APIView):
    permission_classes = (BoardMarksEditorPermission,)

    @extend_schema(responses=DICT_SCHEMA, tags=["board-marks"])
    def get(self, request, exam_subject_id: str):
        es = ExamSubject.objects.select_related("subject", "class_ref", "exam").filter(id=exam_subject_id).first()
        if not es:
            return Response({"error": "Cycle subject not found."}, status=status.HTTP_404_NOT_FOUND)

        qs = StudentProfile.objects.select_related("section", "batch").filter(class_ref_id=es.class_ref_id, is_active=True)
        if request.query_params.get("section_id"):
            qs = qs.filter(section_id=request.query_params["section_id"])
        if request.query_params.get("batch_id"):
            qs = qs.filter(batch_id=request.query_params["batch_id"])
        qs = qs.order_by("register_number", "name")

        marks = {m.student_id: m for m in StudentMark.objects.filter(exam_subject_id=exam_subject_id)}
        papers = dict(EvaluatedPaper.objects.filter(exam_subject_id=exam_subject_id).values_list("student_id", "file_url"))
        students = []
        for sp in qs:
            m = marks.get(sp.id)
            students.append({
                "student_id": sp.id,
                "register_number": sp.register_number,
                "name": sp.name,
                "section_name": sp.section.name,
                "batch_name": sp.batch.name if sp.batch_id else None,
                "marks_id": m.id if m else None,
                "marks_obtained": m.marks_obtained if m else None,
                "grade": m.grade if m else None,
                "teacher_remarks": m.teacher_remarks if m else None,
                "evaluated_paper_url": papers.get(sp.id),
            })
        exam_subject = as_row(es, subject_name=es.subject.name, class_name=es.class_ref.name, exam_name=es.exam.name)
        return Response({"examSubject": exam_subject, "students": students})

    @extend_schema(request=serializers.DictField(), responses=DICT_SCHEMA, tags=["board-marks"])
    def post(self, request, exam_subject_id: str):
        records = request.data.get("records")
        if not isinstance(records, list) or not records:
            return Response({"error": "records array is required."}, status=status.HTTP_400_BAD_REQUEST)
        es = ExamSubject.objects.filter(id=exam_subject_id).only("class_ref_id", "max_marks").first()
        if not es:
            return Response({"error": "Cycle subject not found."}, status=status.HTTP_404_NOT_FOUND)

        with transaction.atomic():
            for r in records:
                if not isinstance(r, dict) or not r.get("student_id"):
                    continue
                marks_obtained = to_number(r.get("marks_obtained"))
                if marks_obtained is None:
                    continue
                values = {
                    "marks_obtained": marks_obtained,
                    "grade": r.get("grade") or None,
                    "teacher_remarks": r.get("teacher_remarks") or None,
                }
                StudentMark.objects.update_or_create(
                    exam_subject_id=exam_subject_id,
                    student_id=r["student_id"],
                    defaults=values,
                    create_defaults={"id": prefixed_id("sm"), **values},
                )
            _recompute_class_ranks(exam_subject_id)

        log_audit(request, "BOARD_MARKS_SAVED", "student_marks", exam_subject_id, {
            "count": len(records), "class_id": es.class_ref_id,
        })
        return Response({"success": True, "message": "Board marks saved successfully."})


class BoardMarksScopeView(APIView):
    permission_classes = (IsAuthenticated,)

    @extend_schema(responses=DICT_SCHEMA, tags=["board-marks"])
    def get(self, request):
        branch_id = request.query_params.get("branch_id") or request.user.branch_id
        rows = (
            StudentProfile.objects.filter(class_ref__branch_id=branch_id, is_active=True)
            .values("section_id", "batch_id", class_id=F("class_ref_id"))
            .annotate(students=Count("id"))
            .order_by()
        )
        return Response({"scope": list(rows)})


class BoardMarksSetupView(APIView):
    permission_classes = (BoardMarksEditorPermission,)

    @extend_schema(request=serializers.DictField(), responses=DICT_SCHEMA, tags=["board-marks"])
    def post(self, request):
        d = request.data
        name = str(d.get("exam_name") or "").strip()
        exam_date, subject_id, class_id = d.get("exam_date"), d.get("subject_id"), d.get("class_id")
        max_marks = to_number(d.get("max_marks"))
        passing = to_number(d.get("passing_marks") if d.get("passing_marks") is not None else 35)
        if not name or not subject_id or not class_id or not exam_date:
            return Response({"error": "Exam name, date, subject and class are required."}, status=status.HTTP_400_BAD_REQUEST)
        if max_marks is None or max_marks <= 0:
            return Response({"error": "Max marks must be a number above zero."}, status=status.HTTP_400_BAD_REQUEST)
        if passing is None or passing < 0 or passing > max_marks:
            return Response({"error": "Passing marks must be between 0 and the max marks."}, status=status.HTTP_400_BAD_REQUEST)

        branch_id = d.get("branch_id") or request.user.branch_id
        with transaction.atomic():
            exam = (
                Exam.objects.select_for_update()
                .filter(branch_id=branch_id, exam_type=BOARD_EXAM_TYPE, name__iexact=name)
                .order_by("-start_date")
                .first()
            )
            if not exam:
                exam = Exam.objects.create(
                    id=prefixed_id("exam-board"),
                    branch_id=branch_id,
                    name=name,
                    exam_type=BOARD_EXAM_TYPE,
                    academic_year=d.get("academic_year") or "2026-27",
                    start_date=exam_date,
                    end_date=exam_date,
                )
            else:
                exam.start_date = min(exam.start_date, str(exam_date))
                exam.end_date = max(exam.end_date, str(exam_date))
                exam.save(update_fields=["start_date", "end_date"])

            es = ExamSubject.objects.filter(exam_id=exam.id, subject_id=subject_id, class_ref_id=class_id).first()
            if es:
                es.max_marks, es.passing_marks, es.exam_date = max_marks, passing, exam_date
                es.save(update_fields=["max_marks", "passing_marks", "exam_date"])
            else:
                es = ExamSubject.objects.create(
                    id=prefixed_id("es-board"),
                    exam_id=exam.id,
                    subject_id=subject_id,
                    class_ref_id=class_id,
                    max_marks=max_marks,
                    passing_marks=passing,
                    exam_date=exam_date,
                )
        log_audit(request, "BOARD_EXAM_SETUP", "exam_subjects", es.id, {
            "exam_name": name, "class_id": class_id, "subject_id": subject_id,
        })
        return Response({"success": True, "examId": exam.id, "examSubjectId": es.id})


class BoardPaperUploadView(APIView):
    permission_classes = (BoardMarksEditorPermission,)
    parser_classes = (MultiPartParser, FormParser, JSONParser)

    @extend_schema(request=None, responses=DICT_SCHEMA, tags=["board-marks"])
    def post(self, request, exam_subject_id: str, student_id: str):
        upload = request.FILES.get("paper")
        if not upload:
            return Response({"error": "paper file is required."}, status=status.HTTP_400_BAD_REQUEST)
        file_url = save_uploaded_media("evaluated_papers", upload.name, upload)
        values = {"file_url": file_url, "uploaded_by": request.user, "uploaded_at": timezone.now()}
        paper, _ = EvaluatedPaper.objects.update_or_create(
            student_id=student_id,
            exam_subject_id=exam_subject_id,
            defaults=values,
            create_defaults={"id": prefixed_id("ep-board"), **values},
        )
        log_audit(request, "BOARD_EVALUATED_PAPER_UPLOADED", "evaluated_papers", paper.id, {
            "studentId": student_id, "examSubjectId": exam_subject_id,
        })
        return Response({"success": True, "fileUrl": file_url, "message": "Evaluated paper uploaded successfully."})


class BoardClassCycleGridView(APIView):
    permission_classes = (IsAuthenticated,)

    @extend_schema(responses=DICT_SCHEMA, tags=["board-marks"])
    def get(self, request, class_id: str, exam_id: str):
        subjects = [
            {
                "exam_subject_id": es.id,
                "subject_name": es.subject.name,
                "subject_code": es.subject.code,
                "max_marks": es.max_marks,
            }
            for es in ExamSubject.objects.select_related("subject")
            .filter(exam_id=exam_id, class_ref_id=class_id)
            .order_by("subject__name")
        ]
        students = list(
            StudentProfile.objects.select_related("section").filter(class_ref_id=class_id).order_by("section__name", "name")
        )
        es_ids = [s["exam_subject_id"] for s in subjects]
        marks = {
            (m["exam_subject_id"], m["student_id"]): m["marks_obtained"]
            for m in StudentMark.objects.filter(exam_subject_id__in=es_ids, student_id__in=[s.id for s in students]).values(
                "exam_subject_id", "student_id", "marks_obtained"
            )
        }
        grid = []
        for sp in students:
            subject_marks = []
            for subj in subjects:
                val = marks.get((subj["exam_subject_id"], sp.id))
                subject_marks.append({
                    "subject": subj["subject_name"],
                    "marks_obtained": float(val) if val is not None else None,
                    "max_marks": float(subj["max_marks"]),
                })
            attempted = [m for m in subject_marks if m["marks_obtained"] is not None]
            total_obtained = sum(m["marks_obtained"] for m in attempted)
            total_max = sum(m["max_marks"] for m in attempted)
            grid.append({
                "id": sp.id,
                "register_number": sp.register_number,
                "name": sp.name,
                "section_name": sp.section.name,
                "subjectMarks": subject_marks,
                "totalObtained": total_obtained,
                "totalMax": total_max,
                "percentage": round(total_obtained / total_max * 100, 2) if total_max > 0 else 0,
            })
        grid.sort(key=lambda r: r["totalObtained"], reverse=True)
        for idx, row in enumerate(grid, start=1):
            row["classRank"] = idx
        return Response({"subjects": subjects, "grid": grid})
