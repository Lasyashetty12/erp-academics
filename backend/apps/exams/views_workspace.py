"""Exam workspace API (/api/exam-workspace/*) for the Exam Management screen, and the /api/exam-management/*
routes the My exam duties, Invigilation scan and Exam seating screens call.

Everything is built on the shared models: SchoolClass sections write the exam, Room rows (placed on a
campus in Blueprint) seat it, TeacherProfile staff invigilate it and the live timetable decides who is free.
The client keeps its own ids as strings of these database ids. Request ids are "rq<id>", note ids "n<id>".
"""

import secrets
from datetime import date as Date
from datetime import timedelta

from django.core.exceptions import ValidationError
from django.db import transaction
from django.utils import timezone
from rest_framework import status
from rest_framework.response import Response
from rest_framework.views import APIView

from apps.academics.models import Department, Room, SchoolClass, StaffType, StudentProfile, TeacherProfile
from apps.accounts.models import Role
from apps.common.permissions import roles

from apps.campus.notify import notify

from . import workspace_rules as rules
from .models import (
    ExamDuty,
    ExamDutyRequest,
    ExamNote,
    ExamNoteRead,
    ExamPlan,
    ExamPlanRoom,
    ExamPlanSeat,
    ExamStudentAttendance,
)

EXAM_OFFICE = (Role.ADMIN, Role.PRINCIPAL, Role.EXAM_DEPARTMENT)
STAFF = EXAM_OFFICE + (Role.HOD, Role.TEACHER)
IsExamStaff = roles(*STAFF)
IsExamOffice = roles(*EXAM_OFFICE)
CanScan = roles(Role.ADMIN, Role.PRINCIPAL, Role.EXAM_DEPARTMENT, Role.FLOOR_ATTENDER)
QR_SECONDS = 30
QR_OPENS_BEFORE = timedelta(minutes=60)


def _error(message, code=status.HTTP_400_BAD_REQUEST):
    return Response({"error": message}, status=code)


def _subject(department_name):
    from apps.campus.views_workspace import subject_of

    return subject_of(department_name)


def _me(user):
    """The signed-in person as the exam screens see them: role, staff id and department (subject name)."""
    tp = getattr(user, "teacher_profile", None)
    dept = None
    if tp is not None and user.role == Role.HOD:
        headed = Department.objects.filter(hod=tp).first()
        dept = _subject(headed.name if headed else tp.department)
    return {"role": user.role, "teacher": tp, "staffId": str(tp.id) if tp else None, "department": dept}


def current_plan():
    """The exam the screens work on: the most recently saved one."""
    return ExamPlan.objects.order_by("-created_at", "-id").first()


def _hhmm(t):
    return t.strftime("%H:%M")


def plan_payload(plan):
    if plan is None:
        return None
    rooms = list(plan.plan_rooms.all())
    return {
        "id": str(plan.id),
        "name": plan.name,
        "date": plan.date.isoformat(),
        "start": _hhmm(plan.start_time),
        "durationMin": plan.duration_min,
        "campus": str(plan.campus_id) if plan.campus_id else "",
        "syllabus": plan.syllabus,
        "pattern": plan.pattern,
        "sectionIds": [str(i) for i in plan.sections.order_by("id").values_list("id", flat=True)],
        "papers": plan.papers or [],
        "roomIds": [str(r.room_id) for r in rooms],
        "demand": {r.department: r.duties.count() for r in plan.duty_requests.all()},
    }


def requests_payload(plan):
    if plan is None:
        return []
    section_ids = [str(i) for i in plan.sections.values_list("id", flat=True)]
    out = []
    for req in plan.duty_requests.prefetch_related("duties__room"):
        duties = list(req.duties.all())
        out.append(
            {
                "id": f"rq{req.id}",
                "examName": plan.name,
                "date": plan.date.isoformat(),
                "start": _hhmm(plan.start_time),
                "durationMin": plan.duration_min,
                "sectionIds": section_ids,
                "dept": req.department,
                "count": len(duties),
                "roomIds": [str(d.room_id) for d in duties],
                "roomNames": [d.room.name for d in duties],
                "status": req.status,
                "staffIds": [str(d.teacher_id) for d in duties if d.teacher_id],
                "createdAt": int(req.created_at.timestamp() * 1000),
                "assignedAt": int(req.assigned_at.timestamp() * 1000) if req.assigned_at else None,
            }
        )
    return out


