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
    for sp in StudentProfile.objects.select_related("user", "parent_user").order_by("school_class_id", "roll_number"):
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
                "parentUser": sp.parent_user.username if sp.parent_user_id else "",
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

CanSeeOutpass = roles(Role.ADMIN, Role.PRINCIPAL, Role.WARDEN, Role.HEAD_WARDEN, Role.GATE_STAFF, Role.PARENT)
DECIDERS = (Role.ADMIN, Role.PRINCIPAL, Role.HEAD_WARDEN)
MAKERS = (Role.ADMIN, Role.PRINCIPAL, Role.WARDEN, Role.HEAD_WARDEN)
PICKUP = (Role.ADMIN, Role.PRINCIPAL, Role.WARDEN, Role.HEAD_WARDEN, Role.GATE_STAFF)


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
        "byParent": bool(o.created_by_id and o.created_by_id == sp.parent_user_id),
        "released": o.released_at is not None,
        "releasedAt": o.released_at.isoformat() if o.released_at else None,
        "releasedBy": o.released_by.full_name if o.released_by else None,
        "parentName": sp.parent_name,
        "otpSent": bool(o.otp_request_id),
    }


def _outpasses():
    return Outpass.objects.select_related("student__user", "student__school_class", "created_by", "decided_by", "released_by")


def _bed_of(sp):
    """Where the student sleeps now: (block, floor, room, warden)."""
    bed = HostelBed.objects.select_related("room__campus").filter(student=sp).first()
    if bed is None:
        return "", "", "", ""
    room = bed.room
    floor = "Ground Floor" if room.floor == 0 else f"{room.floor}{'st' if room.floor == 1 else 'nd' if room.floor == 2 else 'rd' if room.floor == 3 else 'th'} Floor"
    name = room.name if not room.name[:1].isdigit() else f"Room {room.name}"
    return room.campus.name, floor, name, room.campus.in_charge or ""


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
        rows = _outpasses()
        if request.user.role == Role.PARENT:
            rows = rows.filter(student__parent_user=request.user)
        return Response({"outpasses": [serialize_outpass(o) for o in rows]})

    def put(self, request):
        items = (request.data or {}).get("outpasses")
        if not isinstance(items, list):
            return error("Send the outpasses as a list.")
        user = request.user
        is_parent = user.role == Role.PARENT
        existing = {o.number: o for o in Outpass.objects.all()}
        with transaction.atomic():
            for item in items:
                if not isinstance(item, dict):
                    continue
                number = str(item.get("id") or "")
                o = existing.get(number)
                if is_parent and o is not None:
                    continue  # a parent can only make requests, never change one
                sid = str(item.get("studentId") or "")
                if o is not None and str(o.student_id) != sid:
                    o = None  # the same number made on another device: this one gets a new number
                    number = ""
                if o is None:
                    if user.role not in MAKERS and not is_parent:
                        return error("Your role cannot make outpasses.", status.HTTP_403_FORBIDDEN)
                    sp = StudentProfile.objects.select_related("user").filter(pk=sid).first() if sid.isdigit() else None
                    if sp is None:
                        return error("Choose a student for the outpass.")
                    if is_parent and sp.parent_user_id != user.id:
                        return error("You can only ask for an outpass for your own child.", status.HTTP_403_FORBIDDEN)
                    if sp.residence_status != "RESIDENT":
                        return error("Outpasses are only for hostel residents.")
                    if not str(item.get("reason") or "").strip():
                        return error("Enter the reason for leaving.")
                    block, floor, room, warden = _bed_of(sp)
                    o = Outpass(
                        number=number if number and number not in existing else _next_number(),
                        student=sp,
                        reason=str(item.get("reason") or "")[:2000],
                        destination=str(item.get("destination") or "")[:255],
                        out_at=str(item.get("outAt") or "")[:32],
                        return_by=str(item.get("returnBy") or "")[:32],
                        guardian=sp.parent_name[:128],
                        parent_phone=sp.parent_phone[:32],
                        # The photo and the OTP are taken when the parent comes to pick the child up.
                        block=block[:128], floor=floor[:64], room=room[:64], warden_name=warden[:128],
                        created_by=user,
                    )
                    if not o.out_at or not o.return_by:
                        return error("Enter when the student leaves and when they return.")
                    o.save()
                    existing[o.number] = o
                    _notify_request(o, sp, user)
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
                    if "status" in changed:
                        _notify_decision(o)
        return Response({"outpasses": [serialize_outpass(o) for o in _outpasses()]})


def _notify_request(o, sp, by):
    from .notify import notify, users_with_roles

    who = "Parent" if by.role == Role.PARENT else "Warden"
    notify(users_with_roles([Role.HEAD_WARDEN], exclude=by), f"Outpass request: {sp.user.full_name}",
           f"{who} {by.full_name} asked for an outpass ({o.reason[:80]}). Waiting for your decision.", "gate-pass")


def _notify_decision(o):
    from .notify import notify

    sp = o.student
    users = [u for u in (sp.parent_user, sp.user) if u is not None]
    notify(users, f"Outpass {o.status.lower()}: {sp.user.full_name}", o.note or f"{o.number} was {o.status.lower()}.", "gate-pass")


