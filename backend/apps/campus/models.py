"""Campus modules merged from Chandrakala's copy, rebuilt on this repo's models.

Blueprint campuses own the rooms: a college campus's rooms are the shared academics.Room rows (so classes,
the timetable and exams all see the same rooms), and a hostel campus's rooms carry beds for students.
"""

from django.conf import settings
from django.db import models

from apps.academics.models import Room, SchoolClass, StudentProfile
from apps.common.models import TimeStampedModel


class Campus(TimeStampedModel):
    class Kind(models.TextChoices):
        COLLEGE = "COLLEGE", "College campus"
        HOSTEL = "HOSTEL", "Hostel"

    class HostelType(models.TextChoices):
        BOYS = "BOYS", "Boys hostel"
        GIRLS = "GIRLS", "Girls hostel"

    kind = models.CharField(max_length=16, choices=Kind.choices)
    hostel_type = models.CharField(max_length=8, choices=HostelType.choices, null=True, blank=True)
    name = models.CharField(max_length=80)
    landmark = models.CharField(max_length=255, blank=True, default="")
    in_charge = models.CharField(max_length=128, blank=True, default="")
    phone = models.CharField(max_length=16, blank=True, default="")
    floors = models.PositiveSmallIntegerField(default=1)

    class Meta:
        ordering = ["kind", "name"]
        constraints = [models.UniqueConstraint(fields=["kind", "name"], name="unique_campus_name_per_kind")]

    def __str__(self):
        return self.name


class CampusClassroom(models.Model):
    """Places one shared Room on a college campus, with its benches for exam seating."""

    campus = models.ForeignKey(Campus, on_delete=models.CASCADE, related_name="classrooms")
    room = models.OneToOneField(Room, on_delete=models.CASCADE, related_name="campus_place")
    benches = models.PositiveSmallIntegerField(default=0)
    per_bench = models.PositiveSmallIntegerField(default=0)
    # Benches stand in this many columns (0 = the default 3). Benches are numbered 1.. row by row from the board.
    columns = models.PositiveSmallIntegerField(default=0)
    damaged = models.JSONField(default=list, blank=True)  # bench numbers that cannot be used

    class Meta:
        ordering = ["room__floor", "room__name"]


class HostelRoom(models.Model):
    campus = models.ForeignKey(Campus, on_delete=models.CASCADE, related_name="hostel_rooms")
    name = models.CharField(max_length=64)
    floor = models.PositiveSmallIntegerField(default=0)
    beds = models.PositiveSmallIntegerField(default=1)

    class Meta:
        ordering = ["campus", "floor", "id"]
        constraints = [models.UniqueConstraint(fields=["campus", "name"], name="unique_hostel_room_name")]

    def __str__(self):
        return f"{self.campus.name} {self.name}"


class HostelBed(models.Model):
    """One bed. ``position`` 0 is the first bed of the room (the lower bunk)."""

    room = models.ForeignKey(HostelRoom, on_delete=models.CASCADE, related_name="bed_rows")
    position = models.PositiveSmallIntegerField()
    student = models.OneToOneField(
        StudentProfile, on_delete=models.SET_NULL, null=True, blank=True, related_name="hostel_bed"
    )

    class Meta:
        ordering = ["room", "position"]
        constraints = [models.UniqueConstraint(fields=["room", "position"], name="unique_bed_position")]


