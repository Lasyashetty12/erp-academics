import time
from collections import defaultdict

from django.core.cache import cache
from drf_spectacular.utils import extend_schema
from rest_framework import generics, status
from rest_framework.permissions import IsAuthenticated
from rest_framework.response import Response
from rest_framework.views import APIView

from apps.accounts.models import Role
from apps.common.permissions import roles

from django.db.models import Count

from django.db import IntegrityError, transaction
from django.shortcuts import get_object_or_404
from django.utils import timezone

from apps.academics.models import Room, SchoolClass, Subject, TeacherProfile

from .models import Day, PeriodSlot, SectionTimetable, TimetableEntry, TimetableVersion
from .serializers import GenerateTimetableSerializer, TimetableEntrySerializer
from .versions import is_blocked, live_version, record_version, restore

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

        if is_blocked():
            return Response(
                {"detail": "The timetable is frozen. Unfreeze it before generating a new one."},
                status=status.HTTP_409_CONFLICT,
            )
        serializer = GenerateTimetableSerializer(data=request.data)
        serializer.is_valid(raise_exception=True)
        result = generate_timetable_task.delay(serializer.validated_data.get("school_class"))
        return Response({"task_id": result.id}, status=status.HTTP_202_ACCEPTED)


class PeriodListView(APIView):
    """The teaching periods with their start and end times. Gaps between them are the breaks. Anyone signed in may read them
    (a student's timetable shows the times)."""

    permission_classes = [IsAuthenticated]

    def get(self, request):
        return Response(
            [{"number": p.number, "start": p.start_time, "end": p.end_time} for p in PeriodSlot.objects.order_by("number")]
        )


class WorkloadView(APIView):
    """Periods and hours per subject for the whole college, from the saved timetable."""

    permission_classes = [roles(Role.ADMIN, Role.PRINCIPAL)]

    def get(self, request):
        try:
            minutes = max(20, min(120, int(request.query_params.get("period_minutes", 50))))
        except ValueError:
            minutes = 50
        rows = (
            TimetableEntry.objects.values("subject__name")
            .annotate(periods=Count("id"), teachers=Count("teacher", distinct=True))
            .order_by("-periods", "subject__name")
        )
        total_periods = sum(r["periods"] for r in rows)
        peak = max((r["periods"] for r in rows), default=0)
        out = []
        for r in rows:
            out.append(
                {
                    "department": r["subject__name"],
                    "periods": r["periods"],
                    "hours": round(r["periods"] * minutes / 60, 1),
                    "teachers": r["teachers"],
                    "periods_per_teacher": round(r["periods"] / r["teachers"], 1) if r["teachers"] else 0,
                    "share": round(100 * r["periods"] / peak) if peak else 0,
                }
            )
        return Response(
            {
                "total_periods": total_periods,
                "total_hours": round(total_periods * minutes / 60, 1),
                "rows": out,
            }
        )


VERSION_ACTIONS = {"freeze", "unfreeze", "activate", "rename", "delete"}
DAY_VALUES = {d.value for d in Day}
MAX_PUBLISH_ENTRIES = 6000


MAX_GRID_CELLS = 5000


def _clean_grid(raw):
    """Keep only the fields the saved grid needs. Returns None when it is too large or not a grid."""
    if not isinstance(raw, dict):
        return None
    out, total = {}, 0
    for class_id, g in raw.items():
        if not isinstance(g, dict):
            continue
        cells = g.get("cells") if isinstance(g.get("cells"), dict) else {}
        total += len(cells)
        if total > MAX_GRID_CELLS:
            return None

        def clean_slots(raw_slots):
            return [
                {"key": str(s.get("key", ""))[:12], "label": str(s.get("label", ""))[:60], "start": str(s.get("start", ""))[:8],
                 "end": str(s.get("end", ""))[:8], "kind": str(s.get("kind", ""))[:10]}
                for s in (raw_slots or [])[:60]
                if isinstance(s, dict)
            ]

        out[str(class_id)] = {
            "slots": clean_slots(g.get("slots")),
            # Saturday runs shorter periods, so its times are saved too (older saves have none).
            "sat_slots": clean_slots(g.get("sat_slots")),
            "cells": {str(k)[:60]: str(v)[:600] for k, v in cells.items()},
        }
    return out


def _version_json(v):
    return {
        "id": v.id,
        "label": v.label,
        "created_at": v.created_at,
        "is_live": v.is_live,
        "is_frozen": v.is_frozen,
        "entry_count": len(v.entries),
    }


