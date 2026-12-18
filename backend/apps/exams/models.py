"""Exams, marks, tests, PU exam allocation/invigilation, and Paper Studio models."""
from django.conf import settings
from django.db import models
from django.db.models import Q
from django.utils import timezone

from apps.common.models import StringIdModel, TimestampedModel


class Exam(StringIdModel):
    """Exam / board marks cycle definition."""

    branch = models.ForeignKey("core.Branch", on_delete=models.CASCADE, related_name="exams", db_column="branch_id")
    name = models.CharField(max_length=128)
    exam_type = models.CharField(max_length=64)
    academic_year = models.CharField(max_length=64)
    start_date = models.CharField(max_length=32)
    end_date = models.CharField(max_length=32)

    class Meta:
        db_table = "exams"


class ExamSubject(StringIdModel):
    """Subject slot inside an exam/board marks cycle."""

    exam = models.ForeignKey(Exam, on_delete=models.CASCADE, related_name="subjects", db_column="exam_id")
    subject = models.ForeignKey("academics.Subject", on_delete=models.CASCADE, related_name="exam_subjects", db_column="subject_id")
    class_ref = models.ForeignKey("academics.ClassRoom", on_delete=models.CASCADE, related_name="exam_subjects", db_column="class_id")
    max_marks = models.FloatField(default=100)
    passing_marks = models.FloatField(default=35)
    exam_date = models.CharField(max_length=32, null=True, blank=True)

    class Meta:
        db_table = "exam_subjects"


class StudentMark(StringIdModel):
    """Student score and computed rank for an exam subject."""

    exam_subject = models.ForeignKey(
        ExamSubject,
        on_delete=models.CASCADE,
        related_name="student_marks",
        db_column="exam_subject_id",
    )
    student = models.ForeignKey(
        "academics.StudentProfile",
        on_delete=models.CASCADE,
        related_name="exam_marks",
        db_column="student_id",
    )
    marks_obtained = models.FloatField()
    grade = models.CharField(max_length=16, null=True, blank=True)
    rank_in_class = models.IntegerField(null=True, blank=True)
    rank_in_batch = models.IntegerField(null=True, blank=True)
    teacher_remarks = models.TextField(null=True, blank=True)

    class Meta:
        db_table = "student_marks"
        constraints = [
            models.UniqueConstraint(fields=["exam_subject", "student"], name="uq_student_marks_sub_student"),
        ]
        indexes = [
            models.Index(fields=["student"], name="idx_marks_student"),
            models.Index(fields=["exam_subject"], name="idx_marks_subject"),
        ]


class EvaluatedPaper(StringIdModel):
    """Uploaded evaluated answer sheet or OMR scan for a student's exam subject."""

    student = models.ForeignKey(
        "academics.StudentProfile",
        on_delete=models.CASCADE,
        related_name="evaluated_papers",
        db_column="student_id",
    )
    exam_subject = models.ForeignKey(
        ExamSubject,
        on_delete=models.CASCADE,
        related_name="evaluated_papers",
        db_column="exam_subject_id",
    )
    file_url = models.TextField()
    uploaded_by = models.ForeignKey(
        settings.AUTH_USER_MODEL,
        on_delete=models.SET_NULL,
        null=True,
        blank=True,
        related_name="uploaded_evaluated_papers",
        db_column="uploaded_by",
    )
    uploaded_at = models.DateTimeField(default=timezone.now)

    class Meta:
        db_table = "evaluated_papers"
        constraints = [
            models.UniqueConstraint(fields=["student", "exam_subject"], name="uq_eval_paper_student_subject"),
        ]


class ExamRemark(StringIdModel):
    """Report card remarks per student and exam cycle."""

    student = models.ForeignKey(
        "academics.StudentProfile",
        on_delete=models.CASCADE,
        related_name="exam_remarks",
        db_column="student_id",
    )
    exam = models.ForeignKey(Exam, on_delete=models.CASCADE, related_name="remarks", db_column="exam_id")
    class_teacher_remarks = models.TextField(null=True, blank=True)
    subject_teacher_remarks = models.TextField(null=True, blank=True)
    hod_remarks = models.TextField(null=True, blank=True)
    principal_remarks = models.TextField(null=True, blank=True)

    class Meta:
        db_table = "exam_remarks"
        constraints = [
            models.UniqueConstraint(fields=["student", "exam"], name="uq_exam_remark_student_exam"),
        ]


