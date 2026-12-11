from django.db import transaction
from django.shortcuts import get_object_or_404
from drf_spectacular.utils import extend_schema
from drf_spectacular.types import OpenApiTypes
from rest_framework import generics, status
from rest_framework.exceptions import PermissionDenied
from rest_framework.permissions import IsAuthenticated
from rest_framework.response import Response
from rest_framework.views import APIView

from apps.accounts.models import Role
from apps.common.permissions import roles

from .models import Exam, ExamSeat, ExamSubject, StudentMark
from .serializers import (
    EnterMarksSerializer,
    ExamSeatSerializer,
    ExamSerializer,
    ExamSubjectSerializer,
    StudentMarkSerializer,
)

ADMIN_LIKE = roles(Role.ADMIN, Role.PRINCIPAL)


class ExamListCreateView(generics.ListCreateAPIView):
    serializer_class = ExamSerializer

    def get_queryset(self):
        return Exam.objects.all()

    def get_permissions(self):
        if self.request.method == "GET":
            return [IsAuthenticated()]
        return [ADMIN_LIKE()]


class ExamSubjectCreateView(generics.CreateAPIView):
    serializer_class = ExamSubjectSerializer
    permission_classes = [ADMIN_LIKE]


@extend_schema(request=OpenApiTypes.OBJECT, responses=OpenApiTypes.OBJECT)
class EnterMarksView(APIView):
    """Enter marks for one subject of an exam. The subject's teacher or staff may do this."""

    permission_classes = [roles(Role.ADMIN, Role.PRINCIPAL, Role.TEACHER)]

    def _may_enter(self, user, exam_subject):
        if user.role in (Role.ADMIN, Role.PRINCIPAL):
            return True
        profile = getattr(user, "teacher_profile", None)
        return profile is not None and exam_subject.subject.teacher_id == profile.id

    def get(self, request, pk):
        exam_subject = get_object_or_404(ExamSubject, pk=pk)
        if not self._may_enter(request.user, exam_subject):
            raise PermissionDenied("You cannot view marks for this subject.")
        marks = StudentMark.objects.filter(exam_subject=exam_subject).select_related("student__user")
        return Response(StudentMarkSerializer(marks, many=True).data)

    @extend_schema(request=EnterMarksSerializer, responses={200: None})
    def put(self, request, pk):
        exam_subject = get_object_or_404(ExamSubject, pk=pk)
        if not self._may_enter(request.user, exam_subject):
            raise PermissionDenied("You cannot enter marks for this subject.")
        serializer = EnterMarksSerializer(data=request.data, context={"exam_subject": exam_subject})
        serializer.is_valid(raise_exception=True)
        with transaction.atomic():
            for item in serializer.validated_data["marks"]:
                absent = item["is_absent"]
                StudentMark.objects.update_or_create(
                    exam_subject=exam_subject,
                    student_id=item["student"],
                    defaults={
                        "marks": None if absent else item.get("marks"),
                        "is_absent": absent,
                        "entered_by": request.user,
                    },
                )
        return Response({"saved": len(serializer.validated_data["marks"])})


@extend_schema(request=OpenApiTypes.OBJECT, responses=OpenApiTypes.OBJECT)
class ExamSeatingView(APIView):
    """Start seating allocation as a Celery job (staff), or list seats (staff; a student sees their own)."""

    permission_classes = [IsAuthenticated]

    def get(self, request, pk):
        exam = get_object_or_404(Exam, pk=pk)
        seats = ExamSeat.objects.filter(exam=exam).select_related("student__user", "room")
        if request.user.role == Role.STUDENT:
            profile = getattr(request.user, "student_profile", None)
            seats = seats.filter(student=profile) if profile else seats.none()
        elif request.user.role not in (Role.ADMIN, Role.PRINCIPAL, Role.TEACHER):
            raise PermissionDenied("Your role cannot view seating.")
        return Response(ExamSeatSerializer(seats, many=True).data)

    def post(self, request, pk):
        if request.user.role not in (Role.ADMIN, Role.PRINCIPAL):
            raise PermissionDenied("Only admin or principal can allocate seats.")
        exam = get_object_or_404(Exam, pk=pk)
        from apps.workers.tasks import allocate_exam_seating_task

        result = allocate_exam_seating_task.delay(exam.id)
        return Response({"task_id": result.id}, status=status.HTTP_202_ACCEPTED)
