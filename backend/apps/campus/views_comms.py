"""Grievances, SMS workflow/history, and Parent Connect WebRTC signaling views."""
from __future__ import annotations

import json
import re
from datetime import timedelta

from django.db.models import Count, Q, Sum
from django.utils import timezone
from drf_spectacular.utils import extend_schema
from rest_framework import serializers, status
from rest_framework.permissions import IsAuthenticated
from rest_framework.response import Response
from rest_framework.views import APIView

from apps.academics.models import StudentProfile
from apps.accounts.models import User
from apps.campus.models import (
    Grievance,
    PcBlocked,
    PcCall,
    PcContact,
    PcSchedule,
    PcSignal,
    SmsLog,
    SmsWorkflowSetting,
)
from apps.academics.issues import raise_issue, set_issue_status
from apps.common.audit import log_audit
from apps.common.permissions import IsAdminOrPrincipal, IsHostelStaff, make_role_permission
from apps.workers.notifications_service import list_sms_workflows, send_sms_now
from apps.workers.tasks import dispatch_async, send_push_to_users_task

IsSmsSender = make_role_permission("ADMIN", "PRINCIPAL", "WARDEN", "HEAD_WARDEN", "TEACHER", "HOD")
IsParentConnectUser = make_role_permission("STUDENT", "PARENT")

CLEAN_ROLE_RE = re.compile(r"\s*\((Student|Parent)\)\s*$", re.IGNORECASE)
PHONE_RE = re.compile(r"^[+0-9][0-9 \-]{6,18}$")
HHMM_RE = re.compile(r"^([01]\d|2[0-3]):[0-5]\d$")
RING_SECONDS = 45


def _clean_name(val: str | None) -> str:
    return CLEAN_ROLE_RE.sub("", val or "").strip()


# ---------------------------------------------------------------------------
# Grievances (/api/grievances/*)
# ---------------------------------------------------------------------------


class GrievanceListCreateView(APIView):
    def get_permissions(self):
        if self.request.method == "GET":
            return [IsAuthenticated(), IsHostelStaff()]
        return [IsAuthenticated()]

    @extend_schema(responses={"200": serializers.DictField()}, tags=["grievances"])
    def get(self, request):
        branch_id = request.query_params.get("branch_id") or request.user.branch_id
        qs = Grievance.objects.select_related("student", "responded_by").filter(branch_id=branch_id)
        if request.query_params.get("status"):
            qs = qs.filter(status=request.query_params["status"])
        return Response(
            {
                "grievances": [
                    {
                        "id": g.id,
                        "branch_id": g.branch_id,
                        "student_id": g.student_id,
                        "category": g.category,
                        "subject": g.subject,
                        "description": g.description,
                        "status": g.status,
                        "response": g.response,
                        "responded_by": g.responded_by_id,
                        "responded_at": g.responded_at,
                        "created_at": g.created_at,
                        "student_name": g.student.name,
                        "register_number": g.student.register_number,
                        "responded_by_name": g.responded_by.name if g.responded_by else None,
                    }
                    for g in qs.order_by("-created_at")
                ]
            }
        )

    @extend_schema(responses={"201": serializers.DictField()}, tags=["grievances"])
    def post(self, request):
        own_sp = getattr(request.user, "student_profile", None)
        if not own_sp:
            return Response({"error": "Only a student account can file a grievance."}, status=status.HTTP_403_FORBIDDEN)
        if own_sp.residence_status != "RESIDENT":
            return Response({"error": "Grievances are available to hostel residents only."}, status=status.HTTP_403_FORBIDDEN)
        data = request.data or {}
        if not data.get("subject") or not data.get("description"):
            return Response({"error": "subject and description are required."}, status=status.HTTP_400_BAD_REQUEST)
        grv = Grievance.objects.create(
            branch_id=own_sp.branch_id,
            student=own_sp,
            category=data.get("category") or "GENERAL",
            subject=data["subject"],
            description=data["description"],
        )
        raise_issue(
            request.user, branch_id=grv.branch_id, title=grv.subject, description=grv.description, category=grv.category, grievance=grv,
            location="Hostel",
        )
        log_audit(request, "GRIEVANCE_FILED", "grievances", grv.id, {"category": grv.category, "subject": grv.subject})
        return Response({"success": True, "id": grv.id, "message": "Grievance submitted to the Warden."}, status=status.HTTP_201_CREATED)


