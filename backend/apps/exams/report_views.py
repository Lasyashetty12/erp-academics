"""Report cards built from the exam tables: subject marks, overall percentage and grade,
class and batch rank, and attendance during the exam. Endpoints:
  GET  /api/exams/reports/exams           exams and their subjects
  POST /api/exams/reports/generate        one student's report card
  POST /api/exams/reports/bulk-generate   the students of a class, stream or section
"""

from datetime import date as date_cls
from decimal import Decimal

from django.conf import settings
from django.db.models import Sum
from django.shortcuts import get_object_or_404
from rest_framework.exceptions import ValidationError
from rest_framework.response import Response
from rest_framework.views import APIView

from apps.academics.models import StudentProfile
from apps.accounts.models import Role
from apps.attendance.models import DailyStudentAttendance
from apps.common.permissions import roles

from .models import Exam, ExamSubject, StudentMark

VIEWERS = roles(Role.ADMIN, Role.PRINCIPAL, Role.TEACHER)


def percent(part, whole) -> float:
    return round(100 * float(part) / float(whole), 2) if whole else 0.0


def grade_for(pc: float, absent: bool = False) -> str:
    if absent:
        return "F"
    for floor, letter in ((90, "A+"), (80, "A"), (70, "B+"), (60, "B"), (50, "C"), (40, "D")):
        if pc >= floor:
            return letter
    return "F"


def _rank(exam, student, scope: dict):
    """Rank of this student among everyone in the same scope who has marks in this exam."""
    rows = (
        StudentMark.objects.filter(exam_subject__exam=exam, marks__isnull=False, is_absent=False, **scope)
        .values("student_id")
        .annotate(total=Sum("marks"), max_total=Sum("exam_subject__max_marks"))
    )
    scores = {r["student_id"]: percent(r["total"], r["max_total"]) for r in rows if r["max_total"]}
    mine = scores.get(student.id)
    if mine is None:
        return None
    return 1 + sum(1 for v in scores.values() if v > mine)


def _attendance_percent(student, exam) -> float:
    days = DailyStudentAttendance.objects.filter(
        student=student, date__range=(exam.start_date, exam.end_date), status__in=["P", "A", "L"]
    )
    marked = days.count()
    present = days.filter(status="P").count()
    return percent(present, marked)


def build_report(student: StudentProfile, exam: Exam, subject_ids) -> dict:
    exam_subjects = ExamSubject.objects.filter(exam=exam).select_related("subject")
    if subject_ids and "ALL" not in subject_ids:
        exam_subjects = exam_subjects.filter(subject_id__in=[int(s) for s in subject_ids if str(s).isdigit()])
    exam_subjects = list(exam_subjects)
    marks = {m.exam_subject_id: m for m in StudentMark.objects.filter(
        student=student, exam_subject_id__in=[x.id for x in exam_subjects])}

    subjects, total_obtained, total_max = [], Decimal(0), Decimal(0)
    for x in exam_subjects:
        m = marks.get(x.id)
        has_mark = bool(m and m.marks is not None and not m.is_absent)
        obtained = float(m.marks) if has_mark else 0.0
        max_marks = float(x.max_marks)
        pc = percent(obtained, max_marks)
        subjects.append({
            "subject_id": x.subject_id,
            "subject_name": x.subject.name,
            "subject_code": x.subject.code,
            "max_marks": max_marks,
            "marks_obtained": obtained,
            "grade": grade_for(pc, absent=not has_mark),
            "evaluated_paper_url": None,
            "teacher_remarks": "",
        })
        total_obtained += Decimal(str(obtained))
        total_max += x.max_marks

    overall = percent(total_obtained, total_max)
    school_class = student.school_class
    return {
        "student": {
            "id": student.id,
            "name": student.user.full_name,
            "register_number": str(student.roll_number),
            "class_name": school_class.name,
            "section_name": school_class.section,
            "batch_name": school_class.stream,
            "parent_name": "",
            "parent_phone": "",
            "is_hostelite": False,
            "photo_url": None,
            "college_name": getattr(settings, "COLLEGE_NAME", "Manchester PU College"),
            "college_address": getattr(settings, "COLLEGE_ADDRESS", ""),
            "college_city": getattr(settings, "COLLEGE_CITY", ""),
            "college_phone": getattr(settings, "COLLEGE_PHONE", ""),
            "principal_name": getattr(settings, "PRINCIPAL_NAME", ""),
        },
        "exam": {"id": exam.id, "name": exam.name, "academic_year": exam.academic_year},
        "subjects": subjects,
        "summary": {
            "totalObtainedMarks": float(total_obtained),
            "totalMaxMarks": float(total_max),
            "overallPercentage": overall,
            "overallGrade": grade_for(overall),
            "classRank": _rank(exam, student, {"student__school_class_id": school_class.id}),
            "batchRank": _rank(exam, student, {"student__school_class__stream": school_class.stream}) if school_class.stream else None,
            "attendancePercentage": _attendance_percent(student, exam),
        },
        "remarks": {"class_teacher_remarks": ""},
    }


class ReportExamsView(APIView):
    permission_classes = [VIEWERS]

    def get(self, request):
        exams = Exam.objects.all().order_by("-start_date")
        exam_subjects = ExamSubject.objects.select_related("subject")
        return Response({
            "exams": [
                {"id": e.id, "name": e.name, "academic_year": e.academic_year, "exam_type": e.exam_type}
                for e in exams
            ],
            "examSubjects": [
                {"id": x.subject_id, "exam_id": x.exam_id, "subject_id": x.subject_id,
                 "subject_name": x.subject.name, "subject_code": x.subject.code, "max_marks": float(x.max_marks)}
                for x in exam_subjects
            ],
        })


class ReportGenerateView(APIView):
    permission_classes = [VIEWERS]

    def post(self, request):
        student_id = request.data.get("student_id")
        exam_id = request.data.get("exam_id")
        if not student_id or not exam_id:
            raise ValidationError({"detail": "student_id and exam_id are required."})
        student = get_object_or_404(StudentProfile.objects.select_related("user", "school_class"), pk=student_id)
        exam = get_object_or_404(Exam, pk=exam_id)
        return Response(build_report(student, exam, request.data.get("subject_ids") or ["ALL"]))


class ReportBulkGenerateView(APIView):
    permission_classes = [VIEWERS]

    def post(self, request):
        exam_id = request.data.get("exam_id")
        if not exam_id:
            raise ValidationError({"exam_id": "exam_id is required."})
        exam = get_object_or_404(Exam, pk=exam_id)
        students = StudentProfile.objects.select_related("user", "school_class")
        if request.data.get("class_id") or request.data.get("section_id"):
            students = students.filter(school_class_id=request.data.get("class_id") or request.data.get("section_id"))
        if request.data.get("batch_id"):
            students = students.filter(school_class__stream=request.data["batch_id"])
        students = list(students.order_by("school_class__code", "roll_number"))
        return Response({
            "exam": {"id": exam.id, "name": exam.name},
            "totalStudents": len(students),
            "students": [{"id": s.id, "name": s.user.full_name, "roll": s.roll_number, "class_name": s.school_class.name} for s in students],
        })
