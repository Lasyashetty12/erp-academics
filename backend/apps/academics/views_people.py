"""Staff, Teacher, and Student directory/profile/marks endpoints (/api/staff/*, /api/teachers/*, /api/students/*)."""
from __future__ import annotations

import secrets

from django.db import transaction
from django.db.models import Count, OuterRef, Q, Subquery, Sum
from drf_spectacular.utils import extend_schema
from rest_framework import serializers, status
from rest_framework.parsers import MultiPartParser, FormParser, JSONParser
from rest_framework.permissions import IsAuthenticated
from rest_framework.response import Response
from rest_framework.views import APIView

from apps.academics.models import (
    Batch,
    ClassRoom,
    LectureSession,
    NonTeachingProfile,
    Section,
    StaffAttendance,
    StudentDocument,
    StudentProfile,
    Subject,
    SubstitutionAssignment,
    TeacherAbsence,
    TeacherAssignment,
    TeacherProfile,
    TimetableEntry,
)
from apps.academics.utils import DAY_ORDER, day_of_week_for_date, resolve_hod_department_id, today_iso
from apps.accounts.models import User
from apps.common.audit import log_audit
from apps.common.permissions import IsAdminOrPrincipal, IsManagement, IsTeachingStaff, make_role_permission
from apps.common.storage import PhotoError, save_uploaded_media, save_uploaded_photo
from apps.core.models import AcademicYear, Branch, Department
from apps.exams.models import EvaluatedPaper, Exam, ExamSubject, StudentMark

STAFF_CATEGORIES = ["Floor In Charge", "Cleaning", "Bus", "Warden", "Mess"]
CATEGORY_TO_ROLE = {
    "Floor In Charge": "FLOOR_ATTENDER",
    "Warden": "WARDEN",
    "Cleaning": "NON_TEACHING_STAFF",
    "Bus": "NON_TEACHING_STAFF",
    "Mess": "NON_TEACHING_STAFF",
}
NON_TEACHING_ROLES = ("NON_TEACHING_STAFF", "FLOOR_ATTENDER", "WARDEN", "HEAD_WARDEN", "GATE_STAFF")

HOD_DESIGNATION = "Professor & HOD"
TEACHER_DESIGNATIONS = [HOD_DESIGNATION, "Senior Faculty", "Faculty", "Lab Faculty"]
REQUIRED_DEPARTMENTS = [
    ("Physics Department", "PHY"),
    ("Chemistry Department", "CHEM"),
    ("Mathematics Department", "MATH"),
    ("Biology Department", "BIO"),
    ("Computer Science Department", "CS"),
    ("Electronics Department", "ELEC"),
    ("Kannada Department", "KAN"),
    ("Sanskrit Department", "SANS"),
    ("Hindi Department", "HIN"),
    ("English Department", "ENG"),
]

STUDENT_DOC_TYPES = [
    "AADHAR",
    "STUDY_CERTIFICATE",
    "SSLC_MARKS_CARD",
    "TC",
    "CASTE_INCOME_CERTIFICATE",
    "EWS",
    "PWD",
]
COMPETITIVE_EXAM_TYPES = ("NEET Test", "JEE Test", "KCET Test")


# ---------------------------------------------------------------------------
# Non-Teaching Staff (/api/staff/*)
# ---------------------------------------------------------------------------


def _free_username(base: str) -> str:
    """``base``, or ``base2``, ``base3``... when that login already exists."""
    base = base.strip().lower()[:100]
    candidate, n = base, 1
    while User.objects.filter(username=candidate).exists():
        n += 1
        candidate = f"{base}{n}"
    return candidate


def _department_has_hod(dept: Department) -> bool:
    return bool(dept.hod_user_id) or TeacherProfile.objects.filter(department_id=dept.id, is_hod=True).exists()


def _department_for_new_staff(request, department_id: str) -> tuple[Department | None, Response | None]:
    """Lock the department a person is being added to, and check this user may add people there."""
    dept = Department.objects.select_for_update().filter(id=department_id).first()
    if not dept:
        return None, Response({"error": "Department not found."}, status=status.HTTP_400_BAD_REQUEST)
    role = request.user.role
    if (role != "ADMIN" and dept.branch_id != request.user.branch_id) or (
        role == "HOD" and resolve_hod_department_id(request.user) != dept.id
    ):
        return None, Response(
            {"error": "You can add staff only to your own department."}, status=status.HTTP_403_FORBIDDEN
        )
    return dept, None


def _hod_needed() -> Response:
    return Response(
        {"error": "Add the HOD of this department first, then add its staff."}, status=status.HTTP_409_CONFLICT
    )


class StaffCategoriesView(APIView):
    permission_classes = (IsAuthenticated,)

    @extend_schema(responses={"200": serializers.DictField()}, tags=["staff"])
    def get(self, request):
        return Response({"categories": STAFF_CATEGORIES})