class GrievanceMineView(APIView):
    permission_classes = (IsAuthenticated,)

    @extend_schema(responses={"200": serializers.DictField()}, tags=["grievances"])
    def get(self, request):
        own_sp = getattr(request.user, "student_profile", None)
        target_id = request.query_params.get("student_id") or (own_sp.id if own_sp else None)
        if not target_id:
            return Response({"error": "No student profile linked to this account."}, status=status.HTTP_400_BAD_REQUEST)
        if request.user.role == "STUDENT" and (not own_sp or own_sp.id != target_id):
            return Response({"error": "Access denied: you can only view your own grievances."}, status=status.HTTP_403_FORBIDDEN)
        qs = Grievance.objects.select_related("responded_by").filter(student_id=target_id).order_by("-created_at")
        return Response(
            {
                "grievances": [
                    {
                        "id": g.id,
                        "category": g.category,
                        "subject": g.subject,
                        "description": g.description,
                        "status": g.status,
                        "response": g.response,
                        "responded_at": g.responded_at,
                        "created_at": g.created_at,
                        "responded_by_name": g.responded_by.name if g.responded_by else None,
                    }
                    for g in qs
                ]
            }
        )


class GrievanceRespondView(APIView):
    permission_classes = (IsAuthenticated, IsHostelStaff)

    @extend_schema(responses={"200": serializers.DictField()}, tags=["grievances"])
    def put(self, request, grievance_id: str):
        data = request.data or {}
        new_status = data.get("status")
        if new_status and new_status not in ("OPEN", "IN_PROGRESS", "RESOLVED"):
            return Response({"error": "status must be OPEN, IN_PROGRESS or RESOLVED."}, status=status.HTTP_400_BAD_REQUEST)
        grv = Grievance.objects.filter(id=grievance_id).first()
        if not grv:
            return Response({"error": "Grievance not found."}, status=status.HTTP_404_NOT_FOUND)
        if new_status:
            grv.status = new_status
        if data.get("response") is not None:
            grv.response = data["response"]
        grv.responded_by = request.user
        grv.responded_at = timezone.now()
        grv.save()
        if hasattr(grv, "issue"):
            set_issue_status(grv.issue, request.user, grv.status)
        log_audit(request, "GRIEVANCE_RESPONDED", "grievances", grievance_id, {"status": grv.status})
        return Response({"success": True, "message": "Grievance updated."})


# ---------------------------------------------------------------------------
# SMS (/api/sms/*)
# ---------------------------------------------------------------------------


class SmsLogsView(APIView):
    permission_classes = (IsAuthenticated, IsAdminOrPrincipal)

    @extend_schema(responses={"200": serializers.DictField()}, tags=["sms"])
    def get(self, request):
        branch_id = request.query_params.get("branch_id") or request.user.branch_id
        limit = min(int(request.query_params.get("limit") or 100), 300)
        rows = SmsLog.objects.select_related("sent_by").filter(branch_id=branch_id).order_by("-sent_at")[:limit]
        return Response(
            {
                "logs": [
                    {
                        "id": l.id,
                        "branch_id": l.branch_id,
                        "recipient_phone": l.recipient_phone,
                        "recipient_name": l.recipient_name,
                        "trigger_type": l.trigger_type,
                        "message": l.message,
                        "status": l.status,
                        "related_entity_type": l.related_entity_type,
                        "related_entity_id": l.related_entity_id,
                        "sent_by": l.sent_by_id,
                        "sent_at": l.sent_at,
                        "sent_by_name": l.sent_by.name if l.sent_by else None,
                    }
                    for l in rows
                ]
            }
        )


class SmsWorkflowsListView(APIView):
    permission_classes = (IsAuthenticated, IsAdminOrPrincipal)

    @extend_schema(responses={"200": serializers.DictField()}, tags=["sms"])
    def get(self, request):
        branch_id = request.query_params.get("branch_id") or request.user.branch_id
        return Response({"workflows": list_sms_workflows(branch_id)})


class SmsWorkflowUpdateView(APIView):
    permission_classes = (IsAuthenticated, IsAdminOrPrincipal)

    @extend_schema(responses={"200": serializers.DictField()}, tags=["sms"])
    def put(self, request, trigger_key: str):
        data = request.data or {}
        if not isinstance(data.get("is_enabled"), bool):
            return Response({"error": "is_enabled (boolean) is required."}, status=status.HTTP_400_BAD_REQUEST)
        branch_id = data.get("branch_id") or request.user.branch_id
        SmsWorkflowSetting.objects.update_or_create(
            id=f"{branch_id}-{trigger_key}",
            defaults={"branch_id": branch_id, "trigger_key": trigger_key, "is_enabled": data["is_enabled"]},
        )
        return Response({"success": True})


