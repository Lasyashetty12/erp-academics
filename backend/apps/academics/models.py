"""Academics models (classes, sections, batches, subjects, teachers, students, timetable, lectures, ops)."""
from django.conf import settings
from django.db import models

from apps.common.models import StringIdModel, TimestampedModel


class ClassRoom(StringIdModel):
    """Academic class level (e.g. '1 PUC', '2 PUC')."""

    branch = models.ForeignKey("core.Branch", on_delete=models.CASCADE, related_name="classes", db_column="branch_id")
    name = models.CharField(max_length=128)

    class Meta:
        db_table = "classes"


class Batch(StringIdModel):
    """Competitive/stream batch (e.g. NEET, JEE, KCET, Regular PU)."""

    branch = models.ForeignKey("core.Branch", on_delete=models.CASCADE, related_name="batches", db_column="branch_id")
    name = models.CharField(max_length=128)
    code = models.CharField(max_length=64)

    class Meta:
        db_table = "batches"


class Section(StringIdModel):
    """Class section (e.g. A, B, C) with optional classroom and default batch."""

    class_ref = models.ForeignKey(ClassRoom, on_delete=models.CASCADE, related_name="sections", db_column="class_id")
    name = models.CharField(max_length=64)
    default_batch = models.ForeignKey(
        Batch,
        on_delete=models.SET_NULL,
        null=True,
        blank=True,
        related_name="default_sections",
        db_column="default_batch_id",
    )
    room = models.ForeignKey(
        "core.Room",
        on_delete=models.SET_NULL,
        null=True,
        blank=True,
        related_name="assigned_sections",
        db_column="room_id",
    )

    class Meta:
        db_table = "sections"


class BatchCoverage(StringIdModel):
    """Legacy/optional mapping between batch and class/section."""

    batch = models.ForeignKey(Batch, on_delete=models.CASCADE, related_name="coverages", db_column="batch_id")
    class_ref = models.ForeignKey(ClassRoom, on_delete=models.CASCADE, related_name="batch_coverages", db_column="class_id")
    section = models.ForeignKey(Section, on_delete=models.CASCADE, related_name="batch_coverages", db_column="section_id")

    class Meta:
        db_table = "batch_coverage"
        constraints = [
            models.UniqueConstraint(fields=["batch", "section"], name="uq_batch_coverage_batch_section"),
        ]


class Subject(StringIdModel):
    """Academic subject linked to a department."""

    department = models.ForeignKey(
        "core.Department",
        on_delete=models.CASCADE,
        related_name="subjects",
        db_column="department_id",
    )
    name = models.CharField(max_length=128)
    code = models.CharField(max_length=64)

    class Meta:
        db_table = "subjects"


class TeacherProfile(TimestampedModel):
    """Extended profile for teaching faculty."""

    user = models.OneToOneField(
        settings.AUTH_USER_MODEL,
        on_delete=models.CASCADE,
        related_name="teacher_profile",
        db_column="user_id",
    )
    employee_id = models.CharField(max_length=64, unique=True)
    photo_url = models.TextField(null=True, blank=True)
    date_of_birth = models.CharField(max_length=64, null=True, blank=True)
    phone = models.CharField(max_length=64, null=True, blank=True)
    email = models.CharField(max_length=128, null=True, blank=True)
    address = models.TextField(null=True, blank=True)
    department = models.ForeignKey(
        "core.Department",
        on_delete=models.SET_NULL,
        null=True,
        blank=True,
        related_name="teachers",
        db_column="department_id",
    )
    designation = models.CharField(max_length=128)
    joining_date = models.CharField(max_length=64, null=True, blank=True)
    qualification = models.CharField(max_length=255, null=True, blank=True)
    specialization = models.CharField(max_length=255, null=True, blank=True)
    experience_years = models.IntegerField(default=0)
    is_hod = models.BooleanField(default=False)

    class Meta:
        db_table = "teacher_profiles"


class NonTeachingProfile(TimestampedModel):
    """Links a non-teaching staff account to the department it works in."""

    user = models.OneToOneField(
        settings.AUTH_USER_MODEL,
        on_delete=models.CASCADE,
        related_name="non_teaching_profile",
        db_column="user_id",
    )
    department = models.ForeignKey(
        "core.Department",
        on_delete=models.SET_NULL,
        null=True,
        blank=True,
        related_name="non_teaching_staff",
        db_column="department_id",
    )

    class Meta:
        db_table = "non_teaching_profiles"


