"""Notice board (/api/announcements), College calendar (/api/calendar) and SMS (/api/sms/*).

Shapes match NoticeboardModule.tsx, CalendarPage.tsx and SmsModule.tsx. SMS has no paid gateway configured,
so a send is written to the SMS log for every recipient (marked SENT) without leaving the server.
"""

from datetime import date

from django.db.models import Q
from rest_framework import status
from rest_framework.response import Response
from rest_framework.views import APIView

from apps.academics.models import SchoolClass, StudentProfile
from apps.accounts.models import Role
from apps.common.permissions import roles

from .common import IsSignedIn, error, text
from .models import Announcement, CalendarEvent, SmsLog, SmsWorkflow
from .notify import notify, users_with_roles

POSTERS = (
    Role.ADMIN, Role.PRINCIPAL, Role.HOD, Role.TEACHER, Role.WARDEN, Role.HEAD_WARDEN,
    Role.FLOOR_ATTENDER, Role.STAFF, Role.GATE_STAFF, Role.EXAM_DEPARTMENT,
)
CATEGORIES = {"GENERAL", "ACADEMIC", "EXAM", "EVENT", "HOLIDAY", "URGENT", "HOSTEL", "SPORTS", "CIRCULAR"}
# The client calls non-teaching staff NON_TEACHING_STAFF; the server role is STAFF.
ROLE_ALIASES = {"NON_TEACHING_STAFF": Role.STAFF}


def _role_names(user):
    names = {user.role}
    names.update(k for k, v in ROLE_ALIASES.items() if v == user.role)
    return names


def serialize_announcement(a: Announcement) -> dict:
    return {
        "id": str(a.id),
        "title": a.title,
        "content": a.content,
        "category": a.category,
        "target_roles": ",".join(a.target_roles) if a.target_roles else None,
        "is_pinned": 1 if a.is_pinned else 0,
        "posted_by_name": a.posted_by.full_name if a.posted_by else "College office",
        "posted_by_id": str(a.posted_by_id) if a.posted_by_id else None,
        "created_at": a.created_at.isoformat(),
    }


class AnnouncementListView(APIView):
    permission_classes = [IsSignedIn]

    def get(self, request):
        user = request.user
        rows = Announcement.objects.select_related("posted_by")
        if user.role not in (Role.ADMIN, Role.PRINCIPAL):
            mine = _role_names(user)
            rows = [a for a in rows if not a.target_roles or mine & set(a.target_roles) or a.posted_by_id == user.id]
        return Response({"announcements": [serialize_announcement(a) for a in rows]})

    def post(self, request):
        if request.user.role not in POSTERS:
            return error("Your role cannot post notices.", status.HTTP_403_FORBIDDEN)
        data = request.data or {}
        title, content = text(data, "title", 200), str(data.get("content") or "").strip()
        if not title or not content:
            return error("Enter a title and the notice text.")
        category = str(data.get("category") or "GENERAL").upper()
        targets = data.get("target_roles")
        if targets is not None and not (isinstance(targets, list) and all(isinstance(t, str) for t in targets)):
            return error("target_roles must be a list of roles.")
        a = Announcement.objects.create(
            title=title, content=content[:5000], category=category if category in CATEGORIES else "GENERAL",
            target_roles=[t[:32] for t in targets] if targets else None, is_pinned=bool(data.get("is_pinned")),
            posted_by=request.user,
        )
        wanted = set()
        for t in targets or []:
            wanted.add(ROLE_ALIASES.get(t, t))
        notify(users_with_roles(wanted or None, exclude=request.user),
               f"{'Urgent notice' if a.category == 'URGENT' else 'Notice'}: {a.title}", a.content[:200], "noticeboard")
        return Response({"announcement": serialize_announcement(a)}, status=status.HTTP_201_CREATED)


class AnnouncementDetailView(APIView):
    permission_classes = [IsSignedIn]

    def delete(self, request, pk):
        a = Announcement.objects.filter(pk=pk).first()
        if a is None:
            return error("Notice not found.", status.HTTP_404_NOT_FOUND)
        if request.user.role not in (Role.ADMIN, Role.PRINCIPAL) and a.posted_by_id != request.user.id:
            return error("Only the person who posted it, or the office, can delete a notice.", status.HTTP_403_FORBIDDEN)
        a.delete()
        return Response(status=status.HTTP_204_NO_CONTENT)


# ---------- college calendar ----------

CALENDAR_EDITORS = (Role.ADMIN, Role.PRINCIPAL, Role.HOD, Role.EXAM_DEPARTMENT)


def serialize_event(e: CalendarEvent) -> dict:
    return {
        "id": str(e.id),
        "title": e.title,
        "description": e.description,
        "event_date": e.event_date.isoformat(),
        "end_date": e.end_date.isoformat() if e.end_date else None,
        "event_type": e.event_type,
        "from_exam": e.exam_plan_id is not None,
    }


def _date(value):
    try:
        return date.fromisoformat(str(value)[:10])
    except ValueError:
        return None


