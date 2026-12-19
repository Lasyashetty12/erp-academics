from django.db import models

from apps.academics.models import Room, SchoolClass, Subject, TeacherProfile
from apps.common.models import TimeStampedModel


class Day(models.TextChoices):
    MONDAY = "Monday", "Monday"
    TUESDAY = "Tuesday", "Tuesday"
    WEDNESDAY = "Wednesday", "Wednesday"
    THURSDAY = "Thursday", "Thursday"
    FRIDAY = "Friday", "Friday"
    SATURDAY = "Saturday", "Saturday"


class PeriodSlot(TimeStampedModel):
    number = models.PositiveSmallIntegerField(unique=True)
    start_time = models.CharField(max_length=5)  # "08:45"
    end_time = models.CharField(max_length=5)

    class Meta:
        ordering = ["number"]

    def __str__(self):
        return f"Period {self.number} ({self.start_time}-{self.end_time})"


class TimetableEntry(TimeStampedModel):
    school_class = models.ForeignKey(SchoolClass, on_delete=models.CASCADE, related_name="timetable")
    subject = models.ForeignKey(Subject, on_delete=models.CASCADE, related_name="timetable")
    teacher = models.ForeignKey(TeacherProfile, on_delete=models.CASCADE, related_name="timetable")
    room = models.ForeignKey(Room, on_delete=models.CASCADE, related_name="timetable")
    day_of_week = models.CharField(max_length=16, choices=Day.choices)
    period_number = models.PositiveSmallIntegerField()

    class Meta:
        ordering = ["day_of_week", "period_number"]
        constraints = [
            # A class, a teacher and a room can each be in only one place per period.
            models.UniqueConstraint(fields=["school_class", "day_of_week", "period_number"], name="uniq_class_slot"),
            models.UniqueConstraint(fields=["teacher", "day_of_week", "period_number"], name="uniq_teacher_slot"),
            models.UniqueConstraint(fields=["room", "day_of_week", "period_number"], name="uniq_room_slot"),
        ]

    def __str__(self):
        return f"{self.school_class.code} {self.day_of_week} P{self.period_number} {self.subject.code}"


class TimetableVersion(TimeStampedModel):
    """A saved copy of the whole timetable. Each generate saves one; the live one is what students and teachers see."""

    label = models.CharField(max_length=120, blank=True)
    is_live = models.BooleanField(default=False)
    is_frozen = models.BooleanField(default=False)
    # One dict per period: school_class_id, subject_id, teacher_id, room_id, day_of_week, period_number.
    entries = models.JSONField(default=list)
    # The generator's grid per class (slots with times, and the cell text), saved with the version. Empty for engine versions.
    grid = models.JSONField(default=dict, blank=True)

    class Meta:
        ordering = ["-created_at", "-id"]

    def __str__(self):
        return f"{self.label or 'Timetable'} ({self.created_at:%d %b %Y %H:%M})"


class SectionTimetable(TimeStampedModel):
    """A timetable saved for one class section from the timetable generator. Saving freezes it.

    cells maps "Mon|rowId|P1" to {"text": "Physics · Ravi S", "teacher": 10}. Each save adds a new row,
    so the history keeps every timestamped copy; the newest one is the section's current timetable.
    """

    school_class = models.ForeignKey(SchoolClass, on_delete=models.CASCADE, related_name="saved_timetables")
    label = models.CharField(max_length=120, blank=True)
    cells = models.JSONField(default=dict)

    class Meta:
        ordering = ["-created_at", "-id"]


class LeaveRequest(TimeStampedModel):
    """A teacher asks to be off one period on one date. The head of the department accepts it with a substitute, or rejects it.

    The slot (class, subject, day, period) is copied onto the request, so it stays readable if the timetable is built again.
    """

    class Status(models.TextChoices):
        PENDING = "PENDING", "Pending"
        APPROVED = "APPROVED", "Approved"
        REJECTED = "REJECTED", "Rejected"

    teacher = models.ForeignKey(TeacherProfile, on_delete=models.CASCADE, related_name="leave_requests")
    entry = models.ForeignKey(TimetableEntry, on_delete=models.SET_NULL, null=True, blank=True, related_name="leave_requests")
    school_class = models.ForeignKey(SchoolClass, on_delete=models.CASCADE, related_name="leave_requests")
    subject = models.ForeignKey(Subject, on_delete=models.CASCADE, related_name="leave_requests")
    day_of_week = models.CharField(max_length=16, choices=Day.choices)
    period_number = models.PositiveSmallIntegerField()
    date = models.DateField()
    reason = models.CharField(max_length=300, blank=True, default="")
    status = models.CharField(max_length=10, choices=Status.choices, default=Status.PENDING)
    substitute = models.ForeignKey(TeacherProfile, on_delete=models.SET_NULL, null=True, blank=True, related_name="substitutions")
    decided_by = models.ForeignKey("accounts.User", on_delete=models.SET_NULL, null=True, blank=True, related_name="+")
    decided_at = models.DateTimeField(null=True, blank=True)
    note = models.CharField(max_length=300, blank=True, default="")

    class Meta:
        ordering = ["-date", "period_number", "-id"]
        indexes = [models.Index(fields=["date", "status"], name="idx_leave_date_status")]
