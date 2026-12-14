from collections import defaultdict
from django.db.models import Count, Q
from django.db.models.functions import TruncMonth
from rest_framework.permissions import IsAuthenticated
from apps.accounts.models import Role
from apps.common.permissions import roles
from rest_framework.response import Response
from rest_framework.views import APIView

from apps.academics.models import StudentProfile
from apps.attendance.models import DailyStudentAttendance
from apps.exams.models import StudentMark

# Each report column lists the database subject names it can match.
# Biology/CS takes whichever one the student studies (PCMB or PCMC).
PU_COLUMNS = [
    ("Physics", ["Physics"]),
    ("Chemistry", ["Chemistry"]),
    ("Maths", ["Mathematics"]),
    ("Biology/CS", ["Biology", "Computer Science"]),
]
NEET_COLUMNS = [
    ("Physics", ["Physics"]),
    ("Chemistry", ["Chemistry"]),
    ("Botany", ["Botany"]),
    ("Zoology", ["Zoology"]),
]

# Keys are the exam_type values stored in the database.
REPORT_STAFF = roles(Role.ADMIN, Role.PRINCIPAL)

SECTIONS = {
    "Unit Test": ("PU Examination Marks", PU_COLUMNS),
    "Mid Term": ("Mid Term Examination", PU_COLUMNS),
    "NEET": ("NEET Objective Tests", NEET_COLUMNS),
    "CET": ("CET Objective Tests", PU_COLUMNS),
}


def _mean(values):
    values = [v for v in values if v is not None]
    return round(sum(values) / len(values), 1) if values else None


def _value(subs, names):
    """Return (marks, max_marks) for the first matching subject name, or (None, None)."""
    for name in names:
        if name in subs:
            return subs[name]
    return (None, None)


def build_sections(student):
    marks = (StudentMark.objects.filter(student=student)
             .select_related("exam_subject__exam", "exam_subject__subject")
             .order_by("exam_subject__exam__start_date", "exam_subject__exam_id"))
    exams = {}
    for m in marks:
        es = m.exam_subject
        exam = exams.setdefault(es.exam_id, {"exam": es.exam, "subs": {}})
        got = None if m.is_absent or m.marks is None else float(m.marks)
        exam["subs"][es.subject.name] = (got, float(es.max_marks))

    sections = []
    for code, (title, columns) in SECTIONS.items():
        tests = [e for e in exams.values() if e["exam"].exam_type == code]
        if not tests:
            continue
        labels = [label for label, _ in columns]
        subject_max = {}
        rows = []
        for t in tests:
            subs = t["subs"]
            got_by_label = {}
            total = 0.0
            max_total = 0.0
            for label, names in columns:
                got, maximum = _value(subs, names)
                got_by_label[label] = got
                if maximum is not None:
                    subject_max.setdefault(label, maximum)
                    max_total += maximum  # absent subjects still count toward the maximum
                    if got is not None:
                        total += got
            rows.append({
                "date": t["exam"].start_date.isoformat(),
                "name": t["exam"].name,
                "subjects": got_by_label,
                "total": round(total, 1),
                "max": round(max_total, 1),
                "per": round(total * 100 / max_total) if max_total else None,
            })
        sections.append({
            "key": code,
            "title": title,
            "subjects": labels,
            "subjectMax": subject_max,
            "rows": rows,
            "average": {
                "subjects": {label: _mean([r["subjects"][label] for r in rows]) for label in labels},
                "total": _mean([r["total"] for r in rows]),
                "per": _mean([r["per"] for r in rows]),
            },
        })
    return sections


def build_attendance(student):
    qs = (DailyStudentAttendance.objects.filter(student=student)
          .annotate(month=TruncMonth("date"))
          .values("month")
          .annotate(work=Count("id", filter=~Q(status="H")),
                    present=Count("id", filter=Q(status="P")))
          .order_by("month"))
    months = [{"month": r["month"].strftime("%b"), "work": r["work"], "present": r["present"],
               "per": round(r["present"] * 100 / r["work"]) if r["work"] else None} for r in qs]
    work = sum(m["work"] for m in months)
    present = sum(m["present"] for m in months)
    return {"months": months, "work": work, "present": present,
            "per": round(present * 100 / work) if work else None}


def _report_payload(student):
    user = student.user
    return {
        "student": {
            "name": user.get_full_name() or user.username,
            "roll_no": student.roll_number,
            "section": str(student.school_class),
            "combination": "",   # not on StudentProfile yet
            "language": "",      # not on StudentProfile yet
            "father": "",        # not on StudentProfile yet
        },
        "attendance": build_attendance(student),
        "sections": build_sections(student),
    }


class CumulativeReportView(APIView):
    """Staff view: report for any student, by ?student_id=."""
    permission_classes = [REPORT_STAFF]

    def get(self, request):
        student = (StudentProfile.objects.select_related("user", "school_class")
                   .get(pk=request.query_params.get("student_id")))
        return Response(_report_payload(student))


class MyCumulativeReportView(APIView):
    """Student view: the logged-in student's own report only."""
    permission_classes = [IsAuthenticated]

    def get(self, request):
        student = (StudentProfile.objects.select_related("user", "school_class")
                   .filter(user=request.user).first())
        if student is None:
            return Response({"detail": "No student profile for this account."}, status=404)
        return Response(_report_payload(student))


class StudentSearchView(APIView):
    """Search students by name, username or roll number. Returns at most 25 matches."""
    permission_classes = [REPORT_STAFF]

    def get(self, request):
        q = (request.query_params.get("q") or "").strip()
        if not q:
            return Response({"results": []})
        match = (Q(user__first_name__icontains=q)
                 | Q(user__last_name__icontains=q)
                 | Q(user__username__icontains=q))
        if q.isdigit():
            match |= Q(roll_number=int(q))
        rows = (StudentProfile.objects.select_related("user", "school_class")
                .filter(match).order_by("roll_number")[:25])
        return Response({"results": [
            {
                "id": s.id,
                "name": s.user.get_full_name() or s.user.username,
                "roll_number": s.roll_number,
                "section": str(s.school_class),
            } for s in rows
        ]})


class StudentLookupView(APIView):
    """Find a student profile by class and roll number, so a screen can open its report."""
    permission_classes = [REPORT_STAFF]

    def get(self, request):
        school_class = request.query_params.get("school_class")
        roll = request.query_params.get("roll")
        if not school_class or not roll:
            return Response({"detail": "school_class and roll are required."}, status=400)
        student = (StudentProfile.objects.filter(school_class_id=school_class, roll_number=roll)
                   .first())
        if student is None:
            return Response({"detail": "Student not found."}, status=404)
        return Response({"id": student.id})