class OutpassOtpView(APIView):
    """The OTP hub: the warden sends the code to the parent who has come to pick the child up."""

    permission_classes = [roles(*PICKUP)]

    def post(self, request, number):
        from .otp import OtpError, send_otp

        o = _outpasses().filter(number=number).first()
        if o is None:
            return error("Outpass not found.", status.HTTP_404_NOT_FOUND)
        if o.status != Outpass.Status.APPROVED:
            return error("The head warden has not approved this outpass yet.", status.HTTP_409_CONFLICT)
        if o.released_at:
            return error("The student has already left with this outpass.", status.HTTP_409_CONFLICT)
        sp = o.student
        from .otp import phone_e164

        from apps.academics.parents import ensure_parent_account

        # The parent's login is the number on the student's record: made and linked here if it is not yet.
        if sp.parent_user_id is None and ensure_parent_account(sp) is None:
            return error("There is no parent phone number on this student's record. Add it in the student's Personal Details.")
        # The code is read in the parent's app inbox, so the hub's phone check only needs a phone-shaped value.
        destination = phone_e164(sp.parent_phone) or "+919999999999"
        try:
            # The code goes to the parent's own app inbox (their Outpass page), where they read it out to the warden.
            rid, dev_code, expires_in = send_otp(f"parent-{sp.parent_user_id}", destination)
        except OtpError as exc:
            return error(str(exc), status.HTTP_502_BAD_GATEWAY)
        o.otp_request_id = rid
        o.save(update_fields=["otp_request_id", "updated_at"])
        out = {"sent": True, "to": f"{sp.parent_name or 'the parent'}'s app", "via": "app", "expiresIn": expires_in}
        if dev_code:
            out["devCode"] = dev_code  # only with DEBUG on and no OTP service key
        return Response(out)


class OutpassOtpCancelView(APIView):
    """The warden cancels the pickup: the code sent is no longer accepted."""

    permission_classes = [roles(*PICKUP)]

    def post(self, request, number):
        updated = Outpass.objects.filter(number=number, released_at__isnull=True).update(otp_request_id="")
        return Response({"cancelled": bool(updated)})


class OutpassReleaseView(APIView):
    """The parent says the code; with their photo the student is handed over."""

    permission_classes = [roles(*PICKUP)]

    def post(self, request, number):
        from .otp import OtpError, verify_otp

        o = _outpasses().filter(number=number).first()
        if o is None:
            return error("Outpass not found.", status.HTTP_404_NOT_FOUND)
        if o.status != Outpass.Status.APPROVED:
            return error("The head warden has not approved this outpass yet.", status.HTTP_409_CONFLICT)
        if o.released_at:
            return error("The student has already left with this outpass.", status.HTTP_409_CONFLICT)
        photo = str((request.data or {}).get("photo") or "")
        code = str((request.data or {}).get("code") or "").strip()
        if not photo:
            return error("Take the photo of the person picking the student up.")
        if not o.otp_request_id:
            return error("Send the OTP first.")
        if not code:
            return error("Enter the code the parent received.")
        try:
            ok = verify_otp(o.otp_request_id, code)
        except OtpError as exc:
            return error(str(exc), status.HTTP_502_BAD_GATEWAY)
        if not ok:
            return error("That code is not right.", status.HTTP_400_BAD_REQUEST)
        o.photo = photo[:400000]
        o.otp_verified = True
        o.released_at, o.released_by = timezone.now(), request.user
        o.save(update_fields=["photo", "otp_verified", "released_at", "released_by", "updated_at"])
        return Response({"outpass": serialize_outpass(_outpasses().get(pk=o.pk))})


class MyCodesView(APIView):
    """The pickup codes waiting in the signed-in parent's app inbox."""

    permission_classes = [roles(Role.PARENT)]

    def get(self, request):
        from .otp import OtpError, inbox_codes

        try:
            codes = inbox_codes(f"parent-{request.user.id}")
        except OtpError as exc:
            return error(str(exc), status.HTTP_502_BAD_GATEWAY)
        return Response({"codes": [{"code": c.get("code"), "expiresIn": c.get("expires_in"), "label": c.get("purpose_label") or "Pickup code"} for c in codes]})


class LinkParentView(APIView):
    """POST {"username"} links a parent's sign-in account to a student (DELETE-like: send an empty username to unlink)."""

    permission_classes = [roles(Role.ADMIN, Role.PRINCIPAL, Role.HEAD_WARDEN)]

    def post(self, request, student_id):
        from django.contrib.auth import get_user_model

        sp = StudentProfile.objects.filter(pk=student_id).first()
        if sp is None:
            return error("Student not found.", status.HTTP_404_NOT_FOUND)
        username = str((request.data or {}).get("username") or "").strip()
        if not username:
            sp.parent_user = None
        else:
            u = get_user_model().objects.filter(username__iexact=username, role=Role.PARENT).first()
            if u is None:
                return error("There is no parent account with that username.")
            sp.parent_user = u
        sp.save(update_fields=["parent_user", "updated_at"])
        return Response({"parent": sp.parent_user.username if sp.parent_user else None})


class MyChildrenView(APIView):
    """The hostel children linked to the signed-in parent, with where they stay."""

    permission_classes = [roles(Role.PARENT)]

    def get(self, request):
        out = []
        for sp in StudentProfile.objects.select_related("user", "school_class").filter(parent_user=request.user):
            block, floor, room, warden = _bed_of(sp)
            out.append({"id": str(sp.id), "name": sp.user.full_name, "section": sp.school_class.name,
                        "roll": sp.register_number or str(sp.roll_number), "hostel": sp.residence_status == "RESIDENT",
                        "block": block, "floor": floor, "room": room, "warden": warden})
        return Response({"children": out})
