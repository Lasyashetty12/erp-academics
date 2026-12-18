"""Classes, sections, and batches endpoints (/api/classes/*, /api/batches/*)."""
from __future__ import annotations

from django.db.models import Count
from drf_spectacular.utils import extend_schema
from rest_framework import serializers, status
from rest_framework.permissions import IsAuthenticated
from rest_framework.response import Response
from rest_framework.views import APIView

from apps.academics.models import Batch, ClassRoom, Section, StudentProfile
from apps.common.audit import log_audit
from apps.common.permissions import IsAdminOrPrincipal
from apps.core.models import Room
from apps.core.serializers import RoomSerializer

CLASS_NAME_PRESETS = ["1 PUC", "2 PUC", "Long Term"]
BATCH_PRESETS = [
    {"name": "NEET Batch", "code": "NEET"},
    {"name": "JEE Batch", "code": "JEE"},
    {"name": "KCET Batch", "code": "KCET"},
    {"name": "Regular PU", "code": "REG"},
]


class ClassRoomsOptionsView(APIView):
    """Rooms available for section classroom assignment."""

    permission_classes = (IsAuthenticated,)

    @extend_schema(responses={"200": serializers.DictField()}, tags=["academics"])
    def get(self, request):
        branch_id = request.query_params.get("branch_id") or request.user.branch_id
        rooms = Room.objects.filter(branch_id=branch_id).order_by("floor", "room_number")
        return Response({"rooms": RoomSerializer(rooms, many=True).data})


class ClassNamePresetsView(APIView):
    """Unused preset class names for Add Class dropdown."""

    permission_classes = (IsAuthenticated,)

    @extend_schema(responses={"200": serializers.DictField()}, tags=["academics"])
    def get(self, request):
        branch_id = request.query_params.get("branch_id") or request.user.branch_id
        existing = set(ClassRoom.objects.filter(branch_id=branch_id).values_list("name", flat=True))
        return Response({"presets": [n for n in CLASS_NAME_PRESETS if n not in existing]})


class ClassListCreateView(APIView):
    """List classes with nested sections/rooms/student counts or create a new class."""

    def get_permissions(self):
        if self.request.method == "POST":
            return [IsAuthenticated(), IsAdminOrPrincipal()]
        return [IsAuthenticated()]

    @extend_schema(responses={"200": serializers.DictField()}, tags=["academics"])
    def get(self, request):
        branch_id = request.query_params.get("branch_id") or request.user.branch_id
        classes = (
            ClassRoom.objects.filter(branch_id=branch_id)
            .annotate(student_count=Count("students"))
            .order_by("name")
        )
        sections = (
            Section.objects.select_related("room", "default_batch")
            .filter(class_ref__branch_id=branch_id)
            .annotate(student_count=Count("students"))
            .order_by("name")
        )
        sections_by_class: dict[str, list[dict]] = {}
        for sec in sections:
            sections_by_class.setdefault(sec.class_ref_id, []).append(
                {
                    "id": sec.id,
                    "class_id": sec.class_ref_id,
                    "name": sec.name,
                    "default_batch_id": sec.default_batch_id,
                    "room_id": sec.room_id,
                    "room_number": sec.room.room_number if sec.room else None,
                    "room_floor": sec.room.floor if sec.room else None,
                    "default_batch_name": sec.default_batch.name if sec.default_batch else None,
                    "default_batch_code": sec.default_batch.code if sec.default_batch else None,
                    "studentCount": sec.student_count,
                }
            )

        payload = [
            {
                "id": c.id,
                "branch_id": c.branch_id,
                "name": c.name,
                "sections": sections_by_class.get(c.id, []),
                "studentCount": c.student_count,
            }
            for c in classes
        ]
        return Response({"classes": payload})

    @extend_schema(responses={"201": serializers.DictField()}, tags=["academics"])
    def post(self, request):
        data = request.data or {}
        name = (data.get("name") or "").strip()
        if not name:
            return Response({"error": "name is required."}, status=status.HTTP_400_BAD_REQUEST)
        cls = ClassRoom.objects.create(branch_id=data.get("branch_id") or request.user.branch_id, name=name)
        log_audit(request, "CLASS_CREATED", "classes", cls.id, {"name": name})
        return Response(
            {"success": True, "id": cls.id, "message": "Class created successfully."},
            status=status.HTTP_201_CREATED,
        )