class StaffListCreateView(APIView):
    def get_permissions(self):
        if self.request.method == "POST":
            return [IsAuthenticated(), IsAdminOrPrincipal()]
        return [IsAuthenticated()]

    @extend_schema(responses={"200": serializers.DictField()}, tags=["staff"])
    def get(self, request):
        branch_id = request.query_params.get("branch_id") or request.user.branch_id
        role_filter = request.query_params.get("role")
        category_filter = request.query_params.get("category")
        search = request.query_params.get("search")
        today = today_iso()

        today_att = StaffAttendance.objects.filter(user_id=OuterRef("id"), date=today).values("status")[:1]
        qs = (
            User.objects.select_related("branch", "non_teaching_profile__department")
            .filter(branch_id=branch_id, role__in=[role_filter] if role_filter else NON_TEACHING_ROLES)
            .annotate(att_status=Subquery(today_att))
            .order_by("role", "name")
        )
        if category_filter:
            qs = qs.filter(staff_category=category_filter)
        if search:
            qs = qs.filter(
                Q(name__icontains=search)
                | Q(username__icontains=search)
                | Q(email__icontains=search)
                | Q(phone__icontains=search)
            )

        hod_dept_id = resolve_hod_department_id(request.user)
        if hod_dept_id:
            qs = qs.filter(non_teaching_profile__department_id=hod_dept_id)

        def department_of(u: User) -> Department | None:
            profile = getattr(u, "non_teaching_profile", None)
            return profile.department if profile else None

        staff_members = [
            {
                "id": u.id,
                "department_id": dept.id if (dept := department_of(u)) else None,
                "department_name": dept.name if dept else None,
                "branch_id": u.branch_id,
                "role": u.role,
                "staff_category": u.staff_category,
                "username": u.username,
                "email": u.email,
                "name": u.name,
                "phone": u.phone,
                "avatar_url": u.avatar_url,
                "is_active": 1 if u.is_active else 0,
                "created_at": u.created_at,
                "branch_name": u.branch.name if u.branch else None,
                "branch_code": u.branch.code if u.branch else None,
                "branch_city": u.branch.city if u.branch else None,
                "attendance_status": u.att_status or "PRESENT",
            }
            for u in qs
        ]
        return Response({"staffMembers": staff_members})

    @extend_schema(responses={"201": serializers.DictField()}, tags=["staff"])
    def post(self, request):
        data = request.data or {}
        name = (data.get("name") or "").strip()
        username = (data.get("username") or "").strip()
        email = (data.get("email") or "").strip() or None
        phone = data.get("phone") or ""
        staff_category = data.get("staff_category") or None
        role = data.get("role") or None
        password = data.get("password")

        if not name or (not role and not staff_category):
            return Response({"error": "Name and a role/department are required."}, status=status.HTTP_400_BAD_REQUEST)
        if staff_category and staff_category not in STAFF_CATEGORIES:
            return Response(
                {"error": f"Invalid department. Allowed: {', '.join(STAFF_CATEGORIES)}"},
                status=status.HTTP_400_BAD_REQUEST,
            )
        if not role and staff_category:
            role = CATEGORY_TO_ROLE[staff_category]
        if role not in NON_TEACHING_ROLES:
            return Response(
                {"error": f"Invalid non-teaching role. Allowed: {', '.join(NON_TEACHING_ROLES)}"},
                status=status.HTTP_400_BAD_REQUEST,
            )

        if username and User.objects.filter(username=username.lower()).exists():
            return Response({"error": "This username is already taken."}, status=status.HTTP_409_CONFLICT)
        final_username = username or _free_username(email.split("@")[0] if email else name.replace(" ", "."))
        generated_pw = not (password and str(password).strip())
        raw_pw = secrets.token_urlsafe(9) if generated_pw else str(password).strip()
        with transaction.atomic():
            dept = None
            if data.get("department_id"):
                dept, refused = _department_for_new_staff(request, data["department_id"])
                if refused:
                    return refused
                if not _department_has_hod(dept):
                    return _hod_needed()
            branch_id = dept.branch_id if dept else data.get("branch_id") or request.user.branch_id
            user = User.objects.create_user(
                username=final_username,
                password=raw_pw,
                branch_id=branch_id or _default_branch_id(),
                role=role,
                staff_category=staff_category,
                email=email,
                name=name,
                phone=phone,
                is_active=True,
            )
            if dept:
                NonTeachingProfile.objects.create(user=user, department=dept)
        log_audit(request, "STAFF_REGISTERED", "users", user.id, {"name": name, "role": role, "staff_category": staff_category, "email": email})
        return Response(
            {
                "success": True,
                "message": f"{staff_category or role.replace('_', ' ')} staff account created successfully.",
                "staffId": user.id,
                "username": user.username,
                "temporaryPassword": raw_pw if generated_pw else None,
            },
            status=status.HTTP_201_CREATED,
        )


class StaffDetailView(APIView):
    def get_permissions(self):
        if self.request.method == "PUT":
            return [IsAuthenticated(), IsAdminOrPrincipal()]
        return [IsAuthenticated()]

    @extend_schema(responses={"200": serializers.DictField()}, tags=["staff"])
    def get(self, request, staff_id: str):
        u = User.objects.select_related("branch").filter(id=staff_id).first()
        if not u:
            return Response({"error": "Staff member not found."}, status=status.HTTP_404_NOT_FOUND)
        return Response(
            {
                "staff": {
                    "id": u.id,
                    "branch_id": u.branch_id,
                    "role": u.role,
                    "staff_category": u.staff_category,
                    "username": u.username,
                    "email": u.email,
                    "name": u.name,
                    "phone": u.phone,
                    "avatar_url": u.avatar_url,
                    "is_active": 1 if u.is_active else 0,
                    "created_at": u.created_at,
                    "branch_name": u.branch.name if u.branch else None,
                    "branch_code": u.branch.code if u.branch else None,
                    "branch_city": u.branch.city if u.branch else None,
                }
            }
        )

    @extend_schema(responses={"200": serializers.DictField()}, tags=["staff"])
    def put(self, request, staff_id: str):
        u = User.objects.filter(id=staff_id).first()
        if not u:
            return Response({"error": "Staff member not found."}, status=status.HTTP_404_NOT_FOUND)
        data = request.data or {}
        cat = data.get("staff_category")
        if cat and cat not in STAFF_CATEGORIES:
            return Response(
                {"error": f"Invalid department. Allowed: {', '.join(STAFF_CATEGORIES)}"},
                status=status.HTTP_400_BAD_REQUEST,
            )
        for field in ("name", "phone", "role", "staff_category"):
            if data.get(field) is not None:
                setattr(u, field, data[field])
        if "is_active" in data:
            u.is_active = bool(data["is_active"])
        u.save()
        log_audit(request, "STAFF_UPDATED", "users", staff_id, {"name": u.name, "role": u.role, "staff_category": u.staff_category})
        return Response({"success": True, "message": "Staff profile updated successfully."})


class StaffAttendanceMarkView(APIView):
    permission_classes = (IsAuthenticated, IsManagement)

    @extend_schema(responses={"200": serializers.DictField()}, tags=["staff"])
    def post(self, request, staff_id: str):
        data = request.data or {}
        att_status = data.get("status")
        if att_status not in ("PRESENT", "ABSENT"):
            return Response({"error": "status must be PRESENT or ABSENT."}, status=status.HTTP_400_BAD_REQUEST)
        target_date = data.get("date") or today_iso()
        StaffAttendance.objects.update_or_create(
            user_id=staff_id,
            date=target_date,
            defaults={"status": att_status, "marked_by": request.user},
        )
        log_audit(request, "STAFF_ATTENDANCE_MARKED", "staff_attendance", staff_id, {"status": att_status, "date": target_date})
        return Response({"success": True, "message": f"Marked {att_status.lower()} for {target_date}."})


# ---------------------------------------------------------------------------
# Teachers (/api/teachers/*)
# ---------------------------------------------------------------------------


def _default_branch_id():
    """First branch, used when the logged-in admin has no branch of their own."""
    return Branch.objects.order_by("created_at").values_list("id", flat=True).first()


def _ensure_required_departments(branch_id: str) -> None:
    if not Branch.objects.filter(id=branch_id).exists():
        return
    existing_codes = set(Department.objects.filter(branch_id=branch_id).values_list("code", flat=True))
    to_create = [
        Department(id=f"dept-{code.lower()}-{branch_id}", branch_id=branch_id, name=name, code=code)
        for name, code in REQUIRED_DEPARTMENTS
        if code not in existing_codes
    ]
    if to_create:
        Department.objects.bulk_create(to_create, ignore_conflicts=True)