def _visible_notes(user, me):
    qs = ExamNote.objects.all()
    if user.role in (Role.ADMIN, Role.PRINCIPAL):
        return qs
    if user.role == Role.EXAM_DEPARTMENT:
        return qs.filter(audience=ExamNote.Audience.EXAM)
    tp = me["teacher"]
    if tp is None:
        return qs.none()
    mine = qs.filter(audience=ExamNote.Audience.STAFF, teacher=tp)
    if user.role == Role.HOD and me["department"]:
        mine = mine | qs.filter(audience=ExamNote.Audience.HOD, department=me["department"])
    return mine


def notes_payload(user, me):
    notes = list(_visible_notes(user, me)[:300])
    read = set(ExamNoteRead.objects.filter(user=user, note__in=notes).values_list("note_id", flat=True))
    return [
        {
            "id": f"n{n.id}",
            "to": n.audience,
            "dept": n.department or None,
            "staffId": str(n.teacher_id) if n.teacher_id else None,
            "reqId": f"rq{n.request_id}" if n.request_id else None,
            "roomId": str(n.room_id) if n.room_id else None,
            "text": n.text,
            "ts": int(n.created_at.timestamp() * 1000),
            "read": n.id in read,
        }
        for n in notes
    ]


def state_payload(user):
    me = _me(user)
    plan = current_plan()
    attendance = {}
    if plan is not None:
        attendance = {str(a.student_id): a.status.lower() for a in plan.student_attendance.all()}
    return {
        "me": {"role": me["role"], "staffId": me["staffId"], "department": me["department"]},
        "plan": plan_payload(plan),
        "requests": requests_payload(plan),
        "notes": notes_payload(user, me),
        "attendance": attendance,
    }


class StateView(APIView):
    permission_classes = [IsExamStaff]

    def get(self, request):
        return Response(state_payload(request.user))


def _clean_papers(raw, section_ids):
    """The papers of an exam: each a saved Question Paper Generator paper with the classes that write it."""
    if not raw:
        return []
    if not isinstance(raw, list) or len(raw) > 20:
        raise ValueError("Choose up to 20 papers.")
    from qpaper.models import Paper

    out, seen_papers, seen_sections = [], set(), set()
    for item in raw:
        pid = str((item or {}).get("id") or "")
        try:
            paper = Paper.objects.filter(pk=pid).first()
        except (ValueError, ValidationError):
            paper = None
        if paper is None:
            raise ValueError("A chosen question paper was deleted. Choose the papers again.")
        if pid in seen_papers:
            raise ValueError(f"{paper.name} is chosen twice.")
        seen_papers.add(pid)
        sections = [int(s) for s in (item or {}).get("sectionIds") or [] if str(s).isdigit()]
        if not sections:
            raise ValueError(f"Choose the classes that write {paper.name}.")
        if set(sections) - section_ids:
            raise ValueError(f"{paper.name} has a class that is not part of this exam.")
        clash = seen_sections & set(sections)
        if clash:
            raise ValueError("A class cannot write two papers in the same exam.")
        seen_sections |= set(sections)
        out.append({"id": pid, "name": paper.name, "durationMin": paper.duration_min, "sectionIds": [str(s) for s in sections]})
    if seen_sections != section_ids:
        raise ValueError("Every class of the exam must write one of the chosen papers.")
    return out