class ClassDetailView(APIView):
    """Update or delete an academic class."""

    permission_classes = (IsAuthenticated, IsAdminOrPrincipal)

    @extend_schema(responses={"200": serializers.DictField()}, tags=["academics"])
    def put(self, request, class_id: str):
        cls = ClassRoom.objects.filter(id=class_id).first()
        if not cls:
            return Response({"error": "Class not found."}, status=status.HTTP_404_NOT_FOUND)
        name = (request.data or {}).get("name")
        if name:
            cls.name = str(name).strip()
            cls.save(update_fields=["name"])
        log_audit(request, "CLASS_UPDATED", "classes", class_id, {"name": cls.name})
        return Response({"success": True, "message": "Class updated successfully."})

    @extend_schema(responses={"200": serializers.DictField()}, tags=["academics"])
    def delete(self, request, class_id: str):
        count = StudentProfile.objects.filter(class_ref_id=class_id).count()
        if count > 0:
            return Response(
                {"error": f"Cannot delete: {count} student(s) are still enrolled in this class."},
                status=status.HTTP_400_BAD_REQUEST,
            )
        ClassRoom.objects.filter(id=class_id).delete()
        log_audit(request, "CLASS_DELETED", "classes", class_id, {})
        return Response({"success": True, "message": "Class deleted successfully."})


class ClassSectionCreateView(APIView):
    """Add a section to a class."""

    permission_classes = (IsAuthenticated, IsAdminOrPrincipal)

    @extend_schema(responses={"201": serializers.DictField()}, tags=["academics"])
    def post(self, request, class_id: str):
        cls = ClassRoom.objects.filter(id=class_id).first()
        if not cls:
            return Response({"error": "Class not found."}, status=status.HTTP_404_NOT_FOUND)
        data = request.data or {}
        name = (data.get("name") or "").strip()
        if not name:
            return Response({"error": "name is required."}, status=status.HTTP_400_BAD_REQUEST)
        room_id = data.get("room_id") or None
        sec = Section.objects.create(class_ref=cls, name=name, room_id=room_id)
        log_audit(request, "SECTION_CREATED", "sections", sec.id, {"class_id": class_id, "name": name, "room_id": room_id})
        return Response(
            {"success": True, "id": sec.id, "message": "Section added successfully."},
            status=status.HTTP_201_CREATED,
        )


class SectionRoomAssignView(APIView):
    """Assign or clear a classroom for a section."""

    permission_classes = (IsAuthenticated, IsAdminOrPrincipal)

    @extend_schema(responses={"200": serializers.DictField()}, tags=["academics"])
    def put(self, request, section_id: str):
        sec = Section.objects.filter(id=section_id).first()
        if not sec:
            return Response({"error": "Section not found."}, status=status.HTTP_404_NOT_FOUND)
        room_id = (request.data or {}).get("room_id") or None
        sec.room_id = room_id
        sec.save(update_fields=["room"])
        log_audit(request, "SECTION_ROOM_ASSIGNED", "sections", section_id, {"room_id": room_id})
        return Response(
            {"success": True, "message": "Classroom assigned successfully." if room_id else "Classroom unassigned."}
        )


class SectionDefaultBatchView(APIView):
    """Assign or clear default batch for a section."""

    permission_classes = (IsAuthenticated, IsAdminOrPrincipal)

    @extend_schema(responses={"200": serializers.DictField()}, tags=["academics"])
    def put(self, request, section_id: str):
        sec = Section.objects.filter(id=section_id).first()
        if not sec:
            return Response({"error": "Section not found."}, status=status.HTTP_404_NOT_FOUND)
        batch_id = (request.data or {}).get("batch_id") or None
        sec.default_batch_id = batch_id
        sec.save(update_fields=["default_batch"])
        log_audit(request, "SECTION_DEFAULT_BATCH_SET", "sections", section_id, {"batch_id": batch_id})
        return Response(
            {"success": True, "message": "Default batch assigned." if batch_id else "Default batch cleared."}
        )


class SectionDeleteView(APIView):
    """Delete an empty section."""

    permission_classes = (IsAuthenticated, IsAdminOrPrincipal)

    @extend_schema(responses={"200": serializers.DictField()}, tags=["academics"])
    def delete(self, request, section_id: str):
        count = StudentProfile.objects.filter(section_id=section_id).count()
        if count > 0:
            return Response(
                {"error": f"Cannot delete: {count} student(s) are still enrolled in this section."},
                status=status.HTTP_400_BAD_REQUEST,
            )
        Section.objects.filter(id=section_id).delete()
        log_audit(request, "SECTION_DELETED", "sections", section_id, {})
        return Response({"success": True, "message": "Section deleted successfully."})


class BatchPresetsView(APIView):
    """Unused preset batch codes for a branch."""

    permission_classes = (IsAuthenticated,)

    @extend_schema(responses={"200": serializers.DictField()}, tags=["academics"])
    def get(self, request):
        branch_id = request.query_params.get("branch_id") or request.user.branch_id
        existing = set(Batch.objects.filter(branch_id=branch_id).values_list("code", flat=True))
        return Response({"presets": [p for p in BATCH_PRESETS if p["code"] not in existing]})


