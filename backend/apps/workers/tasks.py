"""Celery background tasks for heavy jobs (SMS, push, OCR/OMR, PDFs, timetable, exams)."""
from __future__ import annotations

import logging
from typing import Any

from celery import shared_task
from django.conf import settings

from apps.workers.engines.media_vision import process_classroom_photo_sync, render_report_card_pdf
from apps.workers.engines.omr_ocr import evaluate_omr_submission, extract_ocr_text_from_image
from apps.workers.notifications_service import send_push_to_users_now, send_sms_now

logger = logging.getLogger(__name__)


@shared_task(ignore_result=True)
def send_sms_task(
    branch_id: str,
    phone: str,
    message: str,
    trigger: str,
    recipient_name: str | None = None,
    related_entity_type: str | None = None,
    related_entity_id: str | None = None,
    sent_by_id: str | None = None,
    skip_workflow_check: bool = False,
) -> bool:
    """Async SMS dispatch task executed by Render Celery worker."""
    sent, _ = send_sms_now(
        branch_id=branch_id,
        phone=phone,
        message=message,
        trigger=trigger,
        recipient_name=recipient_name,
        related_entity_type=related_entity_type,
        related_entity_id=related_entity_id,
        sent_by_id=sent_by_id,
        skip_workflow_check=skip_workflow_check,
    )
    return sent


@shared_task(ignore_result=True)
def send_push_to_users_task(user_ids: list[str], payload: dict[str, Any]) -> int:
    """Async Web Push delivery task executed by Render Celery worker."""
    return send_push_to_users_now(user_ids, payload)


@shared_task
def process_classroom_photo_task(lecture_session_id: str, photo_url: str = "") -> dict[str, Any]:
    """Run vision face/attendance detection outside web requests."""
    return process_classroom_photo_sync(lecture_session_id, photo_url)


@shared_task
def evaluate_omr_task(payload: dict[str, Any]) -> dict[str, Any]:
    """Evaluate OMR bubble payload inside Celery worker."""
    return evaluate_omr_submission(payload)


@shared_task
def ocr_image_task(image_bytes: bytes) -> dict[str, Any]:
    """Run OpenCV + OCR extraction inside Celery worker."""
    return extract_ocr_text_from_image(image_bytes)


@shared_task
def generate_report_card_pdf_task(report: dict[str, Any]) -> bytes:
    """Generate ReportLab PDF report card inside Celery worker."""
    return render_report_card_pdf(report)


@shared_task(ignore_result=True)
def notify_exam_published_task(exam_id: str) -> int:
    """Fan out exam-published notifications to invigilators, students, and parents."""
    from apps.exams.notifications import notify_exam_published

    return notify_exam_published(exam_id)


def dispatch_async(task, *args, **kwargs):
    """Queue Celery task when Redis broker is active, else run inline cleanly."""
    if getattr(settings, "CELERY_TASK_ALWAYS_EAGER", False):  # no broker here; trying to reach one takes seconds
        return task(*args, **kwargs)
    try:
        return task.delay(*args, **kwargs)
    except Exception:
        logger.warning("Celery broker unavailable; executing task %s inline.", task.name)
        return task(*args, **kwargs)