def _serialize_teacher_profile(tp: TeacherProfile) -> dict:
    u = tp.user
    return {
        "id": tp.id,
        "user_id": tp.user_id,
        "employee_id": tp.employee_id,
        "photo_url": tp.photo_url,
        "date_of_birth": tp.date_of_birth,
        "phone": tp.phone or u.phone,
        "email": tp.email or u.email,
        "address": tp.address,
        "department_id": tp.department_id,
        "designation": tp.designation,
        "joining_date": tp.joining_date,
        "qualification": tp.qualification,
        "specialization": tp.specialization,
        "experience_years": tp.experience_years,
        "is_hod": 1 if tp.is_hod else 0,
        "name": u.name,
        "username": u.username,
        "user_email": u.email,
        "user_phone": u.phone,
        "avatar_url": u.avatar_url,
        "is_active": 1 if u.is_active else 0,
        "department_name": tp.department.name if tp.department else None,
        "department_code": tp.department.code if tp.department else None,
        "branch_name": u.branch.name if u.branch else None,
        "branch_code": u.branch.code if u.branch else None,
        "branch_city": u.branch.city if u.branch else None,
    }


def _serialize_teacher_assignments(teacher_id: str) -> list[dict]:
    rows = TeacherAssignment.objects.select_related(
        "department", "subject", "class_ref", "section", "batch"
    ).filter(teacher_id=teacher_id)
    return [
        {
            "id": a.id,
            "teacher_id": a.teacher_id,
            "department_id": a.department_id,
            "subject_id": a.subject_id,
            "class_id": a.class_ref_id,
            "section_id": a.section_id,
            "batch_id": a.batch_id,
            "academic_year_id": a.academic_year_id,
            "is_class_teacher": 1 if a.is_class_teacher else 0,
            "department_name": a.department.name,
            "subject_name": a.subject.name,
            "subject_code": a.subject.code,
            "class_name": a.class_ref.name,
            "section_name": a.section.name,
            "batch_name": a.batch.name,
        }
        for a in rows
    ]


class TeacherDepartmentsView(APIView):
    permission_classes = (IsAuthenticated,)

    @extend_schema(responses={"200": serializers.DictField()}, tags=["teachers"])
    def get(self, request):
        branch_id = request.query_params.get("branch_id") or request.user.branch_id
        _ensure_required_departments(branch_id)
        hod_dept_id = resolve_hod_department_id(request.user)
        if hod_dept_id:
            qs = Department.objects.filter(id=hod_dept_id)
        else:
            qs = Department.objects.filter(Q(branch_id=branch_id) | Q(branch__isnull=True)).order_by("name")
        qs = qs.select_related("hod_user")
        return Response(
            {
                "departments": [
                    {
                        "id": d.id,
                        "branch_id": d.branch_id,
                        "name": d.name,
                        "code": d.code,
                        "hod_user_id": d.hod_user_id,
                        "hod_name": d.hod_user.name if d.hod_user else None,
                    }
                    for d in qs
                ]
            }
        )


class TeacherDesignationsView(APIView):
    permission_classes = (IsAuthenticated,)

    @extend_schema(responses={"200": serializers.DictField()}, tags=["teachers"])
    def get(self, request):
        return Response({"designations": TEACHER_DESIGNATIONS})


class TeacherMetadataOptionsView(APIView):
    permission_classes = (IsAuthenticated,)

    @extend_schema(responses={"200": serializers.DictField()}, tags=["teachers"])
    def get(self, request):
        branch_id = request.query_params.get("branch_id") or request.user.branch_id
        return Response(
            {
                "departments": list(Department.objects.filter(Q(branch_id=branch_id) | Q(branch__isnull=True)).order_by("name").values()),
                "classes": list(ClassRoom.objects.filter(branch_id=branch_id).order_by("name").values()),
                "sections": list(Section.objects.filter(class_ref__branch_id=branch_id).order_by("name").values("id", "class_ref_id", "name")),
                "batches": list(Batch.objects.filter(branch_id=branch_id).order_by("name").values()),
                "subjects": list(Subject.objects.filter(department__branch_id=branch_id).order_by("name").values()),
            }
        )


class TeacherMeProfileView(APIView):
    permission_classes = (IsAuthenticated,)

    @extend_schema(responses={"200": serializers.DictField()}, tags=["teachers"])
    def get(self, request):
        tp = TeacherProfile.objects.select_related("user__branch", "department").filter(user_id=request.user.id).first()
        if not tp:
            return Response({"error": "Teacher profile not found."}, status=status.HTTP_404_NOT_FOUND)
        return Response({"profile": _serialize_teacher_profile(tp), "assignments": _serialize_teacher_assignments(tp.id)})


class TeacherMeTimetableView(APIView):
    permission_classes = (IsAuthenticated,)

    @extend_schema(responses={"200": serializers.DictField()}, tags=["teachers"])
    def get(self, request):
        own_tp = TeacherProfile.objects.filter(user_id=request.user.id).first()
        target_teacher_id = request.query_params.get("teacher_id") or (own_tp.id if own_tp else None)
        if not target_teacher_id and request.user.role not in ("ADMIN", "HOD", "PRINCIPAL"):
            return Response({"error": "No teacher profile linked to this account."}, status=status.HTTP_400_BAD_REQUEST)

        today_str = today_iso()
        current_day = day_of_week_for_date(today_str)

        entries = list(
            TimetableEntry.objects.select_related(
                "subject", "class_ref", "section", "batch", "room", "teacher__user"
            ).filter(teacher_id=target_teacher_id)
        )
        entries.sort(key=lambda e: (DAY_ORDER.get(e.day_of_week, 9), e.period_number))
        weekly = [
            {
                "id": e.id,
                "branch_id": e.branch_id,
                "day_of_week": e.day_of_week,
                "period_number": e.period_number,
                "start_time": e.start_time,
                "end_time": e.end_time,
                "subject_id": e.subject_id,
                "class_id": e.class_ref_id,
                "section_id": e.section_id,
                "batch_id": e.batch_id,
                "room_id": e.room_id,
                "teacher_id": e.teacher_id,
                "subject_name": e.subject.name,
                "subject_code": e.subject.code,
                "class_name": e.class_ref.name,
                "section_name": e.section.name,
                "batch_name": e.batch.name,
                "room_number": e.room.room_number,
                "floor": e.room.floor,
                "employee_id": e.teacher.employee_id,
                "teacher_name": e.teacher.user.name,
            }
            for e in entries
        ]
        today_tt = [item for item in weekly if item["day_of_week"] == current_day]

        sub_qs = SubstitutionAssignment.objects.select_related(
            "timetable_entry__subject",
            "timetable_entry__class_ref",
            "timetable_entry__section",
            "timetable_entry__batch",
            "timetable_entry__room",
            "original_teacher__user",
            "assigned_by",
        ).filter(substitute_teacher_id=target_teacher_id, date=today_str)
        substitution_duties = [
            {
                "id": sa.id,
                "timetable_entry_id": sa.timetable_entry_id,
                "date": sa.date,
                "status": sa.status,
                "remarks": sa.remarks,
                "period_number": sa.timetable_entry.period_number,
                "start_time": sa.timetable_entry.start_time,
                "end_time": sa.timetable_entry.end_time,
                "subject_name": sa.timetable_entry.subject.name,
                "class_name": sa.timetable_entry.class_ref.name,
                "section_name": sa.timetable_entry.section.name,
                "batch_name": sa.timetable_entry.batch.name,
                "room_number": sa.timetable_entry.room.room_number,
                "floor": sa.timetable_entry.room.floor,
                "original_teacher_name": sa.original_teacher.user.name,
                "assigned_by_name": sa.assigned_by.name,
            }
            for sa in sub_qs
        ]

        pending_qs = LectureSession.objects.select_related("subject", "class_ref", "section", "room").filter(
            Q(teacher_id=target_teacher_id) | Q(substitute_teacher_id=target_teacher_id),
            date=today_str,
            finalization_status=LectureSession.FinalizationStatus.PENDING,
        )
        pending_lectures = [
            {
                "id": ls.id,
                "date": ls.date,
                "scheduled_start": ls.scheduled_start,
                "scheduled_end": ls.scheduled_end,
                "subject_name": ls.subject.name,
                "class_name": ls.class_ref.name,
                "section_name": ls.section.name,
                "room_number": ls.room.room_number,
            }
            for ls in pending_qs
        ]

        upcoming_qs = ExamSubject.objects.select_related("exam", "subject", "class_ref").order_by("exam__start_date")[:5]
        upcoming_tests = [
            {
                "id": es.id,
                "exam_id": es.exam_id,
                "exam_name": es.exam.name,
                "exam_type": es.exam.exam_type,
                "start_date": es.exam.start_date,
                "subject_name": es.subject.name,
                "class_name": es.class_ref.name,
            }
            for es in upcoming_qs
        ]

        return Response(
            {
                "currentDay": current_day,
                "todayDate": today_str,
                "todayTimetable": today_tt,
                "weeklyTimetable": weekly,
                "substitutionDuties": substitution_duties,
                "pendingAttendanceLectures": pending_lectures,
                "upcomingTests": upcoming_tests,
            }
        )