def _clean_plan(data):
    name = str(data.get("name") or "").strip()[:128]
    if not name:
        raise ValueError("Enter the exam name.")
    try:
        plan_date = Date.fromisoformat(str(data.get("date"))[:10])
    except ValueError:
        raise ValueError("Enter the exam date.") from None
    start = rules.parse_hhmm(data.get("start"))
    if start is None:
        raise ValueError("Enter the start time.")
    try:
        duration = int(data.get("durationMin"))
    except (TypeError, ValueError):
        raise ValueError("Choose how long the exam is.") from None
    if not 5 <= duration <= 600:
        raise ValueError("The exam must last between 5 minutes and 10 hours.")
    section_ids = [int(s) for s in data.get("sectionIds") or [] if str(s).isdigit()]
    papers = _clean_papers(data.get("papers"), set(section_ids))
    if papers:
        duration = max(p["durationMin"] for p in papers)  # the exam lasts as long as its longest paper
    room_ids = [int(r) for r in data.get("roomIds") or [] if str(r).isdigit()]
    if not section_ids:
        raise ValueError("Choose at least one class.")
    if not room_ids:
        raise ValueError("Choose at least one room.")
    sections = list(SchoolClass.objects.filter(id__in=section_ids))
    rooms = {r.id: r for r in Room.objects.filter(id__in=room_ids)}
    if len(sections) != len(set(section_ids)) or len(rooms) != len(set(room_ids)):
        raise ValueError("A class or room was removed. Open the exam set up again.")
    from apps.campus.models import Campus

    campus_id = str(data.get("campus") or "")
    campus = Campus.objects.filter(pk=campus_id, kind=Campus.Kind.COLLEGE).first() if campus_id.isdigit() else None
    return {
        "name": name, "date": plan_date, "start": start, "duration": duration,
        "syllabus": data.get("syllabus") if data.get("syllabus") in ExamPlan.Syllabus.values else "2nd",
        "pattern": data.get("pattern") if data.get("pattern") in ExamPlan.Pattern.values else "zigzag",
        "sections": sections, "rooms": [rooms[r] for r in room_ids], "campus": campus, "papers": papers,
    }


def _check_room_clash(cleaned, exclude_plan_id):
    begin, end = rules.window(cleaned["date"], cleaned["start"], cleaned["duration"])
    room_ids = {r.id for r in cleaned["rooms"]}
    for other in ExamPlan.objects.filter(date=cleaned["date"]).exclude(pk=exclude_plan_id):
        if rules.overlaps(begin, end, *rules.plan_window(other)):
            clash = other.plan_rooms.filter(room_id__in=room_ids).select_related("room").first()
            if clash:
                raise ValueError(f"{clash.room.name} is already used by {other.name} at that time.")


def _save_seats(plan, seats, cleaned):
    """Seats as the screen computed them. Every student must belong to an exam class and sit in an exam room."""
    section_ids = {s.id for s in cleaned["sections"]}
    room_ids = {r.id for r in cleaned["rooms"]}
    students = {
        sp.id: sp for sp in StudentProfile.objects.filter(school_class_id__in=section_ids, user__is_active=True)
    }
    rows, seen, places = [], set(), set()
    for s in seats or []:
        sid, rid = str(s.get("studentId", "")), str(s.get("roomId", ""))
        if not (sid.isdigit() and rid.isdigit()):
            continue
        sid, rid = int(sid), int(rid)
        try:
            bench, seat = int(s.get("bench")), int(s.get("seat"))
        except (TypeError, ValueError):
            continue
        if sid not in students or rid not in room_ids or sid in seen or (rid, bench, seat) in places:
            raise ValueError("The seating does not match the classes and rooms. Open the exam set up again.")
        seen.add(sid)
        places.add((rid, bench, seat))
        rows.append(
            ExamPlanSeat(plan=plan, student_id=sid, room_id=rid, bench=bench, seat=seat,
                         label=str(s.get("label") or "")[:16], paper=s.get("group") if s.get("group") in ("1st", "2nd") else "2nd")
        )
    ExamPlanSeat.objects.filter(plan=plan).delete()
    ExamPlanSeat.objects.bulk_create(rows)


