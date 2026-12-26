"""Students screen API: classes and sections, the student roster, one student's profile, marks and photo.

The response shapes match what client/src/academic/StudentsAcademic.tsx reads. Ids are sent as strings.
In this project a SchoolClass is one section of a standard, so the screen's "class" is the standard
(11, 12, LT), its "sections" are SchoolClass rows, and its "batches" are the streams (PCMB, PCMC...).
Teachers see only the sections they teach. Students and parents cannot read the roster.
"""

import re
from datetime import date

from django.db import IntegrityError, transaction
from django.db.models import Count, Q
from rest_framework import status
from rest_framework.parsers import FormParser, MultiPartParser
from rest_framework.response import Response
from rest_framework.views import APIView

from apps.accounts.models import Role, User
from apps.common.permissions import roles
from apps.exams.models import StudentMark
from apps.timetable.models import TimetableEntry, TimetableVersion

from apps.timetable.models import PeriodSlot

from .parents import ensure_parent_account
from .models import Batch, Room, SchoolClass, StaffType, StudentProfile, Subject, TeacherProfile

from .views_people import (
    DEFAULT_LOGIN_PASSWORD,
    CanResetPassword,
    _error,
    _free_username,
    _split_name,
    reset_password,
    save_posted_photo,
)

CanRead = roles(Role.ADMIN, Role.PRINCIPAL, Role.HOD, Role.TEACHER)
CanAdd = roles(Role.ADMIN, Role.PRINCIPAL, Role.HOD)
CanEdit = roles(Role.ADMIN, Role.PRINCIPAL, Role.HOD, Role.TEACHER)
CanManageClasses = roles(Role.ADMIN, Role.PRINCIPAL)
# Wardens and the exam office also read the roster (Hostel requests, hosteller registry, exam seating).
CanReadRoster = roles(Role.ADMIN, Role.PRINCIPAL, Role.HOD, Role.TEACHER, Role.WARDEN, Role.HEAD_WARDEN, Role.EXAM_DEPARTMENT)

STANDARD_NAMES = {"11": "11th Standard", "12": "12th Standard", "LT": "Long Term (LT)"}
NO_STREAM = "STANDARD"
COMPETITIVE_EXAM_TYPES = ("NEET Test", "JEE Test", "KCET Test")


def _standard_of(sc: SchoolClass) -> str:
    return sc.standard or "Other"


def _standard_order(std: str):
    return ({"11": 0, "12": 1, "LT": 2}.get(std, 3), std)


def _section_label(sc: SchoolClass) -> str:
    return sc.section or sc.code


def teacher_section_ids(user) -> set[int]:
    """Sections (SchoolClass ids) a teacher teaches: their subjects plus their timetable."""
    profile = TeacherProfile.objects.filter(user=user).first()
    if not profile:
        return set()
    ids = set(
        Subject.objects.filter(Q(teacher=profile) | Q(teacher2=profile)).values_list("school_class_id", flat=True)
    )
    ids.update(TimetableEntry.objects.filter(teacher=profile).values_list("school_class_id", flat=True))
    return ids


def _scoped(request, qs):
    """Teachers are limited to their own sections."""
    if request.user.role == Role.TEACHER:
        return qs.filter(school_class_id__in=teacher_section_ids(request.user))
    return qs