class TeacherAssignment(StringIdModel):
    """Subject/class/section/batch teaching assignment."""

    teacher = models.ForeignKey(
        TeacherProfile,
        on_delete=models.CASCADE,
        related_name="assignments",
        db_column="teacher_id",
    )
    department = models.ForeignKey(
        "core.Department",
        on_delete=models.CASCADE,
        related_name="teacher_assignments",
        db_column="department_id",
    )
    subject = models.ForeignKey(Subject, on_delete=models.CASCADE, related_name="assignments", db_column="subject_id")
    class_ref = models.ForeignKey(ClassRoom, on_delete=models.CASCADE, related_name="teacher_assignments", db_column="class_id")
    section = models.ForeignKey(Section, on_delete=models.CASCADE, related_name="teacher_assignments", db_column="section_id")
    batch = models.ForeignKey(Batch, on_delete=models.CASCADE, related_name="teacher_assignments", db_column="batch_id")
    academic_year = models.ForeignKey(
        "core.AcademicYear",
        on_delete=models.SET_NULL,
        null=True,
        blank=True,
        related_name="teacher_assignments",
        db_column="academic_year_id",
    )
    is_class_teacher = models.BooleanField(default=False)

    class Meta:
        db_table = "teacher_assignments"


class StudentProfile(TimestampedModel):
    """Student academic, guardian, and hostel profile."""

    class ResidenceStatus(models.TextChoices):
        RESIDENT = "RESIDENT", "Resident"
        NON_RESIDENT = "NON_RESIDENT", "Non-Resident"

    class AdmissionType(models.TextChoices):
        FIRST_PU = "1ST_PU", "1st PU"
        SECOND_PU = "2ND_PU", "2nd PU"
        LONG_TERM = "LONG_TERM", "Long Term"

    user = models.OneToOneField(
        settings.AUTH_USER_MODEL,
        on_delete=models.CASCADE,
        null=True,
        blank=True,
        related_name="student_profile",
        db_column="user_id",
    )
    branch = models.ForeignKey("core.Branch", on_delete=models.CASCADE, related_name="students", db_column="branch_id")
    register_number = models.CharField(max_length=64, unique=True)
    name = models.CharField(max_length=128)
    photo_url = models.TextField(null=True, blank=True)
    date_of_birth = models.CharField(max_length=64, null=True, blank=True)
    gender = models.CharField(max_length=32, null=True, blank=True)
    phone = models.CharField(max_length=64, null=True, blank=True)
    email = models.CharField(max_length=128, null=True, blank=True)
    address = models.TextField(null=True, blank=True)
    parent_user = models.ForeignKey(
        settings.AUTH_USER_MODEL,
        on_delete=models.SET_NULL,
        null=True,
        blank=True,
        related_name="children_profiles",
        db_column="parent_user_id",
    )
    parent_name = models.CharField(max_length=128)
    parent_phone = models.CharField(max_length=64)
    parent_email = models.CharField(max_length=128, null=True, blank=True)
    class_ref = models.ForeignKey(ClassRoom, on_delete=models.PROTECT, related_name="students", db_column="class_id")
    section = models.ForeignKey(Section, on_delete=models.PROTECT, related_name="students", db_column="section_id")
    batch = models.ForeignKey(Batch, on_delete=models.PROTECT, related_name="students", db_column="batch_id")
    is_hostelite = models.BooleanField(default=False)
    hostel_room = models.ForeignKey(
        "campus.HostelRoom",
        on_delete=models.SET_NULL,
        null=True,
        blank=True,
        related_name="students",
        db_column="hostel_room_id",
    )
    category = models.CharField(max_length=64, null=True, blank=True)
    sslc_result = models.CharField(max_length=64, null=True, blank=True)
    residence_status = models.CharField(
        max_length=32,
        choices=ResidenceStatus.choices,
        default=ResidenceStatus.NON_RESIDENT,
    )
    admission_type = models.CharField(
        max_length=32,
        choices=AdmissionType.choices,
        default=AdmissionType.FIRST_PU,
    )
    is_active = models.BooleanField(default=True)

    class Meta:
        db_table = "student_profiles"
        indexes = [
            models.Index(fields=["branch", "class_ref", "section", "batch"], name="idx_student_branch"),
        ]


