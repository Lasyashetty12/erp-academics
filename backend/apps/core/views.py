"""Core endpoints: branches, branding, announcements, notifications/push, calendar, audit."""
from __future__ import annotations

import re

from django.conf import settings
from django.db import transaction
from django.db.models import Q
from drf_spectacular.utils import extend_schema
from rest_framework import serializers, status
from rest_framework.permissions import AllowAny, IsAuthenticated
from rest_framework.response import Response
from rest_framework.views import APIView

from apps.academics.models import Batch, ClassRoom, Section, Subject
from apps.accounts.models import PushSubscription, User
from apps.common.audit import log_audit
from apps.common.permissions import IsAdminOrPrincipal, IsManagement, make_role_permission
from apps.core.models import (
    Announcement,
    AppSetting,
    AuditLog,
    Branch,
    CalendarEvent,
    Department,
    Notification,
    Room,
)
from apps.core.serializers import (
    AnnouncementSerializer,
    AuditLogSerializer,
    BranchSerializer,
    CalendarEventSerializer,
    DepartmentSerializer,
    NotificationSerializer,
    RoomSerializer,
)

POSTER_ROLES = (
    "ADMIN",
    "PRINCIPAL",
    "HOD",
    "TEACHER",
    "HEAD_WARDEN",
    "FLOOR_ATTENDER",
    "NON_TEACHING_STAFF",
    "GATE_STAFF",
)
IsAnnouncementPoster = make_role_permission(*POSTER_ROLES)
IsNotificationSender = make_role_permission(
    "ADMIN", "PRINCIPAL", "HOD", "TEACHER", "WARDEN", "HEAD_WARDEN", "FLOOR_ATTENDER"
)

BRAND_LIMITS = {"collegeName": 80, "tagline": 40, "campusName": 60}
MAX_LOGO_CHARS = 400_000
DATA_IMAGE_RE = re.compile(r"^data:image/(png|jpeg|webp);base64,[A-Za-z0-9+/=]+$")


def create_notification(
    user_id: str,
    title: str,
    message: str | None = None,
    link_tab: str | None = None,
) -> str:
    """Create a single in-app notification for a user."""
    notif = Notification.objects.create(
        user_id=user_id,
        title=title[:255],
        message=message,
        link_tab=link_tab,
    )
    return notif.id


def _read_branding() -> dict[str, str]:
    rows = AppSetting.objects.filter(key__startswith="brand.")
    return {row.key[6:]: row.value for row in rows}


class BranchListView(APIView):
    """Public branch selector list displayed on login page."""

    permission_classes = (AllowAny,)
    authentication_classes = ()

    @extend_schema(responses={"200": serializers.DictField()}, tags=["core"])
    def get(self, request):
        branches = Branch.objects.order_by("name")
        return Response({"branches": BranchSerializer(branches, many=True).data})


class BranchMetaView(APIView):
    """Branch academic metadata (classes, sections, batches, departments, subjects, rooms)."""

    permission_classes = (IsAuthenticated,)

    @extend_schema(responses={"200": serializers.DictField()}, tags=["core"])
    def get(self, request, branch_id: str):
        branch = Branch.objects.filter(id=branch_id).first()
        if not branch:
            return Response({"error": "Branch not found"}, status=status.HTTP_404_NOT_FOUND)

        classes = list(ClassRoom.objects.filter(branch_id=branch_id).values("id", "branch_id", "name"))
        sections = [
            {
                "id": s.id,
                "class_id": s.class_ref_id,
                "name": s.name,
                "default_batch_id": s.default_batch_id,
                "room_id": s.room_id,
                "class_name": s.class_ref.name,
            }
            for s in Section.objects.select_related("class_ref").filter(class_ref__branch_id=branch_id)
        ]
        batches = list(Batch.objects.filter(branch_id=branch_id).values("id", "branch_id", "name", "code"))
        departments = DepartmentSerializer(Department.objects.filter(branch_id=branch_id), many=True).data
        subjects = [
            {
                "id": s.id,
                "department_id": s.department_id,
                "name": s.name,
                "code": s.code,
                "department_name": s.department.name,
                "department_code": s.department.code,
            }
            for s in Subject.objects.select_related("department").filter(department__branch_id=branch_id)
        ]
        rooms = RoomSerializer(Room.objects.filter(branch_id=branch_id).order_by("floor", "room_number"), many=True).data

        return Response(
            {
                "branch": BranchSerializer(branch).data,
                "classes": classes,
                "sections": sections,
                "batches": batches,
                "departments": departments,
                "subjects": subjects,
                "rooms": rooms,
            }
        )


