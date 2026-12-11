from rest_framework import generics
from rest_framework.permissions import IsAuthenticated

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
    queryset = SchoolClass.objects.all()
    serializer_class = SchoolClassSerializer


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
    queryset = TeacherProfile.objects.select_related("user").order_by("employee_code")
    serializer_class = TeacherSerializer
    permission_classes = [roles(Role.ADMIN, Role.PRINCIPAL)]