class SmsSendView(APIView):
    permission_classes = (IsAuthenticated, IsSmsSender)

    @extend_schema(responses={"200": serializers.DictField()}, tags=["sms"])
    def post(self, request):
        data = request.data or {}
        target_type = data.get("to")
        message = (data.get("message") or "").strip()
        if not message:
            return Response({"error": "message is required."}, status=status.HTTP_400_BAD_REQUEST)
        branch_id = request.user.branch_id
        recipients: list[tuple[str, str]] = []

        if target_type == "STUDENT":
            sid = data.get("student_id")
            if not sid:
                return Response({"error": "student_id is required."}, status=status.HTTP_400_BAD_REQUEST)
            sp = StudentProfile.objects.filter(id=sid, branch_id=branch_id).first()
            if not sp:
                return Response({"error": "Student not found."}, status=status.HTTP_404_NOT_FOUND)
            if sp.parent_phone:
                recipients.append((sp.parent_phone, f"{sp.parent_name or 'Parent'} ({sp.name})"))
        elif target_type == "CLASS":
            cls_id = data.get("class_id")
            if not cls_id:
                return Response({"error": "class_id is required."}, status=status.HTTP_400_BAD_REQUEST)
            qs = StudentProfile.objects.filter(branch_id=branch_id, class_ref_id=cls_id).exclude(parent_phone="")
            if data.get("section_id"):
                qs = qs.filter(section_id=data["section_id"])
            for sp in qs:
                if sp.parent_phone:
                    recipients.append((sp.parent_phone, f"{sp.parent_name or 'Parent'} ({sp.name})"))
        elif target_type == "CUSTOM":
            phone = data.get("phone")
            if not phone:
                return Response({"error": "phone is required."}, status=status.HTTP_400_BAD_REQUEST)
            recipients.append((phone, "Custom Recipient"))
        else:
            return Response({"error": "to must be one of 'STUDENT', 'CLASS', 'CUSTOM'."}, status=status.HTTP_400_BAD_REQUEST)

        if not recipients:
            return Response({"error": "No recipients with a phone number on file were found."}, status=status.HTTP_400_BAD_REQUEST)

        sent_count = 0
        for phone, rname in recipients:
            sent, _ = send_sms_now(
                branch_id=branch_id,
                phone=phone,
                recipient_name=rname,
                message=message,
                trigger="MANUAL",
                sent_by_id=request.user.id,
                skip_workflow_check=True,
            )
            if sent:
                sent_count += 1
        return Response({"success": True, "recipientsTargeted": len(recipients), "sent": sent_count})


# ---------------------------------------------------------------------------
# Parent Connect (/api/parent-connect/*)
# ---------------------------------------------------------------------------


def _ensure_pc_schedule() -> None:
    if PcSchedule.objects.count() == 0:
        PcSchedule.objects.bulk_create([PcSchedule(day_of_week=d) for d in range(7)], ignore_conflicts=True)


def _pc_availability() -> dict:
    _ensure_pc_schedule()
    now_local = timezone.localtime()
    # Sunday=0 .. Saturday=6 matching JS Date.getDay()
    py_dow = (now_local.weekday() + 1) % 7
    hhmm = now_local.strftime("%H:%M")
    row = PcSchedule.objects.filter(day_of_week=py_dow).first()
    sched_dict = (
        {
            "day_of_week": row.day_of_week,
            "start_time": row.start_time,
            "end_time": row.end_time,
            "max_duration_minutes": row.max_duration_minutes,
            "is_active": 1 if row.is_active else 0,
        }
        if row
        else None
    )
    if not row or not row.is_active:
        return {"isAllowed": False, "reason": "Calling is switched off today by the hostel.", "schedule": sched_dict}
    if hhmm < row.start_time or hhmm > row.end_time:
        return {"isAllowed": False, "reason": f"Calls are allowed between {row.start_time} and {row.end_time}.", "schedule": sched_dict}
    return {"isAllowed": True, "reason": None, "schedule": sched_dict}


def _end_pc_call(call_id: str, reason: str) -> None:
    call = PcCall.objects.filter(id=call_id, status__in=("ringing", "connected")).first()
    if not call:
        return
    now = timezone.now()
    if call.status == "connected":
        call.status = "ended"
    elif reason == "rejected":
        call.status = "rejected"
    else:
        call.status = "missed"
    call.ended_at = now
    call.end_reason = reason
    if call.started_at:
        elapsed = max(0, int((now - call.started_at).total_seconds()))
        local_dow = (timezone.localtime(call.started_at).weekday() + 1) % 7
        sched = PcSchedule.objects.filter(day_of_week=local_dow).first()
        cap_sec = (sched.max_duration_minutes if sched else 15) * 60
        call.duration_seconds = min(elapsed, cap_sec)
    else:
        call.duration_seconds = 0
    call.save()


def _pc_housekeeping() -> None:
    cutoff_ring = timezone.now() - timedelta(seconds=RING_SECONDS)
    PcCall.objects.filter(status="ringing", initiated_at__lt=cutoff_ring).update(
        status="missed", ended_at=timezone.now(), end_reason="no_answer"
    )
    for call in PcCall.objects.filter(status="connected", started_at__isnull=False):
        local_dow = (timezone.localtime(call.started_at).weekday() + 1) % 7
        sched = PcSchedule.objects.filter(day_of_week=local_dow).first()
        max_mins = sched.max_duration_minutes if sched else 15
        if call.started_at + timedelta(minutes=max_mins) < timezone.now():
            _end_pc_call(call.id, "max_duration_exceeded")


