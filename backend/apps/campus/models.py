"""Campus operations models (hostels, outpasses, OTPs, SMS workflows, grievances, Parent Connect)."""
from django.conf import settings
from django.db import models
from django.utils import timezone

from apps.common.models import StringIdModel, TimestampedModel


class Hostel(StringIdModel):
    """Residential hostel building."""

    class HostelType(models.TextChoices):
        BOYS = "BOYS", "Boys"
        GIRLS = "GIRLS", "Girls"

    branch = models.ForeignKey("core.Branch", on_delete=models.CASCADE, related_name="hostels", db_column="branch_id")
    name = models.CharField(max_length=128)
    type = models.CharField(max_length=32, choices=HostelType.choices)
    blueprint = models.OneToOneField(
        "core.Campus", on_delete=models.CASCADE, null=True, blank=True, related_name="hostel", db_column="campus_id"
    )

    class Meta:
        db_table = "hostels"


class HostelBlock(StringIdModel):
    """Block/wing inside a hostel."""

    hostel = models.ForeignKey(Hostel, on_delete=models.CASCADE, related_name="blocks", db_column="hostel_id")
    name = models.CharField(max_length=128)

    class Meta:
        db_table = "hostel_blocks"


class HostelRoom(StringIdModel):
    """Hostel room inside a block."""

    block = models.ForeignKey(HostelBlock, on_delete=models.CASCADE, related_name="rooms", db_column="block_id")
    room_number = models.CharField(max_length=64)
    floor = models.IntegerField()
    capacity = models.IntegerField(default=4)

    class Meta:
        db_table = "hostel_rooms"


class HostelBed(StringIdModel):
    """Individual bed inside a hostel room optionally assigned to a student."""

    room = models.ForeignKey(HostelRoom, on_delete=models.CASCADE, related_name="beds", db_column="room_id")
    bed_number = models.CharField(max_length=64)
    student = models.OneToOneField(
        "academics.StudentProfile",
        on_delete=models.SET_NULL,
        null=True,
        blank=True,
        related_name="hostel_bed",
        db_column="student_id",
    )

    class Meta:
        db_table = "hostel_beds"


class Outpass(TimestampedModel):
    """Student campus exit / gate pass request with parent OTP verification."""

    class Status(models.TextChoices):
        PENDING = "PENDING", "Pending"
        APPROVED = "APPROVED", "Approved"
        REJECTED = "REJECTED", "Rejected"
        OUT = "OUT", "Out"
        RETURNED = "RETURNED", "Returned"
        EXPIRED = "EXPIRED", "Expired"

    outpass_number = models.CharField(max_length=64, unique=True)
    branch = models.ForeignKey("core.Branch", on_delete=models.CASCADE, related_name="outpasses", db_column="branch_id")
    student = models.ForeignKey(
        "academics.StudentProfile",
        on_delete=models.CASCADE,
        related_name="outpasses",
        db_column="student_id",
    )
    reason = models.TextField()
    pickup_person_name = models.CharField(max_length=128)
    pickup_person_phone = models.CharField(max_length=64)
    relationship = models.CharField(max_length=64)
    id_type = models.CharField(max_length=64, null=True, blank=True)
    id_number = models.CharField(max_length=64, null=True, blank=True)
    pickup_photo_url = models.TextField(null=True, blank=True)
    parent_phone = models.CharField(max_length=64)
    parent_otp_verified = models.BooleanField(default=False)
    parent_verified_at = models.DateTimeField(null=True, blank=True)
    verification_code = models.CharField(max_length=16, null=True, blank=True)
    status = models.CharField(max_length=32, choices=Status.choices, default=Status.PENDING)
    requested_at = models.DateTimeField(default=timezone.now)
    approved_by = models.ForeignKey(
        settings.AUTH_USER_MODEL,
        on_delete=models.SET_NULL,
        null=True,
        blank=True,
        related_name="approved_outpasses",
        db_column="approved_by",
    )
    approved_at = models.DateTimeField(null=True, blank=True)
    rejection_reason = models.TextField(null=True, blank=True)
    exit_time = models.DateTimeField(null=True, blank=True)
    exit_gate_staff = models.ForeignKey(
        settings.AUTH_USER_MODEL,
        on_delete=models.SET_NULL,
        null=True,
        blank=True,
        related_name="exit_outpasses",
        db_column="exit_gate_staff_id",
    )
    return_time = models.DateTimeField(null=True, blank=True)
    return_gate_staff = models.ForeignKey(
        settings.AUTH_USER_MODEL,
        on_delete=models.SET_NULL,
        null=True,
        blank=True,
        related_name="return_outpasses",
        db_column="return_gate_staff_id",
    )
    digital_signature_hash = models.TextField(null=True, blank=True)

    class Meta:
        db_table = "outpasses"
        indexes = [
            models.Index(fields=["branch", "status", "requested_at"], name="idx_outpass_lookup"),
            models.Index(fields=["student"], name="idx_outpass_student"),
        ]