class Outpass(TimeStampedModel):
    """A hostel student's gate pass, from the warden's request to the head warden's decision."""

    class Status(models.TextChoices):
        PENDING = "Pending", "Pending"
        APPROVED = "Approved", "Approved"
        REJECTED = "Rejected", "Rejected"

    number = models.CharField(max_length=32, unique=True)  # "OP-2026-0001"
    student = models.ForeignKey(StudentProfile, on_delete=models.CASCADE, related_name="outpasses")
    reason = models.TextField()
    destination = models.CharField(max_length=255, blank=True, default="")
    out_at = models.CharField(max_length=32)  # as the screen sends it (datetime-local)
    return_by = models.CharField(max_length=32)
    guardian = models.CharField(max_length=128, blank=True, default="")
    guardian_phone = models.CharField(max_length=32, blank=True, default="")
    parent_phone = models.CharField(max_length=32, blank=True, default="")
    photo = models.TextField(blank=True, default="")  # small compressed photo taken at the gate
    otp_verified = models.BooleanField(default=False)
    status = models.CharField(max_length=16, choices=Status.choices, default=Status.PENDING)
    created_by = models.ForeignKey(settings.AUTH_USER_MODEL, on_delete=models.SET_NULL, null=True, related_name="+")
    decided_by = models.ForeignKey(
        settings.AUTH_USER_MODEL, on_delete=models.SET_NULL, null=True, blank=True, related_name="+"
    )
    decided_at = models.DateTimeField(null=True, blank=True)
    note = models.TextField(blank=True, default="")
    seen = models.BooleanField(default=False)
    # Where the student stayed when the pass was made (kept, so the pass reads the same later).
    block = models.CharField(max_length=128, blank=True, default="")
    floor = models.CharField(max_length=64, blank=True, default="")
    room = models.CharField(max_length=64, blank=True, default="")
    warden_name = models.CharField(max_length=128, blank=True, default="")
    # The pickup: when the parent comes, the warden sends an OTP from the OTP service and takes a photo.
    otp_request_id = models.CharField(max_length=64, blank=True, default="")
    released_at = models.DateTimeField(null=True, blank=True)
    released_by = models.ForeignKey(
        settings.AUTH_USER_MODEL, on_delete=models.SET_NULL, null=True, blank=True, related_name="+"
    )

    class Meta:
        ordering = ["-created_at", "-id"]


class Announcement(TimeStampedModel):
    title = models.CharField(max_length=200)
    content = models.TextField()
    category = models.CharField(max_length=32, default="GENERAL")
    target_roles = models.JSONField(null=True, blank=True)  # None means everyone
    target_class = models.ForeignKey(SchoolClass, on_delete=models.CASCADE, null=True, blank=True, related_name="+")
    is_pinned = models.BooleanField(default=False)
    posted_by = models.ForeignKey(settings.AUTH_USER_MODEL, on_delete=models.SET_NULL, null=True, related_name="+")

    class Meta:
        ordering = ["-is_pinned", "-created_at", "-id"]


class CalendarEvent(TimeStampedModel):
    class Type(models.TextChoices):
        HOLIDAY = "HOLIDAY", "Holiday"
        EXAM = "EXAM", "Exam"
        TEST = "TEST", "Test"
        EVENT = "EVENT", "Event"
        MEETING = "MEETING", "Meeting"

    title = models.CharField(max_length=200)
    description = models.TextField(blank=True, default="")
    event_date = models.DateField()
    end_date = models.DateField(null=True, blank=True)
    event_type = models.CharField(max_length=16, choices=Type.choices, default=Type.EVENT)
    created_by = models.ForeignKey(settings.AUTH_USER_MODEL, on_delete=models.SET_NULL, null=True, related_name="+")
    # Set when the event was made from an exam, so the exam keeps its calendar entry up to date.
    exam_plan = models.OneToOneField(
        "exams.ExamPlan", on_delete=models.CASCADE, null=True, blank=True, related_name="calendar_event"
    )

    class Meta:
        ordering = ["event_date", "id"]


class SmsWorkflow(models.Model):
    trigger_key = models.CharField(max_length=64, unique=True)
    is_enabled = models.BooleanField(default=True)


class SmsLog(models.Model):
    class Status(models.TextChoices):
        SENT = "SENT", "Sent"
        FAILED = "FAILED", "Failed"

    recipient_phone = models.CharField(max_length=32)
    recipient_name = models.CharField(max_length=255, blank=True, default="")
    trigger_type = models.CharField(max_length=64, default="MANUAL")
    message = models.TextField()
    status = models.CharField(max_length=8, choices=Status.choices, default=Status.SENT)
    sent_by = models.ForeignKey(settings.AUTH_USER_MODEL, on_delete=models.SET_NULL, null=True, related_name="+")
    sent_at = models.DateTimeField(auto_now_add=True)

    class Meta:
        ordering = ["-sent_at", "-id"]


