"""Admission pipeline (/api/admissions/*): applicants from first enquiry until they are admitted as students."""
from __future__ import annotations

from django.db import transaction
from django.db.models import Q
from drf_spectacular.utils import extend_schema
from rest_framework import serializers, status
from rest_framework.permissions import IsAuthenticated
from rest_framework.response import Response
from rest_framework.views import APIView

from apps.academics.models import AdmissionApplication, Batch, Section, StudentProfile
from apps.academics.views_people import create_student
from apps.common.audit import log_audit
from apps.common.permissions import IsManagement

DICT_SCHEMA = {"200": serializers.DictField()}
Stage = AdmissionApplication.Stage
TEXT_FIELDS = ("name", "gender", "phone", "parent_name", "parent_phone", "sslc_result", "previous_school", "stream", "note")
REQUIRED = ("name", "parent_name", "parent_phone")
ADMISSION_TYPES = {c for c, _ in StudentProfile.AdmissionType.choices}
STAGES = {c for c, _ in Stage.choices}


def _row(app: AdmissionApplication) -> dict:
    return {
        "id": app.id,
        "branch_id": app.branch_id,
        "name": app.name,
        "gender": app.gender,
        "phone": app.phone,
        "parent_name": app.parent_name,
        "parent_phone": app.parent_phone,
        "sslc_result": app.sslc_result,
        "previous_school": app.previous_school,
        "admission_type": app.admission_type,
        "stream": app.stream,
        "wants_hostel": app.wants_hostel,
        "stage": app.stage,
        "note": app.note,
        "student_id": app.student_id,
        "created_at": app.created_at.isoformat() if app.created_at else None,
        "updated_at": app.updated_at.isoformat() if app.updated_at else None,
    }


def _branch_id(request) -> str | None:
    # Only an administrator may look at another branch; everyone else works in their own.
    if request.user.role == "ADMIN" and request.query_params.get("branch_id"):
        return request.query_params["branch_id"]
    return request.user.branch_id


def _bad(message: str) -> Response:
    return Response({"error": message}, status=status.HTTP_400_BAD_REQUEST)


def _clean(data, *, partial: bool) -> tuple[dict, str | None]:
    """Validate applicant fields from a request body; returns (fields, error message)."""
    fields: dict = {}
    for key in TEXT_FIELDS:
        if key in data:
            value = data.get(key)
            fields[key] = str(value).strip() if value not in (None, "") else None
    if not partial or any(k in data for k in REQUIRED):
        missing = [k for k in REQUIRED if (not partial or k in data) and not fields.get(k)]
        if missing:
            return {}, f"{', '.join(missing)} {'is' if len(missing) == 1 else 'are'} required."
    if "admission_type" in data or not partial:
        admission_type = data.get("admission_type") or StudentProfile.AdmissionType.FIRST_PU
        if admission_type not in ADMISSION_TYPES:
            return {}, f"admission_type must be one of {', '.join(sorted(ADMISSION_TYPES))}."
        fields["admission_type"] = admission_type
    if "stage" in data:
        stage = data.get("stage")
        if stage not in STAGES:
            return {}, f"stage must be one of {', '.join(sorted(STAGES))}."
        if stage == Stage.ADMITTED:
            return {}, "Use 'Admit' to admit an applicant: it creates the student record."
        fields["stage"] = stage
    if "wants_hostel" in data:
        fields["wants_hostel"] = bool(data.get("wants_hostel"))
    for key in ("phone", "parent_phone"):
        if fields.get(key) and len(fields[key]) > 32:
            return {}, f"{key} is too long."
    return fields, None


class AdmissionListCreateView(APIView):
    permission_classes = (IsAuthenticated, IsManagement)

    @extend_schema(responses=DICT_SCHEMA, tags=["admissions"])
    def get(self, request):
        qs = AdmissionApplication.objects.filter(branch_id=_branch_id(request)).order_by("-created_at")
        qp = request.query_params
        if qp.get("stage"):
            qs = qs.filter(stage=qp["stage"])
        if qp.get("admission_type"):
            qs = qs.filter(admission_type=qp["admission_type"])
        if qp.get("search"):
            term = qp["search"]
            qs = qs.filter(Q(name__icontains=term) | Q(parent_name__icontains=term) | Q(parent_phone__icontains=term))
        return Response({"applications": [_row(a) for a in qs]})

    @extend_schema(request=serializers.DictField(), responses=DICT_SCHEMA, tags=["admissions"])
    def post(self, request):
        fields, error = _clean(request.data or {}, partial=False)
        if error:
            return _bad(error)
        app = AdmissionApplication.objects.create(branch_id=request.user.branch_id, created_by=request.user, **fields)
        log_audit(request, "ADMISSION_APPLICATION_CREATED", "admission_applications", app.id, {"name": app.name})
        return Response({"success": True, "application": _row(app)}, status=status.HTTP_201_CREATED)