class OutpassOtp(StringIdModel):
    """Short-lived parent OTP code tied to an outpass request."""

    outpass = models.ForeignKey(Outpass, on_delete=models.CASCADE, related_name="otps", db_column="outpass_id")
    otp_code = models.CharField(max_length=16)
    expires_at = models.DateTimeField()
    verified_at = models.DateTimeField(null=True, blank=True)

    class Meta:
        db_table = "outpass_otps"


class SmsLog(StringIdModel):
    """Audit record of SMS notifications sent via provider or Celery queue."""

    class SmsStatus(models.TextChoices):
        SENT = "SENT", "Sent"
        FAILED = "FAILED", "Failed"

    branch = models.ForeignKey("core.Branch", on_delete=models.CASCADE, related_name="sms_logs", db_column="branch_id")
    recipient_phone = models.CharField(max_length=32)
    recipient_name = models.CharField(max_length=255, null=True, blank=True)
    trigger_type = models.CharField(max_length=64)
    message = models.TextField()
    status = models.CharField(max_length=32, choices=SmsStatus.choices, default=SmsStatus.SENT)
    related_entity_type = models.CharField(max_length=64, null=True, blank=True)
    related_entity_id = models.CharField(max_length=64, null=True, blank=True)
    sent_by = models.ForeignKey(
        settings.AUTH_USER_MODEL,
        on_delete=models.SET_NULL,
        null=True,
        blank=True,
        related_name="sent_sms_logs",
        db_column="sent_by",
    )
    sent_at = models.DateTimeField(default=timezone.now)

    class Meta:
        db_table = "sms_logs"
        indexes = [
            models.Index(fields=["branch", "-sent_at"], name="idx_sms_logs_branch"),
        ]


class SmsWorkflowSetting(StringIdModel):
    """Per-branch toggle for automated SMS workflow triggers."""

    branch = models.ForeignKey(
        "core.Branch",
        on_delete=models.CASCADE,
        related_name="sms_workflow_settings",
        db_column="branch_id",
    )
    trigger_key = models.CharField(max_length=64)
    is_enabled = models.BooleanField(default=True)

    class Meta:
        db_table = "sms_workflow_settings"
        constraints = [
            models.UniqueConstraint(fields=["branch", "trigger_key"], name="uq_sms_workflow_branch_trigger"),
        ]


class Grievance(TimestampedModel):
    """Student grievance ticket tracked by hostel/admin staff."""

    class Status(models.TextChoices):
        OPEN = "OPEN", "Open"
        IN_PROGRESS = "IN_PROGRESS", "In Progress"
        RESOLVED = "RESOLVED", "Resolved"

    branch = models.ForeignKey("core.Branch", on_delete=models.CASCADE, related_name="grievances", db_column="branch_id")
    student = models.ForeignKey(
        "academics.StudentProfile",
        on_delete=models.CASCADE,
        related_name="grievances",
        db_column="student_id",
    )
    category = models.CharField(max_length=64, default="GENERAL")
    subject = models.CharField(max_length=255)
    description = models.TextField()
    status = models.CharField(max_length=32, choices=Status.choices, default=Status.OPEN)
    response = models.TextField(null=True, blank=True)
    responded_by = models.ForeignKey(
        settings.AUTH_USER_MODEL,
        on_delete=models.SET_NULL,
        null=True,
        blank=True,
        related_name="responded_grievances",
        db_column="responded_by",
    )
    responded_at = models.DateTimeField(null=True, blank=True)

    class Meta:
        db_table = "grievances"
        indexes = [
            models.Index(fields=["branch", "status"], name="idx_grievances_branch"),
            models.Index(fields=["student"], name="idx_grievances_student"),
        ]