class BatchListCreateView(APIView):
    """List batches with student counts or create a new batch."""

    def get_permissions(self):
        if self.request.method == "POST":
            return [IsAuthenticated(), IsAdminOrPrincipal()]
        return [IsAuthenticated()]

    @extend_schema(responses={"200": serializers.DictField()}, tags=["academics"])
    def get(self, request):
        branch_id = request.query_params.get("branch_id") or request.user.branch_id
        batches = (
            Batch.objects.filter(branch_id=branch_id)
            .annotate(student_count=Count("students"))
            .order_by("name")
        )
        return Response(
            {
                "batches": [
                    {
                        "id": b.id,
                        "branch_id": b.branch_id,
                        "name": b.name,
                        "code": b.code,
                        "studentCount": b.student_count,
                    }
                    for b in batches
                ]
            }
        )

    @extend_schema(responses={"201": serializers.DictField()}, tags=["academics"])
    def post(self, request):
        data = request.data or {}
        name = (data.get("name") or "").strip()
        code = (data.get("code") or "").strip()
        if not name or not code:
            return Response({"error": "name and code are required."}, status=status.HTTP_400_BAD_REQUEST)
        batch = Batch.objects.create(
            branch_id=data.get("branch_id") or request.user.branch_id,
            name=name,
            code=code,
        )
        log_audit(request, "BATCH_CREATED", "batches", batch.id, {"name": name, "code": code})
        return Response(
            {"success": True, "id": batch.id, "message": "Batch created successfully."},
            status=status.HTTP_201_CREATED,
        )


class BatchDetailView(APIView):
    """Batch detail with students and derived coverage, update, or delete."""

    def get_permissions(self):
        if self.request.method in ("PUT", "DELETE"):
            return [IsAuthenticated(), IsAdminOrPrincipal()]
        return [IsAuthenticated()]

    @extend_schema(responses={"200": serializers.DictField()}, tags=["academics"])
    def get(self, request, batch_id: str):
        batch = Batch.objects.filter(id=batch_id).first()
        if not batch:
            return Response({"error": "Batch not found."}, status=status.HTTP_404_NOT_FOUND)

        students_qs = (
            StudentProfile.objects.select_related("class_ref", "section")
            .filter(batch_id=batch_id)
            .order_by("class_ref__name", "section__name", "name")
        )
        students = [
            {
                "id": sp.id,
                "register_number": sp.register_number,
                "name": sp.name,
                "phone": sp.phone,
                "admission_type": sp.admission_type,
                "class_name": sp.class_ref.name,
                "section_name": sp.section.name,
            }
            for sp in students_qs
        ]
        seen_cov: set[tuple[str, str]] = set()
        coverage = []
        for sp in students_qs:
            key = (sp.class_ref_id, sp.section_id)
            if key not in seen_cov:
                seen_cov.add(key)
                coverage.append(
                    {
                        "class_id": sp.class_ref_id,
                        "section_id": sp.section_id,
                        "class_name": sp.class_ref.name,
                        "section_name": sp.section.name,
                    }
                )
        default_sections = [
            {
                "class_id": sec.class_ref_id,
                "section_id": sec.id,
                "class_name": sec.class_ref.name,
                "section_name": sec.name,
            }
            for sec in Section.objects.select_related("class_ref")
            .filter(default_batch_id=batch_id)
            .order_by("class_ref__name", "name")
        ]
        return Response(
            {
                "batch": {"id": batch.id, "branch_id": batch.branch_id, "name": batch.name, "code": batch.code},
                "students": students,
                "coverage": coverage,
                "defaultSections": default_sections,
            }
        )

    @extend_schema(responses={"200": serializers.DictField()}, tags=["academics"])
    def put(self, request, batch_id: str):
        batch = Batch.objects.filter(id=batch_id).first()
        if not batch:
            return Response({"error": "Batch not found."}, status=status.HTTP_404_NOT_FOUND)
        data = request.data or {}
        if data.get("name"):
            batch.name = str(data["name"]).strip()
        if data.get("code"):
            batch.code = str(data["code"]).strip()
        batch.save()
        log_audit(request, "BATCH_UPDATED", "batches", batch_id, {"name": batch.name, "code": batch.code})
        return Response({"success": True, "message": "Batch updated successfully."})

    @extend_schema(responses={"200": serializers.DictField()}, tags=["academics"])
    def delete(self, request, batch_id: str):
        count = StudentProfile.objects.filter(batch_id=batch_id).count()
        if count > 0:
            return Response(
                {"error": f"Cannot delete: {count} student(s) are still enrolled in this batch."},
                status=status.HTTP_400_BAD_REQUEST,
            )
        Batch.objects.filter(id=batch_id).delete()
        log_audit(request, "BATCH_DELETED", "batches", batch_id, {})
        return Response({"success": True, "message": "Batch deleted successfully."})
