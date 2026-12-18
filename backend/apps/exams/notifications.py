"""Exam publish / change fan-out notifications (in-app rows + Web Push), run inside Celery."""
from __future__ import annotations

import logging

from apps.core.models import Notification
from apps.exams.models import ExamInvigilatorAssignment, ExamSession, ExamStudentAllocation, PuExam
from apps.workers.notifications_service import send_push_to_users_now

logger = logging.getLogger(__name__)


def _session_rows(session_id: str):
    invigilators = list(
        ExamInvigilatorAssignment.objects.filter(exam_session_id=session_id).values(
            "teacher__user_id", "room__room_number", "room__floor"
        )
    )
    students = list(
        ExamStudentAllocation.objects.filter(exam_session_id=session_id).values(
            "student__user_id", "student__parent_user_id", "room__room_number", "room__floor", "seat_number"
        )
    )
    return invigilators, students


def notify_exam_published(exam_id: str) -> int:
    """Notify every invigilator, student, and parent of a freshly published exam."""
    exam = PuExam.objects.filter(id=exam_id).first()
    if not exam:
        return 0
    notifications: list[Notification] = []
    pushes: list[tuple[str, dict]] = []
    for session in ExamSession.objects.select_related("subject").filter(exam_id=exam_id):
        invigilators, students = _session_rows(session.id)
        when = f"{session.subject.name} on {session.exam_date} at {session.start_time}"
        for inv in invigilators:
            msg = (
                f"{exam.name} — {when}. Room {inv['room__room_number']}, Floor {inv['room__floor']}. "
                f"Reporting time: {session.reporting_time or 'as per instructions'}."
            )
            notifications.append(Notification(user_id=inv["teacher__user_id"], title="Exam Duty Assigned", message=msg, link_tab="my-exam-duty"))
            pushes.append((inv["teacher__user_id"], {
                "title": f"Exam Duty – Room {inv['room__room_number']}", "body": msg,
                "data": {"type": "exam_duty", "id": session.id},
            }))
        for st in students:
            msg = f"{exam.name} — {when}. Room {st['room__room_number']}, Floor {st['room__floor']}, Seat {st['seat_number']}."
            for uid in (st["student__user_id"], st["student__parent_user_id"]):
                if not uid:
                    continue
                notifications.append(Notification(user_id=uid, title="Exam Seating Published", message=msg, link_tab="exam-seating"))
                pushes.append((uid, {
                    "title": "Exam Seating Published", "body": msg,
                    "data": {"type": "exam_seating", "id": session.id},
                }))
    Notification.objects.bulk_create(notifications, batch_size=500)
    for uid, payload in pushes:
        try:
            send_push_to_users_now([uid], payload)
        except Exception:
            logger.exception("Exam publish push failed for user %s", uid)
    return len(notifications)


def notify_exam_changes(exam_id: str, session_ids: list[str]) -> int:
    """In-app notify only the people in sessions whose allocation changed after publish."""
    exam = PuExam.objects.filter(id=exam_id).first()
    if not exam:
        return 0
    notifications: list[Notification] = []
    for session in ExamSession.objects.select_related("subject").filter(exam_id=exam_id, id__in=session_ids):
        invigilators, students = _session_rows(session.id)
        prefix = f"Allocation changed for {exam.name} — {session.subject.name} on {session.exam_date}."
        for inv in invigilators:
            msg = f"{prefix} You are now assigned to Room {inv['room__room_number']}, Floor {inv['room__floor']}."
            notifications.append(Notification(user_id=inv["teacher__user_id"], title="Exam Duty Changed", message=msg, link_tab="my-exam-duty"))
        for st in students:
            msg = f"{prefix} Your new seat: Room {st['room__room_number']}, Floor {st['room__floor']}, Seat {st['seat_number']}."
            for uid in (st["student__user_id"], st["student__parent_user_id"]):
                if uid:
                    notifications.append(Notification(user_id=uid, title="Exam Seating Changed", message=msg, link_tab="exam-seating"))
    Notification.objects.bulk_create(notifications, batch_size=500)
    return len(notifications)