class ClassListView(APIView):
    def get_permissions(self):
        return [CanManageClasses() if self.request.method == "POST" else CanRead()]

    def post(self, request):
        return ClassCreateView().post(request)

    def get(self, request):
        sections = SchoolClass.objects.select_related("room", "default_batch", "class_teacher__user").annotate(n=Count("students")).order_by("standard", "code")
        if request.user.role == Role.TEACHER:
            sections = sections.filter(id__in=teacher_section_ids(request.user))
        grouped: dict[str, list] = {}
        for sc in sections:
            grouped.setdefault(_standard_of(sc), []).append(sc)
        classes = []
        for std in sorted(grouped, key=_standard_order):
            rows = grouped[std]
            classes.append(
                {
                    "id": std,
                    "name": STANDARD_NAMES.get(std, std),
                    "studentCount": sum(r.n for r in rows),
                    "sections": [
                        {
                            "id": str(r.id),
                            "class_id": std,
                            "name": _section_label(r),
                            "default_batch_id": str(r.default_batch_id) if r.default_batch_id else NO_STREAM,
                            "default_batch_name": r.default_batch.name if r.default_batch else None,
                            "room_id": str(r.room_id) if r.room_id else None,
                            "room_number": r.room.name if r.room else None,
                            "room_floor": r.room.floor if r.room else None,
                            "studentCount": r.n,
                            "class_teacher_id": str(r.class_teacher_id) if r.class_teacher_id else None,
                            "class_teacher_name": r.class_teacher.user.full_name if r.class_teacher_id else None,
                        }
                        for r in rows
                    ],
                }
            )
        return Response({"classes": classes})


class ClassBatchOptionsView(APIView):
    permission_classes = [CanRead]

    def get(self, request):
        sections = list(SchoolClass.objects.order_by("standard", "code"))
        standards = sorted({_standard_of(sc) for sc in sections}, key=_standard_order)
        return Response(
            {
                "classes": [{"id": std, "name": STANDARD_NAMES.get(std, std)} for std in standards],
                "sections": [{"id": str(sc.id), "class_ref_id": _standard_of(sc), "name": _section_label(sc)} for sc in sections],
                # A student with no batch studies the "Standard" batch, so a batch can always be chosen.
                "batches": [{"id": str(b.id), "name": b.name, "code": b.code} for b in Batch.objects.all()]
                + [{"id": NO_STREAM, "name": "Standard", "code": "STD"}],
            }
        )


class TeacherMeProfileView(APIView):
    """Which sections the signed-in teacher teaches (the Students screen uses it to scope a teacher)."""

    permission_classes = [CanRead]

    def get(self, request):
        return Response(
            {"assignments": [{"section_id": str(i), "is_class_teacher": False} for i in sorted(teacher_section_ids(request.user))]}
        )


def _to_24h(text: str) -> str:
    """"01:00 PM" -> "13:00". Text without AM/PM (the fixed period table) is returned as it is."""
    m = re.fullmatch(r"\s*(\d{1,2}):(\d{2})\s*([AaPp][Mm])?\s*", text or "")
    if not m:
        return text or ""
    hour, minute, mer = int(m.group(1)), m.group(2), (m.group(3) or "").upper()
    if mer == "PM" and hour < 12:
        hour += 12
    elif mer == "AM" and hour == 12:
        hour = 0
    return f"{hour:02d}:{minute}"


def live_layouts() -> dict[int, dict]:
    """Period times and breaks per section from the live timetable's saved generator grid.

    Result: {section_id: {"times": {False: {period: (start, end)}, True: {...}}, "breaks": [...]}}, where the
    True side is Saturday (shorter periods). Empty when the live timetable was not made in the generator, and
    then the fixed PeriodSlot times are used instead.
    """
    version = TimetableVersion.objects.filter(is_live=True).first()
    layouts: dict[int, dict] = {}
    for class_id, grid in ((version.grid if version else None) or {}).items():
        if not str(class_id).isdigit() or not isinstance(grid, dict):
            continue
        layout = {"times": {False: {}, True: {}}, "breaks": []}
        regular = grid.get("slots") or []
        for saturday, slots in ((False, regular), (True, grid.get("sat_slots") or regular)):
            last_period = 0
            for slot in slots:
                key = str(slot.get("key", ""))
                start, end = _to_24h(slot.get("start", "")), _to_24h(slot.get("end", ""))
                if slot.get("kind") == "class" and key[1:].isdigit():
                    last_period = int(key[1:])
                    layout["times"][saturday][last_period] = (start, end)
                else:
                    layout["breaks"].append(
                        {"after_period": last_period, "label": slot.get("label", "Break"), "kind": slot.get("kind", "break"),
                         "start": start, "end": end, "saturday": saturday}
                    )
        layouts[int(class_id)] = layout
    return layouts


