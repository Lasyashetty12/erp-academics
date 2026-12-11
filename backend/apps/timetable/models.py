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
