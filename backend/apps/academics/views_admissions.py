"""Admission pipeline (/api/admissions/*): applicants from first enquiry until they are admitted as students.

The response shapes match client/src/academic/AdmissionAcademic.tsx. Admitting creates the student login and
profile and links the application, all or nothing.
"""

from django.db import transaction
from django.db.models import Q
from rest_framework import status
from rest_framework.response import Response
from rest_framework.views import APIView

from apps.accounts.models import Role
from apps.common.permissions import roles

from .models import AdmissionApplication, SchoolClass
from .views_people import _error
from .views_students import _standard_of, create_student

CanManageAdmissions = roles(Role.ADMIN, Role.PRINCIPAL, Role.HOD)

Stage = AdmissionApplication.Stage
TEXT_FIELDS = ("name", "gender", "phone", "parent_name", "parent_phone", "sslc_result", "previous_school", "stream", "note")
REQUIRED = ("name", "parent_name", "parent_phone")
ADMISSION_TYPES = {c for c, _ in AdmissionApplication.AdmissionType.choices}
STAGES = {c for c, _ in Stage.choices}


def _row(app: AdmissionApplication) -> dict:
    return {
        "id": str(app.id),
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
        "student_id": str(app.student_id) if app.student_id else None,
        "created_at": app.created_at.isoformat() if app.created_at else None,
        "updated_at": app.updated_at.isoformat() if app.updated_at else None,
    }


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
        admission_type = data.get("admission_type") or AdmissionApplication.AdmissionType.FIRST_PU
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
    permission_classes = [CanManageAdmissions]

    def get(self, request):
        qs = AdmissionApplication.objects.all()
        qp = request.query_params
        if qp.get("stage"):
            qs = qs.filter(stage=qp["stage"])
        if qp.get("admission_type"):
            qs = qs.filter(admission_type=qp["admission_type"])
        if qp.get("search"):
            term = qp["search"]
            qs = qs.filter(Q(name__icontains=term) | Q(parent_name__icontains=term) | Q(parent_phone__icontains=term))
        return Response({"applications": [_row(a) for a in qs]})

    def post(self, request):
        fields, error = _clean(request.data or {}, partial=False)
        if error:
            return _error(error)
        app = AdmissionApplication.objects.create(created_by=request.user, **fields)
        return Response({"success": True, "application": _row(app)}, status=status.HTTP_201_CREATED)


class AdmissionDetailView(APIView):
    permission_classes = [CanManageAdmissions]

    def get(self, request, pk):
        app = AdmissionApplication.objects.filter(pk=pk).first()
        if not app:
            return _error("Application not found.", status.HTTP_404_NOT_FOUND)
        return Response({"application": _row(app)})

    def patch(self, request, pk):
        app = AdmissionApplication.objects.filter(pk=pk).first()
        if not app:
            return _error("Application not found.", status.HTTP_404_NOT_FOUND)
        fields, error = _clean(request.data or {}, partial=True)
        if error:
            return _error(error)
        if app.stage == Stage.ADMITTED and set(fields) - {"note"}:
            return _error("This applicant is already admitted; edit the student record instead.", status.HTTP_409_CONFLICT)
        for key, value in fields.items():
            setattr(app, key, value)
        app.save()
        return Response({"success": True, "application": _row(app)})

    put = patch

    def delete(self, request, pk):
        app = AdmissionApplication.objects.filter(pk=pk).first()
        if not app:
            return _error("Application not found.", status.HTTP_404_NOT_FOUND)
        if app.stage == Stage.ADMITTED:
            return _error("An admitted applicant cannot be deleted; the student record depends on it.", status.HTTP_409_CONFLICT)
        app.delete()
        return Response({"success": True})


class AdmissionAdmitView(APIView):
    """Turn an application into a student: creates the login and profile and links them, all or nothing."""

    permission_classes = [CanManageAdmissions]

    def post(self, request, pk):
        with transaction.atomic():
            app = AdmissionApplication.objects.select_for_update().filter(pk=pk).first()
            if not app:
                return _error("Application not found.", status.HTTP_404_NOT_FOUND)
            if app.stage == Stage.ADMITTED:
                return _error("This applicant is already admitted.", status.HTTP_409_CONFLICT)
            if app.stage == Stage.REJECTED:
                return _error("This application was rejected. Move it back to an earlier stage before admitting.", status.HTTP_409_CONFLICT)
            data = request.data or {}
            register_number = str(data.get("register_number") or "").strip()
            class_id, section_id, batch_id = data.get("class_id"), data.get("section_id"), data.get("batch_id")
            if not (register_number and class_id and section_id and batch_id):
                return _error("register_number, class_id, section_id and batch_id are required.")
            section = SchoolClass.objects.filter(pk=section_id).first() if str(section_id).isdigit() else None
            if not section or _standard_of(section) != str(class_id):
                return _error("Choose a class and section.")
            created = create_student(
                {
                    "name": app.name,
                    "register_number": register_number,
                    "parent_name": app.parent_name,
                    "parent_phone": app.parent_phone,
                    "phone": app.phone or "",
                    "gender": app.gender or "",
                    "sslc_result": app.sslc_result or "",
                    "admission_type": app.admission_type,
                    "residence_status": "RESIDENT" if app.wants_hostel else "NON_RESIDENT",
                    "section_id": section.id,
                    "batch_id": batch_id,
                    "password": data.get("password"),
                }
            )
            if created.status_code != status.HTTP_201_CREATED:
                return created  # nothing was saved, e.g. the register number is taken
            app.student_id = int(created.data["id"])
            app.stage = Stage.ADMITTED
            app.save(update_fields=["student", "stage", "updated_at"])
        return Response({**created.data, "application": _row(app)}, status=status.HTTP_201_CREATED)