class BrandingView(APIView):
    """Institution branding configuration (public GET for login, Admin/Principal PUT)."""

    def get_permissions(self):
        if self.request.method == "GET":
            return [AllowAny()]
        return [IsAuthenticated(), IsAdminOrPrincipal()]

    def get_authenticators(self):
        # self.request is unset while drf-spectacular builds its mock request for schema generation.
        if getattr(getattr(self, "request", None), "method", None) == "GET":
            return []
        return super().get_authenticators()

    @extend_schema(responses={"200": serializers.DictField()}, tags=["core"])
    def get(self, request):
        return Response({"branding": _read_branding()})

    @extend_schema(responses={"200": serializers.DictField()}, tags=["core"])
    def put(self, request):
        body = request.data or {}
        updates: list[tuple[str, str]] = []
        for field, max_len in BRAND_LIMITS.items():
            if field not in body:
                continue
            val = str(body[field]).strip()
            if not val:
                label = (
                    "College name"
                    if field == "collegeName"
                    else "Tagline" if field == "tagline" else "Campus name"
                )
                return Response({"error": f"{label} cannot be empty."}, status=status.HTTP_400_BAD_REQUEST)
            if len(val) > max_len:
                return Response({"error": f"Keep it under {max_len} characters."}, status=status.HTTP_400_BAD_REQUEST)
            updates.append((field, val))

        if "logo" in body:
            logo = str(body["logo"])
            if logo and not DATA_IMAGE_RE.match(logo):
                return Response({"error": "Upload a PNG, JPG or WebP image."}, status=status.HTTP_400_BAD_REQUEST)
            if len(logo) > MAX_LOGO_CHARS:
                return Response(
                    {"error": "That logo is too large. Use an image under 250 KB."},
                    status=status.HTTP_400_BAD_REQUEST,
                )
            updates.append(("logo", logo))

        for k, v in updates:
            if v == "":
                AppSetting.objects.filter(key=f"brand.{k}").delete()
            else:
                AppSetting.objects.update_or_create(key=f"brand.{k}", defaults={"value": v})

        log_audit(request, "BRANDING_UPDATED", "app_settings", "brand", {"fields": [k for k, _ in updates]})
        return Response({"success": True, "branding": _read_branding()})


class AnnouncementListCreateView(APIView):
    """List and publish branch announcements with targeted notification fan-out."""

    def get_permissions(self):
        if self.request.method == "POST":
            return [IsAuthenticated(), IsAnnouncementPoster()]
        return [IsAuthenticated()]

    @extend_schema(responses={"200": serializers.DictField()}, tags=["core"])
    def get(self, request):
        branch_id = request.query_params.get("branch_id") or request.user.branch_id
        category = request.query_params.get("category")
        role = request.user.role

        qs = Announcement.objects.filter(branch_id=branch_id)
        if role not in ("ADMIN", "PRINCIPAL"):
            qs = qs.filter(Q(target_roles__isnull=True) | Q(target_roles="") | Q(target_roles__contains=role))
        if category:
            qs = qs.filter(category=category)
        return Response({"announcements": AnnouncementSerializer(qs, many=True).data})

    @extend_schema(responses={"201": serializers.DictField()}, tags=["core"])
    def post(self, request):
        data = request.data or {}
        title = (data.get("title") or "").strip()
        content = (data.get("content") or "").strip()
        if not title or not content:
            return Response({"error": "title and content are required."}, status=status.HTTP_400_BAD_REQUEST)

        branch_id = data.get("branch_id") or request.user.branch_id
        target_roles = data.get("target_roles")
        if isinstance(target_roles, list):
            role_list = [str(r).strip() for r in target_roles if str(r).strip()]
            target_roles_str = ",".join(role_list) or None
        else:
            target_roles_str = str(target_roles).strip() if target_roles else None
            role_list = [r.strip() for r in target_roles_str.split(",") if r.strip()] if target_roles_str else []

        with transaction.atomic():
            announcement = Announcement.objects.create(
                branch_id=branch_id,
                title=title,
                content=content,
                category=data.get("category") or "GENERAL",
                target_roles=target_roles_str,
                is_pinned=bool(data.get("is_pinned")),
                attachment_url=data.get("attachment_url") or None,
                posted_by=request.user,
                posted_by_name=request.user.name,
            )

            recipients = User.objects.filter(branch_id=branch_id, is_active=True)
            if role_list:
                recipients = recipients.filter(role__in=role_list)

            notifications = [
                Notification(
                    user_id=uid,
                    title=f"New notice: {title}"[:255],
                    message=content[:140],
                    link_tab="noticeboard",
                )
                for uid in recipients.values_list("id", flat=True)
            ]
            if notifications:
                Notification.objects.bulk_create(notifications, batch_size=500)

        log_audit(
            request,
            "ANNOUNCEMENT_POSTED",
            "announcements",
            announcement.id,
            {"title": title, "category": announcement.category, "target_roles": target_roles_str},
        )
        return Response(
            {"success": True, "id": announcement.id, "message": "Announcement posted successfully."},
            status=status.HTTP_201_CREATED,
        )