class AcknowledgeSubstitutionView(APIView):
    permission_classes = (IsAuthenticated, IsTeachingStaff)

    @extend_schema(responses={"200": serializers.DictField()}, tags=["teachers"])
    def post(self, request, sub_id: str):
        from django.utils import timezone

        duty = SubstitutionAssignment.objects.filter(id=sub_id).first()
        if not duty:
            return Response({"error": "Substitution duty record not found."}, status=status.HTTP_404_NOT_FOUND)
        duty.status = SubstitutionAssignment.Status.ACKNOWLEDGED
        duty.acknowledged_at = timezone.now()
        duty.save(update_fields=["status", "acknowledged_at"])
        log_audit(request, "SUBSTITUTION_ACKNOWLEDGED", "substitution_assignments", sub_id, {"dutyId": sub_id, "substituteId": duty.substitute_teacher_id})
        return Response({"success": True, "message": "Substitution duty acknowledged successfully."})


class TeacherListCreateView(APIView):
    def get_permissions(self):
        if self.request.method == "POST":
            return [IsAuthenticated(), IsManagement()]
        return [IsAuthenticated()]

    @extend_schema(responses={"200": serializers.DictField()}, tags=["teachers"])
    def get(self, request):
        branch_id = request.query_params.get("branch_id") or request.user.branch_id
        search = request.query_params.get("search")
        hod_dept_id = resolve_hod_department_id(request.user)
        department_id = hod_dept_id or request.query_params.get("department_id")
        today = today_iso()

        qs = (
            TeacherProfile.objects.select_related("user__branch", "department")
            .filter(user__branch_id=branch_id)
            .annotate(
                assignment_count=Count("assignments", distinct=True),
                period_count=Count("timetable_entries", distinct=True),
            )
            .order_by("user__name")
        )
        if department_id:
            qs = qs.filter(department_id=department_id)
        if search:
            qs = qs.filter(
                Q(user__name__icontains=search)
                | Q(employee_id__icontains=search)
                | Q(qualification__icontains=search)
            )
        absent_ids = set(TeacherAbsence.objects.filter(date=today, status="RECORDED").values_list("teacher_id", flat=True))
        teachers = []
        for tp in qs:
            item = _serialize_teacher_profile(tp)
            item["assignment_count"] = tp.assignment_count
            item["period_count"] = tp.period_count
            item["is_absent_today"] = tp.id in absent_ids
            teachers.append(item)
        return Response({"teachers": teachers})

    @extend_schema(responses={"201": serializers.DictField()}, tags=["teachers"])
    def post(self, request):
        data = request.data or {}
        name = (data.get("name") or "").strip()
        employee_id = (data.get("employee_id") or "").strip()
        department_id = data.get("department_id")
        as_hod = data.get("is_hod") in (True, 1, "true", "1")
        designation = HOD_DESIGNATION if as_hod else data.get("designation") or "Faculty"
        if as_hod and request.user.role not in ("ADMIN", "PRINCIPAL"):
            return Response({"error": "Only the admin or principal can add an HOD."}, status=status.HTTP_403_FORBIDDEN)
        if not name or not employee_id or not department_id:
            return Response(
                {"error": "Name, employee ID, and department are required."},
                status=status.HTTP_400_BAD_REQUEST,
            )
        if designation not in TEACHER_DESIGNATIONS:
            return Response(
                {"error": f"Invalid designation. Allowed: {', '.join(TEACHER_DESIGNATIONS)}"},
                status=status.HTTP_400_BAD_REQUEST,
            )

        email = (data.get("email") or "").strip() or None
        phone = data.get("phone") or ""
        if designation == HOD_DESIGNATION and not as_hod:
            return Response({"error": "Use 'Add HOD' to add the head of a department."}, status=status.HTTP_400_BAD_REQUEST)
        if TeacherProfile.objects.filter(employee_id=employee_id).exists():
            return Response({"error": f"Employee ID {employee_id} is already used."}, status=status.HTTP_409_CONFLICT)
        generated_pw = not (data.get("password") and str(data.get("password")).strip())
        raw_pw = secrets.token_urlsafe(9) if generated_pw else str(data.get("password")).strip()
        with transaction.atomic():
            # The row lock makes two people pressing "Add HOD" at once end with one HOD, not two.
            dept, refused = _department_for_new_staff(request, department_id)
            if refused:
                return refused
            has_hod = _department_has_hod(dept)
            if as_hod and has_hod:
                return Response({"error": "This department already has an HOD."}, status=status.HTTP_409_CONFLICT)
            if not as_hod and not has_hod:
                return _hod_needed()
            user = User.objects.create_user(
                username=_free_username(email.split("@")[0] if email else employee_id),
                password=raw_pw,
                branch_id=dept.branch_id,
                role="HOD" if as_hod else "TEACHER",
                email=email,
                name=name,
                phone=phone,
                is_active=True,
            )
            tp = TeacherProfile.objects.create(
                user=user,
                department=dept,
                employee_id=employee_id,
                designation=designation,
                qualification=data.get("qualification") or "",
                specialization=data.get("specialization") or "",
                experience_years=int(data.get("experience_years") or 0),
                is_hod=as_hod,
            )
            if as_hod:
                dept.hod_user = user
                dept.save(update_fields=["hod_user"])
        log_audit(request, "TEACHER_CREATED", "teacher_profiles", tp.id, {"name": name, "employee_id": employee_id, "department_id": department_id, "is_hod": as_hod})
        return Response(
            {
                "success": True,
                "message": "Teacher profile and account created successfully.",
                "teacherId": tp.id,
                "username": user.username,
                "temporaryPassword": raw_pw if generated_pw else None,
                "userId": user.id,
            },
            status=status.HTTP_201_CREATED,
        )


