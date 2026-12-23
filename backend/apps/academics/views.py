from django.db import transaction
from django.db.models import Count
from rest_framework import generics
from rest_framework.exceptions import ValidationError
from rest_framework.permissions import IsAuthenticated
from rest_framework.response import Response
from rest_framework.views import APIView

from apps.accounts.models import Role
from apps.common.permissions import roles

from .models import Room, SchoolClass, StudentProfile, Subject, TeacherProfile
from .serializers import (
    RoomSerializer,
    SchoolClassSerializer,
    StudentSerializer,
    SubjectSerializer,
    TeacherSerializer,
)

STAFF = roles(Role.ADMIN, Role.PRINCIPAL)


class ReadForAllWriteForStaffMixin:
    """Any signed-in user can read; only admin and principal can change."""

    def get_permissions(self):
        if self.request.method == "GET":
            return [IsAuthenticated()]
        return [STAFF()]


class ClassListView(ReadForAllWriteForStaffMixin, generics.ListCreateAPIView):
    serializer_class = SchoolClassSerializer

    def get_queryset(self):
        return SchoolClass.objects.annotate(student_count=Count("students")).order_by("code")


class RoomListView(ReadForAllWriteForStaffMixin, generics.ListCreateAPIView):
    queryset = Room.objects.all()
    serializer_class = RoomSerializer


class SubjectListView(ReadForAllWriteForStaffMixin, generics.ListCreateAPIView):
    serializer_class = SubjectSerializer

    def get_queryset(self):
        qs = Subject.objects.select_related("school_class", "teacher")
        class_id = self.request.query_params.get("school_class")
        return qs.filter(school_class_id=class_id) if class_id else qs


class StudentListView(generics.ListAPIView):
    """Students in a class. Staff only, so students and parents cannot list classmates."""

    serializer_class = StudentSerializer
    permission_classes = [roles(Role.ADMIN, Role.PRINCIPAL, Role.TEACHER)]

    def get_queryset(self):
        qs = StudentProfile.objects.select_related("user", "school_class")
        class_id = self.request.query_params.get("school_class")
        return qs.filter(school_class_id=class_id) if class_id else qs


class TeacherListView(generics.ListAPIView):
    """Faculty (teaching and non-teaching). Filter with ?department= or ?staff_type=."""

    serializer_class = TeacherSerializer
    permission_classes = [roles(Role.ADMIN, Role.PRINCIPAL)]

    def get_queryset(self):
        qs = TeacherProfile.objects.select_related("user").order_by("employee_code")
        department = self.request.query_params.get("department")
        staff_type = self.request.query_params.get("staff_type")
        if department:
            qs = qs.filter(department=department)
        if staff_type:
            qs = qs.filter(staff_type=staff_type)
        return qs


LANGUAGES = {"English", "Kannada", "Hindi", "Sanskrit"}
# Students choose one of these in the same period; English is a block of its own.
LANGUAGE_BLOCK = ("Kannada", "Hindi", "Sanskrit")


def _teacher(profile):
    if profile is None:
        return None
    return {"id": profile.id, "name": profile.user.full_name, "employee_code": profile.employee_code}
MAX_WEEKLY = 42


def _subject_of(department: str) -> str:
    """The subject name a department stands for ("Chemistry Department" -> "Chemistry")."""
    d = department.strip()
    return d[: -len(" Department")] if d.endswith(" Department") else d


class SectionPlanView(APIView):
    """Subjects of one class, how many periods each gets in a week, and the faculty who teach it.

    GET ?school_class=ID returns the plan. PUT {"school_class": ID, "plan": [{"subject": ID, "weekly_periods": N}]}
    saves new weekly counts. The frontend turns per-day counts into weekly ones before saving.
    """

    permission_classes = [STAFF]

    def get(self, request):
        class_id = request.query_params.get("school_class")
        if not class_id:
            raise ValidationError({"school_class": "Pass ?school_class=ID."})
        subjects = list(
            Subject.objects.filter(school_class_id=class_id)
            .select_related("teacher__user", "teacher2__user")
            .order_by("code")
        )
        names = {s.name for s in subjects}
        if any(s.name in LANGUAGES for s in subjects):
            names |= set(LANGUAGE_BLOCK)  # the block's faculty is shown for every language class
        # A department is saved as "Chemistry" or "Chemistry Department"; both belong to the subject Chemistry.
        faculty = TeacherProfile.objects.filter(
            department__in=names | {f"{n} Department" for n in names}
        ).select_related("user").order_by("employee_code")
        by_dept = {}
        for t in faculty:
            by_dept.setdefault(_subject_of(t.department), []).append(
                {"id": t.id, "name": t.user.full_name, "employee_code": t.employee_code}
            )
        return Response(
            [
                {
                    "id": s.id,
                    "name": s.name,
                    "code": s.code,
                    "kind": "language" if s.name in LANGUAGES else "core",
                    "weekly_periods": s.weekly_periods,
                    "track1": _teacher(s.teacher),
                    "track2": _teacher(s.teacher2),
                    # Everyone in the faculty table who teaches this subject, to choose from.
                    "faculty": by_dept.get(s.name, []),
                    # For a language, the faculty of all languages in its block (Kannada, Hindi, Sanskrit).
                    "block": (
                        [{"name": n, "faculty": by_dept.get(n, [])} for n in LANGUAGE_BLOCK]
                        if s.name in LANGUAGE_BLOCK else None
                    ),
                }
                for s in subjects
            ]
        )

    def put(self, request):
        class_id = request.data.get("school_class")
        plan = request.data.get("plan")
        if not class_id or not isinstance(plan, list):
            raise ValidationError({"plan": "Send school_class and a plan list."})
        subjects = {s.id: s for s in Subject.objects.filter(school_class_id=class_id)}
        changed = []
        for item in plan:
            try:
                sid = int(item["subject"])
                weekly = int(item["weekly_periods"])
            except (KeyError, TypeError, ValueError):
                raise ValidationError({"plan": "Each item needs subject and weekly_periods as numbers."})
            if sid not in subjects:
                raise ValidationError({"plan": f"Subject {sid} is not in this class."})
            if not 0 <= weekly <= MAX_WEEKLY:
                raise ValidationError({"plan": f"weekly_periods must be between 0 and {MAX_WEEKLY}."})
            subject = subjects[sid]
            subject.weekly_periods = weekly
            # Optional track teachers: each must teach this subject (same department) in the faculty table.
            for field, key in (("teacher", "track1_teacher"), ("teacher2", "track2_teacher")):
                if key in item:
                    teacher_id = item[key]
                    if teacher_id in (None, ""):
                        setattr(subject, field, None)
                        continue
                    teacher = TeacherProfile.objects.filter(
                        id=teacher_id, department__in=[subject.name, f"{subject.name} Department"]
                    ).first()
                    if teacher is None:
                        raise ValidationError({"plan": f"Teacher {teacher_id} does not teach {subject.name}."})
                    setattr(subject, field, teacher)
            changed.append(subject)
        with transaction.atomic():
            Subject.objects.bulk_update(changed, ["weekly_periods", "teacher", "teacher2"])
        return Response({"saved": len(changed)})
