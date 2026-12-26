"""Staffs screen API: departments, teaching staff (/teachers) and non-teaching staff (/staff).

The response shapes match what client/src/academic/StaffsAcademic.tsx reads. Ids are sent as strings.
Teaching and non-teaching staff are both TeacherProfile rows (staff_type tells them apart), so both share
the daily staff attendance. Reading is open to admin, principal, HOD and teachers; changes are admin and
principal only, except that an HOD may add and edit faculty (and their photos) of their own department.
An HOD only sees their own department.
"""

import secrets
import uuid

from django.core.files.storage import default_storage
from django.db import transaction
from django.db.models import Q
from django.utils import timezone
from rest_framework import status
from rest_framework.parsers import FormParser, MultiPartParser
from rest_framework.response import Response
from rest_framework.views import APIView

from apps.accounts.models import Role, User
from apps.attendance.models import DailyStaffAttendance, DailyStatus
from apps.common.permissions import roles
from apps.timetable.models import PeriodSlot, TimetableEntry

from .models import Department, StaffType, StudentProfile, TeacherProfile

STAFF_CATEGORIES = ["Floor In Charge", "Cleaning", "Bus", "Warden", "Mess"]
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

PHOTO_MAX_BYTES = 5 * 1024 * 1024
STATUS_WORDS = {DailyStatus.PRESENT: "PRESENT", DailyStatus.ABSENT: "ABSENT", DailyStatus.LEAVE: "LEAVE"}

CanRead = roles(Role.ADMIN, Role.PRINCIPAL, Role.HOD, Role.TEACHER)
CanManage = roles(Role.ADMIN, Role.PRINCIPAL)
# An HOD may add faculty and their photos too, but only in their own department (checked in the view).
CanAddFaculty = roles(Role.ADMIN, Role.PRINCIPAL, Role.HOD)
CanResetPassword = roles(Role.ADMIN)

# New students and faculty sign in with their register number / employee ID and this password
# until an administrator resets it.
DEFAULT_LOGIN_PASSWORD = "123456"
MIN_PASSWORD_LENGTH = 6


def _error(message, code=status.HTTP_400_BAD_REQUEST):
    return Response({"error": message}, status=code)


def reset_password(user, login_id: str, data) -> Response:
    """Set the password an administrator typed. Shared by the student and faculty profile pages."""
    password = str((data or {}).get("password") or "")
    if len(password) < MIN_PASSWORD_LENGTH or not password.strip():
        return _error(f"The password must be at least {MIN_PASSWORD_LENGTH} characters.")
    user.set_password(password)
    user.save(update_fields=["password"])
    return Response({"success": True, "message": f"Password reset for {login_id or user.username}."})


def _split_name(name: str) -> tuple[str, str]:
    first, _, last = name.strip().partition(" ")
    return first, last


def _free_username(base: str) -> str:
    base = (base.strip().lower().replace(" ", ".") or "staff")[:100]
    candidate, n = base, 1
    while User.objects.filter(username=candidate).exists():
        n += 1
        candidate = f"{base}{n}"
    return candidate


def _ensure_required_departments() -> None:
    have = set(Department.objects.values_list("code", flat=True))
    missing = [Department(name=n, code=c) for n, c in REQUIRED_DEPARTMENTS if c not in have]
    if missing:
        Department.objects.bulk_create(missing, ignore_conflicts=True)


def _hod_department_name(user) -> str | None:
    """For an HOD login, the name of their own department (None for everyone else)."""
    if user.role != Role.HOD:
        return None
    profile = TeacherProfile.objects.filter(user=user).first()
    return (profile.department or "") if profile else ""


def _today():
    return timezone.localdate()


def _status_today(profile_ids) -> dict:
    rows = DailyStaffAttendance.objects.filter(date=_today(), teacher_id__in=profile_ids)
    return {r.teacher_id: r.status for r in rows}


