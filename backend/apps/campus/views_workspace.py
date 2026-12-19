"""The shared data the older in-browser screens (Exam Management, Hostel, Gate pass, Blueprint) draw from.

Those screens keep their own data module (client/src/academic/sampleData.ts). GET /api/workspace/academics
fills it with the real staff, sections, students, live timetable and hostel beds, so every screen shows
the same people as Staffs, Students and Classes. Ids are the database ids as strings, the same ids the
Staffs and Students screens use, so "open details" links land on the right person.
"""

import re

from django.db import transaction
from django.utils import timezone
from rest_framework import status
from rest_framework.response import Response
from rest_framework.views import APIView

from apps.academics.models import Department, SchoolClass, StaffType, StudentProfile, Subject, TeacherProfile
from apps.accounts.models import Role
from apps.common.permissions import roles
from apps.timetable.models import PeriodSlot, TimetableEntry

from .common import IsStaff, error
from .hostel import bed_name
from .models import HostelBed, HostelRoom, Outpass

KNOWN_SUBJECTS = ["Physics", "Chemistry", "Mathematics", "Biology", "Computer Science", "English", "Kannada", "Hindi", "Sanskrit"]
DAY_INDEX = {"Monday": 0, "Tuesday": 1, "Wednesday": 2, "Thursday": 3, "Friday": 4, "Saturday": 5}
PCMB = ["Physics", "Chemistry", "Mathematics", "Biology"]


def subject_of(text: str) -> str:
    """"Physics Department" or "PHY Physics" -> "Physics". Unknown names come back without " Department"."""
    name = (text or "").strip()
    for known in KNOWN_SUBJECTS:
        if known.lower() in name.lower():
            return known
    if re.search(r"\bmaths?\b", name, re.I):
        return "Mathematics"
    return re.sub(r"\s*department\s*$", "", name, flags=re.I) or "Administration"


def _hhmm(text: str) -> str:
    m = re.fullmatch(r"\s*(\d{1,2}):(\d{2})\s*([AaPp][Mm])?\s*", text or "")
    if not m:
        return ""
    hour, minute, mer = int(m.group(1)), int(m.group(2)), (m.group(3) or "").upper()
    if mer == "PM" and hour < 12:
        hour += 12
    if mer == "AM" and hour == 12:
        hour = 0
    return f"{hour:02d}:{minute:02d}"


def period_times():
    """{(section_id, is_saturday, period): (start, end)} from the live generator grid, plus the fixed table."""
    from apps.academics.views_students import live_layouts

    fixed = {s.number: (_hhmm(s.start_time), _hhmm(s.end_time)) for s in PeriodSlot.objects.all()}
    return fixed, live_layouts()


def entry_times(entry, fixed, layouts):
    start, end = fixed.get(entry.period_number, ("", ""))
    layout = layouts.get(entry.school_class_id)
    if layout:
        made = layout["times"][entry.day_of_week == "Saturday"].get(entry.period_number)
        if made:
            start, end = _hhmm(made[0]), _hhmm(made[1])
    return start, end


def serialize_staff():
    hods = set(Department.objects.exclude(hod=None).values_list("hod_id", flat=True))
    out = []
    for tp in TeacherProfile.objects.select_related("user").filter(user__is_active=True).order_by("user__first_name", "id"):
        u = tp.user
        teaching = tp.staff_type == StaffType.TEACHING
        out.append(
            {
                "id": str(tp.id),
                "name": u.full_name,
                "gender": "Male",
                "role": "HOD" if tp.id in hods else ("Teacher" if teaching else "Non-Teaching"),
                "designation": tp.designation or ("Faculty" if teaching else tp.staff_category),
                "department": tp.department,
                "subject": subject_of(tp.department) if teaching else "Administration",
                "mobile": u.phone or "",
                "email": u.email or "",
                "empId": tp.employee_code,
                "qualification": tp.qualification,
                "experience": tp.experience_years,
                "region": "",
                "joined": tp.joining_date.isoformat() if tp.joining_date else "",
            }
        )
    return out


def _section_code(sc: SchoolClass) -> str:
    return sc.section or sc.code


def serialize_sections():
    subjects = {}
    for s in Subject.objects.order_by("school_class_id", "code"):
        name = subject_of(s.name)
        subjects.setdefault(s.school_class_id, [])
        if name not in subjects[s.school_class_id]:
            subjects[s.school_class_id].append(name)
    label = {"11": "11th", "12": "12th", "LT": "LT"}
    out = []
    for sc in SchoolClass.objects.select_related("default_batch").order_by("standard", "code"):
        stream = sc.stream or "PCMB"
        code = _section_code(sc)
        out.append(
            {
                "id": str(sc.id),
                "std": sc.standard or "Other",
                "stream": stream,
                "batch": sc.default_batch.name if sc.default_batch else "Regular",
                "code": code,
                "title": f"{label.get(sc.standard, sc.standard or sc.name)} - {stream} - {code}",
                "subjects": subjects.get(sc.id) or PCMB,
                "classTeacherId": "",
                "count": 0,
            }
        )
    return out