def _shape_call(call: PcCall | None, me_id: str) -> dict | None:
    if not call:
        return None
    return {
        "id": call.id,
        "status": call.status,
        "startedAt": call.started_at,
        "initiatedAt": call.initiated_at,
        "endReason": call.end_reason,
        "durationSeconds": call.duration_seconds,
        "isIncoming": call.caller_user_id != me_id,
        "peerUserId": call.parent_user_id if call.student_user_id == me_id else call.student_user_id,
    }


def _seed_pc_contacts() -> None:
    existing_sp_ids = set(PcContact.objects.values_list("student_profile_id", flat=True))
    missing = StudentProfile.objects.select_related("parent_user").filter(is_active=True).exclude(id__in=existing_sp_ids)
    to_create = []
    for sp in missing:
        raw_name = sp.parent_name or (sp.parent_user.name if sp.parent_user else "")
        cleaned = _clean_name(raw_name)
        if not cleaned:
            continue
        rel = "Mother" if re.match(r"^\s*(mrs|ms|smt|miss|shrimati)\b", cleaned, re.IGNORECASE) else "Father"
        to_create.append(
            PcContact(
                student_profile=sp,
                relationship=rel,
                name=cleaned,
                phone=sp.parent_phone or (sp.parent_user.phone if sp.parent_user else None),
                user_id=sp.parent_user_id,
            )
        )
    if to_create:
        PcContact.objects.bulk_create(to_create)


class ParentConnectContactsView(APIView):
    permission_classes = (IsAuthenticated,)

    @extend_schema(responses={"200": serializers.DictField()}, tags=["parent-connect"])
    def get(self, request):
        me = request.user
        qs = StudentProfile.objects.select_related(
            "user", "parent_user", "class_ref", "section"
        ).filter(is_active=True, user__is_active=True, parent_user__is_active=True)
        if me.role == "STUDENT":
            qs = qs.filter(user_id=me.id)
        elif me.role == "PARENT":
            qs = qs.filter(parent_user_id=me.id)
        elif me.role not in ("ADMIN", "PRINCIPAL", "HEAD_WARDEN", "WARDEN"):
            qs = qs.none()

        blocked = set(PcBlocked.objects.values_list("student_user_id", flat=True))
        revoked = {
            (c.student_profile.user_id, c.user_id)
            for c in PcContact.objects.select_related("student_profile").filter(is_authorized=False, user_id__isnull=False)
        }
        contacts = []
        i_am_student = me.role == "STUDENT"
        for sp in qs.order_by("name"):
            su = sp.user
            pu = sp.parent_user
            contacts.append(
                {
                    "pairKey": f"{sp.user_id}:{sp.parent_user_id}",
                    "userId": sp.parent_user_id if i_am_student else sp.user_id,
                    "name": _clean_name(pu.name if i_am_student else sp.name),
                    "role": "PARENT" if i_am_student else "STUDENT",
                    "gender": None if i_am_student else sp.gender,
                    "avatarUrl": pu.avatar_url if i_am_student else (sp.photo_url or su.avatar_url),
                    "relationship": "Parent" if i_am_student else "Your ward",
                    "registerNumber": sp.register_number,
                    "studentName": _clean_name(sp.name),
                    "parentName": _clean_name(pu.name or sp.parent_name),
                    "studentUserId": sp.user_id,
                    "parentUserId": sp.parent_user_id,
                    "studentAvatar": sp.photo_url or su.avatar_url,
                    "parentAvatar": pu.avatar_url,
                    "studentGender": sp.gender,
                    "dob": sp.date_of_birth,
                    "classLabel": " · ".join(filter(None, [sp.class_ref.name, sp.section.name])),
                    "hostelite": bool(sp.is_hostelite),
                    "blocked": (sp.user_id in blocked) or ((sp.user_id, sp.parent_user_id) in revoked),
                }
            )
        return Response({"contacts": contacts})


class ParentConnectAvailabilityView(APIView):
    permission_classes = (IsAuthenticated,)

    @extend_schema(responses={"200": serializers.DictField()}, tags=["parent-connect"])
    def get(self, request):
        return Response(_pc_availability())