def _serialize_teacher(tp: TeacherProfile, dept_by_name: dict, today_status: dict) -> dict:
    u = tp.user
    dept = dept_by_name.get(tp.department)
    is_hod = bool(dept and dept.hod_id == tp.id)
    return {
        "id": str(tp.id),
        "user_id": str(u.id),
        "employee_id": tp.employee_code,
        "photo_url": tp.photo_url or None,
        "avatar_url": tp.photo_url or None,
        "phone": u.phone or None,
        "email": u.email or None,
        "department_id": str(dept.id) if dept else None,
        "department_name": dept.name if dept else (tp.department or None),
        "department_code": dept.code if dept else None,
        "designation": tp.designation,
        "joining_date": tp.joining_date.isoformat() if tp.joining_date else None,
        "qualification": tp.qualification or None,
        "specialization": tp.specialization or None,
        "experience_years": tp.experience_years,
        "is_hod": 1 if is_hod else 0,
        "name": u.full_name,
        "username": u.username,
        "is_active": 1 if u.is_active else 0,
        "is_absent_today": today_status.get(tp.id) == DailyStatus.ABSENT,
        # PRESENT / ABSENT / LEAVE only when the attendance was marked today; otherwise NOT_MARKED
        "attendance_status": STATUS_WORDS.get(today_status.get(tp.id), "NOT_MARKED"),
    }


def _serialize_staff(tp: TeacherProfile, dept_by_name: dict, today_status: dict) -> dict:
    u = tp.user
    dept = dept_by_name.get(tp.department)
    code = today_status.get(tp.id)
    return {
        "id": str(tp.id),
        "role": u.role,
        "staff_category": tp.staff_category or None,
        "username": u.username,
        "email": u.email or None,
        "name": u.full_name,
        "phone": u.phone or None,
        "avatar_url": tp.photo_url or None,
        "is_active": 1 if u.is_active else 0,
        "attendance_status": STATUS_WORDS.get(code, "NOT_MARKED"),
        "department_id": str(dept.id) if dept else None,
        "department_name": dept.name if dept else None,
    }


def _departments_by_name() -> dict:
    return {d.name: d for d in Department.objects.all()}


class StaffCategoriesView(APIView):
    permission_classes = [CanRead]

    def get(self, request):
        return Response({"categories": STAFF_CATEGORIES})


class TeacherDesignationsView(APIView):
    permission_classes = [CanRead]

    def get(self, request):
        return Response({"designations": TEACHER_DESIGNATIONS})


class TeacherDepartmentsView(APIView):
    permission_classes = [CanRead]

    def get(self, request):
        _ensure_required_departments()
        qs = Department.objects.select_related("hod__user").order_by("name")
        own = _hod_department_name(request.user)
        if own is not None:
            qs = qs.filter(name=own)
        return Response(
            {
                "departments": [
                    {
                        "id": str(d.id),
                        "name": d.name,
                        "code": d.code,
                        "hod_user_id": str(d.hod.user_id) if d.hod else None,
                        "hod_name": d.hod.user.full_name if d.hod else None,
                    }
                    for d in qs
                ]
            }
        )


def _department_for_new_staff(department_id):
    """Lock the department a person is being added to. Returns (department, error response)."""
    dept = Department.objects.select_for_update().filter(pk=department_id).first() if str(department_id).isdigit() else None
    if not dept:
        return None, _error("Department not found.")
    return dept, None


def _hod_needed():
    return _error("Add the HOD of this department first, then add its staff.", status.HTTP_409_CONFLICT)