def serialize_students():
    beds = {
        b.student_id: b
        for b in HostelBed.objects.select_related("room__campus").filter(student__isnull=False)
    }
    out = []
    for sp in StudentProfile.objects.select_related("user").order_by("school_class_id", "roll_number"):
        u = sp.user
        bed = beds.get(sp.id)
        hostel = None
        warden = None
        if bed is not None:
            room = bed.room
            floor = "Ground Floor" if room.floor == 0 else f"{room.floor}{'st' if room.floor == 1 else 'nd' if room.floor == 2 else 'rd' if room.floor == 3 else 'th'} Floor"
            hostel = {
                "block": room.campus.name,
                "floor": floor,
                "room": room.name if not room.name[:1].isdigit() else f"Room {room.name}",
                "bed": bed_name(room.beds, bed.position),
                "campusId": str(room.campus_id),
                "roomId": str(room.id),
                "position": bed.position,
            }
            warden = {"name": room.campus.in_charge or "-", "phone": room.campus.phone}
        out.append(
            {
                "id": str(sp.id),
                "sectionId": str(sp.school_class_id),
                "no": sp.roll_number,
                "name": u.full_name,
                "roll": sp.register_number or str(sp.roll_number),
                "gender": "Female" if (sp.gender or "").strip().upper() == "FEMALE" else "Male",
                "sslc": sp.sslc_result,
                "hostel": hostel,
                "warden": warden,
                "fatherName": sp.parent_name,
                "fatherOccupation": "",
                "phone": sp.parent_phone,
                "dob": sp.date_of_birth.isoformat() if sp.date_of_birth else "",
                "blood": "",
                "active": u.is_active,
                "boarder": sp.residence_status == "RESIDENT",
                "deact": None,
                "ability": 0.5,
                "docs": [],
            }
        )
    return out


def serialize_timetable():
    fixed, layouts = period_times()
    rows = []
    entries = TimetableEntry.objects.select_related("subject", "room")
    for e in entries:
        start, end = entry_times(e, fixed, layouts)
        rows.append(
            {
                "entryId": e.id,
                "sectionId": str(e.school_class_id),
                "day": DAY_INDEX.get(e.day_of_week, 6),
                "period": e.period_number,
                "start": start,
                "end": end,
                "staffId": str(e.teacher_id),
                "subject": subject_of(e.subject.name),
                "room": e.room.name,
            }
        )
    return rows


class WorkspaceAcademicsView(APIView):
    permission_classes = [IsStaff]

    def get(self, request):
        return Response(
            {
                "staff": serialize_staff(),
                "sections": serialize_sections(),
                "students": serialize_students(),
                "timetable": serialize_timetable(),
            }
        )


# ---------- hostel: the room shuffle saves where everyone sleeps ----------

CanPlace = roles(Role.ADMIN, Role.PRINCIPAL, Role.WARDEN, Role.HEAD_WARDEN)


class HostelPlacementsView(APIView):
    """POST {"placements": [{"student_id", "room_id", "position"}]} moves students to those beds at once."""

    permission_classes = [CanPlace]

    def post(self, request):
        rows = (request.data or {}).get("placements")
        if not isinstance(rows, list) or not rows:
            return error("Send the new beds as placements.")
        wanted = {}
        for row in rows:
            sid, rid, pos = str(row.get("student_id", "")), str(row.get("room_id", "")), row.get("position")
            if not (sid.isdigit() and rid.isdigit() and isinstance(pos, int)):
                return error("Each placement needs a student, a room and a bed position.")
            wanted[int(sid)] = (int(rid), pos)
        with transaction.atomic():
            beds = {}
            for sid, (rid, pos) in wanted.items():
                bed = HostelBed.objects.select_for_update().filter(room_id=rid, position=pos).first()
                if bed is None:
                    return error("One of the beds no longer exists. Open the Hostel again.", status.HTTP_409_CONFLICT)
                beds[sid] = bed
            students = {sp.id: sp for sp in StudentProfile.objects.filter(id__in=wanted, residence_status="RESIDENT")}
            if len(students) != len(wanted):
                return error("Only hostel residents can be given a bed.")
            # Free every bed involved first, then fill them, so two students can swap.
            HostelBed.objects.filter(student_id__in=wanted).update(student=None)
            HostelBed.objects.filter(id__in=[b.id for b in beds.values()]).update(student=None)
            for sid, bed in beds.items():
                HostelBed.objects.filter(pk=bed.pk).update(student_id=sid)
        return Response({"moved": len(wanted)})


# ---------- gate pass (hostel outpass) ----------

