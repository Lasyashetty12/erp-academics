from django.conf import settings
from django.db import models

from apps.common.models import TimeStampedModel


class Batch(TimeStampedModel):
    """A group students are enrolled in across sections, e.g. NEET, JEE, KCET or Regular PU."""

    name = models.CharField(max_length=128)
    code = models.CharField(max_length=64, unique=True)

    class Meta:
        ordering = ["name"]

    def __str__(self):
        return self.name


class SchoolClass(TimeStampedModel):
    """One section of one standard, e.g. standard "11", stream "PCMB", section "FTB"."""

    name = models.CharField(max_length=64)
    code = models.CharField(max_length=32, unique=True)
    academic_year = models.CharField(max_length=32)
    standard = models.CharField(max_length=8, blank=True, default="", db_index=True)  # "11", "12", "LT"
    stream = models.CharField(max_length=16, blank=True, default="")  # "PCMB", "PCMC"
    section = models.CharField(max_length=16, blank=True, default="")  # "FTB", "A"
    # The section's own classroom. The timetable still places each period in a room of its own.
    room = models.ForeignKey("Room", on_delete=models.SET_NULL, null=True, blank=True, related_name="home_sections")
    # The batch students of this section are in unless they have one of their own.
    default_batch = models.ForeignKey(Batch, on_delete=models.SET_NULL, null=True, blank=True, related_name="default_sections")
    # The section's class teacher. One teacher is class teacher of at most one section.
    class_teacher = models.OneToOneField("TeacherProfile", on_delete=models.SET_NULL, null=True, blank=True, related_name="class_teacher_of")

    class Meta:
        ordering = ["code"]

    def __str__(self):
        return self.name


class Room(TimeStampedModel):
    name = models.CharField(max_length=64, unique=True)
    capacity = models.PositiveIntegerField(default=30)
    floor = models.PositiveSmallIntegerField(default=0)  # 0 is the ground floor

    class Meta:
        ordering = ["name"]

    def __str__(self):
        return self.name


class StaffType(models.TextChoices):
    TEACHING = "TEACHING", "Teaching"
    NON_TEACHING = "NON_TEACHING", "Non-teaching"


class Department(TimeStampedModel):
    """A teaching department. TeacherProfile.department holds the department's name."""

    name = models.CharField(max_length=64, unique=True)
    code = models.CharField(max_length=16, unique=True)
    hod = models.ForeignKey(
        "TeacherProfile", on_delete=models.SET_NULL, null=True, blank=True, related_name="headed_departments"
    )

    class Meta:
        ordering = ["name"]

    def __str__(self):
        return self.name


class TeacherProfile(TimeStampedModel):
    """Every staff member who can be marked in daily staff attendance (teaching and non-teaching)."""

    user = models.OneToOneField(
        settings.AUTH_USER_MODEL, on_delete=models.CASCADE, related_name="teacher_profile"
    )
    employee_code = models.CharField(max_length=32, unique=True)
    staff_type = models.CharField(max_length=16, choices=StaffType.choices, default=StaffType.TEACHING)
    department = models.CharField(max_length=64, blank=True, default="")
    designation = models.CharField(max_length=64, blank=True, default="Faculty")
    qualification = models.CharField(max_length=128, blank=True, default="")
    specialization = models.CharField(max_length=128, blank=True, default="")
    experience_years = models.PositiveSmallIntegerField(default=0)
    joining_date = models.DateField(null=True, blank=True)
    photo_url = models.CharField(max_length=300, blank=True, default="")
    # Only for non-teaching staff: Floor In Charge, Cleaning, Bus, Warden, Mess.
    staff_category = models.CharField(max_length=32, blank=True, default="")

    def __str__(self):
        return f"{self.employee_code} {self.user.full_name}"


