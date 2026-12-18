"""Report cards and analytics (/api/reports/*)."""
from __future__ import annotations

from django.db.models import Avg, Count, F, Q, Sum
from django.utils import timezone
from drf_spectacular.utils import extend_schema
from rest_framework import serializers, status
from rest_framework.parsers import FormParser, JSONParser, MultiPartParser
from rest_framework.permissions import IsAuthenticated
from rest_framework.response import Response
from rest_framework.views import APIView

from apps.academics.models import StudentProfile
from apps.academics.utils import resolve_hod_department_id
from apps.attendance.models import AttendanceRecord, EveningStudyAttendance, HostelAttendance
from apps.common.audit import log_audit
from apps.common.permissions import IsTeachingStaff, make_role_permission
from apps.common.storage import save_uploaded_media
from apps.exams.models import EvaluatedPaper, Exam, ExamRemark, ExamSubject, StudentMark
from apps.exams.utils import as_row, prefixed_id, user_student_id

DICT_SCHEMA = {"200": serializers.DictField()}
IsPaperUploader = make_role_permission("TEACHER", "HOD", "ADMIN")


def _pct(num: float, den: float, digits: int = 1) -> float:
    return round(num / den * 100, digits) if den > 0 else 0


def _student_access_error(request, student_id: str, noun: str) -> Response | None:
    """Server-side guard: STUDENT sees only self, PARENT only their own children."""
    role = request.user.role
    if role == "STUDENT" and user_student_id(request.user) != student_id:
        return Response({"error": f"Access denied: You can only {noun} your own."}, status=status.HTTP_403_FORBIDDEN)
    if role == "PARENT" and not StudentProfile.objects.filter(id=student_id, parent_user_id=request.user.id).exists():
        return Response({"error": f"Access denied: You can only {noun} your own child's."}, status=status.HTTP_403_FORBIDDEN)
    return None


def _overall_grade(pct: float) -> str:
    if pct >= 90:
        return "A+ (Distinction)"
    if pct >= 80:
        return "A (First Class with Distinction)"
    if pct >= 70:
        return "B+ (First Class)"
    if pct >= 60:
        return "B (Second Class)"
    if pct >= 50:
        return "C (Pass Class)"
    return "F"


def _rank_among(exam_id: str, student_id: str, **scope) -> int | None:
    totals = dict(
        StudentMark.objects.filter(exam_subject__exam_id=exam_id, **{f"student__{k}": v for k, v in scope.items()})
        .values("student_id")
        .annotate(total=Sum("marks_obtained"))
        .values_list("student_id", "total")
    )
    if student_id not in totals:
        return None
    mine = float(totals[student_id] or 0)
    return sum(1 for t in totals.values() if float(t or 0) > mine) + 1


class ReportExamsView(APIView):
    permission_classes = (IsAuthenticated,)

    @extend_schema(responses=DICT_SCHEMA, tags=["reports"])
    def get(self, request):
        branch_id = request.query_params.get("branch_id") or request.user.branch_id
        hod_dept = resolve_hod_department_id(request.user)
        exams = Exam.objects.filter(branch_id=branch_id)
        subjects = ExamSubject.objects.select_related("subject", "class_ref").filter(exam__branch_id=branch_id)
        if hod_dept:
            exams = exams.filter(subjects__subject__department_id=hod_dept).distinct()
            subjects = subjects.filter(subject__department_id=hod_dept)
        return Response({
            "exams": [as_row(e) for e in exams.order_by("-start_date")],
            "examSubjects": [
                as_row(es, subject_name=es.subject.name, subject_code=es.subject.code, class_name=es.class_ref.name)
                for es in subjects.order_by(F("exam_date").asc(nulls_last=True))
            ],
        })


