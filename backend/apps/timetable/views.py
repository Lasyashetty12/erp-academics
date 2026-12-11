import time

from django.core.cache import cache
from drf_spectacular.utils import extend_schema
from rest_framework import generics, status
from rest_framework.response import Response
from rest_framework.views import APIView

from apps.accounts.models import Role
from apps.common.permissions import roles

from .models import TimetableEntry
from .serializers import GenerateTimetableSerializer, TimetableEntrySerializer

# Timetables change rarely, and every student loads one at the start of each period.
TIMETABLE_TTL_SECONDS = 60
VERSION_KEY = "timetable:version"


def bump_timetable_version():
    """Call after a rebuild so every cached timetable is treated as stale."""
    cache.set(VERSION_KEY, time.time(), None)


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

    def _scope(self):
        user = self.request.user
        if user.role == Role.STUDENT:
            profile = getattr(user, "student_profile", None)
            return f"class:{profile.school_class_id}" if profile else None
        if user.role == Role.TEACHER:
            profile = getattr(user, "teacher_profile", None)
            return f"teacher:{profile.id}" if profile else None
        return f"all:{self.request.query_params.get('school_class', '')}"

    def list(self, request, *args, **kwargs):
        scope = self._scope()
        if scope is None:
            return super().list(request, *args, **kwargs)
        version = cache.get(VERSION_KEY, 0)
        key = f"timetable:{version}:{scope}:{request.get_full_path()}"
        data = cache.get(key)
        if data is None:
            data = super().list(request, *args, **kwargs).data
            cache.set(key, data, TIMETABLE_TTL_SECONDS)
        return Response(data)


class GenerateTimetableView(APIView):
    """Build the timetable. Runs inline on the free tier (no worker), and as a Celery job when one exists."""

    permission_classes = [roles(Role.ADMIN, Role.PRINCIPAL)]

    @extend_schema(request=GenerateTimetableSerializer, responses={202: None})
    def post(self, request):
        from apps.workers.tasks import generate_timetable_task

        serializer = GenerateTimetableSerializer(data=request.data)
        serializer.is_valid(raise_exception=True)
        result = generate_timetable_task.delay(serializer.validated_data.get("school_class"))
        return Response({"task_id": result.id}, status=status.HTTP_202_ACCEPTED)
