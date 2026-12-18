"""OTP, SMS workflow, and Web Push notification services."""
from __future__ import annotations

import json
import logging
import secrets
from datetime import timedelta

from django.conf import settings
from django.utils import timezone

from apps.accounts.models import PushSubscription
from apps.campus.models import Outpass, OutpassOtp, SmsLog, SmsWorkflowSetting

logger = logging.getLogger(__name__)

SMS_TRIGGER_LABELS = {
    "ATTENDANCE_ABSENT": "Student Marked Absent",
    "OUTPASS_APPROVED": "Outpass Approved",
    "OUTPASS_REJECTED": "Outpass Rejected",
    "OUTPASS_STUDENT_EXIT": "Student Exited Campus (Outpass)",
    "OUTPASS_STUDENT_RETURN": "Student Returned to Campus (Outpass)",
    "GRIEVANCE_RESPONDED": "Hostel Grievance Responded",
    "TEST_SCHEDULED": "New Test/Exam Scheduled",
}


def generate_outpass_otp(outpass_id: str) -> str:
    """Create a cryptographically random 6-digit OTP valid for 15 minutes."""
    otp_code = str(100000 + secrets.randbelow(900000))
    OutpassOtp.objects.create(
        outpass_id=outpass_id,
        otp_code=otp_code,
        expires_at=timezone.now() + timedelta(minutes=15),
    )
    return otp_code


def generate_gate_code() -> str:
    """Create a 4-digit gate verification code."""
    return str(1000 + secrets.randbelow(9000))


def verify_outpass_otp(outpass_id: str, entered_code: str) -> tuple[bool, str]:
    """Verify the latest active OTP for an outpass and mark parent_otp_verified."""
    record = (
        OutpassOtp.objects.filter(outpass_id=outpass_id, verified_at__isnull=True)
        .order_by("-expires_at")
        .first()
    )
    if not record:
        return False, "No active OTP found. Please request a new OTP."
    if record.expires_at < timezone.now():
        return False, "OTP has expired. Please request a new one."
    if record.otp_code != (entered_code or "").strip():
        return False, "Invalid OTP code entered."

    now = timezone.now()
    record.verified_at = now
    record.save(update_fields=["verified_at"])
    Outpass.objects.filter(id=outpass_id).update(parent_otp_verified=True, parent_verified_at=now)
    return True, "Parent verification successful."


def is_sms_trigger_enabled(branch_id: str, trigger_key: str) -> bool:
    setting = SmsWorkflowSetting.objects.filter(branch_id=branch_id, trigger_key=trigger_key).first()
    return True if setting is None else bool(setting.is_enabled)


def send_sms_now(
    *,
    branch_id: str,
    phone: str,
    message: str,
    trigger: str,
    recipient_name: str | None = None,
    related_entity_type: str | None = None,
    related_entity_id: str | None = None,
    sent_by_id: str | None = None,
    skip_workflow_check: bool = False,
) -> tuple[bool, str | None]:
    """Send SMS via configured gateway/log and persist sms_logs."""
    if not phone:
        return False, "No phone number on file."
    if not skip_workflow_check and trigger != "MANUAL":
        if not is_sms_trigger_enabled(branch_id, trigger):
            return False, "Workflow disabled for this trigger."

    logger.info("[SMS] To=%s Trigger=%s Message=%s", phone, trigger, message)
    SmsLog.objects.create(
        branch_id=branch_id,
        recipient_phone=phone,
        recipient_name=recipient_name,
        trigger_type=trigger,
        message=message,
        status=SmsLog.SmsStatus.SENT,
        related_entity_type=related_entity_type,
        related_entity_id=related_entity_id,
        sent_by_id=sent_by_id,
    )
    return True, None


def list_sms_workflows(branch_id: str) -> list[dict]:
    rows = SmsWorkflowSetting.objects.filter(branch_id=branch_id)
    by_key = {row.trigger_key: row.is_enabled for row in rows}
    return [
        {
            "trigger_key": key,
            "label": label,
            "is_enabled": by_key.get(key, True),
        }
        for key, label in SMS_TRIGGER_LABELS.items()
    ]


def send_push_to_users_now(user_ids: list[str], payload: dict) -> int:
    """Deliver Web Push payloads using pywebpush and purge expired 404/410 endpoints."""
    if not user_ids:
        return 0
    pub = getattr(settings, "VAPID_PUBLIC_KEY", "")
    priv = getattr(settings, "VAPID_PRIVATE_KEY", "")
    if not pub or not priv:
        return 0

    from pywebpush import WebPushException, webpush  # type: ignore

    subs = list(PushSubscription.objects.filter(user_id__in=user_ids))
    sent = 0
    body = json.dumps(
        {
            "title": payload.get("title", "Demo ERP"),
            "body": payload.get("body", ""),
            "icon": payload.get("icon", "/icons/icon-192.png"),
            "badge": payload.get("badge", "/icons/badge-72.png"),
            "data": payload.get("data", {}),
        }
    )
    for sub in subs:
        try:
            webpush(
                subscription_info={
                    "endpoint": sub.endpoint,
                    "keys": {"p256dh": sub.p256dh, "auth": sub.auth},
                },
                data=body,
                vapid_private_key=priv,
                vapid_claims={"sub": getattr(settings, "VAPID_CLAIMS_EMAIL", "mailto:admin@example.com")},
            )
            sent += 1
        except WebPushException as exc:
            status_code = getattr(getattr(exc, "response", None), "status_code", None)
            if status_code in (404, 410):
                sub.delete()
            else:
                logger.warning("Push delivery failed for %s: %s", sub.id, exc)
    return sent