class ParentConnectHistoryView(APIView):
    permission_classes = (IsAuthenticated,)

    @extend_schema(responses={"200": serializers.DictField()}, tags=["parent-connect"])
    def get(self, request):
        me = request.user
        qs = PcCall.objects.all()
        if me.role == "STUDENT":
            qs = qs.filter(student_user_id=me.id)
        elif me.role == "PARENT":
            qs = qs.filter(parent_user_id=me.id)
        elif me.role not in ("ADMIN", "PRINCIPAL", "HEAD_WARDEN", "WARDEN"):
            qs = qs.none()
        calls = list(qs.order_by("-initiated_at")[:100])
        uids = {c.student_user_id for c in calls} | {c.parent_user_id for c in calls}
        names = {u.id: _clean_name(u.name) for u in User.objects.filter(id__in=uids)}
        return Response(
            {
                "history": [
                    {
                        "id": c.id,
                        "student_user_id": c.student_user_id,
                        "parent_user_id": c.parent_user_id,
                        "caller_user_id": c.caller_user_id,
                        "status": c.status,
                        "initiated_at": c.initiated_at,
                        "started_at": c.started_at,
                        "ended_at": c.ended_at,
                        "duration_seconds": c.duration_seconds,
                        "end_reason": c.end_reason,
                        "student_name": names.get(c.student_user_id, ""),
                        "parent_name": names.get(c.parent_user_id, ""),
                        "direction": "out" if c.caller_user_id == me.id else "in",
                    }
                    for c in calls
                ]
            }
        )


class ParentConnectCallCreateView(APIView):
    permission_classes = (IsAuthenticated, IsParentConnectUser)

    @extend_schema(responses={"200": serializers.DictField()}, tags=["parent-connect"])
    def post(self, request):
        me = request.user
        to_user_id = (request.data or {}).get("to_user_id")
        if not to_user_id:
            return Response({"error": "to_user_id is required."}, status=status.HTTP_400_BAD_REQUEST)
        student_uid = me.id if me.role == "STUDENT" else to_user_id
        parent_uid = me.id if me.role == "PARENT" else to_user_id

        if not StudentProfile.objects.filter(user_id=student_uid, parent_user_id=parent_uid, is_active=True).exists():
            return Response({"error": "Unauthorized call: this student and parent are not linked."}, status=status.HTTP_400_BAD_REQUEST)
        if PcContact.objects.filter(student_profile__user_id=student_uid, user_id=parent_uid, is_authorized=False).exists():
            return Response({"error": "The hostel office has withdrawn this parent's calling access."}, status=status.HTTP_403_FORBIDDEN)
        if PcBlocked.objects.filter(student_user_id=student_uid).exists():
            return Response({"error": "Calling is switched off for this student by the hostel."}, status=status.HTTP_403_FORBIDDEN)

        av = _pc_availability()
        if not av["isAllowed"]:
            return Response({"error": av["reason"]}, status=status.HTTP_403_FORBIDDEN)
        _pc_housekeeping()
        busy = PcCall.objects.filter(status__in=("ringing", "connected")).filter(
            Q(student_user_id__in=(student_uid, parent_uid)) | Q(parent_user_id__in=(student_uid, parent_uid))
        ).exists()
        if busy:
            return Response({"error": "One of you is already on a call. Try again in a moment."}, status=status.HTTP_409_CONFLICT)

        call = PcCall.objects.create(student_user_id=student_uid, parent_user_id=parent_uid, caller_user_id=me.id)
        dispatch_async(
            send_push_to_users_task,
            [to_user_id],
            {"title": "Incoming call", "body": f"{_clean_name(me.name)} is calling you on Parent Connect", "data": {"type": "system", "id": call.id}},
        )
        return Response({"callId": call.id, "maxDurationMinutes": (av["schedule"] or {}).get("max_duration_minutes", 15)})


def _get_authorized_call(request, call_id: str) -> PcCall | None:
    call = PcCall.objects.filter(id=call_id).first()
    me = request.user
    if not call:
        return None
    if call.student_user_id != me.id and call.parent_user_id != me.id and me.role not in ("ADMIN", "PRINCIPAL", "HEAD_WARDEN", "WARDEN"):
        return None
    return call


class ParentConnectCallAcceptView(APIView):
    permission_classes = (IsAuthenticated,)

    @extend_schema(responses={"200": serializers.DictField()}, tags=["parent-connect"])
    def post(self, request, call_id: str):
        call = _get_authorized_call(request, call_id)
        if not call:
            return Response({"error": "Call not found."}, status=status.HTTP_404_NOT_FOUND)
        if call.caller_user_id == request.user.id:
            return Response({"error": "You cannot answer your own call."}, status=status.HTTP_400_BAD_REQUEST)
        updated = PcCall.objects.filter(id=call.id, status="ringing").update(status="connected", started_at=timezone.now())
        if not updated:
            return Response({"error": "This call is no longer ringing."}, status=status.HTTP_409_CONFLICT)
        PcSignal.objects.create(call_id=call.id, to_user_id=call.caller_user_id, type="accepted", payload=None)
        return Response({"success": True})


class ParentConnectCallRejectView(APIView):
    permission_classes = (IsAuthenticated,)

    @extend_schema(responses={"200": serializers.DictField()}, tags=["parent-connect"])
    def post(self, request, call_id: str):
        call = _get_authorized_call(request, call_id)
        if not call:
            return Response({"error": "Call not found."}, status=status.HTTP_404_NOT_FOUND)
        _end_pc_call(call.id, "rejected")
        return Response({"success": True})