class TeacherListCreateView(APIView):
    def get_permissions(self):
        return [CanAddFaculty() if self.request.method == "POST" else CanRead()]

    def get(self, request):
        qs = TeacherProfile.objects.select_related("user").filter(staff_type=StaffType.TEACHING)
        own = _hod_department_name(request.user)
        if own is not None:
            qs = qs.filter(department=own)
        search = request.query_params.get("search")
        if search:
            qs = qs.filter(
                Q(user__first_name__icontains=search)
                | Q(user__last_name__icontains=search)
                | Q(employee_code__icontains=search)
                | Q(qualification__icontains=search)
            )
        department_id = request.query_params.get("department_id")
        if department_id and str(department_id).isdigit():
            dept = Department.objects.filter(pk=department_id).first()
            qs = qs.filter(department=dept.name) if dept else qs.none()
        profiles = list(qs.order_by("user__first_name", "user__last_name"))
        by_name = _departments_by_name()
        today = _status_today([p.id for p in profiles])
        return Response({"teachers": [_serialize_teacher(tp, by_name, today) for tp in profiles]})

    def post(self, request):
        data = request.data or {}
        name = (data.get("name") or "").strip()
        employee_id = (data.get("employee_id") or "").strip()
        department_id = data.get("department_id")
        as_hod = data.get("is_hod") in (True, 1, "true", "1")
        designation = HOD_DESIGNATION if as_hod else (data.get("designation") or "Faculty")
        if not name or not employee_id or not department_id:
            return _error("Name, employee ID, and department are required.")
        if designation not in TEACHER_DESIGNATIONS:
            return _error(f"Invalid designation. Allowed: {', '.join(TEACHER_DESIGNATIONS)}")
        if designation == HOD_DESIGNATION and not as_hod:
            return _error("Use 'Add HOD' to add the head of a department.")
        own = _hod_department_name(request.user)
        if own is not None and as_hod:
            return _error("Only the administrator or principal can add an HOD.", status.HTTP_403_FORBIDDEN)
        if TeacherProfile.objects.filter(employee_code=employee_id).exists():
            return _error(f"Employee ID {employee_id} is already used.", status.HTTP_409_CONFLICT)
        try:
            experience = max(0, int(data.get("experience_years") or 0))
        except (TypeError, ValueError):
            return _error("Experience must be a whole number of years.")
        email = (data.get("email") or "").strip()
        given_pw = str(data.get("password") or "").strip()
        raw_pw = given_pw or DEFAULT_LOGIN_PASSWORD
        first, last = _split_name(name)
        with transaction.atomic():
            # The row lock makes two people pressing "Add HOD" at once end with one HOD, not two.
            dept, refused = _department_for_new_staff(department_id)
            if refused:
                return refused
            if own is not None and (not own or dept.name != own):
                return _error("You can add faculty only to your own department.", status.HTTP_403_FORBIDDEN)
            has_hod = dept.hod_id is not None
            if as_hod and has_hod:
                return _error("This department already has an HOD.", status.HTTP_409_CONFLICT)
            if not as_hod and not has_hod:
                return _hod_needed()
            user = User.objects.create_user(
                username=_free_username(email.split("@")[0] if email else employee_id),
                password=raw_pw,
                role=Role.HOD if as_hod else Role.TEACHER,
                email=email,
                first_name=first,
                last_name=last,
                phone=(data.get("phone") or "").strip(),
            )
            tp = TeacherProfile.objects.create(
                user=user,
                employee_code=employee_id,
                staff_type=StaffType.TEACHING,
                department=dept.name,
                designation=designation,
                qualification=(data.get("qualification") or "").strip(),
                specialization=(data.get("specialization") or "").strip(),
                experience_years=experience,
                joining_date=_today(),
            )
            if as_hod:
                dept.hod = tp
                dept.save(update_fields=["hod"])
        return Response(
            {
                "success": True,
                "message": "Teacher profile and account created successfully.",
                "teacherId": str(tp.id),
                "username": user.username,
                "temporaryPassword": None if given_pw else raw_pw,
                "userId": str(user.id),
            },
            status=status.HTTP_201_CREATED,
        )