class TeacherDetailView(APIView):
    def get_permissions(self):
        if self.request.method == "PUT":
            return [IsAuthenticated(), IsManagement()]
        return [IsAuthenticated()]

    @extend_schema(responses={"200": serializers.DictField()}, tags=["teachers"])
    def get(self, request, teacher_id: str):
        tp = TeacherProfile.objects.select_related("user__branch", "department").filter(id=teacher_id).first()
        if not tp:
            return Response({"error": "Teacher not found."}, status=status.HTTP_404_NOT_FOUND)
        today_str = today_iso()
        subs_by_entry = {
            sa.timetable_entry_id: sa
            for sa in SubstitutionAssignment.objects.select_related("substitute_teacher__user").filter(date=today_str)
        }
        tt_rows = list(
            TimetableEntry.objects.select_related("subject", "class_ref", "section", "batch", "room").filter(teacher_id=teacher_id)
        )
        tt_rows.sort(key=lambda e: (DAY_ORDER.get(e.day_of_week, 9), e.period_number))
        timetable = []
        for e in tt_rows:
            sa = subs_by_entry.get(e.id)
            timetable.append(
                {
                    "id": e.id,
                    "day_of_week": e.day_of_week,
                    "period_number": e.period_number,
                    "start_time": e.start_time,
                    "end_time": e.end_time,
                    "subject_id": e.subject_id,
                    "class_id": e.class_ref_id,
                    "section_id": e.section_id,
                    "batch_id": e.batch_id,
                    "room_id": e.room_id,
                    "teacher_id": e.teacher_id,
                    "subject_name": e.subject.name,
                    "subject_code": e.subject.code,
                    "class_name": e.class_ref.name,
                    "section_name": e.section.name,
                    "batch_name": e.batch.name,
                    "room_number": e.room.room_number,
                    "floor": e.room.floor,
                    "substitution_status": sa.status if sa else None,
                    "substitution_date": sa.date if sa else None,
                    "substitute_teacher_name": sa.substitute_teacher.user.name if sa else None,
                    "substitute_employee_id": sa.substitute_teacher.employee_id if sa else None,
                }
            )
        return Response(
            {
                "profile": _serialize_teacher_profile(tp),
                "assignments": _serialize_teacher_assignments(tp.id),
                "timetable": timetable,
            }
        )

    @extend_schema(responses={"200": serializers.DictField()}, tags=["teachers"])
    def put(self, request, teacher_id: str):
        tp = TeacherProfile.objects.select_related("user").filter(id=teacher_id).first()
        if not tp:
            return Response({"error": "Teacher profile not found."}, status=status.HTTP_404_NOT_FOUND)
        data = request.data or {}
        designation = data.get("designation")
        if designation and designation not in TEACHER_DESIGNATIONS:
            return Response(
                {"error": f"Invalid designation. Allowed: {', '.join(TEACHER_DESIGNATIONS)}"},
                status=status.HTTP_400_BAD_REQUEST,
            )
        if designation == HOD_DESIGNATION and designation != tp.designation and not tp.is_hod:
            return Response({"error": "Use 'Add HOD' to add the head of a department."}, status=status.HTTP_400_BAD_REQUEST)
        with transaction.atomic():
            u = tp.user
            if data.get("name") is not None:
                u.name = data["name"]
            if data.get("phone") is not None:
                u.phone = data["phone"]
            if "is_active" in data:
                u.is_active = bool(data["is_active"])
            u.save()
            for field in ("department_id", "employee_id", "designation", "qualification", "specialization"):
                if data.get(field) is not None:
                    setattr(tp, field, data[field])
            if data.get("experience_years") is not None:
                tp.experience_years = int(data["experience_years"])
            tp.save()
        log_audit(request, "TEACHER_UPDATED", "teacher_profiles", teacher_id, {"designation": tp.designation, "qualification": tp.qualification})
        return Response({"success": True, "message": "Teacher profile updated successfully."})


class TeacherAssignView(APIView):
    permission_classes = (IsAuthenticated, IsManagement)

    @extend_schema(responses={"201": serializers.DictField()}, tags=["teachers"])
    def post(self, request, teacher_id: str):
        tp = TeacherProfile.objects.filter(id=teacher_id).first()
        if not tp:
            return Response({"error": "Teacher profile not found."}, status=status.HTTP_404_NOT_FOUND)
        data = request.data or {}
        if not data.get("subject_id") or not data.get("class_id") or not data.get("section_id") or not data.get("batch_id"):
            return Response(
                {"error": "Subject, class, section, and batch are required."},
                status=status.HTTP_400_BAD_REQUEST,
            )
        dept_id = data.get("department_id") or tp.department_id
        current_ay = AcademicYear.objects.filter(is_current=True).first()
        asg = TeacherAssignment.objects.create(
            teacher=tp,
            department_id=dept_id,
            subject_id=data["subject_id"],
            class_ref_id=data["class_id"],
            section_id=data["section_id"],
            batch_id=data["batch_id"],
            academic_year=current_ay,
            is_class_teacher=bool(data.get("is_class_teacher")),
        )
        log_audit(request, "TEACHER_ASSIGNED", "teacher_assignments", asg.id, {"teacherId": teacher_id, "subject_id": data["subject_id"], "class_id": data["class_id"]})
        return Response(
            {"success": True, "message": "Academic assignment saved successfully.", "assignmentId": asg.id},
            status=status.HTTP_201_CREATED,
        )


# ---------------------------------------------------------------------------
# Students (/api/students/*)
# ---------------------------------------------------------------------------


def _serialize_student_detail(sp: StudentProfile) -> dict:
    return {
        "id": sp.id,
        "user_id": sp.user_id,
        "branch_id": sp.branch_id,
        "register_number": sp.register_number,
        "name": sp.name,
        "photo_url": sp.photo_url,
        "date_of_birth": sp.date_of_birth,
        "gender": sp.gender,
        "phone": sp.phone,
        "email": sp.email,
        "address": sp.address,
        "parent_user_id": sp.parent_user_id,
        "parent_name": sp.parent_name,
        "parent_phone": sp.parent_phone,
        "parent_email": sp.parent_email,
        "class_id": sp.class_ref_id,
        "section_id": sp.section_id,
        "batch_id": sp.batch_id,
        "is_hostelite": 1 if sp.is_hostelite else 0,
        "hostel_room_id": sp.hostel_room_id,
        "category": sp.category,
        "sslc_result": sp.sslc_result,
        "residence_status": sp.residence_status,
        "admission_type": sp.admission_type,
        "is_active": 1 if sp.is_active else 0,
        "created_at": sp.created_at,
        "class_name": sp.class_ref.name,
        "section_name": sp.section.name,
        "batch_name": sp.batch.name,
        "branch_name": sp.branch.name,
    }