def _timetable_entry(e, times, layouts=None) -> dict:
    slot = times.get(e.period_number)
    start, end = (slot.start_time, slot.end_time) if slot else ("", "")
    layout = (layouts or {}).get(e.school_class_id)
    if layout:  # the generator's own times win over the fixed period table
        made = layout["times"][e.day_of_week == "Saturday"].get(e.period_number)
        if made:
            start, end = made
    return {
        "id": str(e.id),
        "section_id": str(e.school_class_id),
        "day_of_week": e.day_of_week,
        "period_number": e.period_number,
        "start_time": start,
        "end_time": end,
        "subject_name": e.subject.name,
        "room_number": e.room.name,
        "teacher_name": e.teacher.user.full_name,
    }


_DAY_ORDER = {"Monday": 0, "Tuesday": 1, "Wednesday": 2, "Thursday": 3, "Friday": 4, "Saturday": 5}


def _ordered(entries):
    return sorted(entries, key=lambda e: (_DAY_ORDER.get(e.day_of_week, 9), e.period_number))


class TeacherMeTimetableView(APIView):
    """The signed-in teacher's periods. Each carries its section_id, so a screen can pick one section."""

    permission_classes = [CanRead]

    def get(self, request):
        profile = TeacherProfile.objects.filter(user=request.user).first()
        if not profile:
            return Response({"timetable": []})
        times = {s.number: s for s in PeriodSlot.objects.all()}
        layouts = live_layouts()
        entries = TimetableEntry.objects.select_related("subject", "room", "teacher__user").filter(teacher=profile)
        rows = [_timetable_entry(e, times, layouts) for e in _ordered(entries)]
        sections = {r["section_id"] for r in rows}
        return Response(
            {"timetable": rows, "breaks": {str(sid): lay["breaks"] for sid, lay in layouts.items() if str(sid) in sections}}
        )


class AllClassesTimetableView(APIView):
    """Every section's live timetable, grouped by section."""

    permission_classes = [roles(Role.ADMIN, Role.PRINCIPAL, Role.HOD)]

    def get(self, request):
        times = {s.number: s for s in PeriodSlot.objects.all()}
        layouts = live_layouts()
        grouped: dict[int, list] = {}
        entries = TimetableEntry.objects.select_related("subject", "room", "teacher__user")
        for e in _ordered(entries):
            grouped.setdefault(e.school_class_id, []).append(_timetable_entry(e, times, layouts))
        return Response(
            {
                "groups": [
                    {"section_id": str(sid), "entries": rows, "breaks": (layouts.get(sid) or {}).get("breaks", [])}
                    for sid, rows in grouped.items()
                ]
            }
        )


class RoomListView(APIView):
    permission_classes = [CanRead]

    def get(self, request):
        return Response({"rooms": [{"id": str(r.id), "room_number": r.name, "floor": r.floor} for r in Room.objects.order_by("floor", "name")]})


def _standard_key(name: str) -> str:
    """"11th Standard" -> "11", "12" -> "12", "Long Term" -> "LT"; anything else is kept as typed."""
    text = name.strip()
    if re.search(r"long|\blt\b", text, re.I):
        return "LT"
    m = re.match(r"^(1[12])(\b|th|st|nd|\D)", text, re.I)
    return m.group(1) if m else text


def _academic_year() -> str:
    latest = SchoolClass.objects.order_by("-id").values_list("academic_year", flat=True).first()
    if latest:
        return latest
    y = date.today().year
    return f"{y}-{str(y + 1)[2:]}"