class StudentDocument(StringIdModel):
    """Uploaded identity/academic certificate per student (Aadhar, SSLC, TC, etc.)."""

    class DocType(models.TextChoices):
        AADHAR = "AADHAR", "Aadhar"
        STUDY_CERTIFICATE = "STUDY_CERTIFICATE", "Study Certificate"
        SSLC_MARKS_CARD = "SSLC_MARKS_CARD", "SSLC Marks Card"
        TC = "TC", "Transfer Certificate"
        CASTE_INCOME_CERTIFICATE = "CASTE_INCOME_CERTIFICATE", "Caste & Income Certificate"
        EWS = "EWS", "EWS"
        PWD = "PWD", "PWD"

    student = models.ForeignKey(
        StudentProfile,
        on_delete=models.CASCADE,
        related_name="documents",
        db_column="student_id",
    )
    doc_type = models.CharField(max_length=64, choices=DocType.choices)
    file_url = models.TextField()
    category = models.CharField(max_length=64, null=True, blank=True)
    uploaded_by = models.ForeignKey(
        settings.AUTH_USER_MODEL,
        on_delete=models.SET_NULL,
        null=True,
        blank=True,
        related_name="uploaded_student_documents",
        db_column="uploaded_by",
    )
    uploaded_at = models.DateTimeField(auto_now_add=True)

    class Meta:
        db_table = "student_documents"
        constraints = [
            models.UniqueConstraint(fields=["student", "doc_type"], name="uq_student_doc_type"),
        ]
        indexes = [
            models.Index(fields=["student"], name="idx_student_documents_student"),
        ]


class TimetableEntry(StringIdModel):
    """Published live timetable slot."""

    branch = models.ForeignKey("core.Branch", on_delete=models.CASCADE, related_name="timetable_entries", db_column="branch_id")
    day_of_week = models.CharField(max_length=32)
    period_number = models.IntegerField()
    start_time = models.CharField(max_length=16)
    end_time = models.CharField(max_length=16)
    subject = models.ForeignKey(Subject, on_delete=models.CASCADE, related_name="timetable_entries", db_column="subject_id")
    class_ref = models.ForeignKey(ClassRoom, on_delete=models.CASCADE, related_name="timetable_entries", db_column="class_id")
    section = models.ForeignKey(Section, on_delete=models.CASCADE, related_name="timetable_entries", db_column="section_id")
    batch = models.ForeignKey(Batch, on_delete=models.CASCADE, related_name="timetable_entries", db_column="batch_id")
    room = models.ForeignKey("core.Room", on_delete=models.CASCADE, related_name="timetable_entries", db_column="room_id")
    teacher = models.ForeignKey(
        TeacherProfile,
        on_delete=models.CASCADE,
        related_name="timetable_entries",
        db_column="teacher_id",
    )

    class Meta:
        db_table = "timetable_entries"
        indexes = [
            models.Index(fields=["branch", "day_of_week", "period_number"], name="idx_timetable_lookup"),
            models.Index(fields=["teacher"], name="idx_timetable_teacher"),
        ]


class TeacherAbsence(TimestampedModel):
    """Recorded teacher leave/absence for substitution matching."""

    teacher = models.ForeignKey(
        TeacherProfile,
        on_delete=models.CASCADE,
        related_name="absences",
        db_column="teacher_id",
    )
    date = models.CharField(max_length=32)
    reason = models.TextField(null=True, blank=True)
    status = models.CharField(max_length=32, default="RECORDED")

    class Meta:
        db_table = "teacher_absences"
        constraints = [
            models.UniqueConstraint(fields=["teacher", "date"], name="uq_teacher_absence_date"),
        ]


class StaffAttendance(TimestampedModel):
    """Daily staff presence/absence log."""

    class Status(models.TextChoices):
        PRESENT = "PRESENT", "Present"
        ABSENT = "ABSENT", "Absent"

    user = models.ForeignKey(
        settings.AUTH_USER_MODEL,
        on_delete=models.CASCADE,
        related_name="staff_attendance",
        db_column="user_id",
    )
    date = models.CharField(max_length=32)
    status = models.CharField(max_length=16, choices=Status.choices, default=Status.PRESENT)
    marked_by = models.ForeignKey(
        settings.AUTH_USER_MODEL,
        on_delete=models.SET_NULL,
        null=True,
        blank=True,
        related_name="marked_staff_attendance",
        db_column="marked_by",
    )
    updated_at = models.DateTimeField(auto_now=True)

    class Meta:
        db_table = "staff_attendance"
        constraints = [
            models.UniqueConstraint(fields=["user", "date"], name="uq_staff_attendance_user_date"),
        ]