class VersionListView(APIView):
    """Saved timetable versions, newest first. POST saves the current timetable as a new version."""

    permission_classes = [roles(Role.ADMIN, Role.PRINCIPAL)]

    def get(self, request):
        return Response([_version_json(v) for v in TimetableVersion.objects.all()[:200]])

    def post(self, request):
        label = str(request.data.get("label", "")).strip()[:120]
        if not label:
            label = f"Saved {timezone.localtime():%d %b %Y, %H:%M}"
        version = record_version(label)
        return Response(_version_json(version), status=status.HTTP_201_CREATED)


class VersionEntriesView(APIView):
    """The rows of one saved version, with names, in the same shape as the live timetable."""

    permission_classes = [roles(Role.ADMIN, Role.PRINCIPAL)]

    def get(self, request, pk):
        version = get_object_or_404(TimetableVersion, pk=pk)
        class_id = request.query_params.get("school_class")
        subjects = dict(Subject.objects.values_list("id", "name"))
        rooms = dict(Room.objects.values_list("id", "name"))
        teachers = {t.id: t.user.full_name for t in TeacherProfile.objects.select_related("user")}
        rows = []
        for i, row in enumerate(version.entries, start=1):
            if class_id and str(row["school_class_id"]) != class_id:
                continue
            rows.append({
                "id": i,
                "school_class": row["school_class_id"],
                "subject": row["subject_id"],
                "subject_name": subjects.get(row["subject_id"], ""),
                "teacher": row["teacher_id"],
                "teacher_name": teachers.get(row["teacher_id"]),
                "room": row["room_id"],
                "room_name": rooms.get(row["room_id"]),
                "day_of_week": row["day_of_week"],
                "period_number": row["period_number"],
            })
        return Response(rows)


class VersionActionView(APIView):
    """freeze: make this version live and lock it. unfreeze: allow changes again.
    activate: make an old version the live timetable ("take it force")."""

    permission_classes = [roles(Role.ADMIN, Role.PRINCIPAL)]

    def post(self, request, pk, action):
        if action not in VERSION_ACTIONS:
            return Response(status=status.HTTP_404_NOT_FOUND)
        version = get_object_or_404(TimetableVersion, pk=pk)
        if action == "rename":
            label = str(request.data.get("label", "")).strip()[:120]
            if not label:
                return Response({"detail": "Give the timetable a name."}, status=status.HTTP_400_BAD_REQUEST)
            version.label = label
            version.save(update_fields=["label", "updated_at"])
            return Response(_version_json(version))
        if action == "delete":
            if version.is_live:
                return Response({"detail": "This is the live timetable. Make another version live before deleting it."}, status=status.HTTP_409_CONFLICT)
            version.delete()
            return Response({"deleted": True})
        live = live_version()
        if action in {"freeze", "activate"} and live and live.is_frozen and live.id != version.id:
            return Response(
                {"detail": "The current timetable is frozen. Unfreeze it before switching versions."},
                status=status.HTTP_409_CONFLICT,
            )
        with transaction.atomic():
            if action == "unfreeze":
                version.is_frozen = False
                version.save(update_fields=["is_frozen", "updated_at"])
            else:
                if action == "freeze":
                    version.is_frozen = True
                if not version.is_live or action == "activate":
                    restore(version)
                if action == "freeze":
                    version.save(update_fields=["is_frozen", "updated_at"])
        bump_timetable_version()
        version.refresh_from_db()
        return Response(_version_json(version))


MAX_SECTION_CELLS = 600  # 6 days x up to 7 periods x a few rows, with room to spare


def _section_json(t):
    return {
        "id": t.id,
        "school_class": t.school_class_id,
        "label": t.label,
        "created_at": t.created_at,
        "cells": t.cells,
    }


class SectionTimetableView(APIView):
    """Saved section timetables, newest first. POST saves (and freezes) one section's timetable."""

    permission_classes = [roles(Role.ADMIN, Role.PRINCIPAL)]

    def get(self, request):
        qs = SectionTimetable.objects.all()
        class_id = request.query_params.get("school_class")
        if class_id:
            qs = qs.filter(school_class_id=class_id)
        return Response([_section_json(t) for t in qs[:50]])

    def post(self, request):
        class_id = request.data.get("school_class")
        cells = request.data.get("cells")
        if not SchoolClass.objects.filter(pk=class_id).exists():
            return Response({"detail": "Unknown class."}, status=status.HTTP_400_BAD_REQUEST)
        if not isinstance(cells, dict) or len(cells) > MAX_SECTION_CELLS:
            return Response({"detail": "Send cells as an object of up to 600 boxes."}, status=status.HTTP_400_BAD_REQUEST)
        label = str(request.data.get("label", "")).strip()[:120] or f"Saved {timezone.localtime():%d %b %Y, %H:%M}"
        saved = SectionTimetable.objects.create(school_class_id=class_id, label=label, cells=cells)
        return Response(_section_json(saved), status=status.HTTP_201_CREATED)


