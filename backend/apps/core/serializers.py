"""Serializers for core institutional entities."""
from rest_framework import serializers

from apps.core.models import (
    AcademicYear,
    Announcement,
    AuditLog,
    Branch,
    CalendarEvent,
    Department,
    Notification,
    Room,
)


class BranchSerializer(serializers.ModelSerializer):
    class Meta:
        model = Branch
        fields = (
            "id",
            "name",
            "code",
            "city",
            "address",
            "phone",
            "email",
            "logo_url",
            "principal_name",
            "created_at",
        )


class AcademicYearSerializer(serializers.ModelSerializer):
    class Meta:
        model = AcademicYear
        fields = ("id", "name", "is_current")


class DepartmentSerializer(serializers.ModelSerializer):
    branch_id = serializers.CharField(read_only=True)
    hod_user_id = serializers.CharField(read_only=True)

    class Meta:
        model = Department
        fields = ("id", "branch_id", "name", "code", "hod_user_id")


class RoomSerializer(serializers.ModelSerializer):
    branch_id = serializers.CharField(read_only=True)

    class Meta:
        model = Room
        fields = ("id", "branch_id", "room_number", "floor", "building", "campus", "capacity")


class AnnouncementSerializer(serializers.ModelSerializer):
    branch_id = serializers.CharField(read_only=True)
    posted_by = serializers.CharField(source="posted_by_id", read_only=True)

    class Meta:
        model = Announcement
        fields = (
            "id",
            "branch_id",
            "title",
            "content",
            "category",
            "target_roles",
            "is_pinned",
            "attachment_url",
            "posted_by",
            "posted_by_name",
            "created_at",
        )


class NotificationSerializer(serializers.ModelSerializer):
    user_id = serializers.CharField(read_only=True)

    class Meta:
        model = Notification
        fields = ("id", "user_id", "title", "message", "link_tab", "is_read", "created_at")


class CalendarEventSerializer(serializers.ModelSerializer):
    branch_id = serializers.CharField(read_only=True)
    created_by = serializers.CharField(source="created_by_id", read_only=True)

    class Meta:
        model = CalendarEvent
        fields = (
            "id",
            "branch_id",
            "title",
            "description",
            "event_date",
            "end_date",
            "event_type",
            "created_by",
            "created_at",
        )


class AuditLogSerializer(serializers.ModelSerializer):
    user_id = serializers.CharField(read_only=True)

    class Meta:
        model = AuditLog
        fields = (
            "id",
            "user_id",
            "user_name",
            "role",
            "action",
            "entity_type",
            "entity_id",
            "details_json",
            "ip_address",
            "created_at",
        )