class SubstitutionAssignment(TimestampedModel):
    """Teacher substitution assignment for a missed period."""

    class Status(models.TextChoices):
        ASSIGNED = "ASSIGNED", "Assigned"
        ACKNOWLEDGED = "ACKNOWLEDGED", "Acknowledged"
        REJECTED = "REJECTED", "Rejected"

    timetable_entry = models.ForeignKey(
        TimetableEntry,
        on_delete=models.CASCADE,
        related_name="substitutions",
        db_column="timetable_entry_id",
    )
    date = models.CharField(max_length=32)
    original_teacher = models.ForeignKey(
        TeacherProfile,
        on_delete=models.CASCADE,
        related_name="substituted_from",
        db_column="original_teacher_id",
    )
    substitute_teacher = models.ForeignKey(
        TeacherProfile,
        on_delete=models.CASCADE,
        related_name="substituted_to",
        db_column="substitute_teacher_id",
    )
    assigned_by = models.ForeignKey(
        settings.AUTH_USER_MODEL,
        on_delete=models.PROTECT,
        related_name="assigned_substitutions",
        db_column="assigned_by",
    )
    status = models.CharField(max_length=32, choices=Status.choices, default=Status.ASSIGNED)
    acknowledged_at = models.DateTimeField(null=True, blank=True)
    remarks = models.TextField(null=True, blank=True)

    class Meta:
        db_table = "substitution_assignments"


class LectureSession(TimestampedModel):
    """Classroom lecture session captured by floor attender and finalized by teacher."""

    class TeacherStatus(models.TextChoices):
        PRESENT = "PRESENT", "Present"
        ABSENT = "ABSENT", "Absent"
        LATE = "LATE", "Late"
        SUBSTITUTE = "SUBSTITUTE", "Substitute"

    class FinalizationStatus(models.TextChoices):
        PENDING = "PENDING", "Pending"
        COMPLETED = "COMPLETED", "Completed"

    branch = models.ForeignKey("core.Branch", on_delete=models.CASCADE, related_name="lecture_sessions", db_column="branch_id")
    timetable_entry = models.ForeignKey(
        TimetableEntry,
        on_delete=models.SET_NULL,
        null=True,
        blank=True,
        related_name="lecture_sessions",
        db_column="timetable_entry_id",
    )
    date = models.CharField(max_length=32)
    academic_year = models.CharField(max_length=64)
    class_ref = models.ForeignKey(ClassRoom, on_delete=models.PROTECT, related_name="lecture_sessions", db_column="class_id")
    section = models.ForeignKey(Section, on_delete=models.PROTECT, related_name="lecture_sessions", db_column="section_id")
    batch = models.ForeignKey(Batch, on_delete=models.PROTECT, related_name="lecture_sessions", db_column="batch_id")
    subject = models.ForeignKey(Subject, on_delete=models.PROTECT, related_name="lecture_sessions", db_column="subject_id")
    teacher = models.ForeignKey(
        TeacherProfile,
        on_delete=models.PROTECT,
        related_name="lecture_sessions",
        db_column="teacher_id",
    )
    substitute_teacher = models.ForeignKey(
        TeacherProfile,
        on_delete=models.SET_NULL,
        null=True,
        blank=True,
        related_name="substitute_lecture_sessions",
        db_column="substitute_teacher_id",
    )
    room = models.ForeignKey("core.Room", on_delete=models.PROTECT, related_name="lecture_sessions", db_column="room_id")
    floor = models.IntegerField()
    scheduled_start = models.CharField(max_length=16)
    scheduled_end = models.CharField(max_length=16)
    teacher_time_in = models.CharField(max_length=16, null=True, blank=True)
    lecture_start_time = models.CharField(max_length=16, null=True, blank=True)
    lecture_end_time = models.CharField(max_length=16, null=True, blank=True)
    teacher_time_out = models.CharField(max_length=16, null=True, blank=True)
    teacher_status = models.CharField(
        max_length=32,
        choices=TeacherStatus.choices,
        default=TeacherStatus.PRESENT,
    )
    classroom_photo_url = models.TextField(null=True, blank=True)
    recording_url = models.TextField(null=True, blank=True)
    floor_attender = models.ForeignKey(
        settings.AUTH_USER_MODEL,
        on_delete=models.SET_NULL,
        null=True,
        blank=True,
        related_name="attended_lectures",
        db_column="floor_attender_id",
    )
    remarks = models.TextField(null=True, blank=True)
    finalization_status = models.CharField(
        max_length=32,
        choices=FinalizationStatus.choices,
        default=FinalizationStatus.PENDING,
    )

    class Meta:
        db_table = "lecture_sessions"
        indexes = [
            models.Index(fields=["branch", "date", "floor", "room"], name="idx_lecture_lookup"),
        ]