class ParentConnectCallEndView(APIView):
    permission_classes = (IsAuthenticated,)

    @extend_schema(responses={"200": serializers.DictField()}, tags=["parent-connect"])
    def post(self, request, call_id: str):
        call = _get_authorized_call(request, call_id)
        if not call:
            return Response({"error": "Call not found."}, status=status.HTTP_404_NOT_FOUND)
        me = request.user
        is_admin = me.role in ("ADMIN", "PRINCIPAL", "HEAD_WARDEN", "WARDEN")
        if is_admin and me.id not in (call.student_user_id, call.parent_user_id):
            reason = "ended_by_admin"
        elif call.status == "ringing" and call.caller_user_id == me.id:
            reason = "cancelled"
        else:
            reason = "hangup"
        _end_pc_call(call.id, reason)
        if reason == "ended_by_admin":
            log_audit(request, "PARENT_CONNECT_CALL_ENDED", "pc_calls", call.id, {})
        return Response({"success": True})


class ParentConnectSignalView(APIView):
    permission_classes = (IsAuthenticated,)

    @extend_schema(responses={"200": serializers.DictField()}, tags=["parent-connect"])
    def post(self, request, call_id: str):
        call = _get_authorized_call(request, call_id)
        if not call:
            return Response({"error": "Call not found."}, status=status.HTTP_404_NOT_FOUND)
        me = request.user
        if me.id not in (call.student_user_id, call.parent_user_id):
            return Response({"error": "Not your call."}, status=status.HTTP_403_FORBIDDEN)
        data = request.data or {}
        sig_type = data.get("type")
        if sig_type not in ("offer", "answer", "ice"):
            return Response({"error": "Bad signal type."}, status=status.HTTP_400_BAD_REQUEST)
        if call.status not in ("ringing", "connected"):
            return Response({"error": "Call is over."}, status=status.HTTP_409_CONFLICT)
        to_uid = call.parent_user_id if me.id == call.student_user_id else call.student_user_id
        PcSignal.objects.create(call_id=call.id, to_user_id=to_uid, type=sig_type, payload=json.dumps(data.get("payload")))
        return Response({"success": True})


class ParentConnectPollView(APIView):
    permission_classes = (IsAuthenticated,)

    @extend_schema(responses={"200": serializers.DictField()}, tags=["parent-connect"])
    def get(self, request):
        me = request.user
        if me.role not in ("STUDENT", "PARENT"):
            return Response({"call": None, "signals": [], "known": None})
        _pc_housekeeping()
        after = int(request.query_params.get("after") or 0)
        live = (
            PcCall.objects.filter(status__in=("ringing", "connected"))
            .filter(Q(student_user_id=me.id) | Q(parent_user_id=me.id))
            .order_by("-initiated_at")
            .first()
        )
        known = None
        if request.query_params.get("call_id"):
            known = PcCall.objects.filter(id=request.query_params["call_id"]).filter(
                Q(student_user_id=me.id) | Q(parent_user_id=me.id)
            ).first()
        signals = PcSignal.objects.filter(to_user_id=me.id, id__gt=after).order_by("id")[:200]
        return Response(
            {
                "call": _shape_call(live, me.id),
                "known": _shape_call(known, me.id),
                "signals": [
                    {
                        "id": s.id,
                        "callId": s.call_id,
                        "type": s.type,
                        "payload": json.loads(s.payload) if s.payload else None,
                    }
                    for s in signals
                ],
            }
        )


class ParentConnectScheduleView(APIView):
    def get_permissions(self):
        if self.request.method == "PUT":
            return [IsAuthenticated(), IsHostelStaff()]
        return [IsAuthenticated()]

    @extend_schema(responses={"200": serializers.DictField()}, tags=["parent-connect"])
    def get(self, request):
        _ensure_pc_schedule()
        rows = PcSchedule.objects.order_by("day_of_week")
        return Response(
            {
                "schedule": [
                    {
                        "day_of_week": r.day_of_week,
                        "start_time": r.start_time,
                        "end_time": r.end_time,
                        "max_duration_minutes": r.max_duration_minutes,
                        "is_active": 1 if r.is_active else 0,
                    }
                    for r in rows
                ]
            }
        )

    @extend_schema(responses={"200": serializers.DictField()}, tags=["parent-connect"])
    def put(self, request):
        _ensure_pc_schedule()
        rows = (request.data or {}).get("schedule") or []
        for r in rows:
            st, et = str(r.get("start_time") or ""), str(r.get("end_time") or "")
            if not HHMM_RE.match(st) or not HHMM_RE.match(et) or et <= st:
                return Response({"error": "Each day needs a valid start time before its end time."}, status=status.HTTP_400_BAD_REQUEST)
            max_dur = int(r.get("max_duration_minutes") or 0)
            if not (1 <= max_dur <= 120):
                return Response({"error": "Maximum call length must be 1 to 120 minutes."}, status=status.HTTP_400_BAD_REQUEST)
            PcSchedule.objects.filter(day_of_week=int(r["day_of_week"])).update(
                start_time=st, end_time=et, max_duration_minutes=max_dur, is_active=bool(r.get("is_active"))
            )
        log_audit(request, "PARENT_CONNECT_SCHEDULE_UPDATED", "pc_schedule", "all", {"days": len(rows)})
        return Response({"success": True})