class ReportGenerateView(APIView):
    permission_classes = (IsAuthenticated,)

    @extend_schema(request=serializers.DictField(), responses=DICT_SCHEMA, tags=["reports"])
    def post(self, request):
        d = request.data
        student_id, exam_id = d.get("student_id"), d.get("exam_id")
        if not student_id or not exam_id:
            return Response({"error": "student_id and exam_id are required."}, status=status.HTTP_400_BAD_REQUEST)
        denied = _student_access_error(request, student_id, "generate report cards for")
        if denied:
            return denied

        sp = StudentProfile.objects.select_related("class_ref", "section", "batch", "branch").filter(id=student_id).first()
        if not sp:
            return Response({"error": "Student not found."}, status=status.HTTP_404_NOT_FOUND)
        exam = Exam.objects.filter(id=exam_id).first()
        if not exam:
            return Response({"error": "Exam not found."}, status=status.HTTP_404_NOT_FOUND)

        marks_qs = StudentMark.objects.select_related("exam_subject__subject").filter(
            exam_subject__exam_id=exam_id, student_id=student_id
        )
        subject_ids = d.get("subject_ids")
        if isinstance(subject_ids, list) and subject_ids and "ALL" not in subject_ids:
            marks_qs = marks_qs.filter(exam_subject__subject_id__in=subject_ids)
        papers = dict(
            EvaluatedPaper.objects.filter(student_id=student_id, exam_subject__exam_id=exam_id).values_list("exam_subject_id", "file_url")
        )
        subject_marks = []
        for m in marks_qs.order_by("exam_subject__subject__name"):
            es = m.exam_subject
            subject_marks.append(as_row(
                m,
                max_marks=es.max_marks,
                passing_marks=es.passing_marks,
                exam_date=es.exam_date,
                subject_id=es.subject_id,
                subject_name=es.subject.name,
                subject_code=es.subject.code,
                evaluated_paper_url=papers.get(es.id),
            ))
        total_max = sum(float(m["max_marks"] or 0) for m in subject_marks)
        total_obtained = sum(float(m["marks_obtained"] or 0) for m in subject_marks)
        overall_pct = _pct(total_obtained, total_max, 2)

        att = AttendanceRecord.objects.filter(student_id=student_id).aggregate(
            total_lectures=Count("id"),
            present_count=Count("id", filter=Q(status="PRESENT")),
            absent_count=Count("id", filter=Q(status="ABSENT")),
            late_count=Count("id", filter=Q(status="LATE")),
        )
        att_pct = f"{_pct(att['present_count'] + att['late_count'], att['total_lectures']):.1f}"

        remarks = ExamRemark.objects.filter(student_id=student_id, exam_id=exam_id).first()
        history = []
        for e in (
            Exam.objects.filter(subjects__student_marks__student_id=student_id)
            .annotate(
                total_obtained=Sum("subjects__student_marks__marks_obtained", filter=Q(subjects__student_marks__student_id=student_id)),
                total_max=Sum("subjects__max_marks", filter=Q(subjects__student_marks__student_id=student_id)),
            )
            .order_by("-start_date")
        ):
            history.append({
                "exam_id": e.id, "exam_name": e.name, "exam_type": e.exam_type, "academic_year": e.academic_year,
                "start_date": e.start_date, "total_obtained": e.total_obtained, "total_max": e.total_max,
            })

        student = as_row(
            sp,
            class_name=sp.class_ref.name,
            section_name=sp.section.name,
            batch_name=sp.batch.name,
            college_name=sp.branch.name,
            college_address=sp.branch.address,
            college_phone=sp.branch.phone,
            college_email=sp.branch.email,
            principal_name=sp.branch.principal_name,
            college_city=sp.branch.city,
        )
        log_audit(request, "REPORT_CARD_GENERATED", "report_cards", student_id, {
            "student": sp.name, "exam": exam.name, "percentage": overall_pct,
        })
        return Response({
            "student": student,
            "exam": as_row(exam),
            "reportType": d.get("report_type") or "DETAILED",
            "subjects": subject_marks,
            "summary": {
                "totalMaxMarks": total_max,
                "totalObtainedMarks": total_obtained,
                "overallPercentage": overall_pct,
                "overallGrade": _overall_grade(overall_pct),
                "classRank": _rank_among(exam_id, student_id, class_ref_id=sp.class_ref_id),
                "batchRank": _rank_among(exam_id, student_id, batch_id=sp.batch_id),
                "attendancePercentage": f"{att_pct}%",
                "attendanceSummary": att,
            },
            "remarks": as_row(remarks) if remarks else None,
            "examHistory": history,
        })


class ReportBulkGenerateView(APIView):
    permission_classes = (IsTeachingStaff,)

    @extend_schema(request=serializers.DictField(), responses=DICT_SCHEMA, tags=["reports"])
    def post(self, request):
        d = request.data
        if not d.get("exam_id"):
            return Response({"error": "exam_id is required."}, status=status.HTTP_400_BAD_REQUEST)
        qs = StudentProfile.objects.all()
        if isinstance(d.get("student_ids"), list) and d["student_ids"]:
            qs = qs.filter(id__in=d["student_ids"])
        else:
            if d.get("class_id"):
                qs = qs.filter(class_ref_id=d["class_id"])
            if d.get("section_id"):
                qs = qs.filter(section_id=d["section_id"])
            if d.get("batch_id"):
                qs = qs.filter(batch_id=d["batch_id"])
        students = list(qs.order_by("name").values("id", "name", "register_number"))
        log_audit(request, "BULK_REPORT_GENERATED", "exams", d["exam_id"], {
            "studentCount": len(students), "class_id": d.get("class_id"),
            "section_id": d.get("section_id"), "batch_id": d.get("batch_id"),
        })
        return Response({"examId": d["exam_id"], "totalStudents": len(students), "students": students})