class LectureConcept(StringIdModel):
    """Topic/chapter taught log per lecture session."""

    lecture_session = models.OneToOneField(
        LectureSession,
        on_delete=models.CASCADE,
        related_name="concept_log",
        db_column="lecture_session_id",
    )
    chapter = models.CharField(max_length=255)
    concept = models.CharField(max_length=255)
    topic_taught = models.TextField()
    updated_at = models.DateTimeField(auto_now=True)

    class Meta:
        db_table = "lecture_concepts"


class CounsellingRecord(TimestampedModel):
    """Class teacher student counselling log."""

    class Status(models.TextChoices):
        OPEN = "OPEN", "Open"
        FOLLOW_UP = "FOLLOW_UP", "Follow Up"
        RESOLVED = "RESOLVED", "Resolved"

    branch = models.ForeignKey("core.Branch", on_delete=models.CASCADE, related_name="counselling_records", db_column="branch_id")
    student = models.ForeignKey(
        StudentProfile,
        on_delete=models.CASCADE,
        related_name="counselling_records",
        db_column="student_id",
    )
    counsellor = models.ForeignKey(
        settings.AUTH_USER_MODEL,
        on_delete=models.CASCADE,
        related_name="counselling_records",
        db_column="counsellor_id",
    )
    session_date = models.CharField(max_length=32)
    reason = models.CharField(max_length=255, null=True, blank=True)
    notes = models.TextField(null=True, blank=True)
    follow_up_date = models.CharField(max_length=32, null=True, blank=True)
    status = models.CharField(max_length=32, choices=Status.choices, default=Status.OPEN)
    updated_at = models.DateTimeField(auto_now=True)

    class Meta:
        db_table = "counselling_records"
        indexes = [
            models.Index(fields=["student"], name="idx_counselling_student"),
        ]


class DisciplineRecord(TimestampedModel):
    """Hostel/campus student discipline log."""

    class Status(models.TextChoices):
        OPEN = "OPEN", "Open"
        RESOLVED = "RESOLVED", "Resolved"

    branch = models.ForeignKey("core.Branch", on_delete=models.CASCADE, related_name="discipline_records", db_column="branch_id")
    student = models.ForeignKey(
        StudentProfile,
        on_delete=models.CASCADE,
        related_name="discipline_records",
        db_column="student_id",
    )
    incident_date = models.CharField(max_length=32)
    category = models.CharField(max_length=64, null=True, blank=True)
    description = models.TextField()
    action_taken = models.TextField(null=True, blank=True)
    reported_by = models.ForeignKey(
        settings.AUTH_USER_MODEL,
        on_delete=models.SET_NULL,
        null=True,
        blank=True,
        related_name="reported_discipline_records",
        db_column="reported_by",
    )
    status = models.CharField(max_length=32, choices=Status.choices, default=Status.OPEN)

    class Meta:
        db_table = "discipline_records"
        indexes = [
            models.Index(fields=["student"], name="idx_discipline_student"),
        ]