def _compute_exam_ranks(exam_id: str, student_id: str) -> dict:
    rows = list(
        StudentMark.objects.filter(exam_subject__exam_id=exam_id)
        .values("student_id", "student__class_ref_id", "student__section_id")
        .annotate(total_obtained=Sum("marks_obtained"), total_max=Sum("exam_subject__max_marks"))
    )
    if not rows:
        return {"total_obtained": 0, "total_max": 0, "percentage": 0, "overall_rank": None, "section_rank": None}

    target = next((r for r in rows if r["student_id"] == student_id), None)
    if not target:
        return {"total_obtained": 0, "total_max": 0, "percentage": 0, "overall_rank": None, "section_rank": None}

    cls_scores = sorted(
        (float(r["total_obtained"] or 0) for r in rows if r["student__class_ref_id"] == target["student__class_ref_id"]),
        reverse=True,
    )
    sec_scores = sorted(
        (float(r["total_obtained"] or 0) for r in rows if r["student__section_id"] == target["student__section_id"]),
        reverse=True,
    )
    obt = float(target["total_obtained"] or 0)
    mx = float(target["total_max"] or 0)
    return {
        "total_obtained": obt,
        "total_max": mx,
        "percentage": round((obt / mx) * 100, 2) if mx > 0 else 0,
        "overall_rank": cls_scores.index(obt) + 1 if obt in cls_scores else None,
        "section_rank": sec_scores.index(obt) + 1 if obt in sec_scores else None,
    }


def _build_marks_card_response(student_id: str, exam_id: str) -> Response:
    exam = Exam.objects.filter(id=exam_id).first()
    if not exam:
        return Response({"error": "Exam not found."}, status=status.HTTP_404_NOT_FOUND)

    marks = list(
        StudentMark.objects.select_related("exam_subject__subject")
        .filter(exam_subject__exam_id=exam_id, student_id=student_id)
        .order_by("exam_subject__subject__name")
    )
    papers = {
        ep.exam_subject_id: ep.file_url
        for ep in EvaluatedPaper.objects.filter(student_id=student_id, exam_subject__exam_id=exam_id)
    }
    subject_marks = [
        {
            "id": m.id,
            "exam_subject_id": m.exam_subject_id,
            "student_id": m.student_id,
            "marks_obtained": m.marks_obtained,
            "grade": m.grade,
            "rank_in_class": m.rank_in_class,
            "rank_in_batch": m.rank_in_batch,
            "teacher_remarks": m.teacher_remarks,
            "max_marks": m.exam_subject.max_marks,
            "passing_marks": m.exam_subject.passing_marks,
            "exam_date": m.exam_subject.exam_date,
            "subject_name": m.exam_subject.subject.name,
            "subject_code": m.exam_subject.subject.code,
            "evaluated_paper_url": papers.get(m.exam_subject_id),
        }
        for m in marks
    ]
    total_max = sum(float(m["max_marks"]) for m in subject_marks)
    total_obtained = sum(float(m["marks_obtained"]) for m in subject_marks)
    ranks = _compute_exam_ranks(exam_id, student_id)
    return Response(
        {
            "exam": {
                "id": exam.id,
                "branch_id": exam.branch_id,
                "name": exam.name,
                "exam_type": exam.exam_type,
                "academic_year": exam.academic_year,
                "start_date": exam.start_date,
                "end_date": exam.end_date,
            },
            "subjectMarks": subject_marks,
            "totalMarks": total_max,
            "totalObtained": total_obtained,
            "percentage": round((total_obtained / total_max) * 100, 2) if total_max > 0 else 0,
            "sectionRank": ranks["section_rank"],
            "overallRank": ranks["overall_rank"],
        }
    )


class StudentClassBatchOptionsView(APIView):
    permission_classes = (IsAuthenticated,)

    @extend_schema(responses={"200": serializers.DictField()}, tags=["students"])
    def get(self, request):
        branch_id = request.query_params.get("branch_id") or request.user.branch_id
        return Response(
            {
                "classes": list(ClassRoom.objects.filter(branch_id=branch_id).order_by("name").values("id", "branch_id", "name")),
                "sections": list(
                    Section.objects.filter(class_ref__branch_id=branch_id)
                    .order_by("name")
                    .values("id", "class_ref_id", "name", "default_batch_id", "room_id")
                ),
                "batches": list(Batch.objects.filter(branch_id=branch_id).order_by("name").values("id", "branch_id", "name", "code")),
            }
        )


class StudentMeProfileView(APIView):
    permission_classes = (IsAuthenticated,)

    @extend_schema(responses={"200": serializers.DictField()}, tags=["students"])
    def get(self, request):
        sp = None
        if request.user.role == "STUDENT":
            sp = StudentProfile.objects.select_related("class_ref", "section", "batch", "branch").filter(user_id=request.user.id).first()
        elif request.user.role == "PARENT":
            sp = StudentProfile.objects.select_related("class_ref", "section", "batch", "branch").filter(parent_user_id=request.user.id).first()
        if not sp:
            return Response({"error": "No student profile is linked to this account."}, status=status.HTTP_404_NOT_FOUND)
        return Response({"profile": _serialize_student_detail(sp)})


def create_student(request, data) -> Response:
    """Create a student login and profile (used by POST /students and by admitting an application)."""
    required = ("name", "register_number", "parent_name", "parent_phone", "class_id", "section_id", "batch_id")
    if not all(data.get(k) for k in required):
        return Response(
            {"error": "name, register_number, parent_name, parent_phone, class_id, section_id and batch_id are required."},
            status=status.HTTP_400_BAD_REQUEST,
        )
    if StudentProfile.objects.filter(register_number=data["register_number"]).exists():
        return Response({"error": "A student with this register number already exists."}, status=status.HTTP_409_CONFLICT)

    user_username = (data.get("username") or f"student_{data['register_number']}").lower()
    if User.objects.filter(username=user_username).exists():
        return Response({"error": "Username already exists for this student."}, status=status.HTTP_409_CONFLICT)

    branch_id = data.get("branch_id") or request.user.branch_id
    generated_pw = not (data.get("password") and str(data.get("password")).strip())
    raw_pw = secrets.token_urlsafe(9) if generated_pw else str(data.get("password")).strip()
    with transaction.atomic():
        user = User.objects.create_user(
            username=user_username,
            password=raw_pw,
            branch_id=branch_id,
            role="STUDENT",
            name=data["name"],
            email=data.get("email") or None,
            phone=data.get("phone") or None,
            avatar_url=data.get("photo_url") or None,
            is_active=True,
        )
        sp = StudentProfile.objects.create(
            user=user,
            branch_id=branch_id,
            register_number=data["register_number"],
            name=data["name"],
            photo_url=data.get("photo_url") or None,
            date_of_birth=data.get("date_of_birth") or None,
            gender=data.get("gender") or None,
            phone=data.get("phone") or None,
            email=data.get("email") or None,
            address=data.get("address") or None,
            parent_name=data["parent_name"],
            parent_phone=data["parent_phone"],
            parent_email=data.get("parent_email") or None,
            class_ref_id=data["class_id"],
            section_id=data["section_id"],
            batch_id=data["batch_id"],
            is_hostelite=bool(data.get("is_hostelite")),
            category=data.get("category") or None,
            sslc_result=data.get("sslc_result") or None,
            residence_status=data.get("residence_status") or "NON_RESIDENT",
            admission_type=data.get("admission_type") or "1ST_PU",
            is_active=True,
        )
    log_audit(request, "STUDENT_CREATED", "student_profiles", sp.id, {"name": sp.name, "register_number": sp.register_number})
    return Response({"success": True, "id": sp.id, "message": "Student created successfully.", "username": user.username, "temporaryPassword": raw_pw if generated_pw else None}, status=status.HTTP_201_CREATED)