def _make_section(standard: str, label: str, room: Room | None, year: str, stream: str = "", class_teacher=None) -> SchoolClass | None:
    code = f"{standard}-{label}".upper().replace(" ", "")
    if SchoolClass.objects.filter(code=code).exists():
        return None
    try:
        with transaction.atomic():
            return SchoolClass.objects.create(
                name=f"{standard} {label}", code=code, academic_year=year, standard=standard, section=label, stream=stream, room=room,
                class_teacher=class_teacher,
            )
    except IntegrityError:
        return None


class ClassCreateView(APIView):
    """Add a class (a standard). A standard exists through its sections, so it starts with section A,
    optionally with its class teacher (class_teacher_id)."""

    permission_classes = [CanManageClasses]

    def post(self, request):
        data = request.data or {}
        name = (data.get("name") or "").strip()
        if not name:
            return _error("Enter a class name.")
        standard = _standard_key(name)
        if len(standard) > 8:
            return _error("Use a short class name such as 11, 12 or LT.")
        if SchoolClass.objects.filter(standard=standard).exists():
            return _error("This class already exists.", status.HTTP_409_CONFLICT)
        teacher = None
        if data.get("class_teacher_id"):
            teacher, problem = _free_class_teacher(data["class_teacher_id"])
            if problem:
                return problem
        section = _make_section(standard, "A", None, _academic_year(), class_teacher=teacher)
        if not section:
            return _error("This class already exists.", status.HTTP_409_CONFLICT)
        return Response({"success": True, "id": standard, "message": "Class created successfully."}, status=status.HTTP_201_CREATED)


def _free_class_teacher(teacher_id, section_id=None):
    """The teacher to make class teacher, or an error response when they are not found or already have another section."""
    # Only active teaching staff can be class teachers, the same people class-teacher-options lists.
    profile = (
        TeacherProfile.objects.select_related("user").filter(pk=teacher_id, staff_type=StaffType.TEACHING, user__is_active=True).first()
        if str(teacher_id).isdigit()
        else None
    )
    if not profile:
        return None, _error("Teacher not found.")
    other = SchoolClass.objects.filter(class_teacher=profile).exclude(pk=section_id).first()
    if other:
        return None, _error(f"{profile.user.full_name} is already the class teacher of {other.name}.", status.HTTP_409_CONFLICT)
    return profile, None


class ClassTeacherOptionsView(APIView):
    """Faculty who can still be made a class teacher: everyone except those already class teacher of a section.
    ?section_id= keeps that section's own class teacher in the list."""

    permission_classes = [CanRead]

    def get(self, request):
        keep = request.query_params.get("section_id")
        taken = SchoolClass.objects.filter(class_teacher__isnull=False)
        if keep and keep.isdigit():
            taken = taken.exclude(pk=keep)
        profiles = (
            TeacherProfile.objects.select_related("user").filter(user__is_active=True, staff_type=StaffType.TEACHING)
            .exclude(pk__in=taken.values_list("class_teacher_id", flat=True)).order_by("user__first_name", "user__last_name")
        )
        return Response({"teachers": [{"id": str(p.id), "name": p.user.full_name, "department": p.department} for p in profiles]})


class SectionClassTeacherView(APIView):
    """PUT {"teacher_id": 5 | null}: set or clear a section's class teacher."""

    permission_classes = [CanManageClasses]

    def put(self, request, pk):
        section = SchoolClass.objects.filter(pk=pk).first()
        if not section:
            return _error("Section not found.", status.HTTP_404_NOT_FOUND)
        teacher_id = (request.data or {}).get("teacher_id")
        teacher = None
        if teacher_id:
            teacher, problem = _free_class_teacher(teacher_id, section.id)
            if problem:
                return problem
        section.class_teacher = teacher
        section.save(update_fields=["class_teacher", "updated_at"])
        return Response({"success": True, "class_teacher_name": teacher.user.full_name if teacher else None})