class EvaluatedPaperView(APIView):
    permission_classes = (IsAuthenticated,)

    @extend_schema(responses=DICT_SCHEMA, tags=["reports"])
    def get(self, request, student_id: str, exam_subject_id: str):
        denied = _student_access_error(request, student_id, "view evaluated papers for")
        if denied:
            return denied
        ep = (
            EvaluatedPaper.objects.select_related("exam_subject__subject", "exam_subject__exam", "student")
            .filter(student_id=student_id, exam_subject_id=exam_subject_id)
            .first()
        )
        if not ep:
            return Response(
                {"error": "Evaluated paper document not found for this exam subject."},
                status=status.HTTP_404_NOT_FOUND,
            )
        return Response({"paper": as_row(
            ep,
            subject_name=ep.exam_subject.subject.name,
            exam_name=ep.exam_subject.exam.name,
            student_name=ep.student.name,
            register_number=ep.student.register_number,
        )})


class EvaluatedPaperUploadView(APIView):
    permission_classes = (IsPaperUploader,)
    parser_classes = (MultiPartParser, FormParser, JSONParser)

    @extend_schema(request=None, responses=DICT_SCHEMA, tags=["reports"])
    def post(self, request):
        upload = request.FILES.get("paper")
        student_id, exam_subject_id = request.data.get("student_id"), request.data.get("exam_subject_id")
        if not upload or not student_id or not exam_subject_id:
            return Response(
                {"error": "Paper file, student_id, and exam_subject_id are required."},
                status=status.HTTP_400_BAD_REQUEST,
            )
        file_url = save_uploaded_media("evaluated_papers", upload.name, upload)
        values = {"file_url": file_url, "uploaded_by": request.user, "uploaded_at": timezone.now()}
        paper, _ = EvaluatedPaper.objects.update_or_create(
            student_id=student_id, exam_subject_id=exam_subject_id,
            defaults=values, create_defaults={"id": prefixed_id("ep"), **values},
        )
        log_audit(request, "EVALUATED_PAPER_UPLOADED", "evaluated_papers", paper.id, {
            "student_id": student_id, "exam_subject_id": exam_subject_id, "fileUrl": file_url,
        })
        return Response({"success": True, "message": "Evaluated paper uploaded successfully.", "fileUrl": file_url})


class ExamSummaryView(APIView):
    permission_classes = (IsAuthenticated,)

    @extend_schema(responses=DICT_SCHEMA, tags=["reports"])
    def get(self, request, exam_id: str):
        branch_id = request.query_params.get("branch_id") or request.user.branch_id
        hod_dept = resolve_hod_department_id(request.user)
        exam = Exam.objects.filter(id=exam_id, branch_id=branch_id).first()
        if not exam:
            return Response({"error": "Exam not found for this branch."}, status=status.HTTP_404_NOT_FOUND)

        es_qs = ExamSubject.objects.select_related("subject", "class_ref").filter(exam_id=exam_id)
        marks_qs = StudentMark.objects.select_related("exam_subject").filter(exam_subject__exam_id=exam_id)
        if hod_dept:
            es_qs = es_qs.filter(subject__department_id=hod_dept)
            marks_qs = marks_qs.filter(exam_subject__subject__department_id=hod_dept)

        subjects = []
        for es in es_qs.annotate(
            entered_count=Count("student_marks"),
            average_marks=Avg("student_marks__marks_obtained"),
            passed_count=Count("student_marks", filter=Q(student_marks__marks_obtained__gte=F("passing_marks"))),
        ).order_by("subject__name"):
            n = es.entered_count
            subjects.append({
                "exam_subject_id": es.id,
                "subject_id": es.subject_id,
                "name": es.subject.name,
                "code": es.subject.code,
                "className": es.class_ref.name,
                "maxMarks": float(es.max_marks),
                "passMarks": float(es.passing_marks),
                "enteredCount": n,
                "averageMarks": round(float(es.average_marks or 0), 1) if n else 0,
                "passRate": f"{round(es.passed_count / n * 100)}%" if n else "0%",
            })

        per_student: dict[str, dict] = {}
        for m in marks_qs:
            s = per_student.setdefault(m.student_id, {"obt": 0.0, "max": 0.0, "all_passed": True})
            s["obt"] += float(m.marks_obtained or 0)
            s["max"] += float(m.exam_subject.max_marks or 0)
            if float(m.marks_obtained or 0) < float(m.exam_subject.passing_marks or 0):
                s["all_passed"] = False
        total = len(per_student)
        pcts = [(s["obt"] / s["max"] * 100) if s["max"] > 0 else 0 for s in per_student.values()]
        passed = sum(1 for s in per_student.values() if s["all_passed"])
        return Response({
            "exam": as_row(exam),
            "totalStudents": total,
            "averageMarks": f"{sum(pcts) / total:.1f}%" if total else "0%",
            "distinctionCount": sum(1 for p in pcts if p >= 85),
            "passRate": f"{round(passed / total * 100)}%" if total else "0%",
            "subjects": subjects,
        })