CanSeeOutpass = roles(Role.ADMIN, Role.PRINCIPAL, Role.WARDEN, Role.HEAD_WARDEN, Role.GATE_STAFF)
DECIDERS = (Role.ADMIN, Role.PRINCIPAL, Role.HEAD_WARDEN)
MAKERS = (Role.ADMIN, Role.PRINCIPAL, Role.WARDEN, Role.HEAD_WARDEN)


def serialize_outpass(o: Outpass) -> dict:
    sp = o.student
    sc = sp.school_class
    return {
        "id": o.number,
        "studentId": str(sp.id),
        "name": sp.user.full_name,
        "roll": sp.register_number or str(sp.roll_number),
        "section": sc.name,
        "block": o.block,
        "floor": o.floor,
        "room": o.room,
        "wardenName": o.warden_name,
        "parentPhone": o.parent_phone,
        "reason": o.reason,
        "destination": o.destination,
        "outAt": o.out_at,
        "returnBy": o.return_by,
        "guardian": o.guardian,
        "guardianPhone": o.guardian_phone,
        "photo": o.photo,
        "otpVerified": o.otp_verified,
        "createdAt": o.created_at.isoformat(),
        "createdBy": o.created_by.full_name if o.created_by else "",
        "status": o.status,
        "decidedBy": o.decided_by.full_name if o.decided_by else None,
        "decidedAt": o.decided_at.isoformat() if o.decided_at else None,
        "note": o.note,
        "seen": o.seen,
    }


def _outpasses():
    return Outpass.objects.select_related("student__user", "student__school_class", "created_by", "decided_by")


def _next_number():
    year = timezone.localdate().year
    prefix = f"OP-{year}-"
    last = Outpass.objects.filter(number__startswith=prefix).order_by("-number").values_list("number", flat=True).first()
    n = int(last.rsplit("-", 1)[1]) + 1 if last and last.rsplit("-", 1)[1].isdigit() else 1
    return f"{prefix}{n:04d}"


class OutpassListView(APIView):
    """GET the list; PUT {"outpasses": [...]} saves new passes and changes, as the Gate pass screen sends them."""

    permission_classes = [CanSeeOutpass]

    def get(self, request):
        return Response({"outpasses": [serialize_outpass(o) for o in _outpasses()]})

    def put(self, request):
        items = (request.data or {}).get("outpasses")
        if not isinstance(items, list):
            return error("Send the outpasses as a list.")
        user = request.user
        existing = {o.number: o for o in Outpass.objects.all()}
        with transaction.atomic():
            for item in items:
                if not isinstance(item, dict):
                    continue
                number = str(item.get("id") or "")
                o = existing.get(number)
                sid = str(item.get("studentId") or "")
                if o is not None and str(o.student_id) != sid:
                    o = None  # the same number made on another device: this one gets a new number
                    number = ""
                if o is None:
                    if user.role not in MAKERS:
                        return error("Your role cannot make outpasses.", status.HTTP_403_FORBIDDEN)
                    sp = StudentProfile.objects.filter(pk=sid).first() if sid.isdigit() else None
                    if sp is None:
                        return error("Choose a student for the outpass.")
                    if sp.residence_status != "RESIDENT":
                        return error("Outpasses are only for hostel residents.")
                    if not str(item.get("reason") or "").strip():
                        return error("Enter the reason for leaving.")
                    o = Outpass(
                        number=number if number and number not in existing else _next_number(),
                        student=sp,
                        reason=str(item.get("reason") or "")[:2000],
                        destination=str(item.get("destination") or "")[:255],
                        out_at=str(item.get("outAt") or "")[:32],
                        return_by=str(item.get("returnBy") or "")[:32],
                        guardian=str(item.get("guardian") or "")[:128],
                        guardian_phone=str(item.get("guardianPhone") or "")[:32],
                        parent_phone=str(item.get("parentPhone") or "")[:32],
                        photo=str(item.get("photo") or "")[:400000],
                        otp_verified=bool(item.get("otpVerified")),
                        block=str(item.get("block") or "")[:128],
                        floor=str(item.get("floor") or "")[:64],
                        room=str(item.get("room") or "")[:64],
                        warden_name=str(item.get("wardenName") or "")[:128],
                        created_by=user,
                    )
                    o.save()
                    existing[o.number] = o
                    continue
                new_status = item.get("status")
                changed = []
                if new_status in Outpass.Status.values and new_status != o.status:
                    if user.role not in DECIDERS:
                        return error("Only the head warden or the principal can approve or reject.", status.HTTP_403_FORBIDDEN)
                    o.status, o.decided_by, o.decided_at = new_status, user, timezone.now()
                    o.note = str(item.get("note") or "")[:2000]
                    changed += ["status", "decided_by", "decided_at", "note"]
                if bool(item.get("seen")) and not o.seen and user.role in DECIDERS:
                    o.seen = True
                    changed.append("seen")
                if changed:
                    o.save(update_fields=changed + ["updated_at"])
        return Response({"outpasses": [serialize_outpass(o) for o in _outpasses()]})