class HostelMaintenanceRequest(TimestampedModel):
    """Student hostel room maintenance/cleaning request."""

    class Category(models.TextChoices):
        CLEANING = "CLEANING", "Cleaning"
        MAINTENANCE = "MAINTENANCE", "Maintenance"
        ELECTRICAL = "ELECTRICAL", "Electrical"
        PLUMBING = "PLUMBING", "Plumbing"
        FURNITURE = "FURNITURE", "Furniture"
        OTHER = "OTHER", "Other"

    class Status(models.TextChoices):
        OPEN = "OPEN", "Open"
        IN_PROGRESS = "IN_PROGRESS", "In Progress"
        RESOLVED = "RESOLVED", "Resolved"

    branch = models.ForeignKey(
        "core.Branch",
        on_delete=models.CASCADE,
        related_name="hostel_maintenance_requests",
        db_column="branch_id",
    )
    student = models.ForeignKey(
        "academics.StudentProfile",
        on_delete=models.CASCADE,
        related_name="hostel_maintenance_requests",
        db_column="student_id",
    )
    room = models.ForeignKey(
        HostelRoom,
        on_delete=models.CASCADE,
        related_name="maintenance_requests",
        db_column="room_id",
    )
    category = models.CharField(max_length=32, choices=Category.choices, default=Category.MAINTENANCE)
    description = models.TextField()
    status = models.CharField(max_length=32, choices=Status.choices, default=Status.OPEN)
    resolved_at = models.DateTimeField(null=True, blank=True)

    class Meta:
        db_table = "hostel_maintenance_requests"
        indexes = [
            models.Index(fields=["branch", "status"], name="idx_hostel_maint_branch"),
            models.Index(fields=["room"], name="idx_hostel_maint_room"),
        ]


class HostelCleaningSchedule(StringIdModel):
    """Weekly hostel block cleaning timetable."""

    block = models.ForeignKey(
        HostelBlock,
        on_delete=models.CASCADE,
        related_name="cleaning_schedules",
        db_column="block_id",
    )
    day_of_week = models.CharField(max_length=16)
    task = models.CharField(max_length=255)
    time_slot = models.CharField(max_length=64, default="Morning (7:00 - 9:00 AM)")

    class Meta:
        db_table = "hostel_cleaning_schedule"
        constraints = [
            models.UniqueConstraint(fields=["block", "day_of_week", "task"], name="uq_hostel_cleaning_block_day_task"),
        ]


class PcSchedule(models.Model):
    """Parent Connect calling window per day of week (0=Sunday .. 6=Saturday)."""

    day_of_week = models.IntegerField(primary_key=True)
    start_time = models.CharField(max_length=5, default="06:00")
    end_time = models.CharField(max_length=5, default="22:00")
    max_duration_minutes = models.IntegerField(default=15)
    is_active = models.BooleanField(default=True)

    class Meta:
        db_table = "pc_schedule"


class PcCall(StringIdModel):
    """WebRTC audio call log between student and parent."""

    student_user_id = models.CharField(max_length=64)
    parent_user_id = models.CharField(max_length=64)
    caller_user_id = models.CharField(max_length=64)
    status = models.CharField(max_length=16, default="ringing")
    initiated_at = models.DateTimeField(default=timezone.now)
    started_at = models.DateTimeField(null=True, blank=True)
    ended_at = models.DateTimeField(null=True, blank=True)
    duration_seconds = models.IntegerField(default=0)
    end_reason = models.CharField(max_length=64, null=True, blank=True)

    class Meta:
        db_table = "pc_calls"
        indexes = [
            models.Index(fields=["student_user_id", "parent_user_id"], name="idx_pc_calls_users"),
        ]


class PcSignal(models.Model):
    """WebRTC signaling queue messages for Parent Connect."""

    id = models.BigAutoField(primary_key=True)
    call_id = models.CharField(max_length=64)
    to_user_id = models.CharField(max_length=64)
    type = models.CharField(max_length=16)
    payload = models.TextField(null=True, blank=True)
    created_at = models.DateTimeField(default=timezone.now)

    class Meta:
        db_table = "pc_signals"
        indexes = [
            models.Index(fields=["to_user_id", "id"], name="idx_pc_signals_to"),
        ]


class PcBlocked(models.Model):
    """Students blocked from Parent Connect calling."""

    student_user_id = models.CharField(max_length=64, primary_key=True)
    reason = models.TextField(null=True, blank=True)
    created_at = models.DateTimeField(default=timezone.now)

    class Meta:
        db_table = "pc_blocked"


class PcContact(TimestampedModel):
    """Authorized parent/guardian contacts per student for Parent Connect calling."""

    student_profile = models.ForeignKey(
        "academics.StudentProfile",
        on_delete=models.CASCADE,
        related_name="pc_contacts",
        db_column="student_profile_id",
    )
    relationship = models.CharField(max_length=24, default="Father")
    name = models.CharField(max_length=160)
    phone = models.CharField(max_length=24, null=True, blank=True)
    user_id = models.CharField(max_length=64, null=True, blank=True)
    is_authorized = models.BooleanField(default=True)

    class Meta:
        db_table = "pc_contacts"
        indexes = [
            models.Index(fields=["student_profile"], name="idx_pc_contacts_sp"),
        ]
