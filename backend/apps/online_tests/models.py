"""Online and offline class tests, adapted from the demo ERP's tests module.

Differences from the demo: classes are SchoolClass rows, students are StudentProfile rows,
and IDs are database integers (no text prefixes, no branch or batch).
"""

from django.conf import settings
from django.db import models

from apps.academics.models import SchoolClass, StudentProfile, Subject


class OnlineTest(models.Model):
    class Mode(models.TextChoices):
        ONLINE = "ONLINE", "Online"
        OFFLINE = "OFFLINE", "Offline"

    class Status(models.TextChoices):
        SCHEDULED = "SCHEDULED", "Scheduled"
        LIVE = "LIVE", "Live"
        COMPLETED = "COMPLETED", "Completed"
        CANCELLED = "CANCELLED", "Cancelled"

    title = models.CharField(max_length=255)
    mode = models.CharField(max_length=16, choices=Mode.choices)
    school_class = models.ForeignKey(SchoolClass, on_delete=models.PROTECT, related_name="online_tests")
    subject = models.ForeignKey(
        Subject, on_delete=models.SET_NULL, null=True, blank=True, related_name="online_tests"
    )
    scheduled_date = models.DateField()
    start_time = models.TimeField(null=True, blank=True)
    duration_minutes = models.PositiveIntegerField(default=60)
    total_marks = models.FloatField(default=100)
    question_paper = models.FileField(upload_to="online_tests/papers/", null=True, blank=True)
    status = models.CharField(max_length=16, choices=Status.choices, default=Status.SCHEDULED)
    created_by = models.ForeignKey(
        settings.AUTH_USER_MODEL,
        on_delete=models.SET_NULL,
        null=True,
        blank=True,
        related_name="created_online_tests",
    )
    created_at = models.DateTimeField(auto_now_add=True)
    updated_at = models.DateTimeField(auto_now=True)

    class Meta:
        db_table = "online_tests_test"
        ordering = ["-scheduled_date", "-id"]
        indexes = [models.Index(fields=["school_class", "scheduled_date"], name="idx_online_test_class_date")]

    def __str__(self) -> str:
        return self.title


class OnlineTestQuestion(models.Model):
    class Option(models.TextChoices):
        A = "A", "A"
        B = "B", "B"
        C = "C", "C"
        D = "D", "D"

    test = models.ForeignKey(OnlineTest, on_delete=models.CASCADE, related_name="questions")
    question_text = models.TextField()
    option_a = models.TextField()
    option_b = models.TextField()
    option_c = models.TextField()
    option_d = models.TextField()
    correct_option = models.CharField(max_length=1, choices=Option.choices)
    marks = models.FloatField(default=1)
    sort_order = models.PositiveIntegerField(default=0)

    class Meta:
        db_table = "online_tests_question"
        ordering = ["sort_order", "id"]
        indexes = [models.Index(fields=["test", "sort_order"], name="idx_online_tq_test_order")]


class OnlineTestSubmission(models.Model):
    test = models.ForeignKey(OnlineTest, on_delete=models.CASCADE, related_name="submissions")
    student = models.ForeignKey(StudentProfile, on_delete=models.CASCADE, related_name="online_test_submissions")
    marks_obtained = models.FloatField(null=True, blank=True)
    answers = models.JSONField(default=dict)
    submitted_at = models.DateTimeField(null=True, blank=True)

    class Meta:
        db_table = "online_tests_submission"
        constraints = [
            models.UniqueConstraint(fields=["test", "student"], name="uq_online_test_submission"),
        ]
