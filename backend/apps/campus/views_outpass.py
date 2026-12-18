"""Outpass & gate verification views with rate-limited parent OTP (/api/outpass/*)."""
from __future__ import annotations

import secrets

from django.db.models import Q
from django.utils import timezone
from drf_spectacular.utils import extend_schema
from rest_framework import serializers, status
from rest_framework.parsers import FormParser, MultiPartParser
from rest_framework.permissions import IsAuthenticated
from rest_framework.response import Response
from rest_framework.views import APIView

from apps.academics.models import StudentProfile
from apps.campus.models import Outpass
from apps.common.audit import log_audit
from apps.common.permissions import IsAdminOrPrincipal, IsGateStaff, IsManagement, make_role_permission
from apps.common.storage import save_uploaded_media
from apps.workers.notifications_service import generate_gate_code, generate_outpass_otp, verify_outpass_otp
from apps.workers.tasks import dispatch_async, send_sms_task

IsExitGateStaff = make_role_permission("GATE_STAFF", "ADMIN", "PRINCIPAL")


class OutpassPhotoUploadView(APIView):
    permission_classes = (IsAuthenticated,)
    parser_classes = (MultiPartParser, FormParser)

    @extend_schema(responses={"200": serializers.DictField()}, tags=["outpass"])
    def post(self, request):
        file = request.FILES.get("photo")
        if not file:
            return Response({"error": "No photo captured or uploaded."}, status=status.HTTP_400_BAD_REQUEST)
        url = save_uploaded_media("pickup_photos", file.name, file)
        return Response({"success": True, "photoUrl": url})


class OutpassRequestView(APIView):
    permission_classes = (IsAuthenticated,)

    @extend_schema(responses={"200": serializers.DictField()}, tags=["outpass"])
    def post(self, request):
        data = request.data or {}
        student_id = data.get("student_id")
        reason = data.get("reason")
        pickup_name = data.get("pickup_person_name")
        pickup_phone = data.get("pickup_person_phone")
        relationship = data.get("relationship")
        if not all((student_id, reason, pickup_name, pickup_phone, relationship)):
            return Response(
                {"error": "Please provide all required pickup person and student details."},
                status=status.HTTP_400_BAD_REQUEST,
            )
        student = StudentProfile.objects.filter(id=student_id).first()
        if not student:
            return Response({"error": "Student profile not found."}, status=status.HTTP_404_NOT_FOUND)

        date_stamp = timezone.localdate().strftime("%Y%m%d")
        suffix = 100 + secrets.randbelow(900)
        outpass_number = f"OP-{date_stamp}-{suffix}"
        parent_phone = data.get("parent_phone") or student.parent_phone
        branch_id = student.branch_id or request.user.branch_id
        verification_code = generate_gate_code()

        op = Outpass.objects.create(
            outpass_number=outpass_number,
            branch_id=branch_id,
            student=student,
            reason=reason,
            pickup_person_name=pickup_name,
            pickup_person_phone=pickup_phone,
            relationship=relationship,
            id_type=data.get("id_type") or "Aadhaar Card",
            id_number=data.get("id_number") or None,
            pickup_photo_url=data.get("pickup_photo_url") or None,
            parent_phone=parent_phone,
            parent_otp_verified=False,
            verification_code=verification_code,
            status=Outpass.Status.PENDING,
        )
        log_audit(request, "OUTPASS_REQUESTED", "outpasses", op.id, {"outpassNumber": outpass_number, "student": student.name})
        return Response(
            {
                "success": True,
                "message": "Outpass request created. Proceed to Parent OTP Verification.",
                "outpassId": op.id,
                "outpassNumber": outpass_number,
                "parentPhone": parent_phone,
            }
        )