class FloorIssue(TimestampedModel):
    """An issue raised by anyone in the college: students, parents or staff."""

    class ReporterGroup(models.TextChoices):
        STUDENT = "STUDENT", "Student"
        PARENT = "PARENT", "Parent"
        TEACHING = "TEACHING", "Teaching staff"
        NON_TEACHING = "NON_TEACHING", "Non-teaching staff"
        HOSTEL = "HOSTEL", "Hostel"
        EXAM = "EXAM", "Exam department"
        OFFICE = "OFFICE", "College office"

    class Status(models.TextChoices):
        OPEN = "OPEN", "Open"
        IN_PROGRESS = "IN_PROGRESS", "In Progress"
        RESOLVED = "RESOLVED", "Resolved"

    branch = models.ForeignKey("core.Branch", on_delete=models.CASCADE, related_name="floor_issues", db_column="branch_id")
    floor = models.IntegerField(null=True, blank=True)
    room = models.ForeignKey(
        "core.Room",
        on_delete=models.SET_NULL,
        null=True,
        blank=True,
        related_name="floor_issues",
        db_column="room_id",
    )
    title = models.CharField(max_length=160, blank=True, default="")
    location = models.CharField(max_length=160, blank=True, default="")
    photo_url = models.TextField(null=True, blank=True)
    category = models.CharField(max_length=64, default="MAINTENANCE")
    description = models.TextField()
    status = models.CharField(max_length=32, choices=Status.choices, default=Status.OPEN)
    # Who raised it, as they were at that time (kept if the account is later removed).
    reporter_name = models.CharField(max_length=128, blank=True, default="")
    reporter_group = models.CharField(max_length=16, choices=ReporterGroup.choices, blank=True, default="")
    reporter_detail = models.CharField(max_length=160, blank=True, default="")
    assigned_to = models.ForeignKey(
        settings.AUTH_USER_MODEL,
        on_delete=models.SET_NULL,
        null=True,
        blank=True,
        related_name="assigned_issues",
        db_column="assigned_to",
    )
    # Set when the issue came from a student's hostel complaint or room repair request.
    grievance = models.OneToOneField(
        "campus.Grievance", on_delete=models.SET_NULL, null=True, blank=True, related_name="issue", db_column="grievance_id"
    )
    maintenance_request = models.OneToOneField(
        "campus.HostelMaintenanceRequest",
        on_delete=models.SET_NULL,
        null=True,
        blank=True,
        related_name="issue",
        db_column="maintenance_request_id",
    )
    is_demo = models.BooleanField(default=False)
    reported_by = models.ForeignKey(
        settings.AUTH_USER_MODEL,
        on_delete=models.SET_NULL,
        null=True,
        blank=True,
        related_name="reported_floor_issues",
        db_column="reported_by",
    )
    resolved_at = models.DateTimeField(null=True, blank=True)

    class Meta:
        db_table = "floor_issues"
        indexes = [
            models.Index(fields=["branch", "status"], name="idx_floor_issues_branch"),
        ]


class IssueUpdate(TimestampedModel):
    """One step in an issue's history: reported, forwarded, or a status change."""

    class Action(models.TextChoices):
        REPORTED = "REPORTED", "Reported"
        FORWARDED = "FORWARDED", "Forwarded"
        OPEN = "OPEN", "Opened again"
        IN_PROGRESS = "IN_PROGRESS", "In progress"
        RESOLVED = "RESOLVED", "Solved"

    issue = models.ForeignKey(FloorIssue, on_delete=models.CASCADE, related_name="updates", db_column="issue_id")
    actor = models.ForeignKey(
        settings.AUTH_USER_MODEL, on_delete=models.SET_NULL, null=True, blank=True, related_name="issue_updates", db_column="actor_id"
    )
    actor_name = models.CharField(max_length=128)
    action = models.CharField(max_length=16, choices=Action.choices)
    to_name = models.CharField(max_length=128, blank=True, default="")
    note = models.TextField(blank=True, default="")

    class Meta:
        db_table = "issue_updates"


class TimetableConfig(TimestampedModel):
    """Automated timetable generator configuration."""

    class Status(models.TextChoices):
        DRAFT = "DRAFT", "Draft"
        ACTIVE = "ACTIVE", "Active"
        ARCHIVED = "ARCHIVED", "Archived"

    branch = models.ForeignKey("core.Branch", on_delete=models.CASCADE, related_name="timetable_configs", db_column="branch_id")
    academic_year = models.ForeignKey(
        "core.AcademicYear",
        on_delete=models.CASCADE,
        related_name="timetable_configs",
        db_column="academic_year_id",
    )
    name = models.CharField(max_length=255)
    working_days = models.TextField()
    college_start_time = models.CharField(max_length=16)
    college_end_time = models.CharField(max_length=16)
    period_duration_minutes = models.IntegerField(default=45)
    breaks_json = models.TextField(null=True, blank=True)
    use_room_allocation = models.BooleanField(default=True)
    status = models.CharField(max_length=32, choices=Status.choices, default=Status.DRAFT)
    created_by = models.ForeignKey(
        settings.AUTH_USER_MODEL,
        on_delete=models.SET_NULL,
        null=True,
        blank=True,
        related_name="timetable_configs",
        db_column="created_by",
    )

    class Meta:
        db_table = "timetable_configs"