def _sync_calendar(plan):
    from apps.campus.models import CalendarEvent

    CalendarEvent.objects.update_or_create(
        exam_plan=plan,
        defaults={
            "title": plan.name,
            "description": f"Exam from {_hhmm(plan.start_time)} for {plan.duration_min} minutes.",
            "event_date": plan.date,
            "end_date": None,
            "event_type": CalendarEvent.Type.EXAM,
        },
    )


def _announce_exam(plan, by, new):
    """Tell the students of the chosen classes and all staff that an exam was set up or changed."""
    from apps.accounts.models import Role
    from apps.campus.notify import notify, students_of, users_with_roles

    when = f"{plan.date:%d %b %Y}, {_hhmm(plan.start_time)}"
    head = f"{'Exam scheduled' if new else 'Exam updated'}: {plan.name}"
    body = f"{when} · {plan.duration_min} minutes."
    notify(students_of(plan.sections.values_list("id", flat=True), exclude=by), head, body, "tests")
    staff = (Role.ADMIN, Role.PRINCIPAL, Role.HOD, Role.TEACHER, Role.EXAM_DEPARTMENT)
    notify(users_with_roles(staff, exclude=by), head, body, "exam-management")


class PlanView(APIView):
    """PUT {"plan": {...}, "seats": [...]} saves the exam (replacing the current one); DELETE removes it."""

    permission_classes = [IsExamStaff]

    def put(self, request):
        if request.user.role not in EXAM_OFFICE:
            return _error("Only Exam Management can set up an exam.", status.HTTP_403_FORBIDDEN)
        data = request.data or {}
        current = current_plan()
        try:
            cleaned = _clean_plan(data.get("plan") or {})
            with transaction.atomic():
                plan = current or ExamPlan(created_by=request.user)
                before = (plan.name, plan.date, plan.start_time) if plan.pk else None
                if current is not None:
                    # A different exam (new name or date) is a new plan; the old one stays in the history.
                    same = current.name == cleaned["name"] and current.date == cleaned["date"]
                    if not same:
                        plan = ExamPlan(created_by=request.user)
                        before = None
                _check_room_clash(cleaned, plan.pk)
                plan.name, plan.date, plan.start_time = cleaned["name"], cleaned["date"], cleaned["start"]
                plan.duration_min, plan.syllabus, plan.pattern = cleaned["duration"], cleaned["syllabus"], cleaned["pattern"]
                plan.campus = cleaned["campus"]
                plan.papers = cleaned["papers"]
                plan.save()
                plan.sections.set(cleaned["sections"])
                kept = [r.id for r in cleaned["rooms"]]
                ExamPlanRoom.objects.filter(plan=plan).delete()
                ExamPlanRoom.objects.bulk_create([ExamPlanRoom(plan=plan, room_id=r, position=i) for i, r in enumerate(kept)])
                ExamDutyRequest.objects.filter(plan=plan).exclude(duties__room_id__in=kept).delete()
                _save_seats(plan, data.get("seats"), cleaned)
                _sync_calendar(plan)
                from apps.online_tests.exam_sync import sync_exam_tests

                sync_exam_tests(plan, request.user)
                if before != (plan.name, plan.date, plan.start_time):
                    _announce_exam(plan, request.user, new=before is None)
        except ValueError as exc:
            return _error(str(exc))
        return Response(state_payload(request.user))

    def delete(self, request):
        if request.user.role not in EXAM_OFFICE:
            return _error("Only Exam Management can remove an exam.", status.HTTP_403_FORBIDDEN)
        plan = current_plan()
        if plan is not None:
            from apps.online_tests.exam_sync import remove_exam_tests

            remove_exam_tests(plan)
            plan.delete()
        return Response(state_payload(request.user))


def _teaching_staff():
    return TeacherProfile.objects.filter(staff_type=StaffType.TEACHING, user__is_active=True)