class OutpassSendOtpView(APIView):
    permission_classes = (IsAuthenticated,)
    throttle_scope = "otp"

    @extend_schema(responses={"200": serializers.DictField()}, tags=["outpass"])
    def post(self, request, outpass_id: str):
        op = Outpass.objects.select_related("student").filter(id=outpass_id).first()
        if not op:
            return Response({"error": "Outpass not found."}, status=status.HTTP_404_NOT_FOUND)
        otp = generate_outpass_otp(op.id)
        msg = (
            f"Demo ERP: Security Outpass OTP for {op.student.name} is {otp}."
            " Valid for 15 minutes. Do not share with unknown persons."
        )
        dispatch_async(send_sms_task, op.branch_id, op.parent_phone, msg, "MANUAL", op.student.name, "outpass", op.id, request.user.id, True)
        log_audit(request, "PARENT_OTP_SENT", "outpasses", outpass_id, {"student": op.student.name})
        return Response(
            {
                "success": True,
                "message": f"OTP sent to registered parent mobile ({op.parent_phone[:3]}****{op.parent_phone[-3:]})",
            }
        )


class OutpassVerifyOtpView(APIView):
    permission_classes = (IsAuthenticated,)
    throttle_scope = "otp"

    @extend_schema(responses={"200": serializers.DictField()}, tags=["outpass"])
    def post(self, request, outpass_id: str):
        otp = (request.data or {}).get("otp")
        if not otp:
            return Response({"error": "OTP is required."}, status=status.HTTP_400_BAD_REQUEST)
        ok, message = verify_outpass_otp(outpass_id, otp)
        if not ok:
            return Response({"error": message}, status=status.HTTP_400_BAD_REQUEST)
        log_audit(request, "PARENT_OTP_VERIFIED", "outpasses", outpass_id, {"verified": True})
        return Response(
            {
                "success": True,
                "message": "Parent OTP successfully verified. Outpass forwarded to Principal for approval.",
            }
        )


class PendingPrincipalOutpassView(APIView):
    permission_classes = (IsAuthenticated, IsManagement)

    @extend_schema(responses={"200": serializers.DictField()}, tags=["outpass"])
    def get(self, request):
        branch_id = request.query_params.get("branch_id") or request.user.branch_id
        qs = (
            Outpass.objects.select_related(
                "student__class_ref", "student__section", "student__batch", "branch"
            )
            .filter(branch_id=branch_id, status=Outpass.Status.PENDING)
            .order_by("-requested_at")
        )
        out = [
            {
                "id": o.id,
                "outpass_number": o.outpass_number,
                "branch_id": o.branch_id,
                "student_id": o.student_id,
                "reason": o.reason,
                "pickup_person_name": o.pickup_person_name,
                "pickup_person_phone": o.pickup_person_phone,
                "relationship": o.relationship,
                "pickup_photo_url": o.pickup_photo_url,
                "parent_phone": o.parent_phone,
                "parent_otp_verified": 1 if o.parent_otp_verified else 0,
                "verification_code": o.verification_code,
                "status": o.status,
                "requested_at": o.requested_at,
                "student_name": o.student.name,
                "register_number": o.student.register_number,
                "student_photo": o.student.photo_url,
                "class_name": o.student.class_ref.name,
                "section_name": o.student.section.name,
                "batch_name": o.student.batch.name,
                "branch_name": o.branch.name,
                "principal_name": o.branch.principal_name,
            }
            for o in qs
        ]
        return Response({"pendingOutpasses": out})


class OutpassApproveView(APIView):
    permission_classes = (IsAuthenticated, IsAdminOrPrincipal)

    @extend_schema(responses={"200": serializers.DictField()}, tags=["outpass"])
    def post(self, request, outpass_id: str):
        op = Outpass.objects.select_related("student").filter(id=outpass_id).first()
        if not op:
            return Response({"error": "Outpass not found."}, status=status.HTTP_404_NOT_FOUND)
        sig_hash = f"SIG_DIGITAL_PRINCIPAL_{request.user.id[:8]}_{op.verification_code}_{int(timezone.now().timestamp() * 1000)}"
        op.status = Outpass.Status.APPROVED
        op.approved_by = request.user
        op.approved_at = timezone.now()
        op.digital_signature_hash = sig_hash
        op.save(update_fields=["status", "approved_by", "approved_at", "digital_signature_hash"])
        log_audit(request, "OUTPASS_APPROVED", "outpasses", outpass_id, {"outpassNumber": op.outpass_number})
        if op.parent_phone:
            msg = (
                f"Demo ERP: Outpass {op.outpass_number} for {op.student.name} has been APPROVED by the Principal."
                f" Gate code: {op.verification_code}."
            )
            dispatch_async(send_sms_task, op.branch_id, op.parent_phone, msg, "OUTPASS_APPROVED", op.student.name, "outpass", op.id, request.user.id)
        return Response(
            {
                "success": True,
                "message": f"Outpass {op.outpass_number} approved. Verification Code: {op.verification_code}",
                "verificationCode": op.verification_code,
                "digitalSignatureHash": sig_hash,
            }
        )


