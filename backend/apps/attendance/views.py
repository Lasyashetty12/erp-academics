from django.db import transaction
from django.shortcuts import get_object_or_404
from django.db.models import Count, Q
from drf_spectacular.types import OpenApiTypes
from drf_spectacular.utils import extend_schema
from rest_framework import generics, status
from rest_framework.exceptions import PermissionDenied
from rest_framework.permissions import IsAuthenticated
from rest_framework.response import Response
from rest_framework.views import APIView

from apps.accounts.models import Role
from apps.common.permissions import roles

from .models import AttendanceRecord, AttendanceStatus, LectureSession
from .serializers import (
    AttendanceRecordSerializer,
    LectureSessionSerializer,
    MarkAttendanceSerializer,
)

MARKERS = roles(Role.ADMIN, Role.PRINCIPAL, Role.TEACHER)


def _may_mark(user, session):
    if user.role in (Role.ADMIN, Role.PRINCIPAL):
        return True
    profile = getattr(user, "teacher_profile", None)
    return profile is not None and session.teacher_id == profile.id


class LectureSessionCreateView(generics.CreateAPIView):
    """Open a lecture. A teacher may open only subjects they teach."""

    serializer_class = LectureSessionSerializer
    permission_classes = [MARKERS]

    def perform_create(self, serializer):
        user = self.request.user
        subject = serializer.validated_data["subject"]
        if user.role == Role.TEACHER:
            profile = user.teacher_profile
            if subject.teacher_id != profile.id:
                raise PermissionDenied("You do not teach this subject.")
            teacher = profile
        else:
            teacher = subject.teacher
            if teacher is None:
                raise PermissionDenied("This subject has no teacher assigned.")
        serializer.save(teacher=teacher)


@extend_schema(request=OpenApiTypes.OBJECT, responses=OpenApiTypes.OBJECT)
class LectureSessionMarkView(APIView):
    """Record attendance for a lecture. Replaces any earlier marks for the same students."""

    permission_classes = [MARKERS]

    def get(self, request, pk):
        session = get_object_or_404(LectureSession, pk=pk)
        if not _may_mark(request.user, session):
            raise PermissionDenied("You cannot view this lecture.")
        records = AttendanceRecord.objects.filter(session=session).select_related("student__user")
        return Response(AttendanceRecordSerializer(records, many=True).data)

    def put(self, request, pk):
        session = get_object_or_404(LectureSession, pk=pk)
        if not _may_mark(request.user, session):
            raise PermissionDenied("You cannot mark this lecture.")
        serializer = MarkAttendanceSerializer(data=request.data, context={"session": session})
        serializer.is_valid(raise_exception=True)
        with transaction.atomic():
            for item in serializer.validated_data["marks"]:
                AttendanceRecord.objects.update_or_create(
                    session=session,
                    student_id=item["student"],
                    defaults={"status": item["status"], "marked_by": request.user},
                )
        return Response({"saved": len(serializer.validated_data["marks"])}, status=status.HTTP_200_OK)


@extend_schema(request=OpenApiTypes.OBJECT, responses=OpenApiTypes.OBJECT)
class MyAttendanceSummaryView(APIView):
    """A student's own attendance, per subject. Counts PRESENT, LATE and MEDICAL as attended."""

    permission_classes = [roles(Role.STUDENT)]

    def get(self, request):
        profile = getattr(request.user, "student_profile", None)
        if profile is None:
            return Response([])
        rows = (
            AttendanceRecord.objects.filter(student=profile)
            .values("session__subject__code", "session__subject__name")
            .annotate(
                total=Count("id"),
                attended=Count(
                    "id",
                    filter=Q(
                        status__in=[
                            AttendanceStatus.PRESENT,
                            AttendanceStatus.LATE,
                            AttendanceStatus.MEDICAL,
                        ]
                    ),
                ),
            )
            .order_by("session__subject__code")
        )
        data = [
            {
                "subject_code": r["session__subject__code"],
                "subject_name": r["session__subject__name"],
                "total": r["total"],
                "attended": r["attended"],
                "percentage": round(100 * r["attended"] / r["total"], 1) if r["total"] else None,
            }
            for r in rows
        ]
        return Response(data)
