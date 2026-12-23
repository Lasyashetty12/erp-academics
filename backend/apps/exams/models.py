from django.conf import settings
from django.core.validators import MinValueValidator
from django.db import models

from apps.academics.models import Room, SchoolClass, StudentProfile, Subject, TeacherProfile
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


# ---------------------------------------------------------------------------------------------------------------
# Exam workspace (Chandrakala's Exam Management, My exam duty, Invigilator requests, Invigilation scan, Exam
# seating). Built on the shared classes, students, teachers and rooms, so the screens and the timetable agree.
# ---------------------------------------------------------------------------------------------------------------


class ExamPlan(TimeStampedModel):
    """One sitting of an exam: date, time, the classes that write it and the rooms they sit in."""

    class Syllabus(models.TextChoices):
        FIRST = "1st", "1st PU syllabus"
        SECOND = "2nd", "2nd PU syllabus"

    class Pattern(models.TextChoices):
        ZIGZAG = "zigzag", "Zig-zag"
        USHAPE = "ushape", "U shape"

    name = models.CharField(max_length=128)
    campus = models.ForeignKey("campus.Campus", on_delete=models.SET_NULL, null=True, blank=True, related_name="+")
    date = models.DateField()
    start_time = models.TimeField()
    duration_min = models.PositiveSmallIntegerField()
    syllabus = models.CharField(max_length=3, choices=Syllabus.choices, default=Syllabus.SECOND)
    pattern = models.CharField(max_length=8, choices=Pattern.choices, default=Pattern.ZIGZAG)
    sections = models.ManyToManyField(SchoolClass, related_name="exam_plans")
    # The question papers (saved in the Question Paper Generator) written in this exam, and which classes write each:
    # [{"id": paper uuid, "name", "durationMin", "sectionIds": [class ids]}]. The exam lasts as long as its longest paper.
    papers = models.JSONField(default=list, blank=True)
    created_by = models.ForeignKey(
        settings.AUTH_USER_MODEL, on_delete=models.SET_NULL, null=True, blank=True, related_name="+"
    )

    class Meta:
        ordering = ["-date", "-start_time", "-id"]

    def __str__(self):
        return f"{self.name} ({self.date})"


class ExamPlanRoom(models.Model):
    plan = models.ForeignKey(ExamPlan, on_delete=models.CASCADE, related_name="plan_rooms")
    room = models.ForeignKey(Room, on_delete=models.CASCADE, related_name="+")
    position = models.PositiveSmallIntegerField()

    class Meta:
        ordering = ["plan", "position"]
        constraints = [models.UniqueConstraint(fields=["plan", "room"], name="unique_exam_plan_room")]


class ExamPlanSeat(models.Model):
    """A student's seat in an exam, as worked out by the seating rules on the Set up exam screen."""

    plan = models.ForeignKey(ExamPlan, on_delete=models.CASCADE, related_name="plan_seats")
    student = models.ForeignKey(StudentProfile, on_delete=models.CASCADE, related_name="exam_plan_seats")
    room = models.ForeignKey(Room, on_delete=models.CASCADE, related_name="+")
    bench = models.PositiveSmallIntegerField()  # 1-based bench number in the room
    seat = models.PositiveSmallIntegerField()  # 1-based seat on the bench
    label = models.CharField(max_length=16, blank=True, default="")
    paper = models.CharField(max_length=3, default="2nd")

    class Meta:
        ordering = ["room", "bench", "seat"]
        constraints = [
            models.UniqueConstraint(fields=["plan", "student"], name="unique_exam_plan_seat_student"),
            models.UniqueConstraint(fields=["plan", "room", "bench", "seat"], name="unique_exam_plan_seat_place"),
        ]


class ExamDutyRequest(TimeStampedModel):
    """Exam Management asks one department's HOD for invigilators, one per room."""

    class Status(models.TextChoices):
        PENDING = "pending", "Waiting for the HOD"
        ASSIGNED = "assigned", "Assigned"

    plan = models.ForeignKey(ExamPlan, on_delete=models.CASCADE, related_name="duty_requests")
    department = models.CharField(max_length=64)  # subject name as the screens show it, e.g. "Physics"
    status = models.CharField(max_length=16, choices=Status.choices, default=Status.PENDING)
    assigned_at = models.DateTimeField(null=True, blank=True)
    assigned_by = models.ForeignKey(
        settings.AUTH_USER_MODEL, on_delete=models.SET_NULL, null=True, blank=True, related_name="+"
    )

    class Meta:
        ordering = ["plan", "id"]
        constraints = [models.UniqueConstraint(fields=["plan", "department"], name="unique_duty_request_dept")]


