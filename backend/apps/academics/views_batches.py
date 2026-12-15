"""Batches page API: batches (NEET, JEE, KCET, Regular PU...) with their students and the sections they cover.

The response shapes match client/src/pages/BatchesPage.tsx. A student's batch is their own, else their
section's default batch. A batch cannot be deleted while students are in it. Reading is open to admin,
principal, HOD and teachers; changes are admin and principal only.
"""

from django.db.models import Q
from rest_framework import status
from rest_framework.response import Response
from rest_framework.views import APIView

from apps.accounts.models import Role
from apps.common.permissions import roles

from .models import Batch, SchoolClass, StudentProfile
from .views_people import _error
from .views_students import STANDARD_NAMES, _section_label, _standard_of

CanRead = roles(Role.ADMIN, Role.PRINCIPAL, Role.HOD, Role.TEACHER)
CanManage = roles(Role.ADMIN, Role.PRINCIPAL)

BATCH_PRESETS = [
    {"name": "NEET Batch", "code": "NEET"},
    {"name": "JEE Batch", "code": "JEE"},
    {"name": "KCET Batch", "code": "KCET"},
    {"name": "Regular PU", "code": "REG"},
]


def _members(batch):
    """Students whose effective batch is this one."""
    return StudentProfile.objects.filter(
        Q(batch=batch) | Q(batch__isnull=True, school_class__default_batch=batch)
    )


def _class_name(sc: SchoolClass) -> str:
    return STANDARD_NAMES.get(_standard_of(sc), _standard_of(sc))


class BatchPresetsView(APIView):
    """Preset batches not created yet."""

    permission_classes = [CanRead]

    def get(self, request):
        have = set(Batch.objects.values_list("code", flat=True))
        return Response({"presets": [p for p in BATCH_PRESETS if p["code"] not in have]})


class BatchListCreateView(APIView):
    def get_permissions(self):
        return [CanManage() if self.request.method == "POST" else CanRead()]

    def get(self, request):
        rows = [
            {"id": str(b.id), "name": b.name, "code": b.code, "studentCount": _members(b).count()}
            for b in Batch.objects.all()
        ]
        return Response({"batches": rows})

    def post(self, request):
        data = request.data or {}
        name = (data.get("name") or "").strip()
        code = (data.get("code") or "").strip().upper()
        if not name or not code:
            return _error("name and code are required.")
        if len(name) > 128 or len(code) > 64:
            return _error("The name or code is too long.")
        if Batch.objects.filter(code=code).exists():
            return _error(f"A batch with the code {code} already exists.", status.HTTP_409_CONFLICT)
        batch = Batch.objects.create(name=name, code=code)
        return Response({"success": True, "id": str(batch.id), "message": "Batch created successfully."}, status=status.HTTP_201_CREATED)


class BatchDetailView(APIView):
    def get_permissions(self):
        return [CanManage() if self.request.method in ("PUT", "DELETE") else CanRead()]

    def get(self, request, pk):
        batch = Batch.objects.filter(pk=pk).first()
        if not batch:
            return _error("Batch not found.", status.HTTP_404_NOT_FOUND)
        students = _members(batch).select_related("user", "school_class").order_by(
            "school_class__standard", "school_class__code", "roll_number"
        )
        if request.user.role == Role.TEACHER:
            from .views_students import teacher_section_ids

            students = students.filter(school_class_id__in=teacher_section_ids(request.user))
        rows, seen, coverage = [], set(), []
        for sp in students:
            sc = sp.school_class
            rows.append(
                {
                    "id": str(sp.id),
                    "register_number": sp.register_number or str(sp.roll_number),
                    "name": sp.user.full_name,
                    "phone": sp.user.phone or None,
                    "admission_type": sp.admission_type,
                    "class_name": _class_name(sc),
                    "section_name": _section_label(sc),
                }
            )
            if sc.id not in seen:
                seen.add(sc.id)
                coverage.append(
                    {"class_id": _standard_of(sc), "section_id": str(sc.id), "class_name": _class_name(sc), "section_name": _section_label(sc)}
                )
        defaults = [
            {"class_id": _standard_of(sc), "section_id": str(sc.id), "class_name": _class_name(sc), "section_name": _section_label(sc)}
            for sc in SchoolClass.objects.filter(default_batch=batch).order_by("standard", "code")
        ]
        return Response(
            {
                "batch": {"id": str(batch.id), "name": batch.name, "code": batch.code},
                "students": rows,
                "coverage": coverage,
                "defaultSections": defaults,
            }
        )

    def put(self, request, pk):
        batch = Batch.objects.filter(pk=pk).first()
        if not batch:
            return _error("Batch not found.", status.HTTP_404_NOT_FOUND)
        data = request.data or {}
        if data.get("name"):
            batch.name = str(data["name"]).strip()[:128]
        if data.get("code"):
            code = str(data["code"]).strip().upper()[:64]
            if Batch.objects.exclude(pk=batch.pk).filter(code=code).exists():
                return _error(f"A batch with the code {code} already exists.", status.HTTP_409_CONFLICT)
            batch.code = code
        batch.save()
        return Response({"success": True, "message": "Batch updated successfully."})

    def delete(self, request, pk):
        batch = Batch.objects.filter(pk=pk).first()
        if not batch:
            return _error("Batch not found.", status.HTTP_404_NOT_FOUND)
        count = _members(batch).count()
        if count:
            return _error(f"Cannot delete: {count} student(s) are still enrolled in this batch.")
        batch.delete()
        return Response({"success": True, "message": "Batch deleted successfully."})
