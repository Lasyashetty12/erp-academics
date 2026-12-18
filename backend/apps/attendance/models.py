"""Attendance domain models (class attendance, classroom photos, evening study, hostel roll call)."""
from django.conf import settings
from django.db import models
from django.utils import timezone

from apps.common.models import StringIdModel, TimestampedModel


class AttendanceRecord(StringIdModel):
    """Per-student attendance entry for a lecture session."""

    class Status(models.TextChoices):
        PRESENT = "PRESENT", "Present"
        ABSENT = "ABSENT", "Absent"
        LATE = "LATE", "Late"
        EXCUSED = "EXCUSED", "Excused"
        MEDICAL = "MEDICAL", "Medical"
        ON_LEAVE = "ON_LEAVE", "On Leave"

    lecture_session = models.ForeignKey(
        "academics.LectureSession",
        on_delete=models.CASCADE,
        related_name="attendance_records",
        db_column="lecture_session_id",
    )
    student = models.ForeignKey(
        "academics.StudentProfile",
        on_delete=models.CASCADE,
        related_name="attendance_records",
        db_column="student_id",
    )
    status = models.CharField(max_length=32, choices=Status.choices)
    detection_confidence = models.FloatField(null=True, blank=True)
    match_status = models.CharField(max_length=32, null=True, blank=True)
    marked_by = models.ForeignKey(
        settings.AUTH_USER_MODEL,
        on_delete=models.SET_NULL,
        null=True,
        blank=True,
        related_name="marked_attendance_records",
        db_column="marked_by",
    )
    verified_by = models.ForeignKey(
        settings.AUTH_USER_MODEL,
        on_delete=models.SET_NULL,
        null=True,
        blank=True,
        related_name="verified_attendance_records",
        db_column="verified_by",
    )
    updated_at = models.DateTimeField(auto_now=True)

    class Meta:
        db_table = "attendance_records"
        constraints = [
            models.UniqueConstraint(fields=["lecture_session", "student"], name="uq_attendance_lecture_student"),
        ]
        indexes = [
            models.Index(fields=["lecture_session"], name="idx_attendance_lecture"),
        ]


class AttendancePhoto(StringIdModel):
    """Classroom attendance photo processed asynchronously in Celery."""

    lecture_session = models.ForeignKey(
        "academics.LectureSession",
        on_delete=models.CASCADE,
        related_name="attendance_photos",
        db_column="lecture_session_id",
    )
    photo_url = models.TextField()
    detections_json = models.TextField(null=True, blank=True)
    uploaded_at = models.DateTimeField(default=timezone.now)

    class Meta:
        db_table = "attendance_photos"


class EveningStudySession(TimestampedModel):
    """Evening study hall monitoring session."""

    branch = models.ForeignKey(
        "core.Branch",
        on_delete=models.CASCADE,
        related_name="evening_study_sessions",
        db_column="branch_id",
    )
    date = models.CharField(max_length=32)
    study_hall = models.CharField(max_length=128)
    floor = models.IntegerField()
    start_time = models.CharField(max_length=16)
    end_time = models.CharField(max_length=16)
    supervisor = models.ForeignKey(
        settings.AUTH_USER_MODEL,
        on_delete=models.SET_NULL,
        null=True,
        blank=True,
        related_name="supervised_study_sessions",
        db_column="supervisor_id",
    )
    remarks = models.TextField(null=True, blank=True)

    class Meta:
        db_table = "evening_study_sessions"


class EveningStudyAttendance(StringIdModel):
    """Per-student evening study hall attendance."""

    class Status(models.TextChoices):
        PRESENT = "PRESENT", "Present"
        ABSENT = "ABSENT", "Absent"
        LATE = "LATE", "Late"
        LEFT_EARLY = "LEFT_EARLY", "Left Early"
        ON_LEAVE = "ON_LEAVE", "On Leave"

    session = models.ForeignKey(
        EveningStudySession,
        on_delete=models.CASCADE,
        related_name="attendance_entries",
        db_column="session_id",
    )
    student = models.ForeignKey(
        "academics.StudentProfile",
        on_delete=models.CASCADE,
        related_name="evening_study_attendance",
        db_column="student_id",
    )
    entry_time = models.CharField(max_length=16, null=True, blank=True)
    exit_time = models.CharField(max_length=16, null=True, blank=True)
    duration_minutes = models.IntegerField(null=True, blank=True)
    status = models.CharField(max_length=32, choices=Status.choices)
    remarks = models.TextField(null=True, blank=True)

    class Meta:
        db_table = "evening_study_attendance"
        constraints = [
            models.UniqueConstraint(fields=["session", "student"], name="uq_evening_study_session_student"),
        ]


class HostelAttendance(TimestampedModel):
    """Daily hostel night/morning attendance record."""

    class Status(models.TextChoices):
        PRESENT = "PRESENT", "Present"
        ABSENT = "ABSENT", "Absent"
        OUTPASS = "OUTPASS", "Outpass"
        LEAVE = "LEAVE", "Leave"
        MEDICAL = "MEDICAL", "Medical"
        LATE_RETURN = "LATE_RETURN", "Late Return"

    date = models.CharField(max_length=32)
    time = models.CharField(max_length=16)
    student = models.ForeignKey(
        "academics.StudentProfile",
        on_delete=models.CASCADE,
        related_name="hostel_attendance",
        db_column="student_id",
    )
    room = models.ForeignKey(
        "campus.HostelRoom",
        on_delete=models.CASCADE,
        related_name="hostel_attendance",
        db_column="room_id",
    )
    status = models.CharField(max_length=32, choices=Status.choices)
    warden = models.ForeignKey(
        settings.AUTH_USER_MODEL,
        on_delete=models.SET_NULL,
        null=True,
        blank=True,
        related_name="marked_hostel_attendance",
        db_column="warden_id",
    )
    remarks = models.TextField(null=True, blank=True)

    class Meta:
        db_table = "hostel_attendance"
        constraints = [
            models.UniqueConstraint(fields=["date", "student"], name="uq_hostel_attendance_date_student"),
        ]