class TeacherDetailView(APIView):
    # An HOD edits faculty of their own department only: _profile hides everyone else from them.
    def get_permissions(self):
        return [CanAddFaculty() if self.request.method == "PUT" else CanRead()]

    def _profile(self, request, pk):
        tp = TeacherProfile.objects.select_related("user").filter(pk=pk, staff_type=StaffType.TEACHING).first()
        own = _hod_department_name(request.user)
        if tp and own is not None and tp.department != own:
            return None
        return tp

    def get(self, request, pk):
        tp = self._profile(request, pk)
        if not tp:
            return _error("Teacher not found.", status.HTTP_404_NOT_FOUND)
        times = {s.number: s for s in PeriodSlot.objects.all()}
        order = {"Monday": 0, "Tuesday": 1, "Wednesday": 2, "Thursday": 3, "Friday": 4, "Saturday": 5}
        entries = sorted(
            TimetableEntry.objects.select_related("subject", "school_class", "room").filter(teacher=tp),
            key=lambda e: (order.get(e.day_of_week, 9), e.period_number),
        )
        timetable = []
        for e in entries:
            slot = times.get(e.period_number)
            timetable.append(
                {
                    "id": str(e.id),
                    "day_of_week": e.day_of_week,
                    "period_number": e.period_number,
                    "start_time": slot.start_time if slot else "",
                    "end_time": slot.end_time if slot else "",
                    "subject_name": e.subject.name,
                    "class_name": e.school_class.name,
                    "section_name": e.school_class.section,
                    "room_number": e.room.name,
                }
            )
        absent = _status_today([tp.id])
        return Response(
            {
                "profile": _serialize_teacher(tp, _departments_by_name(), absent),
                "assignments": [],
                "timetable": timetable,
            }
        )

    def put(self, request, pk):
        tp = self._profile(request, pk)
        if not tp:
            return _error("Teacher profile not found.", status.HTTP_404_NOT_FOUND)
        data = request.data or {}
        designation = data.get("designation")
        if designation and designation not in TEACHER_DESIGNATIONS:
            return _error(f"Invalid designation. Allowed: {', '.join(TEACHER_DESIGNATIONS)}")
        is_hod = Department.objects.filter(hod=tp).exists()
        if designation == HOD_DESIGNATION and designation != tp.designation and not is_hod:
            return _error("Use 'Add HOD' to add the head of a department.")
        if request.user.role == Role.HOD:
            if "is_active" in data:
                return _error("Only the administrator or principal can deactivate an account.", status.HTTP_403_FORBIDDEN)
            if is_hod and designation and designation != tp.designation:
                return _error("Only the administrator or principal can change the HOD's designation.", status.HTTP_403_FORBIDDEN)
        experience = None
        if data.get("experience_years") is not None:
            try:
                experience = max(0, int(data["experience_years"]))
            except (TypeError, ValueError):
                return _error("Experience must be a whole number of years.")
        with transaction.atomic():
            u = tp.user
            if data.get("name") is not None:
                u.first_name, u.last_name = _split_name(str(data["name"]))
            if data.get("phone") is not None:
                u.phone = str(data["phone"]).strip()
            if "is_active" in data:
                u.is_active = bool(data["is_active"])
            u.save()
            for field in ("designation", "qualification", "specialization"):
                if data.get(field) is not None:
                    setattr(tp, field, str(data[field]).strip())
            if experience is not None:
                tp.experience_years = experience
            tp.save()
        return Response({"success": True, "message": "Teacher profile updated successfully."})


class TeacherPasswordView(APIView):
    """An administrator sets a new sign-in password for one faculty member or HOD."""

    permission_classes = [CanResetPassword]

    def post(self, request, pk):
        tp = TeacherProfile.objects.select_related("user").filter(pk=pk, staff_type=StaffType.TEACHING).first()
        if not tp:
            return _error("Teacher not found.", status.HTTP_404_NOT_FOUND)
        return reset_password(tp.user, tp.employee_code, request.data)


def _next_staff_code() -> str:
    n = TeacherProfile.objects.filter(staff_type=StaffType.NON_TEACHING).count() + 1
    while TeacherProfile.objects.filter(employee_code=f"NT-{n:04d}").exists():
        n += 1
    return f"NT-{n:04d}"


class StaffListCreateView(APIView):
    def get_permissions(self):
        return [CanManage() if self.request.method == "POST" else CanRead()]

    def get(self, request):
        qs = TeacherProfile.objects.select_related("user").filter(staff_type=StaffType.NON_TEACHING)
        own = _hod_department_name(request.user)
        if own is not None:
            qs = qs.filter(department=own)
        category = request.query_params.get("category")
        if category:
            qs = qs.filter(staff_category=category)
        search = request.query_params.get("search")
        if search:
            qs = qs.filter(
                Q(user__first_name__icontains=search)
                | Q(user__last_name__icontains=search)
                | Q(user__username__icontains=search)
                | Q(user__email__icontains=search)
                | Q(user__phone__icontains=search)
            )
        profiles = list(qs.order_by("staff_category", "user__first_name"))
        by_name = _departments_by_name()
        today = _status_today([p.id for p in profiles])
        return Response({"staffMembers": [_serialize_staff(p, by_name, today) for p in profiles]})

    def post(self, request):
        data = request.data or {}
        name = (data.get("name") or "").strip()
        category = data.get("staff_category")
        if not name or not category:
            return _error("Name and a role/department are required.")
        if category not in STAFF_CATEGORIES:
            return _error(f"Invalid department. Allowed: {', '.join(STAFF_CATEGORIES)}")
        email = (data.get("email") or "").strip()
        given_pw = str(data.get("password") or "").strip()
        raw_pw = given_pw or secrets.token_urlsafe(9)
        first, last = _split_name(name)
        with transaction.atomic():
            dept_name = ""
            if data.get("department_id"):
                dept, refused = _department_for_new_staff(data["department_id"])
                if refused:
                    return refused
                if dept.hod_id is None:
                    return _hod_needed()
                dept_name = dept.name
            user = User.objects.create_user(
                username=_free_username(email.split("@")[0] if email else name),
                password=raw_pw,
                role=Role.STAFF,
                email=email,
                first_name=first,
                last_name=last,
                phone=(data.get("phone") or "").strip(),
            )
            tp = TeacherProfile.objects.create(
                user=user,
                employee_code=_next_staff_code(),
                staff_type=StaffType.NON_TEACHING,
                department=dept_name,
                designation=category,
                staff_category=category,
                joining_date=_today(),
            )
        return Response(
            {
                "success": True,
                "message": f"{category} staff account created successfully.",
                "staffId": str(tp.id),
                "username": user.username,
                "temporaryPassword": None if given_pw else raw_pw,
            },
            status=status.HTTP_201_CREATED,
        )