class OutpassRejectView(APIView):
    permission_classes = (IsAuthenticated, IsAdminOrPrincipal)

    @extend_schema(responses={"200": serializers.DictField()}, tags=["outpass"])
    def post(self, request, outpass_id: str):
        op = Outpass.objects.select_related("student").filter(id=outpass_id).first()
        if not op:
            return Response({"error": "Outpass not found."}, status=status.HTTP_404_NOT_FOUND)
        reason = (request.data or {}).get("reason") or "Rejected by Principal"
        op.status = Outpass.Status.REJECTED
        op.approved_by = request.user
        op.approved_at = timezone.now()
        op.rejection_reason = reason
        op.save(update_fields=["status", "approved_by", "approved_at", "rejection_reason"])
        log_audit(request, "OUTPASS_REJECTED", "outpasses", outpass_id, {"rejection_reason": reason})
        if op.parent_phone:
            msg = f"Demo ERP: Outpass {op.outpass_number} for {op.student.name} was REJECTED. Reason: {reason}."
            dispatch_async(send_sms_task, op.branch_id, op.parent_phone, msg, "OUTPASS_REJECTED", op.student.name, "outpass", op.id, request.user.id)
        return Response({"success": True, "message": "Outpass has been rejected."})


class GateVerifyView(APIView):
    permission_classes = (IsAuthenticated, IsGateStaff)

    @extend_schema(responses={"200": serializers.DictField()}, tags=["outpass"])
    def get(self, request, query_str: str):
        branch_id = request.query_params.get("branch_id") or request.user.branch_id
        q = query_str.strip()
        op = (
            Outpass.objects.select_related(
                "student__class_ref", "student__section", "student__batch",
                "branch", "approved_by", "exit_gate_staff", "return_gate_staff",
            )
            .filter(branch_id=branch_id)
            .filter(Q(outpass_number=q) | Q(verification_code=q) | Q(id=q))
            .first()
        )
        if not op:
            return Response({"error": "No matching outpass found with this code or number."}, status=status.HTTP_404_NOT_FOUND)
        return Response(
            {
                "outpass": {
                    "id": op.id,
                    "outpass_number": op.outpass_number,
                    "status": op.status,
                    "reason": op.reason,
                    "pickup_person_name": op.pickup_person_name,
                    "pickup_person_phone": op.pickup_person_phone,
                    "relationship": op.relationship,
                    "pickup_photo_url": op.pickup_photo_url,
                    "verification_code": op.verification_code,
                    "parent_otp_verified": 1 if op.parent_otp_verified else 0,
                    "requested_at": op.requested_at,
                    "approved_at": op.approved_at,
                    "exit_time": op.exit_time,
                    "return_time": op.return_time,
                    "student_name": op.student.name,
                    "register_number": op.student.register_number,
                    "student_photo": op.student.photo_url,
                    "gender": op.student.gender,
                    "student_phone": op.student.phone,
                    "class_name": op.student.class_ref.name,
                    "section_name": op.student.section.name,
                    "batch_name": op.student.batch.name,
                    "approved_by_name": op.approved_by.name if op.approved_by else None,
                    "exit_gate_staff_name": op.exit_gate_staff.name if op.exit_gate_staff else None,
                    "return_gate_staff_name": op.return_gate_staff.name if op.return_gate_staff else None,
                    "branch_name": op.branch.name,
                    "branch_city": op.branch.city,
                    "principal_name": op.branch.principal_name,
                }
            }
        )