class RequestsView(APIView):
    """PUT {"requests": [...]} replaces the current exam's duty requests (one per department, one room each)."""

    permission_classes = [IsExamOffice]

    def put(self, request):
        plan = current_plan()
        if plan is None:
            return _error("Save the exam first.")
        items = (request.data or {}).get("requests")
        if not isinstance(items, list):
            return _error("Send the requests as a list.")
        plan_rooms = set(plan.plan_rooms.values_list("room_id", flat=True))
        used = set()
        cleaned = []
        for item in items:
            dept = str(item.get("dept") or "").strip()[:64]
            room_ids = [int(r) for r in item.get("roomIds") or [] if str(r).isdigit()]
            if not dept or not room_ids:
                continue
            if set(room_ids) - plan_rooms or used & set(room_ids):
                return _error("Each room needs exactly one invigilator from one department.")
            used.update(room_ids)
            cleaned.append((dept, room_ids))
        with transaction.atomic():
            ExamDutyRequest.objects.filter(plan=plan).delete()
            for dept, room_ids in cleaned:
                req = ExamDutyRequest.objects.create(plan=plan, department=dept)
                ExamDuty.objects.bulk_create(
                    [ExamDuty(plan=plan, request=req, room_id=r, position=i) for i, r in enumerate(room_ids)]
                )
        for dept, room_ids in cleaned:
            heads = [d.hod.user for d in Department.objects.filter(hod__isnull=False).select_related("hod__user") if _subject(d.name) == dept]
            if heads:
                notify(heads, f"Duty request: {len(room_ids)} invigilator(s) for {plan.name}",
                       f"{plan.date:%d %b %Y}, {plan.start_time:%H:%M}. Pick free faculty from {dept}.", "invigilator-requests")
        return Response(state_payload(request.user))


class AssignView(APIView):
    """POST {"staffIds": [...]}: the HOD (or the exam office) picks one free teacher per room."""

    permission_classes = [IsExamStaff]

    def post(self, request, pk):
        req = ExamDutyRequest.objects.select_related("plan").filter(pk=pk).first()
        if req is None:
            return _error("This request was removed. Open Duty requests again.", status.HTTP_404_NOT_FOUND)
        me = _me(request.user)
        if request.user.role not in EXAM_OFFICE and not (request.user.role == Role.HOD and me["department"] == req.department):
            return _error(f"Only the {req.department} HOD can assign this request.", status.HTTP_403_FORBIDDEN)
        ids = [int(s) for s in (request.data or {}).get("staffIds") or [] if str(s).isdigit()]
        duties = list(req.duties.order_by("position"))
        if len(ids) != len(duties) or len(set(ids)) != len(ids):
            return _error(f"Pick {len(duties)} different faculty.")
        teachers = {t.id: t for t in _teaching_staff().select_related("user").filter(id__in=ids)}
        if len(teachers) != len(ids):
            return _error("Only active teaching staff can invigilate.")
        plan = req.plan
        in_class = rules.teachers_in_class(plan)
        on_duty = rules.teachers_on_other_duty(plan)
        same_exam = set(
            ExamDuty.objects.filter(plan=plan, teacher_id__in=ids).exclude(request=req).values_list("teacher_id", flat=True)
        )
        for tid in ids:
            name = teachers[tid].user.full_name
            if tid in in_class:
                return _error(f"{name} has a class ({in_class[tid]}) during the exam.", status.HTTP_409_CONFLICT)
            if tid in on_duty:
                return _error(f"{name} already invigilates {on_duty[tid]} at that time.", status.HTTP_409_CONFLICT)
            if tid in same_exam:
                return _error(f"{name} already invigilates another room in this exam.", status.HTTP_409_CONFLICT)
        with transaction.atomic():
            for duty, tid in zip(duties, ids):
                duty.teacher_id = tid
                duty.attendance = ExamDuty.Attendance.PENDING
                duty.qr_token = None
                duty.save(update_fields=["teacher", "attendance", "qr_token", "updated_at"])
            req.status, req.assigned_at, req.assigned_by = ExamDutyRequest.Status.ASSIGNED, timezone.now(), request.user
            req.save(update_fields=["status", "assigned_at", "assigned_by", "updated_at"])
        for duty, tid in zip(duties, ids):
            notify([teachers[tid].user], f"Invigilation duty: {duty.room.name} · {plan.name}",
                   f"{plan.date:%d %b %Y}, {plan.start_time:%H:%M}, {plan.duration_min} minutes.", "my-exam-duty")
        return Response(state_payload(request.user))