def _teacher_section_ids(user) -> set[str]:
    """Sections a teacher teaches: their assignments plus their timetable (what the teacher screens show)."""
    ids = set(
        TeacherAssignment.objects.filter(teacher__user_id=user.id, section_id__isnull=False).values_list(
            "section_id", flat=True
        )
    )
    ids.update(TimetableEntry.objects.filter(teacher__user_id=user.id).values_list("section_id", flat=True))
    return ids


class StudentListCreateView(APIView):
    def get_permissions(self):
        if self.request.method == "POST":
            return [IsAuthenticated(), IsManagement()]
        return [IsAuthenticated()]

    @extend_schema(responses={"200": serializers.DictField()}, tags=["students"])
    def get(self, request):
        role = request.user.role
        if role in ("STUDENT", "PARENT"):
            # The roster holds every student's phone and residence; students and parents use /students/me/profile.
            return Response(
                {"error": "Students and parents cannot view the student list."},
                status=status.HTTP_403_FORBIDDEN,
            )
        branch_id = request.query_params.get("branch_id") or request.user.branch_id
        qs = (
            StudentProfile.objects.select_related(
                "class_ref", "section", "batch", "hostel_bed__room__block__hostel"
            )
            .filter(branch_id=branch_id)
            .order_by("name")
        )
        if role == "TEACHER":
            qs = qs.filter(section_id__in=_teacher_section_ids(request.user))
        for qp, field in (
            ("class_id", "class_ref_id"),
            ("section_id", "section_id"),
            ("batch_id", "batch_id"),
            ("admission_type", "admission_type"),
            ("residence_status", "residence_status"),
        ):
            val = request.query_params.get(qp)
            if val:
                qs = qs.filter(**{field: val})
        search = request.query_params.get("search")
        if search:
            qs = qs.filter(Q(register_number__icontains=search) | Q(phone__icontains=search) | Q(name__icontains=search))

        students = []
        for sp in qs:
            bed = getattr(sp, "hostel_bed", None)
            room = bed.room if bed else None
            block = room.block if room else None
            hostel = block.hostel if block else None
            students.append(
                {
                    "id": sp.id,
                    "register_number": sp.register_number,
                    "name": sp.name,
                    "phone": sp.phone,
                    "photo_url": sp.photo_url,
                    "residence_status": sp.residence_status,
                    "admission_type": sp.admission_type,
                    "is_active": 1 if sp.is_active else 0,
                    "class_id": sp.class_ref_id,
                    "section_id": sp.section_id,
                    "batch_id": sp.batch_id,
                    "class_name": sp.class_ref.name,
                    "section_name": sp.section.name,
                    "batch_name": sp.batch.name,
                    "hostel_room_number": room.room_number if room else None,
                    "hostel_bed_number": bed.bed_number if bed else None,
                    "hostel_block_name": block.name if block else None,
                    "hostel_name": hostel.name if hostel else None,
                }
            )
        return Response({"students": students, "total": len(students)})

    @extend_schema(responses={"201": serializers.DictField()}, tags=["students"])
    def post(self, request):
        return create_student(request, request.data or {})


class StudentDetailView(APIView):
    def get_permissions(self):
        if self.request.method == "PUT":
            return [IsAuthenticated(), IsTeachingStaff()]
        if self.request.method == "DELETE":
            return [IsAuthenticated(), IsAdminOrPrincipal()]
        return [IsAuthenticated()]

    @extend_schema(responses={"200": serializers.DictField()}, tags=["students"])
    def get(self, request, student_id: str):
        if request.user.role == "STUDENT":
            own = getattr(request.user, "student_profile", None)
            if not own or own.id != student_id:
                return Response({"error": "Access denied: you can only view your own profile."}, status=status.HTTP_403_FORBIDDEN)
        sp = StudentProfile.objects.select_related("class_ref", "section", "batch", "branch").filter(id=student_id).first()
        if not sp:
            return Response({"error": "Student not found."}, status=status.HTTP_404_NOT_FOUND)
        docs = [
            {
                "id": d.id,
                "student_id": d.student_id,
                "doc_type": d.doc_type,
                "file_url": d.file_url,
                "category": d.category,
                "uploaded_by": d.uploaded_by_id,
                "uploaded_at": d.uploaded_at,
            }
            for d in StudentDocument.objects.filter(student_id=student_id)
        ]
        return Response({"profile": _serialize_student_detail(sp), "documents": docs})

    @extend_schema(responses={"200": serializers.DictField()}, tags=["students"])
    def put(self, request, student_id: str):
        sp = StudentProfile.objects.select_related("user").filter(id=student_id).first()
        if not sp:
            return Response({"error": "Student not found."}, status=status.HTTP_404_NOT_FOUND)
        data = request.data or {}
        for field in (
            "name", "date_of_birth", "gender", "phone", "email", "address",
            "parent_name", "parent_phone", "parent_email", "category",
            "sslc_result", "residence_status", "admission_type", "photo_url",
        ):
            if data.get(field) is not None:
                setattr(sp, field, data[field])
        if data.get("class_id") is not None:
            sp.class_ref_id = data["class_id"]
        if data.get("section_id") is not None:
            sp.section_id = data["section_id"]
        if data.get("batch_id") is not None:
            sp.batch_id = data["batch_id"]
        if "is_hostelite" in data:
            sp.is_hostelite = bool(data["is_hostelite"])
        sp.save()
        if sp.user:
            for uf in ("name", "email", "phone"):
                if data.get(uf) is not None:
                    setattr(sp.user, uf, data[uf])
            if data.get("photo_url") is not None:
                sp.user.avatar_url = data["photo_url"]
            sp.user.save()
        log_audit(request, "STUDENT_UPDATED", "student_profiles", student_id, {"name": sp.name})
        return Response({"success": True, "message": "Student profile updated successfully."})

    @extend_schema(responses={"200": serializers.DictField()}, tags=["students"])
    def delete(self, request, student_id: str):
        updated = StudentProfile.objects.filter(id=student_id).update(is_active=False)
        if not updated:
            return Response({"error": "Student not found."}, status=status.HTTP_404_NOT_FOUND)
        log_audit(request, "STUDENT_DEACTIVATED", "student_profiles", student_id, {})
        return Response({"success": True, "message": "Student deactivated successfully."})