class OutpassRecordExitView(APIView):
    permission_classes = (IsAuthenticated, IsExitGateStaff)

    @extend_schema(responses={"200": serializers.DictField()}, tags=["outpass"])
    def post(self, request, outpass_id: str):
        op = Outpass.objects.filter(id=outpass_id).first()
        if not op:
            return Response({"error": "Outpass not found."}, status=status.HTTP_404_NOT_FOUND)
        if op.status != Outpass.Status.APPROVED:
            return Response({"error": f"Cannot exit. Outpass status is {op.status}"}, status=status.HTTP_400_BAD_REQUEST)
        op.status = Outpass.Status.OUT
        op.exit_time = timezone.now()
        op.exit_gate_staff = request.user
        op.save(update_fields=["status", "exit_time", "exit_gate_staff"])
        log_audit(request, "GATE_EXIT_RECORDED", "outpasses", outpass_id, {"outpassNumber": op.outpass_number})
        return Response({"success": True, "message": "Student exit recorded successfully."})


class OutpassRecordReturnView(APIView):
    permission_classes = (IsAuthenticated, IsGateStaff)

    @extend_schema(responses={"200": serializers.DictField()}, tags=["outpass"])
    def post(self, request, outpass_id: str):
        op = Outpass.objects.filter(id=outpass_id).first()
        if not op:
            return Response({"error": "Outpass not found."}, status=status.HTTP_404_NOT_FOUND)
        if op.status != Outpass.Status.OUT:
            return Response({"error": f"Cannot record return. Outpass status is currently {op.status}"}, status=status.HTTP_400_BAD_REQUEST)
        op.status = Outpass.Status.RETURNED
        op.return_time = timezone.now()
        op.return_gate_staff = request.user
        op.save(update_fields=["status", "return_time", "return_gate_staff"])
        log_audit(request, "GATE_RETURN_RECORDED", "outpasses", outpass_id, {"outpassNumber": op.outpass_number})
        return Response({"success": True, "message": "Student return recorded successfully."})


class OutpassRegisterView(APIView):
    permission_classes = (IsAuthenticated,)

    @extend_schema(responses={"200": serializers.DictField()}, tags=["outpass"])
    def get(self, request):
        branch_id = request.query_params.get("branch_id") or request.user.branch_id
        qs = Outpass.objects.select_related(
            "student__class_ref", "student__section", "student__batch",
            "approved_by", "exit_gate_staff", "return_gate_staff",
        ).filter(branch_id=branch_id)
        status_filter = request.query_params.get("status")
        if status_filter and status_filter != "ALL":
            qs = qs.filter(status=status_filter)
        if request.query_params.get("date"):
            qs = qs.filter(requested_at__date=request.query_params["date"])
        if request.query_params.get("class_id"):
            qs = qs.filter(student__class_ref_id=request.query_params["class_id"])
        search = request.query_params.get("search")
        if search:
            qs = qs.filter(Q(student__name__icontains=search) | Q(student__register_number__icontains=search) | Q(outpass_number__icontains=search))

        rows = list(qs.order_by("-requested_at")[:100])
        outpasses = [
            {
                "id": o.id,
                "outpass_number": o.outpass_number,
                "status": o.status,
                "reason": o.reason,
                "pickup_person_name": o.pickup_person_name,
                "pickup_person_phone": o.pickup_person_phone,
                "relationship": o.relationship,
                "verification_code": o.verification_code,
                "parent_otp_verified": 1 if o.parent_otp_verified else 0,
                "requested_at": o.requested_at,
                "approved_at": o.approved_at,
                "exit_time": o.exit_time,
                "return_time": o.return_time,
                "student_id": o.student_id,
                "student_name": o.student.name,
                "register_number": o.student.register_number,
                "student_photo": o.student.photo_url,
                "class_name": o.student.class_ref.name,
                "section_name": o.student.section.name,
                "batch_name": o.student.batch.name,
                "approved_by_name": o.approved_by.name if o.approved_by else None,
                "exit_gate_staff_name": o.exit_gate_staff.name if o.exit_gate_staff else None,
                "return_gate_staff_name": o.return_gate_staff.name if o.return_gate_staff else None,
            }
            for o in rows
        ]
        counts = {
            "total": len(outpasses),
            "pending": sum(1 for o in outpasses if o["status"] == "PENDING"),
            "approved": sum(1 for o in outpasses if o["status"] == "APPROVED"),
            "out": sum(1 for o in outpasses if o["status"] == "OUT"),
            "returned": sum(1 for o in outpasses if o["status"] == "RETURNED"),
            "rejected": sum(1 for o in outpasses if o["status"] == "REJECTED"),
        }
        return Response({"counts": counts, "outpasses": outpasses})