class NotesView(APIView):
    """POST {"notes": [{to, dept?, staffId?, roomId?, text}]} adds notifications to the current exam."""

    permission_classes = [IsExamStaff]

    def post(self, request):
        plan = current_plan()
        items = (request.data or {}).get("notes")
        if not isinstance(items, list):
            return _error("Send the notes as a list.")
        rows = []
        for n in items[:100]:
            to = n.get("to")
            text = str(n.get("text") or "").strip()[:1000]
            if to not in ExamNote.Audience.values or not text:
                continue
            sid, rid = str(n.get("staffId") or ""), str(n.get("roomId") or "")
            dept = str(n.get("dept") or "")[:64]
            req = None
            if plan is not None and dept:
                req = ExamDutyRequest.objects.filter(plan=plan, department=dept).first()
            rows.append(
                ExamNote(
                    audience=to, department=dept, plan=plan, request=req, text=text,
                    teacher_id=int(sid) if sid.isdigit() and TeacherProfile.objects.filter(pk=sid).exists() else None,
                    room_id=int(rid) if rid.isdigit() and Room.objects.filter(pk=rid).exists() else None,
                )
            )
        ExamNote.objects.bulk_create(rows)
        return Response(state_payload(request.user))


class NotesReadView(APIView):
    permission_classes = [IsExamStaff]

    def post(self, request):
        ids = [int(str(i)[1:]) for i in (request.data or {}).get("ids") or [] if str(i)[1:].isdigit()]
        me = _me(request.user)
        visible = _visible_notes(request.user, me).filter(id__in=ids)
        ExamNoteRead.objects.bulk_create(
            [ExamNoteRead(note=n, user=request.user) for n in visible], ignore_conflicts=True
        )
        return Response({"read": len(ids)})


# ---------- /exam-management/* for My exam duties, Invigilation scan and Exam seating ----------


def _end(plan):
    return rules.plan_window(plan)[1]


def _papers_in_room(plan, room):
    """Which paper the students in this room write: 1st PU, 2nd PU, or both."""
    papers = set(ExamPlanSeat.objects.filter(plan=plan, room=room).values_list("paper", flat=True)) or {plan.syllabus}
    names = sorted("1st PU" if p == "1st" else "2nd PU" for p in papers)
    return " & ".join(dict.fromkeys(names))


def _duty_row(d):
    plan, room = d.plan, d.room
    place = getattr(room, "campus_place", None)
    begin, end = rules.plan_window(plan)
    return {
        "assignment_id": str(d.id),
        "session_id": str(plan.id),
        "room_id": str(room.id),
        "room_number": room.name,
        "floor": room.floor,
        "exam_date": plan.date.isoformat(),
        "start_time": begin.strftime("%H:%M"),
        "end_time": end.strftime("%H:%M"),
        "reporting_time": (begin - timedelta(minutes=30)).strftime("%H:%M"),
        "subject_name": plan.name,
        "exam_name": plan.name,
        "pu_level": _papers_in_room(plan, room),
        "instructions": None,
        "benches": place.benches if place else 0,
        "seats_per_bench": place.per_bench if place else 0,
        "duty_attendance_status": d.attendance,
        "duty_marked_at": d.checked_at.isoformat() if d.checked_at else None,
    }


class MyDutiesView(APIView):
    permission_classes = [IsExamStaff]

    def get(self, request):
        tp = getattr(request.user, "teacher_profile", None)
        if tp is None:
            return Response({"duties": []})
        duties = ExamDuty.objects.select_related("plan", "room__campus_place").filter(teacher=tp).order_by("-plan__date", "-plan__start_time")
        return Response({"duties": [_duty_row(d) for d in duties]})