class StaffDetailView(APIView):
    def get_permissions(self):
        return [CanManage() if self.request.method == "PUT" else CanRead()]

    def _profile(self, request, pk):
        tp = TeacherProfile.objects.select_related("user").filter(pk=pk, staff_type=StaffType.NON_TEACHING).first()
        own = _hod_department_name(request.user)
        if tp and own is not None and tp.department != own:
            return None
        return tp

    def get(self, request, pk):
        tp = self._profile(request, pk)
        if not tp:
            return _error("Staff member not found.", status.HTTP_404_NOT_FOUND)
        today = _status_today([tp.id])
        return Response({"staff": _serialize_staff(tp, _departments_by_name(), today)})

    def put(self, request, pk):
        tp = self._profile(request, pk)
        if not tp:
            return _error("Staff member not found.", status.HTTP_404_NOT_FOUND)
        data = request.data or {}
        category = data.get("staff_category")
        if category and category not in STAFF_CATEGORIES:
            return _error(f"Invalid department. Allowed: {', '.join(STAFF_CATEGORIES)}")
        u = tp.user
        if data.get("name") is not None:
            u.first_name, u.last_name = _split_name(str(data["name"]))
        if data.get("phone") is not None:
            u.phone = str(data["phone"]).strip()
        if "is_active" in data:
            u.is_active = bool(data["is_active"])
        u.save()
        if category:
            tp.staff_category = tp.designation = category
            tp.save(update_fields=["staff_category", "designation"])
        return Response({"success": True, "message": "Staff profile updated successfully."})


class StaffAttendanceMarkView(APIView):
    permission_classes = [CanManage]

    def post(self, request, pk):
        tp = TeacherProfile.objects.filter(pk=pk, staff_type=StaffType.NON_TEACHING).first()
        if not tp:
            return _error("Staff member not found.", status.HTTP_404_NOT_FOUND)
        word = (request.data or {}).get("status")
        code = {"PRESENT": DailyStatus.PRESENT, "ABSENT": DailyStatus.ABSENT}.get(word)
        if not code:
            return _error("status must be PRESENT or ABSENT.")
        day = (request.data or {}).get("date") or _today().isoformat()
        DailyStaffAttendance.objects.update_or_create(
            teacher=tp, date=day, defaults={"status": code, "marked_by": request.user}
        )
        return Response({"success": True, "message": f"Marked {word.lower()} for {day}."})


# File signatures: Pillow is not installed, so the type is read from the first bytes.
def _image_extension(head: bytes) -> str | None:
    if head.startswith(b"\xff\xd8\xff"):
        return ".jpg"
    if head.startswith(b"\x89PNG\r\n\x1a\n"):
        return ".png"
    if head[:4] == b"RIFF" and head[8:12] == b"WEBP":
        return ".webp"
    return None