class FloorIssue(TimeStampedModel):
    class Status(models.TextChoices):
        OPEN = "OPEN", "Not solved"
        IN_PROGRESS = "IN_PROGRESS", "In progress"
        RESOLVED = "RESOLVED", "Solved"

    title = models.CharField(max_length=160)
    category = models.CharField(max_length=64, default="OTHER")
    description = models.TextField()
    location = models.CharField(max_length=160, blank=True, default="")
    room = models.ForeignKey(Room, on_delete=models.SET_NULL, null=True, blank=True, related_name="issues")
    photo_url = models.CharField(max_length=300, blank=True, default="")
    status = models.CharField(max_length=16, choices=Status.choices, default=Status.OPEN)
    reported_by = models.ForeignKey(settings.AUTH_USER_MODEL, on_delete=models.SET_NULL, null=True, related_name="+")
    reporter_name = models.CharField(max_length=255, blank=True, default="")
    reporter_group = models.CharField(max_length=32, blank=True, default="")
    reporter_detail = models.CharField(max_length=160, blank=True, default="")
    assigned_to = models.ForeignKey(
        settings.AUTH_USER_MODEL, on_delete=models.SET_NULL, null=True, blank=True, related_name="+"
    )
    resolved_at = models.DateTimeField(null=True, blank=True)

    class Meta:
        ordering = ["-created_at", "-id"]


class IssueUpdate(models.Model):
    issue = models.ForeignKey(FloorIssue, on_delete=models.CASCADE, related_name="updates")
    action = models.CharField(max_length=16)  # REPORTED, FORWARDED, OPEN, IN_PROGRESS, RESOLVED
    actor_name = models.CharField(max_length=255)
    to_name = models.CharField(max_length=255, blank=True, default="")
    note = models.TextField(blank=True, default="")
    created_at = models.DateTimeField(auto_now_add=True)

    class Meta:
        ordering = ["created_at", "id"]


class FeeHead(TimeStampedModel):
    """One fee item (tuition, hostel, ...) for a standard and, optionally, one batch. Set on the Fee screen."""

    standard = models.CharField(max_length=8)  # "11", "12", "LT"
    batch = models.ForeignKey("academics.Batch", on_delete=models.CASCADE, null=True, blank=True, related_name="+")
    name = models.CharField(max_length=128)
    amount = models.DecimalField(max_digits=10, decimal_places=2)
    due_date = models.DateField(null=True, blank=True)
    residents_only = models.BooleanField(default=False)

    class Meta:
        ordering = ["standard", "due_date", "id"]


class FeePayment(TimeStampedModel):
    student = models.ForeignKey(StudentProfile, on_delete=models.CASCADE, related_name="fee_payments")
    head = models.ForeignKey(FeeHead, on_delete=models.SET_NULL, null=True, blank=True, related_name="payments")
    amount = models.DecimalField(max_digits=10, decimal_places=2)
    mode = models.CharField(max_length=32, default="Cash")
    receipt_number = models.CharField(max_length=32, unique=True)
    paid_on = models.DateField()
    recorded_by = models.ForeignKey(settings.AUTH_USER_MODEL, on_delete=models.SET_NULL, null=True, related_name="+")

    class Meta:
        ordering = ["-paid_on", "-id"]


class Notification(models.Model):
    """One line in a user's bell (top bar): exam duties, duty requests and the like."""

    user = models.ForeignKey(settings.AUTH_USER_MODEL, on_delete=models.CASCADE, related_name="bell_notifications")
    title = models.CharField(max_length=255)
    message = models.TextField(blank=True, default="")
    link_tab = models.CharField(max_length=64, blank=True, default="")
    is_read = models.BooleanField(default=False)
    created_at = models.DateTimeField(auto_now_add=True)

    class Meta:
        ordering = ["-created_at"]
        indexes = [models.Index(fields=["user", "is_read"])]