class DutyQrView(APIView):
    """A fresh one-time code for the teacher's own duty, valid for 30 seconds, from an hour before the exam."""

    permission_classes = [IsExamStaff]

    def post(self, request, pk):
        tp = getattr(request.user, "teacher_profile", None)
        duty = ExamDuty.objects.select_related("plan").filter(pk=pk, teacher=tp).first() if tp else None
        if duty is None:
            return _error("This duty is not yours.", status.HTTP_404_NOT_FOUND)
        if duty.attendance == ExamDuty.Attendance.PRESENT:
            return _error("You are already marked present for this duty.", status.HTTP_409_CONFLICT)
        begin, end = rules.plan_window(duty.plan)
        now = timezone.localtime().replace(tzinfo=None)
        if now < begin - QR_OPENS_BEFORE or now > end:
            return _error("The duty code opens an hour before the exam and closes when it ends.", status.HTTP_409_CONFLICT)
        duty.qr_token = secrets.token_urlsafe(24)
        duty.qr_valid_until = timezone.now() + timedelta(seconds=QR_SECONDS)
        duty.save(update_fields=["qr_token", "qr_valid_until", "updated_at"])
        return Response({"token": duty.qr_token, "validUntil": duty.qr_valid_until.isoformat()})


class ScanView(APIView):
    permission_classes = [CanScan]

    def post(self, request):
        token = str((request.data or {}).get("token") or "").strip()
        if not token:
            return _error("Scan the invigilator's duty QR code.")
        duty = ExamDuty.objects.select_related("plan", "room", "teacher__user").filter(qr_token=token).first()
        if duty is None:
            return _error("This QR code is not valid. Ask the invigilator to show the code again.", status.HTTP_404_NOT_FOUND)
        result = {
            "teacherName": duty.teacher.user.full_name if duty.teacher else "",
            "roomNumber": duty.room.name,
            "subjectName": duty.plan.name,
            "examName": duty.plan.name,
        }
        if duty.attendance == ExamDuty.Attendance.PRESENT:
            return Response({"success": True, "alreadyMarked": True, "message": "Already marked present.", **result})
        if duty.qr_valid_until is None or duty.qr_valid_until < timezone.now():
            return _error("This QR code has expired. Ask the invigilator to show the new one.", status.HTTP_409_CONFLICT)
        duty.attendance, duty.checked_at, duty.checked_by = ExamDuty.Attendance.PRESENT, timezone.now(), request.user
        duty.qr_token = None
        duty.save(update_fields=["attendance", "checked_at", "checked_by", "qr_token", "updated_at"])
        return Response({"success": True, "alreadyMarked": False, "message": "Invigilator marked present.", **result})


def _may_mark(user, plan, room_id=None):
    if user.role in EXAM_OFFICE:
        return True
    tp = getattr(user, "teacher_profile", None)
    if tp is None:
        return False
    duties = ExamDuty.objects.filter(plan=plan, teacher=tp)
    return duties.filter(room_id=room_id).exists() if room_id is not None else duties.exists()


def _seat_rows(plan):
    marks = {a.student_id: a for a in plan.student_attendance.select_related("marked_by")}
    rows = []
    for s in plan.plan_seats.select_related("student__user", "student__school_class", "room"):
        sp, a = s.student, marks.get(s.student_id)
        sc = sp.school_class
        rows.append(
            {
                "id": str(s.id),
                "student_id": str(sp.id),
                "student_name": sp.user.full_name,
                "register_number": sp.register_number or str(sp.roll_number),
                "class_id": sc.standard or "Other",
                "section_id": str(sc.id),
                "class_name": sc.name,
                "section_name": sc.section or sc.code,
                "bench_number": s.bench,
                "seat_number": s.seat,
                "room_number": s.room.name,
                "attendance_status": a.status if a and a.status != "LEAVE" else ("ABSENT" if a else "PENDING"),
                "marked_by_name": a.marked_by.full_name if a and a.marked_by else None,
                "marked_at": a.marked_at.isoformat() if a else None,
            }
        )
    return rows