class AdmissionDetailView(APIView):
    permission_classes = (IsAuthenticated, IsManagement)

    def _get(self, request, application_id: str) -> AdmissionApplication | None:
        return AdmissionApplication.objects.filter(id=application_id, branch_id=_branch_id(request)).first()

    @extend_schema(responses=DICT_SCHEMA, tags=["admissions"])
    def get(self, request, application_id: str):
        app = self._get(request, application_id)
        if not app:
            return Response({"error": "Application not found."}, status=status.HTTP_404_NOT_FOUND)
        return Response({"application": _row(app)})

    @extend_schema(request=serializers.DictField(), responses=DICT_SCHEMA, tags=["admissions"])
    def patch(self, request, application_id: str):
        app = self._get(request, application_id)
        if not app:
            return Response({"error": "Application not found."}, status=status.HTTP_404_NOT_FOUND)
        fields, error = _clean(request.data or {}, partial=True)
        if error:
            return _bad(error)
        if app.stage == Stage.ADMITTED and set(fields) - {"note"}:
            return Response(
                {"error": "This applicant is already admitted; edit the student record instead."},
                status=status.HTTP_409_CONFLICT,
            )
        for key, value in fields.items():
            setattr(app, key, value)
        app.save()
        log_audit(request, "ADMISSION_APPLICATION_UPDATED", "admission_applications", app.id, {"stage": app.stage})
        return Response({"success": True, "application": _row(app)})

    put = patch

    @extend_schema(responses=DICT_SCHEMA, tags=["admissions"])
    def delete(self, request, application_id: str):
        app = self._get(request, application_id)
        if not app:
            return Response({"error": "Application not found."}, status=status.HTTP_404_NOT_FOUND)
        if app.stage == Stage.ADMITTED:
            return Response(
                {"error": "An admitted applicant cannot be deleted; the student record depends on it."},
                status=status.HTTP_409_CONFLICT,
            )
        app.delete()
        log_audit(request, "ADMISSION_APPLICATION_DELETED", "admission_applications", application_id, {})
        return Response({"success": True})


class AdmissionAdmitView(APIView):
    """Turn an application into a student: creates the login and profile and links them, all or nothing."""

    permission_classes = (IsAuthenticated, IsManagement)

    @extend_schema(request=serializers.DictField(), responses=DICT_SCHEMA, tags=["admissions"])
    def post(self, request, application_id: str):
        app = AdmissionApplication.objects.filter(id=application_id, branch_id=_branch_id(request)).first()
        if not app:
            return Response({"error": "Application not found."}, status=status.HTTP_404_NOT_FOUND)
        if app.stage == Stage.ADMITTED:
            return Response({"error": "This applicant is already admitted."}, status=status.HTTP_409_CONFLICT)
        if app.stage == Stage.REJECTED:
            return Response(
                {"error": "This application was rejected. Move it back to an earlier stage before admitting."},
                status=status.HTTP_409_CONFLICT,
            )
        data = request.data or {}
        register_number = str(data.get("register_number") or "").strip()
        class_id, section_id, batch_id = data.get("class_id"), data.get("section_id"), data.get("batch_id")
        if not (register_number and class_id and section_id and batch_id):
            return _bad("register_number, class_id, section_id and batch_id are required.")
        # Check the placement belongs to this branch (and the section to the class) before creating anything.
        if not Section.objects.filter(id=section_id, class_ref_id=class_id, class_ref__branch_id=app.branch_id).exists():
            return _bad("Choose a class and section of this branch.")
        if not Batch.objects.filter(id=batch_id, branch_id=app.branch_id).exists():
            return _bad("Choose a batch of this branch.")

        payload = {
            "branch_id": app.branch_id,
            "name": app.name,
            "register_number": register_number,
            "parent_name": app.parent_name,
            "parent_phone": app.parent_phone,
            "phone": app.phone,
            "gender": app.gender,
            "sslc_result": app.sslc_result,
            "admission_type": app.admission_type,
            "residence_status": "RESIDENT" if app.wants_hostel else "NON_RESIDENT",
            "is_hostelite": app.wants_hostel,
            "class_id": class_id,
            "section_id": section_id,
            "batch_id": batch_id,
            "username": data.get("username"),
            "password": data.get("password"),
        }
        with transaction.atomic():
            created = create_student(request, payload)
            if created.status_code != status.HTTP_201_CREATED:
                return created  # validation problem (e.g. register number taken): nothing was saved
            app.student_id = created.data["id"]
            app.stage = Stage.ADMITTED
            app.save(update_fields=["student", "stage", "updated_at"])
        log_audit(request, "ADMISSION_APPLICATION_ADMITTED", "admission_applications", app.id, {"student_id": app.student_id})
        return Response({**created.data, "application": _row(app)}, status=status.HTTP_201_CREATED)