class Test(TimestampedModel):
    """Online or offline class test (scheduled mock/weekly quiz)."""

    class Mode(models.TextChoices):
        ONLINE = "ONLINE", "Online"
        OFFLINE = "OFFLINE", "Offline"

    class Status(models.TextChoices):
        SCHEDULED = "SCHEDULED", "Scheduled"
        LIVE = "LIVE", "Live"
        COMPLETED = "COMPLETED", "Completed"
        CANCELLED = "CANCELLED", "Cancelled"

    branch = models.ForeignKey("core.Branch", on_delete=models.CASCADE, related_name="tests", db_column="branch_id")
    title = models.CharField(max_length=255)
    mode = models.CharField(max_length=32, choices=Mode.choices)
    class_ref = models.ForeignKey("academics.ClassRoom", on_delete=models.CASCADE, related_name="tests", db_column="class_id")
    batch = models.ForeignKey("academics.Batch", on_delete=models.CASCADE, related_name="tests", db_column="batch_id")
    subject = models.ForeignKey(
        "academics.Subject",
        on_delete=models.SET_NULL,
        null=True,
        blank=True,
        related_name="tests",
        db_column="subject_id",
    )
    scheduled_date = models.CharField(max_length=32)
    start_time = models.CharField(max_length=16, null=True, blank=True)
    duration_minutes = models.IntegerField(default=60)
    total_marks = models.FloatField(default=100)
    question_paper_url = models.TextField(null=True, blank=True)
    status = models.CharField(max_length=32, choices=Status.choices, default=Status.SCHEDULED)
    created_by = models.ForeignKey(
        settings.AUTH_USER_MODEL,
        on_delete=models.SET_NULL,
        null=True,
        blank=True,
        related_name="created_tests",
        db_column="created_by",
    )

    class Meta:
        db_table = "tests"
        indexes = [
            models.Index(fields=["branch", "class_ref", "batch", "scheduled_date"], name="idx_tests_lookup"),
        ]


class TestQuestion(StringIdModel):
    """MCQ question inside an online/offline test."""

    class Option(models.TextChoices):
        A = "A", "A"
        B = "B", "B"
        C = "C", "C"
        D = "D", "D"

    test = models.ForeignKey(Test, on_delete=models.CASCADE, related_name="questions", db_column="test_id")
    question_text = models.TextField()
    option_a = models.CharField(max_length=255)
    option_b = models.CharField(max_length=255)
    option_c = models.CharField(max_length=255)
    option_d = models.CharField(max_length=255)
    correct_option = models.CharField(max_length=8, choices=Option.choices)
    marks = models.FloatField(default=1)
    sort_order = models.IntegerField(default=0)

    class Meta:
        db_table = "test_questions"
        indexes = [
            models.Index(fields=["test"], name="idx_test_questions_test"),
        ]


class TestSubmission(StringIdModel):
    """Student submission and score for a test."""

    test = models.ForeignKey(Test, on_delete=models.CASCADE, related_name="submissions", db_column="test_id")
    student = models.ForeignKey(
        "academics.StudentProfile",
        on_delete=models.CASCADE,
        related_name="test_submissions",
        db_column="student_id",
    )
    marks_obtained = models.FloatField(null=True, blank=True)
    answers_json = models.TextField(null=True, blank=True)
    submitted_at = models.DateTimeField(null=True, blank=True)

    class Meta:
        db_table = "test_submissions"
        constraints = [
            models.UniqueConstraint(fields=["test", "student"], name="uq_test_submission_test_student"),
        ]
        indexes = [
            models.Index(fields=["test"], name="idx_test_submissions_test"),
        ]