class StudentProfile(TimeStampedModel):
    user = models.OneToOneField(
        settings.AUTH_USER_MODEL, on_delete=models.CASCADE, related_name="student_profile"
    )
    school_class = models.ForeignKey(SchoolClass, on_delete=models.PROTECT, related_name="students")
    roll_number = models.PositiveIntegerField()
    # Admission details shown on the Students screen. Students made before these existed have them blank.
    register_number = models.CharField(max_length=32, null=True, blank=True, unique=True)
    batch = models.ForeignKey(Batch, on_delete=models.SET_NULL, null=True, blank=True, related_name="students")
    photo_url = models.CharField(max_length=300, blank=True, default="")
    date_of_birth = models.DateField(null=True, blank=True)
    gender = models.CharField(max_length=16, blank=True, default="")
    address = models.TextField(blank=True, default="")
    parent_name = models.CharField(max_length=128, blank=True, default="")
    parent_phone = models.CharField(max_length=32, blank=True, default="")
    parent_email = models.CharField(max_length=254, blank=True, default="")
    # The parent's sign-in account, so a parent sees (and applies outpasses for) their own child only.
    parent_user = models.ForeignKey(
        settings.AUTH_USER_MODEL, on_delete=models.SET_NULL, null=True, blank=True, related_name="children"
    )
    sslc_result = models.CharField(max_length=32, blank=True, default="")
    residence_status = models.CharField(max_length=16, default="NON_RESIDENT")  # NON_RESIDENT or RESIDENT
    admission_type = models.CharField(max_length=16, default="1ST_PU")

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
    # A subject can run in two tracks (batches) for the same class, each with its own teacher.
    teacher2 = models.ForeignKey(
        TeacherProfile, on_delete=models.SET_NULL, null=True, blank=True, related_name="subjects_track2"
    )

    class Meta:
        ordering = ["school_class", "code"]
        constraints = [
            models.UniqueConstraint(fields=["school_class", "code"], name="unique_subject_code_per_class")
        ]

    def __str__(self):
        return f"{self.code} {self.name}"


class AdmissionApplication(TimeStampedModel):
    """An applicant from first enquiry until they are admitted as a student."""

    class Stage(models.TextChoices):
        ENQUIRY = "ENQUIRY", "Enquiry"
        APPLIED = "APPLIED", "Applied"
        DOCUMENTS_VERIFIED = "DOCUMENTS_VERIFIED", "Documents verified"
        SEAT_OFFERED = "SEAT_OFFERED", "Seat offered"
        FEE_PAID = "FEE_PAID", "Fee paid"
        ADMITTED = "ADMITTED", "Admitted"
        REJECTED = "REJECTED", "Rejected"

    class AdmissionType(models.TextChoices):
        FIRST_PU = "1ST_PU", "1st PU"
        SECOND_PU = "2ND_PU", "2nd PU"
        LONG_TERM = "LONG_TERM", "Long Term"

    name = models.CharField(max_length=255)
    gender = models.CharField(max_length=16, null=True, blank=True)
    phone = models.CharField(max_length=32, null=True, blank=True)
    parent_name = models.CharField(max_length=255)
    parent_phone = models.CharField(max_length=32)
    sslc_result = models.CharField(max_length=64, null=True, blank=True)
    previous_school = models.CharField(max_length=255, null=True, blank=True)
    admission_type = models.CharField(max_length=32, choices=AdmissionType.choices, default=AdmissionType.FIRST_PU)
    stream = models.CharField(max_length=64, null=True, blank=True)
    wants_hostel = models.BooleanField(default=False)
    stage = models.CharField(max_length=32, choices=Stage.choices, default=Stage.ENQUIRY)
    note = models.TextField(null=True, blank=True)
    student = models.OneToOneField(
        StudentProfile, on_delete=models.SET_NULL, null=True, blank=True, related_name="admission_application"
    )
    created_by = models.ForeignKey(
        settings.AUTH_USER_MODEL, on_delete=models.SET_NULL, null=True, blank=True, related_name="+"
    )

    class Meta:
        ordering = ["-created_at", "-id"]
        indexes = [models.Index(fields=["stage"], name="idx_admission_stage")]

    def __str__(self):
        return f"{self.name} ({self.stage})"