class ExamDuty(TimeStampedModel):
    """One room of one exam and the teacher who invigilates it."""

    class Attendance(models.TextChoices):
        PENDING = "PENDING", "Not checked yet"
        PRESENT = "PRESENT", "Present"

    plan = models.ForeignKey(ExamPlan, on_delete=models.CASCADE, related_name="duties")
    request = models.ForeignKey(ExamDutyRequest, on_delete=models.CASCADE, related_name="duties")
    room = models.ForeignKey(Room, on_delete=models.CASCADE, related_name="+")
    position = models.PositiveSmallIntegerField()
    teacher = models.ForeignKey(
        TeacherProfile, on_delete=models.SET_NULL, null=True, blank=True, related_name="exam_duties"
    )
    qr_token = models.CharField(max_length=64, null=True, blank=True, unique=True)
    qr_valid_until = models.DateTimeField(null=True, blank=True)
    attendance = models.CharField(max_length=8, choices=Attendance.choices, default=Attendance.PENDING)
    checked_at = models.DateTimeField(null=True, blank=True)
    checked_by = models.ForeignKey(
        settings.AUTH_USER_MODEL, on_delete=models.SET_NULL, null=True, blank=True, related_name="+"
    )

    class Meta:
        ordering = ["request", "position"]
        constraints = [models.UniqueConstraint(fields=["plan", "room"], name="unique_exam_duty_room")]


class ExamNote(models.Model):
    """A notification on the exam screens: to the exam office, one department's HOD, or one teacher."""

    class Audience(models.TextChoices):
        EXAM = "exam", "Exam Management"
        HOD = "hod", "HOD of a department"
        STAFF = "staff", "One faculty member"

    audience = models.CharField(max_length=8, choices=Audience.choices)
    department = models.CharField(max_length=64, blank=True, default="")
    teacher = models.ForeignKey(TeacherProfile, on_delete=models.CASCADE, null=True, blank=True, related_name="+")
    plan = models.ForeignKey(ExamPlan, on_delete=models.CASCADE, null=True, blank=True, related_name="notes")
    request = models.ForeignKey(ExamDutyRequest, on_delete=models.SET_NULL, null=True, blank=True, related_name="+")
    room = models.ForeignKey(Room, on_delete=models.SET_NULL, null=True, blank=True, related_name="+")
    text = models.TextField()
    created_at = models.DateTimeField(auto_now_add=True)

    class Meta:
        ordering = ["-created_at", "-id"]


class ExamNoteRead(models.Model):
    note = models.ForeignKey(ExamNote, on_delete=models.CASCADE, related_name="reads")
    user = models.ForeignKey(settings.AUTH_USER_MODEL, on_delete=models.CASCADE, related_name="+")

    class Meta:
        constraints = [models.UniqueConstraint(fields=["note", "user"], name="unique_exam_note_read")]


class ExamStudentAttendance(models.Model):
    """Whether a seated student came. Marked by the room's invigilator or the exam office."""

    class Status(models.TextChoices):
        PRESENT = "PRESENT", "Present"
        ABSENT = "ABSENT", "Absent"
        LEAVE = "LEAVE", "On leave"

    plan = models.ForeignKey(ExamPlan, on_delete=models.CASCADE, related_name="student_attendance")
    student = models.ForeignKey(StudentProfile, on_delete=models.CASCADE, related_name="+")
    status = models.CharField(max_length=8, choices=Status.choices)
    marked_by = models.ForeignKey(settings.AUTH_USER_MODEL, on_delete=models.SET_NULL, null=True, related_name="+")
    marked_at = models.DateTimeField(auto_now=True)

    class Meta:
        constraints = [models.UniqueConstraint(fields=["plan", "student"], name="unique_exam_student_attendance")]