class CalendarListView(APIView):
    permission_classes = [IsSignedIn]

    def get(self, request):
        return Response({"events": [serialize_event(e) for e in CalendarEvent.objects.all()]})

    def post(self, request):
        if request.user.role not in CALENDAR_EDITORS:
            return error("Only the college office can add calendar events.", status.HTTP_403_FORBIDDEN)
        data = request.data or {}
        title = text(data, "title", 200)
        start = _date(data.get("event_date"))
        end = _date(data.get("end_date")) if data.get("end_date") else None
        if not title or start is None:
            return error("Enter a title and a date.")
        if end and end < start:
            return error("The end date is before the start date.")
        kind = str(data.get("event_type") or "EVENT").upper()
        e = CalendarEvent.objects.create(
            title=title, description=str(data.get("description") or "")[:2000], event_date=start, end_date=end,
            event_type=kind if kind in CalendarEvent.Type.values else "EVENT", created_by=request.user,
        )
        when = start.strftime("%d %b %Y") + (f" to {end.strftime('%d %b %Y')}" if end else "")
        notify(users_with_roles(None, exclude=request.user), f"{e.get_event_type_display()}: {e.title}",
               f"{when}. {e.description}".strip()[:200], "calendar")
        return Response({"event": serialize_event(e)}, status=status.HTTP_201_CREATED)


class CalendarDetailView(APIView):
    permission_classes = [IsSignedIn]

    def delete(self, request, pk):
        if request.user.role not in CALENDAR_EDITORS:
            return error("Only the college office can remove calendar events.", status.HTTP_403_FORBIDDEN)
        e = CalendarEvent.objects.filter(pk=pk).first()
        if e is None:
            return error("Event not found.", status.HTTP_404_NOT_FOUND)
        if e.exam_plan_id:
            return error("This date comes from Exam Management. Change or remove the exam there.", status.HTTP_409_CONFLICT)
        e.delete()
        return Response(status=status.HTTP_204_NO_CONTENT)


# ---------- SMS ----------

IsOfficeSms = roles(Role.ADMIN, Role.PRINCIPAL)
WORKFLOWS = [
    ("ABSENT_ALERT", "Tell parents when a student is absent"),
    ("OUTPASS_APPROVED", "Tell parents when an outpass is approved"),
    ("EXAM_SCHEDULE", "Send the exam timetable to students"),
    ("FEE_REMINDER", "Remind parents about fee due dates"),
]


def serialize_log(s: SmsLog) -> dict:
    return {
        "id": str(s.id),
        "recipient_phone": s.recipient_phone,
        "recipient_name": s.recipient_name or None,
        "trigger_type": s.trigger_type,
        "message": s.message,
        "status": s.status,
        "sent_by_name": s.sent_by.full_name if s.sent_by else None,
        "sent_at": s.sent_at.isoformat(),
    }


class SmsWorkflowListView(APIView):
    permission_classes = [IsOfficeSms]

    def get(self, request):
        saved = dict(SmsWorkflow.objects.values_list("trigger_key", "is_enabled"))
        return Response(
            {"workflows": [{"trigger_key": k, "label": label, "is_enabled": saved.get(k, True)} for k, label in WORKFLOWS]}
        )


class SmsWorkflowDetailView(APIView):
    permission_classes = [IsOfficeSms]

    def put(self, request, key):
        if key not in dict(WORKFLOWS):
            return error("Unknown workflow.", status.HTTP_404_NOT_FOUND)
        enabled = (request.data or {}).get("is_enabled")
        if not isinstance(enabled, bool):
            return error("is_enabled must be true or false.")
        SmsWorkflow.objects.update_or_create(trigger_key=key, defaults={"is_enabled": enabled})
        return Response({"trigger_key": key, "is_enabled": enabled})


class SmsLogListView(APIView):
    permission_classes = [IsOfficeSms]

    def get(self, request):
        try:
            limit = max(1, min(500, int(request.query_params.get("limit", 100))))
        except ValueError:
            limit = 100
        return Response({"logs": [serialize_log(s) for s in SmsLog.objects.select_related("sent_by")[:limit]]})


class SmsSendView(APIView):
    permission_classes = [IsOfficeSms]

    def post(self, request):
        data = request.data or {}
        message = str(data.get("message") or "").strip()
        if not message:
            return error("Enter a message to send.")
        if len(message) > 640:
            return error("Keep the message under 640 characters.")
        to = data.get("to")
        recipients = []
        if to == "CUSTOM":
            phone = str(data.get("phone") or "").strip()
            if not phone.replace("+", "").isdigit() or not 8 <= len(phone) <= 15:
                return error("Enter a valid phone number.")
            recipients = [(phone, "")]
        elif to == "CLASS":
            class_id, section_id = str(data.get("class_id") or ""), str(data.get("section_id") or "")
            sections = SchoolClass.objects.all()
            if section_id:
                sections = sections.filter(pk=section_id) if section_id.isdigit() else sections.none()
            elif class_id:
                sections = sections.filter(standard="" if class_id == "Other" else class_id)
            else:
                return error("Select a class.")
            students = StudentProfile.objects.select_related("user").filter(school_class__in=sections, user__is_active=True)
            recipients = [(sp.parent_phone, f"Parent of {sp.user.full_name}") for sp in students if sp.parent_phone]
        else:
            return error("Choose who to send to.")
        logs = [
            SmsLog(recipient_phone=p, recipient_name=n, trigger_type="MANUAL", message=message, sent_by=request.user)
            for p, n in recipients
        ]
        SmsLog.objects.bulk_create(logs)
        return Response({"sent": len(logs), "recipientsTargeted": len(recipients)})


def _sms_enabled(key):
    row = SmsWorkflow.objects.filter(trigger_key=key).first()
    return row.is_enabled if row else True


def log_automatic_sms(key, phone, name, message, user=None):
    """Used by other modules (outpass decisions, exams) when their workflow is switched on."""
    if phone and _sms_enabled(key):
        SmsLog.objects.create(recipient_phone=phone, recipient_name=name, trigger_type=key, message=message, sent_by=user)


__all__ = ["log_automatic_sms", "Q"]