class AnnouncementDeleteView(APIView):
    """Delete an announcement (author or Admin/Principal)."""

    permission_classes = (IsAuthenticated, IsAnnouncementPoster)

    @extend_schema(responses={"200": serializers.DictField()}, tags=["core"])
    def delete(self, request, announcement_id: str):
        ann = Announcement.objects.filter(id=announcement_id).first()
        if not ann:
            return Response({"error": "Announcement not found."}, status=status.HTTP_404_NOT_FOUND)
        if ann.posted_by_id != request.user.id and request.user.role not in ("ADMIN", "PRINCIPAL"):
            return Response({"error": "You can only delete your own announcements."}, status=status.HTTP_403_FORBIDDEN)
        ann.delete()
        log_audit(request, "ANNOUNCEMENT_DELETED", "announcements", announcement_id, {})
        return Response({"success": True, "message": "Announcement deleted successfully."})


class MyNotificationsView(APIView):
    """Fetch current user's recent 50 notifications and unread count."""

    permission_classes = (IsAuthenticated,)

    @extend_schema(responses={"200": serializers.DictField()}, tags=["core"])
    def get(self, request):
        qs = Notification.objects.filter(user_id=request.user.id).order_by("-created_at")[:50]
        unread_count = Notification.objects.filter(user_id=request.user.id, is_read=False).count()
        return Response({"notifications": NotificationSerializer(qs, many=True).data, "unreadCount": unread_count})


class NotificationReadView(APIView):
    """Mark one notification read."""

    permission_classes = (IsAuthenticated,)

    @extend_schema(responses={"200": serializers.DictField()}, tags=["core"])
    def post(self, request, notification_id: str):
        Notification.objects.filter(id=notification_id, user_id=request.user.id).update(is_read=True)
        return Response({"success": True})


class NotificationReadAllView(APIView):
    """Mark all unread notifications for the signed-in user as read."""

    permission_classes = (IsAuthenticated,)

    @extend_schema(responses={"200": serializers.DictField()}, tags=["core"])
    def post(self, request):
        Notification.objects.filter(user_id=request.user.id, is_read=False).update(is_read=True)
        return Response({"success": True})


class NotificationCreateView(APIView):
    """Send an ad-hoc notification to a specific user."""

    permission_classes = (IsAuthenticated, IsNotificationSender)

    @extend_schema(responses={"201": serializers.DictField()}, tags=["core"])
    def post(self, request):
        data = request.data or {}
        user_id = data.get("user_id")
        title = (data.get("title") or "").strip()
        if not user_id or not title:
            return Response({"error": "user_id and title are required."}, status=status.HTTP_400_BAD_REQUEST)
        notif_id = create_notification(user_id, title, data.get("message"), data.get("link_tab"))
        log_audit(request, "NOTIFICATION_SENT", "notifications", notif_id, {"user_id": user_id, "title": title})
        return Response({"success": True, "id": notif_id, "message": "Notification sent successfully."}, status=status.HTTP_201_CREATED)


class VapidPublicKeyView(APIView):
    """Expose Web Push VAPID public key when configured."""

    permission_classes = (IsAuthenticated,)

    @extend_schema(responses={"200": serializers.DictField()}, tags=["core"])
    def get(self, request):
        key = getattr(settings, "VAPID_PUBLIC_KEY", "")
        if not key:
            return Response(
                {"error": "Push notifications are not configured on this server yet."},
                status=status.HTTP_503_SERVICE_UNAVAILABLE,
            )
        return Response({"publicKey": key})


class PushStatusView(APIView):
    """Report active Web Push device subscriptions for the current user."""

    permission_classes = (IsAuthenticated,)

    @extend_schema(responses={"200": serializers.DictField()}, tags=["core"])
    def get(self, request):
        count = PushSubscription.objects.filter(user_id=request.user.id).count()
        return Response({"subscribed": count > 0, "deviceCount": count})


class PushSubscribeView(APIView):
    """Register or refresh a browser Web Push subscription."""

    permission_classes = (IsAuthenticated,)

    @extend_schema(responses={"201": serializers.DictField()}, tags=["core"])
    def post(self, request):
        data = request.data or {}
        endpoint = data.get("endpoint")
        keys = data.get("keys") or {}
        if not endpoint or not keys.get("p256dh") or not keys.get("auth"):
            return Response(
                {"error": "A valid PushSubscription (endpoint, keys.p256dh, keys.auth) is required."},
                status=status.HTTP_400_BAD_REQUEST,
            )
        sub, created = PushSubscription.objects.update_or_create(
            endpoint=endpoint,
            defaults={
                "user": request.user,
                "p256dh": keys["p256dh"],
                "auth": keys["auth"],
                "user_agent": request.META.get("HTTP_USER_AGENT"),
                "platform": data.get("platform"),
            },
        )
        if created:
            log_audit(request, "PUSH_SUBSCRIBED", "push_subscriptions", sub.id, {"platform": data.get("platform")})
        return Response({"success": True, "id": sub.id}, status=status.HTTP_201_CREATED if created else status.HTTP_200_OK)


