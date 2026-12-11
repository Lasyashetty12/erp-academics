from django.conf import settings
from django.db import models

from apps.common.models import TimeStampedModel


class SchoolClass(TimeStampedModel):
    name = models.CharField(max_length=64)
    code = models.CharField(max_length=32, unique=True)
    academic_year = models.CharField(max_length=32)

    class Meta:
        ordering = ["code"]

    def __str__(self):
        return self.name


class Room(TimeStampedModel):
    name = models.CharField(max_length=64, unique=True)
    capacity = models.PositiveIntegerField(default=30)

    class Meta:
        ordering = ["name"]

    def __str__(self):
        return self.name


class TeacherProfile(TimeStampedModel):
    user = models.OneToOneField(
        settings.AUTH_USER_MODEL, on_delete=models.CASCADE, related_name="teacher_profile"
    )
    employee_code = models.CharField(max_length=32, unique=True)

    def __str__(self):
        return f"{self.employee_code} {self.user.full_name}"


class StudentProfile(TimeStampedModel):
    user = models.OneToOneField(
        settings.AUTH_USER_MODEL, on_delete=models.CASCADE, related_name="student_profile"
    )
    school_class = models.ForeignKey(SchoolClass, on_delete=models.PROTECT, related_name="students")
    roll_number = models.PositiveIntegerField()

    class Meta:
        ordering = ["school_class", "roll_number"]
        constraints = [
            models.UniqueConstraint(
                fields=["school_class", "roll_number"], name="unique_roll_per_class"
            )
        ]

    def __str__(self):
        return f"{self.roll_number} {self.user.full_name}"


class Subject(TimeStampedModel):
    school_class = models.ForeignKey(SchoolClass, on_delete=models.CASCADE, related_name="subjects")
    name = models.CharField(max_length=128)
    code = models.CharField(max_length=32)
    weekly_periods = models.PositiveSmallIntegerField(default=5)
    teacher = models.ForeignKey(
        TeacherProfile, on_delete=models.SET_NULL, null=True, blank=True, related_name="subjects"
    )

    class Meta:
        ordering = ["school_class", "code"]
        constraints = [
            models.UniqueConstraint(fields=["school_class", "code"], name="unique_subject_code_per_class")
        ]

    def __str__(self):
        return f"{self.code} {self.name}"