class SubjectRequirement(StringIdModel):
    """Weekly period requirement per subject/class/section in a timetable config."""

    config = models.ForeignKey(
        TimetableConfig,
        on_delete=models.CASCADE,
        related_name="subject_requirements",
        db_column="config_id",
    )
    subject = models.ForeignKey(
        Subject,
        on_delete=models.CASCADE,
        related_name="timetable_requirements",
        db_column="subject_id",
    )
    class_ref = models.ForeignKey(
        ClassRoom,
        on_delete=models.CASCADE,
        related_name="timetable_requirements",
        db_column="class_id",
    )
    section = models.ForeignKey(
        Section,
        on_delete=models.CASCADE,
        related_name="timetable_requirements",
        db_column="section_id",
    )
    periods_per_week = models.IntegerField()
    avoid_repeat_same_day = models.BooleanField(default=True)

    class Meta:
        db_table = "subject_requirements"
        constraints = [
            models.UniqueConstraint(
                fields=["config", "subject", "class_ref", "section"],
                name="uq_subject_req_cfg_sub_cls_sec",
            ),
        ]
        indexes = [
            models.Index(fields=["config"], name="idx_subj_req_config"),
        ]


class TeacherAvailability(StringIdModel):
    """Weekly availability constraints per teacher inside a timetable config."""

    config = models.ForeignKey(
        TimetableConfig,
        on_delete=models.CASCADE,
        related_name="teacher_availabilities",
        db_column="config_id",
    )
    teacher = models.ForeignKey(
        TeacherProfile,
        on_delete=models.CASCADE,
        related_name="timetable_availabilities",
        db_column="teacher_id",
    )
    available_days = models.TextField()
    max_hours_per_week = models.IntegerField()

    class Meta:
        db_table = "teacher_availability"
        constraints = [
            models.UniqueConstraint(fields=["config", "teacher"], name="uq_teacher_availability_cfg_teacher"),
        ]
        indexes = [
            models.Index(fields=["config"], name="idx_tchr_avail_config"),
        ]


class TeacherUnavailablePeriod(StringIdModel):
    """Explicit blocked day/period slot for a teacher in a timetable config."""

    config = models.ForeignKey(
        TimetableConfig,
        on_delete=models.CASCADE,
        related_name="teacher_unavailable_periods",
        db_column="config_id",
    )
    teacher = models.ForeignKey(
        TeacherProfile,
        on_delete=models.CASCADE,
        related_name="unavailable_periods",
        db_column="teacher_id",
    )
    day_of_week = models.CharField(max_length=32)
    period_number = models.IntegerField()

    class Meta:
        db_table = "teacher_unavailable_periods"
        constraints = [
            models.UniqueConstraint(
                fields=["config", "teacher", "day_of_week", "period_number"],
                name="uq_teacher_unavail_slot",
            ),
        ]
        indexes = [
            models.Index(fields=["config", "teacher"], name="idx_teacher_unavailable_config"),
        ]


class TimetableDraft(TimestampedModel):
    """Generated candidate timetable snapshot produced by the Celery solver."""

    class Status(models.TextChoices):
        DRAFT = "DRAFT", "Draft"
        GENERATED = "GENERATED", "Generated"
        CONFLICTS_FOUND = "CONFLICTS_FOUND", "Conflicts Found"
        READY_FOR_APPROVAL = "READY_FOR_APPROVAL", "Ready For Approval"
        PUBLISHED = "PUBLISHED", "Published"

    config = models.ForeignKey(
        TimetableConfig,
        on_delete=models.CASCADE,
        related_name="drafts",
        db_column="config_id",
    )
    status = models.CharField(max_length=32, choices=Status.choices, default=Status.DRAFT)
    issues_json = models.TextField(null=True, blank=True)
    generated_at = models.DateTimeField(null=True, blank=True)
    published_at = models.DateTimeField(null=True, blank=True)
    published_by = models.ForeignKey(
        settings.AUTH_USER_MODEL,
        on_delete=models.SET_NULL,
        null=True,
        blank=True,
        related_name="published_timetable_drafts",
        db_column="published_by",
    )

    class Meta:
        db_table = "timetable_drafts"
        indexes = [
            models.Index(fields=["config"], name="idx_timetable_drafts_config"),
        ]