class PushUnsubscribeView(APIView):
    """Remove the caller's device Web Push subscription."""

    permission_classes = (IsAuthenticated,)

    @extend_schema(responses={"200": serializers.DictField()}, tags=["core"])
    def post(self, request):
        endpoint = (request.data or {}).get("endpoint")
        if not endpoint:
            return Response({"error": "endpoint is required."}, status=status.HTTP_400_BAD_REQUEST)
        removed, _ = PushSubscription.objects.filter(endpoint=endpoint, user_id=request.user.id).delete()
        log_audit(request, "PUSH_UNSUBSCRIBED", "push_subscriptions", endpoint, {})
        return Response({"success": True, "removed": removed})


class CalendarListCreateView(APIView):
    """List and create branch calendar events."""

    def get_permissions(self):
        if self.request.method == "POST":
            return [IsAuthenticated(), IsManagement()]
        return [IsAuthenticated()]

    @extend_schema(responses={"200": serializers.DictField()}, tags=["core"])
    def get(self, request):
        branch_id = request.query_params.get("branch_id") or request.user.branch_id
        month = request.query_params.get("month")
        qs = CalendarEvent.objects.filter(branch_id=branch_id)
        if month:
            qs = qs.filter(event_date__startswith=month)
        return Response({"events": CalendarEventSerializer(qs.order_by("event_date"), many=True).data})

    @extend_schema(responses={"201": serializers.DictField()}, tags=["core"])
    def post(self, request):
        data = request.data or {}
        title = (data.get("title") or "").strip()
        event_date = (data.get("event_date") or "").strip()
        if not title or not event_date:
            return Response({"error": "title and event_date are required."}, status=status.HTTP_400_BAD_REQUEST)
        ev = CalendarEvent.objects.create(
            branch_id=data.get("branch_id") or request.user.branch_id,
            title=title,
            description=data.get("description"),
            event_date=event_date,
            end_date=data.get("end_date") or None,
            event_type=data.get("event_type") or "EVENT",
            created_by=request.user,
        )
        log_audit(request, "CALENDAR_EVENT_CREATED", "calendar_events", ev.id, {"title": title, "event_date": event_date})
        return Response({"success": True, "id": ev.id, "message": "Event added to the college calendar."}, status=status.HTTP_201_CREATED)


class CalendarDetailView(APIView):
    """Update or delete a calendar event (Management only)."""

    permission_classes = (IsAuthenticated, IsManagement)

    @extend_schema(responses={"200": serializers.DictField()}, tags=["core"])
    def put(self, request, event_id: str):
        ev = CalendarEvent.objects.filter(id=event_id).first()
        if not ev:
            return Response({"error": "Event not found."}, status=status.HTTP_404_NOT_FOUND)
        data = request.data or {}
        for field in ("title", "description", "event_date", "event_type"):
            if data.get(field) is not None:
                setattr(ev, field, data[field])
        if "end_date" in data:
            ev.end_date = data.get("end_date") or None
        ev.save()
        log_audit(request, "CALENDAR_EVENT_UPDATED", "calendar_events", event_id, {"title": ev.title})
        return Response({"success": True, "message": "Event updated successfully."})

    @extend_schema(responses={"200": serializers.DictField()}, tags=["core"])
    def delete(self, request, event_id: str):
        CalendarEvent.objects.filter(id=event_id).delete()
        log_audit(request, "CALENDAR_EVENT_DELETED", "calendar_events", event_id, {})
        return Response({"success": True, "message": "Event removed from the college calendar."})


class AuditLogListView(APIView):
    """List audit trail logs (Admin and Principal only)."""

    permission_classes = (IsAuthenticated, IsAdminOrPrincipal)

    @extend_schema(responses={"200": serializers.DictField()}, tags=["core"])
    def get(self, request):
        qs = AuditLog.objects.all()
        action = request.query_params.get("action")
        entity_type = request.query_params.get("entity_type")
        user_id = request.query_params.get("user_id")
        search = request.query_params.get("search")
        if action:
            qs = qs.filter(action=action)
        if entity_type:
            qs = qs.filter(entity_type=entity_type)
        if user_id:
            qs = qs.filter(user_id=user_id)
        if search:
            qs = qs.filter(
                Q(action__icontains=search)
                | Q(entity_type__icontains=search)
                | Q(user_name__icontains=search)
                | Q(details_json__icontains=search)
            )
        logs = qs.order_by("-created_at")[:100]
        return Response({"logs": AuditLogSerializer(logs, many=True).data})