class ExamRoomConfig(models.Model):
    """Exam hall bench & seating capacity configuration for a room."""

    room = models.OneToOneField(
        "core.Room",
        on_delete=models.CASCADE,
        primary_key=True,
        related_name="exam_config",
        db_column="room_id",
    )
    benches = models.IntegerField(default=15)
    seats_per_bench = models.IntegerField(default=3)
    is_available_for_exams = models.BooleanField(default=True)
    assigned_class = models.ForeignKey(
        "academics.ClassRoom",
        on_delete=models.SET_NULL,
        null=True,
        blank=True,
        related_name="exam_room_configs",
        db_column="assigned_class_id",
    )
    assigned_section = models.ForeignKey(
        "academics.Section",
        on_delete=models.SET_NULL,
        null=True,
        blank=True,
        related_name="exam_room_configs",
        db_column="assigned_section_id",
    )
    updated_at = models.DateTimeField(auto_now=True)

    class Meta:
        db_table = "exam_room_configs"


class PuExam(TimestampedModel):
    """PU-level managed examination workflow."""

    class PuLevel(models.TextChoices):
        FIRST = "1 PU", "1 PU"
        SECOND = "2 PU", "2 PU"

    class Layout(models.TextChoices):
        ZIGZAG = "ZIGZAG", "Zigzag"
        USHAPE = "USHAPE", "U-Shape"

    class Status(models.TextChoices):
        DRAFT = "DRAFT", "Draft"
        ROOMS_SELECTED = "ROOMS_SELECTED", "Rooms Selected"
        STUDENTS_ALLOCATED = "STUDENTS_ALLOCATED", "Students Allocated"
        INVIGILATORS_ALLOCATED = "INVIGILATORS_ALLOCATED", "Invigilators Allocated"
        READY_TO_PUBLISH = "READY_TO_PUBLISH", "Ready To Publish"
        PUBLISHED = "PUBLISHED", "Published"

    branch = models.ForeignKey("core.Branch", on_delete=models.CASCADE, related_name="pu_exams", db_column="branch_id")
    academic_year = models.ForeignKey(
        "core.AcademicYear",
        on_delete=models.PROTECT,
        related_name="pu_exams",
        db_column="academic_year_id",
    )
    name = models.CharField(max_length=255)
    pu_level = models.CharField(max_length=8, choices=PuLevel.choices)
    instructions = models.TextField(null=True, blank=True)
    seating_layout = models.CharField(max_length=16, choices=Layout.choices, default=Layout.ZIGZAG)
    separate_same_class = models.BooleanField(default=True)
    status = models.CharField(max_length=24, choices=Status.choices, default=Status.DRAFT)
    created_by = models.ForeignKey(
        settings.AUTH_USER_MODEL,
        on_delete=models.SET_NULL,
        null=True,
        blank=True,
        related_name="created_pu_exams",
        db_column="created_by",
    )
    published_at = models.DateTimeField(null=True, blank=True)

    class Meta:
        db_table = "pu_exams"


class ExamBatch(StringIdModel):
    """Class/section batch participating in a PU exam."""

    exam = models.ForeignKey(PuExam, on_delete=models.CASCADE, related_name="exam_batches", db_column="exam_id")
    class_ref = models.ForeignKey("academics.ClassRoom", on_delete=models.CASCADE, related_name="pu_exam_batches", db_column="class_id")
    section = models.ForeignKey("academics.Section", on_delete=models.CASCADE, related_name="pu_exam_batches", db_column="section_id")

    class Meta:
        db_table = "exam_batches"
        constraints = [
            models.UniqueConstraint(fields=["exam", "class_ref", "section"], name="uq_exam_batch_cls_sec"),
        ]
        indexes = [
            models.Index(fields=["exam"], name="idx_exam_batches_exam"),
        ]


class ExamSession(TimestampedModel):
    """Scheduled subject session within a PU exam."""

    exam = models.ForeignKey(PuExam, on_delete=models.CASCADE, related_name="sessions", db_column="exam_id")
    subject = models.ForeignKey("academics.Subject", on_delete=models.CASCADE, related_name="pu_exam_sessions", db_column="subject_id")
    exam_date = models.DateField()
    start_time = models.CharField(max_length=16)
    end_time = models.CharField(max_length=16)
    reporting_time = models.CharField(max_length=16, null=True, blank=True)

    class Meta:
        db_table = "exam_sessions"
        indexes = [
            models.Index(fields=["exam"], name="idx_exam_sessions_exam"),
        ]