class PersonPhotoView(APIView):
    """Save someone's real photo. ``kind`` comes from the URL: teacher, staff, student, or me (the signed-in user)."""

    permission_classes = (IsAuthenticated,)
    parser_classes = (MultiPartParser, FormParser)

    @staticmethod
    def _find(request, kind: str, person_id: str | None):
        """(user, profile holding photo_url or None), or None when it does not exist or this user may not change it."""
        me = request.user
        if kind == "me":
            # Students' photos are used to check who leaves the hostel, so staff set those.
            return None if me.role == "STUDENT" else (me, TeacherProfile.objects.filter(user_id=me.id).first())
        if kind == "staff":
            user, profile = User.objects.filter(id=person_id, role__in=NON_TEACHING_ROLES).first(), None
        else:
            model = TeacherProfile if kind == "teacher" else StudentProfile
            profile = model.objects.select_related("user").filter(id=person_id).first()
            user = profile.user if profile else None
        if not user:
            return None
        if me.role != "ADMIN" and user.branch_id != me.branch_id:
            return None
        allowed = me.role in ("ADMIN", "PRINCIPAL")
        if kind == "teacher" and me.role == "HOD":
            allowed = profile.department_id == resolve_hod_department_id(me)
        elif kind == "student" and me.role == "HOD":
            allowed = True
        elif kind == "student" and me.role == "TEACHER":
            allowed = profile.section_id in _teacher_section_ids(me)
        return (user, profile) if allowed else None

    @extend_schema(responses={"200": serializers.DictField()}, tags=["people"])
    def post(self, request, kind: str, person_id: str | None = None):
        found = self._find(request, kind, person_id)
        if not found:
            return Response({"error": "You cannot change this person's photo."}, status=status.HTTP_403_FORBIDDEN)
        file = request.FILES.get("photo")
        if not file:
            return Response({"error": "Choose a photo to upload."}, status=status.HTTP_400_BAD_REQUEST)
        try:
            url = save_uploaded_photo("profile_photos", file)
        except PhotoError as exc:
            return Response({"error": str(exc)}, status=status.HTTP_400_BAD_REQUEST)
        user, profile = found
        user.avatar_url = url
        user.save(update_fields=["avatar_url"])
        if profile:
            profile.photo_url = url
            profile.save(update_fields=["photo_url"])
        log_audit(request, "PHOTO_UPDATED", "users", user.id, {"kind": kind})
        return Response({"success": True, "photoUrl": url})


class StudentPhotoUploadView(APIView):
    permission_classes = (IsAuthenticated,)
    parser_classes = (MultiPartParser, FormParser)

    @extend_schema(responses={"200": serializers.DictField()}, tags=["students"])
    def post(self, request):
        file = request.FILES.get("photo")
        if not file:
            return Response({"error": "Photo file is required."}, status=status.HTTP_400_BAD_REQUEST)
        url = save_uploaded_media("student_photos", file.name, file)
        return Response({"success": True, "fileUrl": url})


class StudentDocumentsListView(APIView):
    permission_classes = (IsAuthenticated,)

    @extend_schema(responses={"200": serializers.DictField()}, tags=["students"])
    def get(self, request, student_id: str):
        docs = list(StudentDocument.objects.filter(student_id=student_id).values())
        return Response({"documents": docs, "docTypes": STUDENT_DOC_TYPES})


class StudentDocumentUploadView(APIView):
    permission_classes = (IsAuthenticated, IsManagement)
    parser_classes = (MultiPartParser, FormParser)

    @extend_schema(responses={"200": serializers.DictField()}, tags=["students"])
    def post(self, request, student_id: str):
        file = request.FILES.get("document")
        doc_type = request.data.get("doc_type")
        if not file or not doc_type:
            return Response({"error": "document file and doc_type are required."}, status=status.HTTP_400_BAD_REQUEST)
        if doc_type not in STUDENT_DOC_TYPES:
            return Response(
                {"error": f"doc_type must be one of: {', '.join(STUDENT_DOC_TYPES)}"},
                status=status.HTTP_400_BAD_REQUEST,
            )
        if not StudentProfile.objects.filter(id=student_id).exists():
            return Response({"error": "Student not found."}, status=status.HTTP_404_NOT_FOUND)
        file_url = save_uploaded_media("student_documents", file.name, file)
        doc, _ = StudentDocument.objects.update_or_create(
            student_id=student_id,
            doc_type=doc_type,
            defaults={
                "file_url": file_url,
                "category": request.data.get("category") or None,
                "uploaded_by": request.user,
            },
        )
        log_audit(request, "STUDENT_DOCUMENT_UPLOADED", "student_documents", doc.id, {"student_id": student_id, "doc_type": doc_type})
        return Response({"success": True, "fileUrl": file_url, "message": "Document uploaded successfully."})


class StudentDocumentDeleteView(APIView):
    permission_classes = (IsAuthenticated, IsManagement)

    @extend_schema(responses={"200": serializers.DictField()}, tags=["students"])
    def delete(self, request, student_id: str, doc_type: str):
        StudentDocument.objects.filter(student_id=student_id, doc_type=doc_type).delete()
        log_audit(request, "STUDENT_DOCUMENT_DELETED", "student_documents", student_id, {"doc_type": doc_type})
        return Response({"success": True, "message": "Document removed."})


class StudentMarksListView(APIView):
    permission_classes = (IsAuthenticated,)

    @extend_schema(responses={"200": serializers.DictField()}, tags=["students"])
    def get(self, request, student_id: str, category: str):
        qs = Exam.objects.filter(subjects__student_marks__student_id=student_id).distinct().order_by("-start_date")
        if category == "theory":
            qs = qs.exclude(exam_type__in=COMPETITIVE_EXAM_TYPES).exclude(exam_type="Board Exam")
        elif category == "competitive":
            qs = qs.filter(exam_type__in=COMPETITIVE_EXAM_TYPES)
        elif category == "board":
            qs = qs.filter(exam_type="Board Exam")
        else:
            return Response({"error": "Invalid mark category."}, status=status.HTTP_400_BAD_REQUEST)

        exams = []
        for exam in qs:
            item = {
                "exam_id": exam.id,
                "exam_name": exam.name,
                "exam_type": exam.exam_type,
                "academic_year": exam.academic_year,
                "start_date": exam.start_date,
                **_compute_exam_ranks(exam.id, student_id),
            }
            exams.append(item)
        return Response({"exams": exams})


class StudentMarksCardView(APIView):
    permission_classes = (IsAuthenticated,)

    @extend_schema(responses={"200": serializers.DictField()}, tags=["students"])
    def get(self, request, student_id: str, category: str, exam_id: str):
        return _build_marks_card_response(student_id, exam_id)
