from django.conf import settings
from django.core.validators import MinValueValidator
from django.db import models

from apps.academics.models import Room, StudentProfile, Subject
from apps.common.models import TimeStampedModel


class Exam(TimeStampedModel):
    name = models.CharField(max_length=128)
    exam_type = models.CharField(max_length=64)  # e.g. "Unit Test", "Mid Term", "Board Exam"
    academic_year = models.CharField(max_length=32)
    start_date = models.DateField()
    end_date = models.DateField()

    class Meta:
        ordering = ["-start_date"]

    def __str__(self):
        return self.name


class ExamSubject(TimeStampedModel):
    exam = models.ForeignKey(Exam, on_delete=models.CASCADE, related_name="exam_subjects")
    subject = models.ForeignKey(Subject, on_delete=models.CASCADE, related_name="exam_subjects")
    max_marks = models.DecimalField(max_digits=6, decimal_places=2, default=100)
    passing_marks = models.DecimalField(max_digits=6, decimal_places=2, default=35)
    exam_date = models.DateField(null=True, blank=True)

    class Meta:
        constraints = [models.UniqueConstraint(fields=["exam", "subject"], name="unique_exam_subject")]


class StudentMark(TimeStampedModel):
    exam_subject = models.ForeignKey(ExamSubject, on_delete=models.CASCADE, related_name="marks")
    student = models.ForeignKey(StudentProfile, on_delete=models.CASCADE, related_name="marks")
    marks = models.DecimalField(
        max_digits=6, decimal_places=2, null=True, blank=True, validators=[MinValueValidator(0)]
    )
    is_absent = models.BooleanField(default=False)
    entered_by = models.ForeignKey(
        settings.AUTH_USER_MODEL, on_delete=models.SET_NULL, null=True, blank=True, related_name="+"
    )

    class Meta:
        constraints = [
            models.UniqueConstraint(fields=["exam_subject", "student"], name="unique_mark_per_student")
        ]


class ExamSeat(TimeStampedModel):
    exam = models.ForeignKey(Exam, on_delete=models.CASCADE, related_name="seats")
    student = models.ForeignKey(StudentProfile, on_delete=models.CASCADE, related_name="exam_seats")
    room = models.ForeignKey(Room, on_delete=models.CASCADE, related_name="exam_seats")
    seat_number = models.PositiveIntegerField()

    class Meta:
        ordering = ["room", "seat_number"]
        constraints = [
            models.UniqueConstraint(fields=["exam", "student"], name="unique_seat_per_student"),
            models.UniqueConstraint(fields=["exam", "room", "seat_number"], name="unique_seat_in_room"),
        ]
