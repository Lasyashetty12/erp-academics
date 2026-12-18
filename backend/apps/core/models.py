"""Core institutional models (branches, academic years, departments, rooms, settings, comms, audit)."""
from django.conf import settings
from django.db import models
from django.utils import timezone

from apps.common.models import StringIdModel, TimestampedModel


class Branch(TimestampedModel):
    """Campus branch (e.g. Davangere, Shivamogga, Ballari)."""

    name = models.CharField(max_length=255)
    code = models.CharField(max_length=64, unique=True)
    city = models.CharField(max_length=128)
    address = models.TextField()
    phone = models.CharField(max_length=64)
    email = models.CharField(max_length=128)
    logo_url = models.TextField(null=True, blank=True)
    principal_name = models.CharField(max_length=128)

    class Meta:
        db_table = "branches"
        ordering = ["name"]


class AcademicYear(StringIdModel):
    """Academic year definition."""

    name = models.CharField(max_length=64)
    is_current = models.BooleanField(default=False)

    class Meta:
        db_table = "academic_years"


class Department(StringIdModel):
    """Academic department within a branch."""

    branch = models.ForeignKey(Branch, on_delete=models.CASCADE, related_name="departments", db_column="branch_id")
    name = models.CharField(max_length=128)
    code = models.CharField(max_length=64)
    hod_user = models.ForeignKey(
        settings.AUTH_USER_MODEL,
        on_delete=models.SET_NULL,
        null=True,
        blank=True,
        related_name="headed_departments",
        db_column="hod_user_id",
    )

    class Meta:
        db_table = "departments"


class Campus(TimestampedModel):
    """A college or hostel building entered in Blueprint. Its rooms live in ``rooms`` or ``hostel_rooms``."""

    class Kind(models.TextChoices):
        COLLEGE = "COLLEGE", "College"
        HOSTEL = "HOSTEL", "Hostel"

    branch = models.ForeignKey(Branch, on_delete=models.CASCADE, related_name="campuses", db_column="branch_id")
    kind = models.CharField(max_length=16, choices=Kind.choices)
    name = models.CharField(max_length=80)
    landmark = models.CharField(max_length=255, blank=True, default="")
    in_charge = models.CharField(max_length=128, blank=True, default="")
    phone = models.CharField(max_length=16, blank=True, default="")
    floors = models.IntegerField(default=1)

    class Meta:
        db_table = "campuses"
        ordering = ["name"]


class Room(StringIdModel):
    """Classroom or exam hall within a branch."""

    branch = models.ForeignKey(Branch, on_delete=models.CASCADE, related_name="rooms", db_column="branch_id")
    room_number = models.CharField(max_length=64)
    floor = models.IntegerField()
    building = models.CharField(max_length=128, default="Main Academic Block")
    campus = models.CharField(max_length=80, null=True, blank=True)
    # Set for rooms entered in Blueprint; ``campus`` above keeps the same name for the exam screens.
    blueprint = models.ForeignKey(
        Campus, on_delete=models.CASCADE, null=True, blank=True, related_name="rooms", db_column="campus_id"
    )
    capacity = models.IntegerField(default=60)

    class Meta:
        db_table = "rooms"
        ordering = ["floor", "room_number"]


class AppSetting(models.Model):
    """Key-value institution settings (branding, white-label metadata)."""

    key = models.CharField(max_length=64, primary_key=True)
    value = models.TextField()
    updated_at = models.DateTimeField(auto_now=True)

    class Meta:
        db_table = "app_settings"


class Announcement(TimestampedModel):
    """Branch-scoped noticeboard announcement."""

    branch = models.ForeignKey(Branch, on_delete=models.CASCADE, related_name="announcements", db_column="branch_id")
    title = models.CharField(max_length=255)
    content = models.TextField()
    category = models.CharField(max_length=64, default="GENERAL")
    target_roles = models.CharField(max_length=255, null=True, blank=True)
    is_pinned = models.BooleanField(default=False)
    attachment_url = models.TextField(null=True, blank=True)
    posted_by = models.ForeignKey(
        settings.AUTH_USER_MODEL,
        on_delete=models.SET_NULL,
        null=True,
        blank=True,
        related_name="announcements",
        db_column="posted_by",
    )
    posted_by_name = models.CharField(max_length=128, null=True, blank=True)

    class Meta:
        db_table = "announcements"
        ordering = ["-is_pinned", "-created_at"]


class Notification(TimestampedModel):
    """Per-user inbox notification."""

    user = models.ForeignKey(
        settings.AUTH_USER_MODEL,
        on_delete=models.CASCADE,
        related_name="notifications",
        db_column="user_id",
    )
    title = models.CharField(max_length=255)
    message = models.TextField(null=True, blank=True)
    link_tab = models.CharField(max_length=64, null=True, blank=True)
    is_read = models.BooleanField(default=False)

    class Meta:
        db_table = "notifications"
        indexes = [
            models.Index(fields=["user", "is_read"], name="idx_notifications_user"),
        ]
        ordering = ["-created_at"]


class CalendarEvent(TimestampedModel):
    """College holiday, exam, event, or meeting entry."""

    class EventType(models.TextChoices):
        HOLIDAY = "HOLIDAY", "Holiday"
        EXAM = "EXAM", "Exam"
        EVENT = "EVENT", "Event"
        MEETING = "MEETING", "Meeting"

    branch = models.ForeignKey(Branch, on_delete=models.CASCADE, related_name="calendar_events", db_column="branch_id")
    title = models.CharField(max_length=255)
    description = models.TextField(null=True, blank=True)
    event_date = models.CharField(max_length=32)
    end_date = models.CharField(max_length=32, null=True, blank=True)
    event_type = models.CharField(max_length=32, choices=EventType.choices, default=EventType.EVENT)
    created_by = models.ForeignKey(
        settings.AUTH_USER_MODEL,
        on_delete=models.SET_NULL,
        null=True,
        blank=True,
        related_name="calendar_events",
        db_column="created_by",
    )

    class Meta:
        db_table = "calendar_events"
        indexes = [
            models.Index(fields=["branch", "event_date"], name="idx_cal_events_branch_date"),
        ]


class AuditLog(TimestampedModel):
    """Immutable audit trail for logins, role actions, and configuration changes."""

    user = models.ForeignKey(
        settings.AUTH_USER_MODEL,
        on_delete=models.SET_NULL,
        null=True,
        blank=True,
        related_name="audit_logs",
        db_column="user_id",
    )
    user_name = models.CharField(max_length=128, null=True, blank=True)
    role = models.CharField(max_length=64, null=True, blank=True)
    action = models.CharField(max_length=128)
    entity_type = models.CharField(max_length=128)
    entity_id = models.CharField(max_length=64, null=True, blank=True)
    details_json = models.TextField(null=True, blank=True)
    ip_address = models.CharField(max_length=64, null=True, blank=True)

    class Meta:
        db_table = "audit_logs"
        ordering = ["-created_at"]