class ParentConnectLiveView(APIView):
    permission_classes = (IsAuthenticated, IsHostelStaff)

    @extend_schema(responses={"200": serializers.DictField()}, tags=["parent-connect"])
    def get(self, request):
        _pc_housekeeping()
        live = list(PcCall.objects.filter(status__in=("ringing", "connected")).order_by("-initiated_at"))
        uids = {c.student_user_id for c in live} | {c.parent_user_id for c in live}
        names = {u.id: _clean_name(u.name) for u in User.objects.filter(id__in=uids)}
        since_24h = timezone.now() - timedelta(hours=24)
        recent = PcCall.objects.filter(initiated_at__gt=since_24h)
        stats = {
            "calls24h": recent.count(),
            "completed24h": recent.filter(status="ended").count(),
            "missed24h": recent.filter(status__in=("missed", "rejected")).count(),
            "seconds24h": recent.aggregate(total=Sum("duration_seconds"))["total"] or 0,
        }
        return Response(
            {
                "live": [
                    {
                        "id": c.id,
                        "student_user_id": c.student_user_id,
                        "parent_user_id": c.parent_user_id,
                        "status": c.status,
                        "initiated_at": c.initiated_at,
                        "started_at": c.started_at,
                        "student_name": names.get(c.student_user_id, ""),
                        "parent_name": names.get(c.parent_user_id, ""),
                    }
                    for c in live
                ],
                "stats": stats,
            }
        )


class ParentConnectStudentBlockView(APIView):
    permission_classes = (IsAuthenticated, IsHostelStaff)

    @extend_schema(responses={"200": serializers.DictField()}, tags=["parent-connect"])
    def post(self, request, student_user_id: str):
        blocked = bool((request.data or {}).get("blocked"))
        if blocked:
            PcBlocked.objects.update_or_create(
                student_user_id=student_user_id, defaults={"reason": (request.data or {}).get("reason")}
            )
        else:
            PcBlocked.objects.filter(student_user_id=student_user_id).delete()
        log_audit(request, "PARENT_CONNECT_BLOCKED" if blocked else "PARENT_CONNECT_UNBLOCKED", "pc_blocked", student_user_id, {})
        return Response({"success": True})


class ParentConnectRegisterListView(APIView):
    permission_classes = (IsAuthenticated, IsHostelStaff)

    @extend_schema(responses={"200": serializers.DictField()}, tags=["parent-connect"])
    def get(self, request):
        _seed_pc_contacts()
        blocked = set(PcBlocked.objects.values_list("student_user_id", flat=True))
        contact_counts = dict(
            PcContact.objects.filter(is_authorized=True).values_list("student_profile_id").annotate(c=Count("id"))
        )
        call_aggs = {
            r["student_user_id"]: r
            for r in PcCall.objects.values("student_user_id").annotate(
                talk=Sum("duration_seconds"), cnt=Count("id", filter=~Q(status="ringing"))
            )
        }
        branch_id = request.query_params.get("branch_id") or request.user.branch_id
        qs = StudentProfile.objects.select_related("user", "class_ref", "section").filter(is_active=True)
        if branch_id:
            qs = qs.filter(branch_id=branch_id)
        students = []
        for idx, sp in enumerate(
            qs.order_by("register_number", "id"),
            start=1,
        ):
            cls_name = sp.class_ref.name if sp.class_ref else ""
            lower_cls = cls_name.lower()
            level = "II PU" if "2" in lower_cls or "ii" in lower_cls else ("I PU" if "1" in lower_cls or "i" in lower_cls else "")
            agg = call_aggs.get(sp.user_id, {})
            students.append(
                {
                    "id": sp.id,
                    "userId": sp.user_id,
                    "name": _clean_name(sp.name),
                    "registerNumber": sp.register_number,
                    "gender": sp.gender,
                    "dob": sp.date_of_birth,
                    "photo": sp.photo_url or (sp.user.avatar_url if sp.user else None),
                    "classLabel": " · ".join(filter(None, [cls_name, sp.section.name if sp.section else None])),
                    "level": level,
                    "tab": f"TAB-{idx:03d}",
                    "talkSeconds": agg.get("talk") or 0,
                    "callCount": agg.get("cnt") or 0,
                    "enabled": sp.user_id not in blocked,
                    "allowedContacts": contact_counts.get(sp.id, 0),
                }
            )
        return Response({"students": students})


