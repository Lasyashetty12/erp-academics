from django.db import transaction
from drf_spectacular.utils import extend_schema
from rest_framework import generics, status
from rest_framework.permissions import IsAuthenticated
from rest_framework.response import Response
from rest_framework.views import APIView

from apps.accounts.models import Role
from apps.common.permissions import roles

from .models import TimetableEntry
from .serializers import GenerateTimetableSerializer, TimetableEntrySerializer


class TimetableListView(generics.ListAPIView):
    """Timetable rows. Students see their own class, teachers see their own periods, staff see all."""

    serializer_class = TimetableEntrySerializer

    def get_queryset(self):
        user = self.request.user
        qs = TimetableEntry.objects.select_related("subject", "teacher__user", "room")
        if user.role == Role.STUDENT:
            profile = getattr(user, "student_profile", None)
            return qs.filter(school_class_id=profile.school_class_id) if profile else qs.none()
        if user.role == Role.TEACHER:
            profile = getattr(user, "teacher_profile", None)
            return qs.filter(teacher=profile) if profile else qs.none()
        class_id = self.request.query_params.get("school_class")
        return qs.filter(school_class_id=class_id) if class_id else qs


class GenerateTimetableView(APIView):
    """Queue a timetable build. Runs as a Celery job, so the web request returns at once."""

    permission_classes = [roles(Role.ADMIN, Role.PRINCIPAL)]

    @extend_schema(request=GenerateTimetableSerializer, responses={202: None})
    def post(self, request):
        from apps.workers.tasks import generate_timetable_task

        serializer = GenerateTimetableSerializer(data=request.data)
        serializer.is_valid(raise_exception=True)
        result = generate_timetable_task.delay(serializer.validated_data.get("school_class"))
        return Response({"task_id": result.id}, status=status.HTTP_202_ACCEPTED)