class ExamRoomAllocation(TimestampedModel):
    """Exam hall allocated to an exam session."""

    exam_session = models.ForeignKey(
        ExamSession,
        on_delete=models.CASCADE,
        related_name="room_allocations",
        db_column="exam_session_id",
    )
    room = models.ForeignKey("core.Room", on_delete=models.CASCADE, related_name="exam_room_allocations", db_column="room_id")
    is_priority_room = models.BooleanField(default=False)
    priority_class = models.ForeignKey(
        "academics.ClassRoom",
        on_delete=models.SET_NULL,
        null=True,
        blank=True,
        related_name="priority_exam_rooms",
        db_column="priority_class_id",
    )
    priority_section = models.ForeignKey(
        "academics.Section",
        on_delete=models.SET_NULL,
        null=True,
        blank=True,
        related_name="priority_exam_rooms",
        db_column="priority_section_id",
    )

    class Meta:
        db_table = "exam_room_allocations"
        constraints = [
            models.UniqueConstraint(fields=["exam_session", "room"], name="uq_exam_room_alloc_session_room"),
        ]
        indexes = [
            models.Index(fields=["exam_session"], name="idx_exam_room_alloc_session"),
        ]


class ExamStudentAllocation(TimestampedModel):
    """Bench & seat allocation plus exam attendance for a student in an exam session."""

    class AttendanceStatus(models.TextChoices):
        PENDING = "PENDING", "Pending"
        PRESENT = "PRESENT", "Present"
        ABSENT = "ABSENT", "Absent"

    exam_session = models.ForeignKey(
        ExamSession,
        on_delete=models.CASCADE,
        related_name="student_allocations",
        db_column="exam_session_id",
    )
    student = models.ForeignKey(
        "academics.StudentProfile",
        on_delete=models.CASCADE,
        related_name="exam_allocations",
        db_column="student_id",
    )
    room = models.ForeignKey("core.Room", on_delete=models.CASCADE, related_name="exam_student_allocations", db_column="room_id")
    class_ref = models.ForeignKey("academics.ClassRoom", on_delete=models.CASCADE, related_name="exam_student_allocations", db_column="class_id")
    section = models.ForeignKey("academics.Section", on_delete=models.CASCADE, related_name="exam_student_allocations", db_column="section_id")
    bench_number = models.IntegerField()
    seat_number = models.IntegerField()
    row_number = models.IntegerField(null=True, blank=True)
    attendance_status = models.CharField(
        max_length=16,
        choices=AttendanceStatus.choices,
        default=AttendanceStatus.PENDING,
    )
    marked_by = models.ForeignKey(
        "academics.TeacherProfile",
        on_delete=models.SET_NULL,
        null=True,
        blank=True,
        related_name="marked_exam_students",
        db_column="marked_by",
    )
    marked_at = models.DateTimeField(null=True, blank=True)
    updated_at = models.DateTimeField(auto_now=True)

    class Meta:
        db_table = "exam_student_allocations"
        constraints = [
            models.UniqueConstraint(fields=["exam_session", "student"], name="uq_exam_student_alloc_student"),
            models.UniqueConstraint(fields=["exam_session", "room", "seat_number"], name="uq_exam_student_alloc_seat"),
        ]
        indexes = [
            models.Index(fields=["exam_session"], name="idx_exam_stud_alloc_session"),
            models.Index(fields=["student"], name="idx_exam_stud_alloc_student"),
            models.Index(fields=["exam_session", "attendance_status"], name="idx_exam_stud_alloc_att"),
        ]


class ExamInvigilatorRequest(StringIdModel):
    """HOD fulfillment request for exam room invigilators."""

    class Status(models.TextChoices):
        PENDING = "PENDING", "Pending"
        PARTIAL = "PARTIAL", "Partial"
        FULFILLED = "FULFILLED", "Fulfilled"

    exam_session = models.ForeignKey(
        ExamSession,
        on_delete=models.CASCADE,
        related_name="invigilator_requests",
        db_column="exam_session_id",
    )
    department = models.ForeignKey(
        "core.Department",
        on_delete=models.CASCADE,
        related_name="invigilator_requests",
        db_column="department_id",
    )
    required_count = models.IntegerField()
    status = models.CharField(max_length=16, choices=Status.choices, default=Status.PENDING)
    requested_by = models.ForeignKey(
        settings.AUTH_USER_MODEL,
        on_delete=models.SET_NULL,
        null=True,
        blank=True,
        related_name="invigilator_requests",
        db_column="requested_by",
    )
    requested_at = models.DateTimeField(default=timezone.now)

    class Meta:
        db_table = "exam_invigilator_requests"