class SectionCreateView(APIView):
    permission_classes = [CanManageClasses]

    def post(self, request, standard):
        data = request.data or {}
        label = (data.get("name") or "").strip()
        if not label:
            return _error("Enter a section name.")
        if len(label) > 16:
            return _error("The section name is too long.")
        siblings = SchoolClass.objects.filter(standard=standard)
        if standard == "Other" or not siblings.exists():
            return _error("Class not found.", status.HTTP_404_NOT_FOUND)
        room = None
        if data.get("room_id"):
            room = Room.objects.filter(pk=data["room_id"]).first() if str(data["room_id"]).isdigit() else None
            if not room:
                return _error("Room not found.")
        teacher = None
        if data.get("class_teacher_id"):
            teacher, problem = _free_class_teacher(data["class_teacher_id"])
            if problem:
                return problem
        year = siblings.order_by("-id").values_list("academic_year", flat=True).first()
        section = _make_section(standard, label, room, year, class_teacher=teacher)
        if not section:
            return _error("This section already exists.", status.HTTP_409_CONFLICT)
        return Response({"success": True, "id": str(section.id), "message": "Section added successfully."}, status=status.HTTP_201_CREATED)


def in_batch(batch_id):
    """Students whose effective batch is ``batch_id`` (their own, else their section's default). None means no batch."""
    if batch_id is None:
        return Q(batch__isnull=True, school_class__default_batch__isnull=True)
    return Q(batch_id=batch_id) | Q(batch__isnull=True, school_class__default_batch_id=batch_id)


def _register_number(sp: StudentProfile) -> str:
    return sp.register_number or str(sp.roll_number)


def _summary(sp: StudentProfile) -> dict:
    sc, u = sp.school_class, sp.user
    batch = sp.batch or sc.default_batch
    return {
        "id": str(sp.id),
        "register_number": _register_number(sp),
        "name": u.full_name,
        "phone": u.phone or None,
        "photo_url": sp.photo_url or None,
        "residence_status": sp.residence_status,
        "admission_type": sp.admission_type,
        "is_active": 1 if u.is_active else 0,
        "class_id": _standard_of(sc),
        "section_id": str(sc.id),
        "batch_id": str(batch.id) if batch else NO_STREAM,
        "class_name": STANDARD_NAMES.get(_standard_of(sc), _standard_of(sc)),
        "section_name": _section_label(sc),
        "batch_name": batch.name if batch else "Standard",
        "hostel_bed_number": _hostel_bed_text(sp),
    }


def _hostel_bed_text(sp: StudentProfile):
    """"Boys Hostel A, Room 12, Bed 2" when the student has a hostel bed (Blueprint), else None."""
    bed = getattr(sp, "hostel_bed", None)
    if bed is None:
        return None
    return f"{bed.room.campus.name}, Room {bed.room.name}, Bed {bed.position + 1}"


def _detail(sp: StudentProfile) -> dict:
    u = sp.user
    return {
        **_summary(sp),
        "user_id": str(u.id),
        "username": u.username,
        "date_of_birth": sp.date_of_birth.isoformat() if sp.date_of_birth else None,
        "gender": sp.gender or None,
        "email": u.email or None,
        "address": sp.address or None,
        "parent_name": sp.parent_name,
        "parent_phone": sp.parent_phone,
        "parent_email": sp.parent_email or None,
        "sslc_result": sp.sslc_result or None,
        "created_at": sp.created_at.isoformat(),
    }