def save_posted_photo(request):
    """Check and store the uploaded ``photo`` file. Returns (url, None) or (None, error response)."""
    file = request.FILES.get("photo")
    if not file:
        return None, _error("Choose a photo to upload.")
    if file.size > PHOTO_MAX_BYTES:
        return None, _error("The photo must be smaller than 5 MB.")
    extension = _image_extension(file.read(16))
    if not extension:
        return None, _error("Use a JPG, PNG or WEBP photo.")
    file.seek(0)
    saved = default_storage.save(f"profile_photos/{uuid.uuid4().hex}{extension}", file)
    return default_storage.url(saved), None


class PersonPhotoView(APIView):
    """Save a real photo for a teacher or non-teaching staff member (kind comes from the URL)."""

    permission_classes = [CanAddFaculty]
    parser_classes = (MultiPartParser, FormParser)
    kind = "teacher"

    def post(self, request, pk):
        staff_type = StaffType.TEACHING if self.kind == "teacher" else StaffType.NON_TEACHING
        tp = TeacherProfile.objects.filter(pk=pk, staff_type=staff_type).first()
        if not tp:
            return _error("Person not found.", status.HTTP_404_NOT_FOUND)
        own = _hod_department_name(request.user)
        if own is not None and (staff_type != StaffType.TEACHING or not own or tp.department != own):
            return _error("You can change photos only of faculty in your own department.", status.HTTP_403_FORBIDDEN)
        url, refused = save_posted_photo(request)
        if refused:
            return refused
        tp.photo_url = url
        tp.save(update_fields=["photo_url"])
        return Response({"success": True, "photoUrl": url})


class MyProfileView(APIView):
    """Any signed-in user reads their own profile for the My Profile page: what they sign in with,
    contact details, and the facts their role has (class and parent for a student, department for faculty,
    children for a parent)."""

    def get(self, request):
        u = request.user
        out = {
            "name": u.full_name,
            "role": u.role,
            "username": u.username,
            "login_id": u.username,
            "email": u.email or None,
            "phone": u.phone or None,
            "details": [],
            "children": [],
        }

        def add(label, value):
            if value not in (None, ""):
                out["details"].append({"label": label, "value": str(value)})

        tp = TeacherProfile.objects.filter(user=u).first()
        sp = StudentProfile.objects.select_related("school_class", "batch").filter(user=u).first()
        if sp:
            sc = sp.school_class
            if sp.register_number:
                out["login_id"] = sp.register_number
            add("Register / Roll number", sp.register_number)
            add("Class", sc.name)
            add("Section", sc.section)
            add("Batch", sp.batch.name if sp.batch else "")
            add("Roll no. in class", sp.roll_number)
            add("Date of birth", sp.date_of_birth.strftime("%d-%m-%Y") if sp.date_of_birth else "")
            add("Gender", sp.gender)
            add("Residence", "Hostel resident" if sp.residence_status == "RESIDENT" else "Day scholar")
            add("Parent", sp.parent_name)
            add("Parent mobile", sp.parent_phone)
            add("Address", sp.address)
        elif tp:
            if tp.staff_type == StaffType.TEACHING:
                out["login_id"] = tp.employee_code
            add("Employee ID", tp.employee_code)
            add("Department", tp.department)
            add("Designation", tp.designation)
            add("Category", tp.staff_category)
            add("Qualification", tp.qualification)
            add("Specialization", tp.specialization)
            if tp.staff_type == StaffType.TEACHING:
                add("Experience", f"{tp.experience_years} years")
            add("Joined", tp.joining_date.strftime("%d-%m-%Y") if tp.joining_date else "")
        if u.role == Role.PARENT:
            for child in StudentProfile.objects.select_related("user", "school_class").filter(parent_user=u):
                out["children"].append(
                    {
                        "name": child.user.full_name,
                        "register_number": child.register_number,
                        "class_name": child.school_class.name,
                    }
                )
        return Response(out)


class MyPhotoView(APIView):
    """Any signed-in user saves their own real photo."""

    parser_classes = (MultiPartParser, FormParser)

    def post(self, request):
        url, refused = save_posted_photo(request)
        if refused:
            return refused
        user = request.user
        for name in ("teacher_profile", "student_profile"):
            profile = getattr(user, name, None)
            if profile is not None:
                profile.photo_url = url
                profile.save(update_fields=["photo_url"])
        user.avatar_url = url
        user.save(update_fields=["avatar_url"])
        return Response({"success": True, "photoUrl": url})
