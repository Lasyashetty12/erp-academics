from django.conf import settings
from django.db import models

from apps.academics.models import SchoolClass, StudentProfile, Subject, TeacherProfile
from apps.common.models import TimeStampedModel


class LectureSession(TimeStampedModel):
    school_class = models.ForeignKey(SchoolClass, on_delete=models.CASCADE, related_name="lecture_sessions")
    subject = models.ForeignKey(Subject, on_delete=models.CASCADE, related_name="lecture_sessions")
    teacher = models.ForeignKey(TeacherProfile, on_delete=models.CASCADE, related_name="lecture_sessions")
    date = models.DateField()
    period_number = models.PositiveSmallIntegerField()

    class Meta:
        ordering = ["-date", "period_number"]
        constraints = [
            models.UniqueConstraint(
                fields=["school_class", "date", "period_number"], name="unique_session_per_period"
            )
        ]


class AttendanceStatus(models.TextChoices):
    PRESENT = "PRESENT", "Present"
    ABSENT = "ABSENT", "Absent"
    LATE = "LATE", "Late"
    EXCUSED = "EXCUSED", "Excused"
    MEDICAL = "MEDICAL", "Medical"
    ON_LEAVE = "ON_LEAVE", "On leave"


# High-volume table: one row per student per lecture. Only updated_at is kept to save space.
class AttendanceRecord(models.Model):
    session = models.ForeignKey(LectureSession, on_delete=models.CASCADE, related_name="records")
    student = models.ForeignKey(StudentProfile, on_delete=models.CASCADE, related_name="attendance")
    status = models.CharField(max_length=16, choices=AttendanceStatus.choices)
    updated_at = models.DateTimeField(auto_now=True)
    marked_by = models.ForeignKey(
        settings.AUTH_USER_MODEL, on_delete=models.SET_NULL, null=True, blank=True, related_name="+"
    )

    class Meta:
        constraints = [
            models.UniqueConstraint(fields=["session", "student"], name="unique_record_per_student")
        ]


class DailyStatus(models.TextChoices):
    """Daily attendance codes used by the attendance screens: P, A, L and H."""

    PRESENT = "P", "Present"
    ABSENT = "A", "Absent"
    LEAVE = "L", "Leave"
    HOLIDAY = "H", "Holiday"


class DailyStudentAttendance(TimeStampedModel):
    """One row per student per day. A student with no row for a date is not yet marked."""

    student = models.ForeignKey(StudentProfile, on_delete=models.CASCADE, related_name="daily_attendance")
    date = models.DateField()
    status = models.CharField(max_length=1, choices=DailyStatus.choices)
    marked_by = models.ForeignKey(
        settings.AUTH_USER_MODEL, on_delete=models.SET_NULL, null=True, blank=True, related_name="+"
    )

    class Meta:
        ordering = ["-date", "student_id"]
        constraints = [
            models.UniqueConstraint(fields=["student", "date"], name="unique_daily_student_attendance")
        ]
        indexes = [models.Index(fields=["date", "status"], name="daily_student_date_status")]


class DailyStaffAttendance(TimeStampedModel):
    """One row per staff member per day. Covers teaching and non-teaching staff."""

    teacher = models.ForeignKey(TeacherProfile, on_delete=models.CASCADE, related_name="daily_attendance")
    date = models.DateField()
    status = models.CharField(max_length=1, choices=DailyStatus.choices)
    marked_by = models.ForeignKey(
        settings.AUTH_USER_MODEL, on_delete=models.SET_NULL, null=True, blank=True, related_name="+"
    )

    class Meta:
        ordering = ["-date", "teacher_id"]
        constraints = [
            models.UniqueConstraint(fields=["teacher", "date"], name="unique_daily_staff_attendance")
        ]
        indexes = [models.Index(fields=["date", "status"], name="daily_staff_date_status")]