def create_student(data) -> Response:
    """Create a student login and profile. Used by POST /students and by admitting an applicant."""
    name = (data.get("name") or "").strip()
    register = (data.get("register_number") or "").strip()
    parent_name = (data.get("parent_name") or "").strip()
    parent_phone = (data.get("parent_phone") or "").strip()
    section_id = data.get("section_id")
    if not (name and register and parent_name and parent_phone and section_id):
        return _error("name, register_number, parent_name, parent_phone and section_id are required.")
    section = SchoolClass.objects.filter(pk=section_id).first() if str(section_id).isdigit() else None
    if not section:
        return _error("Choose a class and section.")
    if StudentProfile.objects.filter(register_number=register).exists():
        return _error("A student with this register number already exists.", status.HTTP_409_CONFLICT)
    given_pw = str(data.get("password") or "").strip()
    raw_pw = given_pw or DEFAULT_LOGIN_PASSWORD
    first, last = _split_name(name)
    with transaction.atomic():
        last_roll = (
            StudentProfile.objects.select_for_update().filter(school_class=section).order_by("-roll_number").first()
        )
        user = User.objects.create_user(
            username=_free_username(f"student_{register}"),
            password=raw_pw,
            role=Role.STUDENT,
            first_name=first,
            last_name=last,
            email=(data.get("email") or "").strip(),
            phone=(data.get("phone") or "").strip(),
        )
        sp = StudentProfile.objects.create(
            user=user,
            school_class=section,
            roll_number=(last_roll.roll_number + 1) if last_roll else 1,
            register_number=register,
            date_of_birth=data.get("date_of_birth") or None,
            gender=str(data.get("gender") or "").title(),
            address=data.get("address") or "",
            parent_name=parent_name,
            parent_phone=parent_phone,
            parent_email=(data.get("parent_email") or "").strip(),
            sslc_result=(data.get("sslc_result") or "").strip(),
            residence_status="RESIDENT" if data.get("residence_status") == "RESIDENT" else "NON_RESIDENT",
            admission_type=data.get("admission_type") or "1ST_PU",
            batch=Batch.objects.filter(pk=data["batch_id"]).first() if str(data.get("batch_id") or "").isdigit() else None,
        )
        ensure_parent_account(sp)
    return Response(
        {
            "success": True,
            "id": str(sp.id),
            "message": "Student created successfully.",
            "username": user.username,
            "temporaryPassword": None if given_pw else raw_pw,
        },
        status=status.HTTP_201_CREATED,
    )


class StudentListCreateView(APIView):
    def get_permissions(self):
        return [CanAdd() if self.request.method == "POST" else CanReadRoster()]

    def get(self, request):
        qs = StudentProfile.objects.select_related("user", "school_class__default_batch", "batch", "hostel_bed__room__campus")
        qs = _scoped(request, qs)
        section_id = request.query_params.get("section_id")
        if section_id:
            qs = qs.filter(school_class_id=section_id) if str(section_id).isdigit() else qs.none()
        class_id = request.query_params.get("class_id")
        if class_id:
            qs = qs.filter(school_class__standard="" if class_id == "Other" else class_id)
        batch_id = request.query_params.get("batch_id")
        if batch_id:
            qs = qs.filter(in_batch(None if batch_id == NO_STREAM else batch_id)) if (batch_id == NO_STREAM or str(batch_id).isdigit()) else qs.none()
        for param, field in (("residence_status", "residence_status"), ("admission_type", "admission_type")):
            if request.query_params.get(param):
                qs = qs.filter(**{field: request.query_params[param]})
        search = request.query_params.get("search")
        if search:
            qs = qs.filter(
                Q(register_number__icontains=search)
                | Q(user__phone__icontains=search)
                | Q(user__first_name__icontains=search)
                | Q(user__last_name__icontains=search)
            )
        students = [_summary(sp) for sp in qs.order_by("school_class__code", "roll_number")]
        return Response({"students": students, "total": len(students)})

    def post(self, request):
        return create_student(request.data or {})


def _student_for(request, pk):
    """The student if this user may see them, else None. Teachers only their sections; a student only themself."""
    sp = StudentProfile.objects.select_related("user", "school_class").filter(pk=pk).first()
    if not sp:
        return None
    role = request.user.role
    if role == Role.STUDENT:
        return sp if sp.user_id == request.user.id else None
    if role == Role.TEACHER and sp.school_class_id not in teacher_section_ids(request.user):
        return None
    return sp