class SessionSeatingView(APIView):
    permission_classes = [IsExamStaff]

    def get(self, request, pk):
        plan = ExamPlan.objects.filter(pk=pk).first()
        if plan is None:
            return _error("Exam not found.", status.HTTP_404_NOT_FOUND)
        if not _may_mark(request.user, plan):
            return _error("Only this exam's invigilators can open its seating.", status.HTTP_403_FORBIDDEN)
        return Response({"seating": _seat_rows(plan)})


def _mark(plan, seat_id, new_status, user):
    seat = plan.plan_seats.filter(pk=seat_id).first() if str(seat_id).isdigit() else None
    if seat is None:
        raise ValueError("That seat is not in this exam.")
    if new_status not in ("PRESENT", "ABSENT"):
        raise ValueError("status must be PRESENT or ABSENT.")
    if not _may_mark(user, plan, seat.room_id):
        raise PermissionError("Only the invigilator of that room can mark it.")
    ExamStudentAttendance.objects.update_or_create(
        plan=plan, student_id=seat.student_id, defaults={"status": new_status, "marked_by": user}
    )


class SessionAttendanceView(APIView):
    permission_classes = [IsExamStaff]

    def post(self, request, pk):
        plan = ExamPlan.objects.filter(pk=pk).first()
        if plan is None:
            return _error("Exam not found.", status.HTTP_404_NOT_FOUND)
        data = request.data or {}
        try:
            _mark(plan, data.get("allocation_id"), data.get("status"), request.user)
        except ValueError as exc:
            return _error(str(exc))
        except PermissionError as exc:
            return _error(str(exc), status.HTTP_403_FORBIDDEN)
        return Response({"success": True})


class SessionAttendanceBulkView(APIView):
    permission_classes = [IsExamStaff]

    def post(self, request, pk):
        plan = ExamPlan.objects.filter(pk=pk).first()
        if plan is None:
            return _error("Exam not found.", status.HTTP_404_NOT_FOUND)
        updates = (request.data or {}).get("updates")
        if not isinstance(updates, list):
            return _error("Send the updates as a list.")
        try:
            with transaction.atomic():
                for u in updates:
                    _mark(plan, u.get("allocation_id"), u.get("status"), request.user)
        except ValueError as exc:
            return _error(str(exc))
        except PermissionError as exc:
            return _error(str(exc), status.HTTP_403_FORBIDDEN)
        return Response({"success": True, "updated": len(updates)})


def _seating_entries(student):
    today = timezone.localdate()
    out = []
    for s in ExamPlanSeat.objects.select_related("plan", "room").filter(student=student, plan__date__gte=today).order_by("plan__date"):
        plan = s.plan
        begin, end = rules.plan_window(plan)
        out.append(
            {
                "student_id": str(student.id),
                "student_name": student.user.full_name,
                "exam_name": plan.name,
                "pu_level": "1st PU" if s.paper == "1st" else "2nd PU",
                "instructions": None,
                "exam_date": plan.date.isoformat(),
                "start_time": begin.strftime("%H:%M"),
                "end_time": end.strftime("%H:%M"),
                "reporting_time": (begin - timedelta(minutes=30)).strftime("%H:%M"),
                "subject_name": plan.name,
                "room_number": s.room.name,
                "floor": s.room.floor,
                "bench_number": s.bench,
                "seat_number": s.seat,
            }
        )
    return out


class MySeatingView(APIView):
    permission_classes = [roles(Role.STUDENT)]

    def get(self, request):
        sp = StudentProfile.objects.select_related("user").filter(user=request.user).first()
        return Response({"seating": _seating_entries(sp) if sp else []})


class ChildSeatingView(APIView):
    """Parents are not linked to student records in this database yet, so there is nothing to show."""

    permission_classes = [roles(Role.PARENT)]

    def get(self, request):
        return Response({"seating": []})