class TimetableDraftEntry(StringIdModel):
    """Individual period entry inside a generated timetable draft."""

    draft = models.ForeignKey(
        TimetableDraft,
        on_delete=models.CASCADE,
        related_name="entries",
        db_column="draft_id",
    )
    day_of_week = models.CharField(max_length=32)
    period_number = models.IntegerField()
    start_time = models.CharField(max_length=16)
    end_time = models.CharField(max_length=16)
    subject = models.ForeignKey(Subject, on_delete=models.CASCADE, related_name="draft_entries", db_column="subject_id")
    class_ref = models.ForeignKey(ClassRoom, on_delete=models.CASCADE, related_name="draft_entries", db_column="class_id")
    section = models.ForeignKey(Section, on_delete=models.CASCADE, related_name="draft_entries", db_column="section_id")
    batch = models.ForeignKey(Batch, on_delete=models.CASCADE, related_name="draft_entries", db_column="batch_id")
    room = models.ForeignKey(
        "core.Room",
        on_delete=models.SET_NULL,
        null=True,
        blank=True,
        related_name="draft_entries",
        db_column="room_id",
    )
    teacher = models.ForeignKey(
        TeacherProfile,
        on_delete=models.CASCADE,
        related_name="draft_entries",
        db_column="teacher_id",
    )

    class Meta:
        db_table = "timetable_draft_entries"
        indexes = [
            models.Index(fields=["draft", "day_of_week", "period_number"], name="idx_draft_entries_draft"),
            models.Index(fields=["draft", "teacher"], name="idx_draft_entries_teacher"),
            models.Index(fields=["draft", "class_ref", "section"], name="idx_draft_entries_class"),
        ]


class AdmissionApplication(TimestampedModel):
    """An applicant moving through admission, from first enquiry until admitted (or rejected)."""

    class Stage(models.TextChoices):
        ENQUIRY = "ENQUIRY", "Enquiry"
        APPLIED = "APPLIED", "Applied"
        DOCUMENTS_VERIFIED = "DOCUMENTS_VERIFIED", "Documents verified"
        SEAT_OFFERED = "SEAT_OFFERED", "Seat offered"
        FEE_PAID = "FEE_PAID", "Fee paid"
        ADMITTED = "ADMITTED", "Admitted"
        REJECTED = "REJECTED", "Rejected"

    branch = models.ForeignKey(
        "core.Branch", on_delete=models.CASCADE, related_name="admission_applications", db_column="branch_id"
    )
    name = models.CharField(max_length=255)
    gender = models.CharField(max_length=16, null=True, blank=True)
    phone = models.CharField(max_length=32, null=True, blank=True)
    parent_name = models.CharField(max_length=255)
    parent_phone = models.CharField(max_length=32)
    sslc_result = models.CharField(max_length=64, null=True, blank=True)
    previous_school = models.CharField(max_length=255, null=True, blank=True)
    admission_type = models.CharField(
        max_length=32, choices=StudentProfile.AdmissionType.choices, default=StudentProfile.AdmissionType.FIRST_PU
    )
    stream = models.CharField(max_length=64, null=True, blank=True)
    wants_hostel = models.BooleanField(default=False)
    stage = models.CharField(max_length=32, choices=Stage.choices, default=Stage.ENQUIRY)
    note = models.TextField(null=True, blank=True)
    student = models.OneToOneField(
        StudentProfile,
        on_delete=models.SET_NULL,
        null=True,
        blank=True,
        related_name="admission_application",
        db_column="student_id",
    )
    created_by = models.ForeignKey(
        settings.AUTH_USER_MODEL,
        on_delete=models.SET_NULL,
        null=True,
        blank=True,
        related_name="admission_applications_created",
        db_column="created_by",
    )
    updated_at = models.DateTimeField(auto_now=True)

    class Meta:
        db_table = "admission_applications"
        indexes = [models.Index(fields=["branch", "stage"], name="idx_admission_branch_stage")]