class PublishTimetableView(APIView):
    """Save the whole-college timetable made in the generator as a new version, live and frozen.

    Body: {"label": str, "entries": [{"school_class", "subject", "teacher", "day_of_week", "period_number"}]}.
    Rooms are assigned here: the classes in one period each get a different room.
    """

    permission_classes = [roles(Role.ADMIN, Role.PRINCIPAL)]

    def post(self, request):
        if is_blocked():
            return Response(
                {"detail": "The timetable is frozen. Unfreeze it before saving a new one."},
                status=status.HTTP_409_CONFLICT,
            )
        label = str(request.data.get("label", "")).strip()[:120] or f"Saved {timezone.localtime():%d %b %Y, %H:%M}"
        raw = request.data.get("entries")
        if not isinstance(raw, list) or not raw:
            return Response({"detail": "Allocate the timetable before saving it."}, status=status.HTTP_400_BAD_REQUEST)
        if len(raw) > MAX_PUBLISH_ENTRIES:
            return Response({"detail": "The timetable is too large to save at once."}, status=status.HTTP_400_BAD_REQUEST)

        grid = _clean_grid(request.data.get("grid") or {})
        if grid is None:
            return Response({"detail": "The timetable grid is too large to save."}, status=status.HTTP_400_BAD_REQUEST)
        try:
            rows = [
                {
                    "school_class_id": int(e["school_class"]),
                    "subject_id": int(e["subject"]),
                    "teacher_id": int(e["teacher"]),
                    "day_of_week": str(e["day_of_week"]),
                    "period_number": int(e["period_number"]),
                }
                for e in raw
            ]
        except (KeyError, TypeError, ValueError):
            return Response({"detail": "Some periods are missing a subject, teacher or period number."}, status=status.HTTP_400_BAD_REQUEST)
        if any(r["day_of_week"] not in DAY_VALUES for r in rows):
            return Response({"detail": "A period has an unknown day."}, status=status.HTTP_400_BAD_REQUEST)

        class_ids = set(SchoolClass.objects.values_list("id", flat=True))
        subject_ids = set(Subject.objects.values_list("id", flat=True))
        teacher_ids = set(TeacherProfile.objects.values_list("id", flat=True))
        if any(r["school_class_id"] not in class_ids or r["subject_id"] not in subject_ids or r["teacher_id"] not in teacher_ids for r in rows):
            return Response({"detail": "The timetable refers to a class, subject or teacher that no longer exists. Reload and allocate again."}, status=status.HTTP_400_BAD_REQUEST)

        room_ids = list(Room.objects.order_by("name").values_list("id", flat=True))
        used = defaultdict(set)
        for r in rows:
            slot = (r["day_of_week"], r["period_number"])
            free = [rid for rid in room_ids if rid not in used[slot]]
            if not free:
                return Response({"detail": f"Not enough rooms for every class in {r['day_of_week']} period {r['period_number']}."}, status=status.HTTP_400_BAD_REQUEST)
            r["room_id"] = free[0]
            used[slot].add(free[0])

        try:
            with transaction.atomic():
                TimetableEntry.objects.all().delete()
                TimetableEntry.objects.bulk_create([TimetableEntry(**r) for r in rows])
                version = record_version(label, grid=grid)
                version.is_frozen = True
                version.save(update_fields=["is_frozen", "updated_at"])
        except IntegrityError:
            return Response({"detail": "A teacher or class is in two places in one period. Allocate again."}, status=status.HTTP_409_CONFLICT)
        bump_timetable_version()
        return Response(_version_json(version), status=status.HTTP_201_CREATED)


class VersionGridView(APIView):
    """The saved generator grid of one version, per class: slots with times and the cell text."""

    permission_classes = [roles(Role.ADMIN, Role.PRINCIPAL)]

    def get(self, request, pk):
        version = get_object_or_404(TimetableVersion, pk=pk)
        return Response(version.grid or {})