class StudentOutpassHistoryView(APIView):
    permission_classes = (IsAuthenticated,)

    @extend_schema(responses={"200": serializers.DictField()}, tags=["outpass"])
    def get(self, request, student_id: str):
        own_sp = getattr(request.user, "student_profile", None)
        if request.user.role == "STUDENT" and (not own_sp or own_sp.id != student_id):
            return Response({"error": "Unauthorized to view another student outpass history."}, status=status.HTTP_403_FORBIDDEN)
        rows = Outpass.objects.select_related("approved_by", "exit_gate_staff", "return_gate_staff").filter(
            student_id=student_id
        ).order_by("-requested_at")
        history = [
            {
                "id": o.id,
                "outpass_number": o.outpass_number,
                "reason": o.reason,
                "pickup_person_name": o.pickup_person_name,
                "pickup_person_phone": o.pickup_person_phone,
                "relationship": o.relationship,
                "verification_code": o.verification_code,
                "parent_otp_verified": 1 if o.parent_otp_verified else 0,
                "status": o.status,
                "requested_at": o.requested_at,
                "approved_at": o.approved_at,
                "exit_time": o.exit_time,
                "return_time": o.return_time,
                "rejection_reason": o.rejection_reason,
                "approved_by_name": o.approved_by.name if o.approved_by else None,
                "exit_staff_name": o.exit_gate_staff.name if o.exit_gate_staff else None,
                "return_staff_name": o.return_gate_staff.name if o.return_gate_staff else None,
            }
            for o in rows
        ]
        return Response({"history": history})


class OutpassPrintView(APIView):
    permission_classes = (IsAuthenticated,)

    @extend_schema(responses={"200": serializers.DictField()}, tags=["outpass"])
    def get(self, request, outpass_id: str):
        o = (
            Outpass.objects.select_related(
                "student__class_ref", "student__section", "student__batch",
                "branch", "approved_by", "exit_gate_staff", "return_gate_staff",
            )
            .filter(id=outpass_id)
            .first()
        )
        if not o:
            return Response({"error": "Outpass record not found."}, status=status.HTTP_404_NOT_FOUND)
        return Response(
            {
                "outpass": {
                    "id": o.id,
                    "outpass_number": o.outpass_number,
                    "reason": o.reason,
                    "pickup_person_name": o.pickup_person_name,
                    "pickup_person_phone": o.pickup_person_phone,
                    "relationship": o.relationship,
                    "pickup_photo_url": o.pickup_photo_url,
                    "verification_code": o.verification_code,
                    "digital_signature_hash": o.digital_signature_hash,
                    "status": o.status,
                    "requested_at": o.requested_at,
                    "approved_at": o.approved_at,
                    "student_name": o.student.name,
                    "register_number": o.student.register_number,
                    "student_photo": o.student.photo_url,
                    "gender": o.student.gender,
                    "student_phone": o.student.phone,
                    "class_name": o.student.class_ref.name,
                    "section_name": o.student.section.name,
                    "batch_name": o.student.batch.name,
                    "principal_name": o.approved_by.name if o.approved_by else None,
                    "exit_gate_staff_name": o.exit_gate_staff.name if o.exit_gate_staff else None,
                    "return_gate_staff_name": o.return_gate_staff.name if o.return_gate_staff else None,
                    "college_name": o.branch.name,
                    "college_address": o.branch.address,
                    "college_phone": o.branch.phone,
                    "college_email": o.branch.email,
                    "college_city": o.branch.city,
                    "branch_principal": o.branch.principal_name,
                }
            }
        )