class ExamInvigilatorAssignment(StringIdModel):
    """Room invigilator duty assignment with QR verification token."""

    class AssignedVia(models.TextChoices):
        AUTO = "AUTO", "Auto"
        MANUAL = "MANUAL", "Manual"
        HOD = "HOD", "HOD"

    exam_session = models.ForeignKey(
        ExamSession,
        on_delete=models.CASCADE,
        related_name="invigilator_assignments",
        db_column="exam_session_id",
    )
    room = models.ForeignKey("core.Room", on_delete=models.CASCADE, related_name="invigilator_assignments", db_column="room_id")
    teacher = models.ForeignKey(
        "academics.TeacherProfile",
        on_delete=models.CASCADE,
        related_name="invigilation_assignments",
        db_column="teacher_id",
    )
    assigned_via = models.CharField(max_length=16, choices=AssignedVia.choices, default=AssignedVia.MANUAL)
    request = models.ForeignKey(
        ExamInvigilatorRequest,
        on_delete=models.SET_NULL,
        null=True,
        blank=True,
        related_name="assignments",
        db_column="request_id",
    )
    qr_token = models.CharField(max_length=64, null=True, blank=True)
    qr_token_generated_at = models.DateTimeField(null=True, blank=True)
    duty_attendance_status = models.CharField(max_length=16, default="PENDING")
    duty_marked_by = models.ForeignKey(
        settings.AUTH_USER_MODEL,
        on_delete=models.SET_NULL,
        null=True,
        blank=True,
        related_name="marked_invigilator_duties",
        db_column="duty_marked_by",
    )
    duty_marked_at = models.DateTimeField(null=True, blank=True)
    assigned_at = models.DateTimeField(default=timezone.now)

    class Meta:
        db_table = "exam_invigilator_assignments"
        constraints = [
            models.UniqueConstraint(fields=["exam_session", "room"], name="uq_invigilator_session_room"),
            models.UniqueConstraint(
                fields=["qr_token"],
                condition=Q(qr_token__isnull=False),
                name="uq_invigilator_qr_token",
            ),
        ]
        indexes = [
            models.Index(fields=["exam_session"], name="idx_invigilator_assign_session"),
            models.Index(fields=["teacher"], name="idx_invigilator_assign_teacher"),
        ]


class ExamInvigilatorRequestSelection(StringIdModel):
    """Teachers nominated by an HOD for an invigilation request."""

    request = models.ForeignKey(
        ExamInvigilatorRequest,
        on_delete=models.CASCADE,
        related_name="selections",
        db_column="request_id",
    )
    teacher = models.ForeignKey(
        "academics.TeacherProfile",
        on_delete=models.CASCADE,
        related_name="invigilator_selections",
        db_column="teacher_id",
    )
    selected_by = models.ForeignKey(
        settings.AUTH_USER_MODEL,
        on_delete=models.SET_NULL,
        null=True,
        blank=True,
        related_name="invigilator_selections",
        db_column="selected_by",
    )
    selected_at = models.DateTimeField(default=timezone.now)

    class Meta:
        db_table = "exam_invigilator_request_selections"
        constraints = [
            models.UniqueConstraint(fields=["request", "teacher"], name="uq_invig_req_sel_req_teacher"),
        ]
        indexes = [
            models.Index(fields=["request"], name="idx_invig_req_selections_req"),
        ]


class PaperStudioDoc(models.Model):
    """Paper Studio document store (composite kind/id matching ps_docs JSONB store)."""

    composite_key = models.CharField(max_length=192, primary_key=True)
    kind = models.CharField(max_length=64, db_index=True)
    doc_id = models.CharField(max_length=128)
    data = models.JSONField(default=dict)
    updated_at = models.DateTimeField(auto_now=True)
    updated_by = models.CharField(max_length=128, null=True, blank=True)

    class Meta:
        db_table = "ps_docs"
        constraints = [
            models.UniqueConstraint(fields=["kind", "doc_id"], name="uq_ps_docs_kind_id"),
        ]