class ParentConnectRegisterDetailView(APIView):
    permission_classes = (IsAuthenticated, IsHostelStaff)

    @extend_schema(responses={"200": serializers.DictField()}, tags=["parent-connect"])
    def get(self, request, student_id: str):
        _seed_pc_contacts()
        sp = StudentProfile.objects.filter(id=student_id).first()
        if not sp:
            return Response({"error": "Student not found."}, status=status.HTTP_404_NOT_FOUND)
        contacts = list(PcContact.objects.filter(student_profile=sp).order_by("created_at"))
        contacts.sort(key=lambda c: 0 if c.relationship == "Father" else (1 if c.relationship == "Mother" else 2))
        contacts_by_uid = {c.user_id: c for c in contacts if c.user_id}
        calls = PcCall.objects.filter(student_user_id=sp.user_id).order_by("-initiated_at")[:60]
        parent_users = {u.id: u for u in User.objects.filter(id__in=[c.parent_user_id for c in calls])}
        return Response(
            {
                "contacts": [
                    {
                        "id": c.id,
                        "relationship": c.relationship,
                        "name": _clean_name(c.name),
                        "phone": c.phone or "",
                        "authorized": bool(c.is_authorized),
                    }
                    for c in contacts
                ],
                "calls": [
                    {
                        "id": k.id,
                        "status": k.status,
                        "at": k.initiated_at,
                        "seconds": k.duration_seconds or 0,
                        "direction": "outgoing" if k.caller_user_id == sp.user_id else "incoming",
                        "name": _clean_name(
                            (contacts_by_uid[k.parent_user_id].name if k.parent_user_id in contacts_by_uid else None)
                            or (parent_users[k.parent_user_id].name if k.parent_user_id in parent_users else "")
                        ),
                        "relationship": contacts_by_uid[k.parent_user_id].relationship if k.parent_user_id in contacts_by_uid else "Parent",
                        "phone": (contacts_by_uid[k.parent_user_id].phone if k.parent_user_id in contacts_by_uid else None)
                        or (parent_users[k.parent_user_id].phone if k.parent_user_id in parent_users else "")
                        or "",
                    }
                    for k in calls
                ],
            }
        )


class ParentConnectAddContactView(APIView):
    permission_classes = (IsAuthenticated, IsHostelStaff)

    @extend_schema(responses={"200": serializers.DictField()}, tags=["parent-connect"])
    def post(self, request, student_id: str):
        data = request.data or {}
        rel = data.get("relationship")
        name = str(data.get("name") or "").strip()
        phone = str(data.get("phone") or "").strip() or None
        if rel not in ("Father", "Mother", "Guardian") or not name:
            return Response({"error": "Choose Father, Mother or Guardian and enter a name."}, status=status.HTTP_400_BAD_REQUEST)
        if phone and not PHONE_RE.match(phone):
            return Response({"error": "Enter a valid phone number."}, status=status.HTTP_400_BAD_REQUEST)
        c = PcContact.objects.create(student_profile_id=student_id, relationship=rel, name=name, phone=phone)
        log_audit(request, "PARENT_CONNECT_CONTACT_ADDED", "pc_contacts", c.id, {"student": student_id})
        return Response({"success": True, "id": c.id})


class ParentConnectEditContactView(APIView):
    permission_classes = (IsAuthenticated, IsHostelStaff)

    @extend_schema(responses={"200": serializers.DictField()}, tags=["parent-connect"])
    def put(self, request, contact_id: str):
        data = request.data or {}
        name = str(data.get("name") or "").strip()
        phone = str(data.get("phone") or "").strip() or None
        if phone and not PHONE_RE.match(phone):
            return Response({"error": "Enter a valid phone number."}, status=status.HTTP_400_BAD_REQUEST)
        c = PcContact.objects.filter(id=contact_id).first()
        if not c:
            return Response({"error": "Contact not found."}, status=status.HTTP_404_NOT_FOUND)
        if name:
            c.name = name
        c.phone = phone
        c.save(update_fields=["name", "phone"])
        log_audit(request, "PARENT_CONNECT_CONTACT_EDITED", "pc_contacts", contact_id, {})
        return Response({"success": True})


class ParentConnectAuthorizeContactView(APIView):
    permission_classes = (IsAuthenticated, IsHostelStaff)

    @extend_schema(responses={"200": serializers.DictField()}, tags=["parent-connect"])
    def post(self, request, contact_id: str):
        on = bool((request.data or {}).get("authorized"))
        updated = PcContact.objects.filter(id=contact_id).update(is_authorized=on)
        if not updated:
            return Response({"error": "Contact not found."}, status=status.HTTP_404_NOT_FOUND)
        log_audit(request, "PARENT_CONNECT_ACCESS_RESTORED" if on else "PARENT_CONNECT_ACCESS_REVOKED", "pc_contacts", contact_id, {})
        return Response({"success": True})