class StudentDetailView(APIView):
    def get_permissions(self):
        if self.request.method == "PUT":
            return [CanEdit()]
        return [roles(Role.ADMIN, Role.PRINCIPAL, Role.HOD, Role.TEACHER, Role.STUDENT, Role.WARDEN, Role.HEAD_WARDEN, Role.EXAM_DEPARTMENT)()]

    def get(self, request, pk):
        sp = _student_for(request, pk)
        if not sp:
            return _error("Student not found.", status.HTTP_404_NOT_FOUND)
        return Response({"profile": _detail(sp), "documents": []})

    def put(self, request, pk):
        sp = _student_for(request, pk)
        if not sp:
            return _error("Student not found.", status.HTTP_404_NOT_FOUND)
        data = request.data or {}
        with transaction.atomic():
            u = sp.user
            if data.get("name") is not None:
                u.first_name, u.last_name = _split_name(str(data["name"]))
            if data.get("phone") is not None:
                u.phone = str(data["phone"]).strip()
            if data.get("email") is not None:
                u.email = str(data["email"]).strip()
            if "is_active" in data:
                u.is_active = bool(data["is_active"])
            u.save()
            for field in ("gender", "address", "parent_name", "parent_phone", "parent_email", "sslc_result"):
                if data.get(field) is not None:
                    setattr(sp, field, str(data[field]).strip())
            if "date_of_birth" in data:
                sp.date_of_birth = data["date_of_birth"] or None
            if data.get("residence_status") in ("RESIDENT", "NON_RESIDENT"):
                sp.residence_status = data["residence_status"]
            sp.save()
            if data.get("parent_phone") is not None:
                sp.parent_user = None  # a new number means a different parent account
                ensure_parent_account(sp)
        return Response({"success": True, "message": "Student profile updated successfully."})


class StudentMarksView(APIView):
    """One student's exams with their total marks, split into theory and competitive exams."""

    permission_classes = [roles(Role.ADMIN, Role.PRINCIPAL, Role.HOD, Role.TEACHER, Role.STUDENT)]

    def get(self, request, pk, category):
        sp = _student_for(request, pk)
        if not sp:
            return _error("Student not found.", status.HTTP_404_NOT_FOUND)
        if category not in ("theory", "competitive"):
            return _error("Invalid mark category.")
        marks = StudentMark.objects.select_related("exam_subject__exam").filter(student=sp)
        exams: dict[int, dict] = {}
        for m in marks:
            exam = m.exam_subject.exam
            if (exam.exam_type in COMPETITIVE_EXAM_TYPES) != (category == "competitive"):
                continue
            if category == "theory" and exam.exam_type == "Board Exam":
                continue
            row = exams.setdefault(
                exam.id,
                {"id": str(exam.id), "name": exam.name, "exam_type": exam.exam_type, "start_date": exam.start_date.isoformat(),
                 "total_obtained": 0.0, "total_max": 0.0},
            )
            row["total_max"] += float(m.exam_subject.max_marks)
            row["total_obtained"] += float(m.marks or 0)
        return Response({"exams": sorted(exams.values(), key=lambda e: e["start_date"], reverse=True)})


class StudentPhotoView(APIView):
    """Save a student's real photo. Teachers may do it only for their own sections."""

    permission_classes = [CanEdit]
    parser_classes = (MultiPartParser, FormParser)

    def post(self, request, pk):
        sp = _student_for(request, pk)
        if not sp:
            return _error("You cannot change this person's photo.", status.HTTP_403_FORBIDDEN)
        url, refused = save_posted_photo(request)
        if refused:
            return refused
        sp.photo_url = url
        sp.save(update_fields=["photo_url"])
        return Response({"success": True, "photoUrl": url})


class StudentPasswordView(APIView):
    """An administrator sets a new sign-in password for one student."""

    permission_classes = [CanResetPassword]

    def post(self, request, pk):
        sp = StudentProfile.objects.select_related("user").filter(pk=pk).first()
        if not sp:
            return _error("Student not found.", status.HTTP_404_NOT_FOUND)
        return reset_password(sp.user, sp.register_number, request.data)
