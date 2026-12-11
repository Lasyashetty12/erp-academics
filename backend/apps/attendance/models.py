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