class AttendanceSummaryView(APIView):
    permission_classes = (IsAuthenticated,)

    @extend_schema(responses=DICT_SCHEMA, tags=["reports"])
    def get(self, request):
        branch_id = request.query_params.get("branch_id") or request.user.branch_id
        hod_dept = resolve_hod_department_id(request.user)
        present_q = Q(status__in=("PRESENT", "LATE"))

        lec = AttendanceRecord.objects.filter(lecture_session__branch_id=branch_id)
        if hod_dept:
            lec = lec.filter(lecture_session__subject__department_id=hod_dept)
        lec_stats = lec.aggregate(total=Count("id"), present=Count("id", filter=present_q), absent=Count("id", filter=Q(status="ABSENT")))

        hostel_stats = HostelAttendance.objects.filter(room__block__hostel__branch_id=branch_id).aggregate(
            total=Count("id"), present=Count("id", filter=Q(status="PRESENT")), outpass=Count("id", filter=Q(status="OUTPASS"))
        )
        evening_stats = EveningStudyAttendance.objects.filter(session__branch_id=branch_id).aggregate(
            total=Count("id"), present=Count("id", filter=present_q)
        )
        class_rows = (
            lec.values(
                class_id=F("lecture_session__class_ref_id"),
                class_name=F("lecture_session__class_ref__name"),
                section_id=F("lecture_session__section_id"),
                section_name=F("lecture_session__section__name"),
                batch_name=F("lecture_session__batch__name"),
            )
            .annotate(total=Count("id"), present=Count("id", filter=present_q))
            .order_by("class_name", "section_name")
        )
        return Response({
            "campusAttendance": {
                "total": lec_stats["total"], "present": lec_stats["present"], "absent": lec_stats["absent"],
                "percentage": _pct(lec_stats["present"], lec_stats["total"]),
            },
            "hostelRollCall": {
                "total": hostel_stats["total"], "present": hostel_stats["present"], "outpassCount": hostel_stats["outpass"],
                "percentage": _pct(hostel_stats["present"], hostel_stats["total"]),
            },
            "eveningStudy": {
                "total": evening_stats["total"], "present": evening_stats["present"],
                "percentage": _pct(evening_stats["present"], evening_stats["total"]),
            },
            "classCompliance": [
                {
                    "label": f"{r['class_name']} Section {r['section_name']} ({r['batch_name']})",
                    "total": r["total"],
                    "present": r["present"],
                    "rate": round(r["present"] / r["total"] * 100) if r["total"] else 0,
                }
                for r in class_rows
            ],
        })


class LeaderboardView(APIView):
    permission_classes = (IsAuthenticated,)

    @extend_schema(responses=DICT_SCHEMA, tags=["reports"])
    def get(self, request):
        qp = request.query_params
        branch_id = qp.get("branch_id") or request.user.branch_id
        marks = StudentMark.objects.filter(student__branch_id=branch_id, student__is_active=True)
        if qp.get("class_id"):
            marks = marks.filter(student__class_ref_id=qp["class_id"])
        if qp.get("section_id"):
            marks = marks.filter(student__section_id=qp["section_id"])
        if qp.get("batch_id"):
            marks = marks.filter(student__batch_id=qp["batch_id"])
        if qp.get("exam_id"):
            marks = marks.filter(exam_subject__exam_id=qp["exam_id"])
        hod_dept = resolve_hod_department_id(request.user)
        if hod_dept:
            marks = marks.filter(exam_subject__subject__department_id=hod_dept)

        rows = marks.values(
            "student_id",
            name=F("student__name"),
            register_number=F("student__register_number"),
            photo_url=F("student__photo_url"),
            class_id=F("student__class_ref_id"),
            class_name=F("student__class_ref__name"),
            section_id=F("student__section_id"),
            section_name=F("student__section__name"),
            batch_id=F("student__batch_id"),
            batch_name=F("student__batch__name"),
        ).annotate(
            exams_count=Count("exam_subject__exam_id", distinct=True),
            total_obtained=Sum("marks_obtained"),
            total_max=Sum("exam_subject__max_marks"),
        ).order_by()
        board = []
        for r in rows:
            obtained, mx = float(r["total_obtained"] or 0), float(r["total_max"] or 0)
            board.append({**r, "total_obtained": obtained, "total_max": mx, "percentage": _pct(obtained, mx, 2)})
        board.sort(key=lambda r: (r["percentage"], r["total_obtained"]), reverse=True)
        for idx, r in enumerate(board, start=1):
            r["rank"] = idx
        return Response({"leaderboard": board})
