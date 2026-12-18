"""PU exam management (/api/exam-management/*): rooms, exams, seating, attendance, invigilation."""
from __future__ import annotations

import secrets
from collections import Counter, defaultdict
from datetime import date, datetime, timedelta

from django.db import transaction
from django.db.models import Count, F, Q
from django.utils import timezone
from drf_spectacular.utils import extend_schema
from rest_framework import serializers, status
from rest_framework.permissions import IsAuthenticated
from rest_framework.response import Response
from rest_framework.views import APIView

from apps.academics.models import ClassRoom, Section, StudentProfile, TeacherProfile, TimetableEntry
from apps.common.audit import log_audit
from apps.common.permissions import make_role_permission
from apps.core.models import AcademicYear, Department, Room
from apps.core.views import create_notification
from apps.exams.models import (
    ExamBatch,
    ExamInvigilatorAssignment,
    ExamInvigilatorRequest,
    ExamInvigilatorRequestSelection,
    ExamRoomAllocation,
    ExamRoomConfig,
    ExamSession,
    ExamStudentAllocation,
    PuExam,
)
from apps.exams.utils import EXAM_ROLES, as_row, batch_color, prefixed_id, user_teacher_id
from apps.workers.engines.exam_allocation import (
    BatchInfo,
    RoomInfo,
    assign_seats_in_room,
    generate_room_seat_slots,
    select_invigilators_automatic,
    select_rooms_automatic,
    summarize_allocation,
)
from apps.workers.tasks import dispatch_async, notify_exam_published_task, send_push_to_users_task

DICT_SCHEMA = {"200": serializers.DictField()}
IsExamDept = make_role_permission(*EXAM_ROLES)
IsExamDeptOrHod = make_role_permission(*EXAM_ROLES, "HOD")
IsGateKeeperOfInvigilation = make_role_permission("FLOOR_ATTENDER", "ADMIN", "PRINCIPAL")
DEFAULT_BENCHES = 15
DEFAULT_SEATS_PER_BENCH = 3


def _err(message: str, code: int = status.HTTP_400_BAD_REQUEST, **extra) -> Response:
    return Response({"error": message, **extra}, status=code)


def _is_pos_int(value) -> bool:
    return isinstance(value, int) and not isinstance(value, bool) and value > 0


def _branch(request) -> str:
    return request.query_params.get("branch_id") or request.user.branch_id


def _room_configs(room_ids) -> dict[str, ExamRoomConfig]:
    return {c.room_id: c for c in ExamRoomConfig.objects.filter(room_id__in=list(room_ids))}


def _benches(cfg: ExamRoomConfig | None) -> tuple[int, int, bool]:
    if cfg is None:
        return DEFAULT_BENCHES, DEFAULT_SEATS_PER_BENCH, True
    return int(cfg.benches), int(cfg.seats_per_bench), bool(cfg.is_available_for_exams)


def _session_with_exam(session_id: str) -> ExamSession | None:
    return ExamSession.objects.select_related("exam").filter(id=session_id).first()


# ---------------------------------------------------------------------------
# Allocation data loaders
# ---------------------------------------------------------------------------


def load_branch_rooms(branch_id: str) -> list[RoomInfo]:
    rooms = list(Room.objects.filter(branch_id=branch_id))
    cfgs = _room_configs(r.id for r in rooms)
    result = []
    for r in rooms:
        benches, spb, available = _benches(cfgs.get(r.id))
        result.append(RoomInfo(r.id, r.room_number, int(r.floor), benches, spb, available, r.campus or None))
    return result


def load_session_batches(exam_id: str) -> list[BatchInfo]:
    batches = list(ExamBatch.objects.select_related("class_ref", "section").filter(exam_id=exam_id))
    if not batches:
        return []
    student_q = Q()
    for b in batches:
        student_q |= Q(class_ref_id=b.class_ref_id, section_id=b.section_id)
    by_batch: dict[tuple[str, str], list[str]] = defaultdict(list)
    for sid, cid, secid in StudentProfile.objects.filter(student_q).order_by("register_number").values_list(
        "id", "class_ref_id", "section_id"
    ):
        by_batch[(cid, secid)].append(sid)
    return [
        BatchInfo(
            b.class_ref_id,
            b.section_id,
            f"{b.class_ref.name} {b.section.name}",
            by_batch.get((b.class_ref_id, b.section_id), []),
        )
        for b in batches
    ]


def load_conflicting_room_ids(branch_id: str, session: ExamSession) -> set[str]:
    return set(
        ExamRoomAllocation.objects.filter(
            room__branch_id=branch_id,
            exam_session__exam_date=session.exam_date,
            exam_session__start_time__lt=session.end_time,
            exam_session__end_time__gt=session.start_time,
        )
        .exclude(exam_session_id=session.id)
        .values_list("room_id", flat=True)
        .distinct()
    )


def priority_room_map(branch_id: str, batches: list[BatchInfo]) -> dict[str, str]:
    """Each batch's own classroom: explicit room-config assignment wins over timetable usage."""
    result: dict[str, str] = {}
    for b in batches:
        key = f"{b.class_id}:{b.section_id}"
        assigned = (
            ExamRoomConfig.objects.filter(
                room__branch_id=branch_id, assigned_class_id=b.class_id, assigned_section_id=b.section_id
            )
            .values_list("room_id", flat=True)
            .first()
        )
        if assigned:
            result[key] = assigned
            continue
        row = (
            TimetableEntry.objects.filter(branch_id=branch_id, class_ref_id=b.class_id, section_id=b.section_id)
            .values("room_id")
            .annotate(n=Count("id"))
            .order_by("-n")
            .first()
        )
        if row:
            result[key] = row["room_id"]
    return result


def persist_room_allocations(session_id: str, entries: list[dict]) -> None:
    with transaction.atomic():
        ExamRoomAllocation.objects.filter(exam_session_id=session_id).delete()
        # Re-allocating rooms invalidates any existing seats.
        ExamStudentAllocation.objects.filter(exam_session_id=session_id).delete()
        ExamRoomAllocation.objects.bulk_create([
            ExamRoomAllocation(
                id=prefixed_id("exalloc"),
                exam_session_id=session_id,
                room_id=e["roomId"],
                is_priority_room=bool(e.get("isPriorityRoom")),
                priority_class_id=e.get("priorityClassId") or None,
                priority_section_id=e.get("prioritySectionId") or None,
            )
            for e in entries
        ])


def _overlapping_invigilation(teacher_id: str, session: ExamSession):
    return ExamInvigilatorAssignment.objects.filter(
        teacher_id=teacher_id,
        exam_session__exam_date=session.exam_date,
        exam_session__start_time__lt=session.end_time,
        exam_session__end_time__gt=session.start_time,
    )


def load_teacher_availability(branch_id: str, session: ExamSession, department_id: str | None = None) -> list[dict]:
    weekday = session.exam_date.strftime("%A") if isinstance(session.exam_date, date) else date.fromisoformat(str(session.exam_date)).strftime("%A")
    qs = TeacherProfile.objects.filter(user__branch_id=branch_id, assignments__isnull=False)
    if department_id:
        qs = qs.filter(assignments__department_id=department_id)
    rows = qs.values("id", "user__name", "assignments__department_id", "assignments__department__name").distinct()

    seen: dict[str, dict] = {}
    for r in rows:
        if r["id"] in seen:
            continue
        seen[r["id"]] = {
            "teacherId": r["id"],
            "name": r["user__name"],
            "departmentId": r["assignments__department_id"],
            "departmentName": r["assignments__department__name"],
        }
    teacher_ids = list(seen)
    teaching_busy = set(
        TimetableEntry.objects.filter(
            teacher_id__in=teacher_ids,
            day_of_week=weekday,
            start_time__lt=session.end_time,
            end_time__gt=session.start_time,
        ).values_list("teacher_id", flat=True)
    )
    invig_busy = set(
        ExamInvigilatorAssignment.objects.filter(
            teacher_id__in=teacher_ids,
            exam_session__exam_date=session.exam_date,
            exam_session__start_time__lt=session.end_time,
            exam_session__end_time__gt=session.start_time,
        ).values_list("teacher_id", flat=True)
    )
    day_counts = Counter(
        ExamInvigilatorAssignment.objects.filter(
            teacher_id__in=teacher_ids, exam_session__exam_date=session.exam_date
        ).values_list("teacher_id", flat=True)
    )
    result = []
    for tid, info in seen.items():
        teaching = tid in teaching_busy
        invig = tid in invig_busy
        reason = None
        if teaching:
            reason = "Already teaching a regular class at this time"
        elif invig:
            reason = "Already assigned as an invigilator at an overlapping time"
        result.append({
            **info,
            "isAvailable": not teaching and not invig,
            "unavailableReason": reason,
            "currentInvigilationCount": day_counts.get(tid, 0),
        })
    return result


def load_approved_invigilator_pool(session_id: str) -> set[str]:
    return set(
        ExamInvigilatorRequestSelection.objects.filter(request__exam_session_id=session_id)
        .values_list("teacher_id", flat=True)
        .distinct()
    )


def _rooms_needing_invigilators(session_id: str) -> list[dict]:
    assigned = ExamInvigilatorAssignment.objects.filter(exam_session_id=session_id).values_list("room_id", flat=True)
    return list(
        ExamRoomAllocation.objects.filter(exam_session_id=session_id)
        .exclude(room_id__in=assigned)
        .values("room_id", room_number=F("room__room_number"), floor=F("room__floor"))
    )


def _session_window(exam_date, start_time: str, end_time: str) -> tuple[datetime, datetime]:
    tz = timezone.get_current_timezone()
    day = exam_date if isinstance(exam_date, date) else date.fromisoformat(str(exam_date))

    def at(t: str) -> datetime:
        parts = [int(p) for p in str(t).split(":")[:3]]
        while len(parts) < 3:
            parts.append(0)
        return datetime(day.year, day.month, day.day, parts[0], parts[1], parts[2], tzinfo=tz)

    return at(start_time) - timedelta(minutes=30), at(end_time)


# ---------------------------------------------------------------------------
# Rooms
# ---------------------------------------------------------------------------


class ExamRoomsView(APIView):
    permission_classes = (IsExamDept,)

    @extend_schema(responses=DICT_SCHEMA, tags=["exam-management"])
    def get(self, request):
        branch_id = _branch(request)
        rooms = list(Room.objects.filter(branch_id=branch_id).order_by("floor", "room_number"))
        cfgs = {
            c.room_id: c
            for c in ExamRoomConfig.objects.select_related("assigned_class", "assigned_section").filter(
                room_id__in=[r.id for r in rooms]
            )
        }
        # Section's regular classroom (Classes page) is the most reliable auto-detect source.
        auto_by_room = {}
        for sec in Section.objects.select_related("class_ref").filter(room__isnull=False, class_ref__branch_id=branch_id):
            auto_by_room.setdefault(sec.room_id, {
                "class_id": sec.class_ref_id, "section_id": sec.id,
                "class_name": sec.class_ref.name, "section_name": sec.name,
            })
        # Fallback: the class/section using the room most often in the teaching timetable.
        home_by_room: dict[str, dict] = {}
        usage = (
            TimetableEntry.objects.filter(branch_id=branch_id)
            .values("room_id", "class_ref_id", "section_id", "class_ref__name", "section__name")
            .annotate(n=Count("id"))
            .order_by("room_id", "-n")
        )
        for u in usage:
            home_by_room.setdefault(u["room_id"], {
                "class_id": u["class_ref_id"], "section_id": u["section_id"],
                "class_name": u["class_ref__name"], "section_name": u["section__name"],
            })

        result = []
        to_store: list[tuple[str, dict]] = []
        for r in rooms:
            cfg = cfgs.get(r.id)
            benches, spb, available = _benches(cfg)
            explicit_class = cfg.assigned_class_id if cfg else None
            explicit_section = cfg.assigned_section_id if cfg else None
            auto = auto_by_room.get(r.id)
            home = home_by_room.get(r.id)
            fallback = auto or home or {}
            class_id = explicit_class or fallback.get("class_id")
            section_id = explicit_section or fallback.get("section_id")
            class_name = (cfg.assigned_class.name if cfg and cfg.assigned_class else None) if explicit_class else fallback.get("class_name")
            section_name = (cfg.assigned_section.name if cfg and cfg.assigned_section else None) if explicit_section else fallback.get("section_name")
            is_auto = not explicit_class and auto is not None
            if is_auto:
                to_store.append((r.id, auto))
            result.append({
                "room_id": r.id,
                "room_number": r.room_number,
                "floor": r.floor,
                "building": r.building,
                "campus": r.campus,
                "benches": benches,
                "seats_per_bench": spb,
                "is_available_for_exams": available,
                "assigned_class_name": cfg.assigned_class.name if cfg and cfg.assigned_class else None,
                "assigned_section_name": cfg.assigned_section.name if cfg and cfg.assigned_section else None,
                "total_capacity": benches * spb,
                "assigned_class_id": class_id,
                "assigned_section_id": section_id,
                "home_class_id": class_id,
                "home_section_id": section_id,
                "home_class_label": f"{class_name} - {section_name}" if class_name and section_name else None,
                "is_assigned": bool(explicit_class),
                "is_auto_detected": is_auto,
            })

        # Persist auto-detected classrooms so auto-allocation picks them up; never overwrite explicit ones.
        for room_id, auto in to_store:
            cfg, created = ExamRoomConfig.objects.get_or_create(
                room_id=room_id,
                defaults={"assigned_class_id": auto["class_id"], "assigned_section_id": auto["section_id"]},
            )
            if not created and cfg.assigned_class_id is None:
                cfg.assigned_class_id = auto["class_id"]
                cfg.assigned_section_id = cfg.assigned_section_id or auto["section_id"]
                cfg.save(update_fields=["assigned_class", "assigned_section", "updated_at"])
        return Response({"rooms": result})

    @extend_schema(request=serializers.DictField(), responses=DICT_SCHEMA, tags=["exam-management"])
    def post(self, request):
        d = request.data
        room_number = str(d.get("room_number") or "").strip()
        if not room_number:
            return _err("room_number is required.")
        try:
            floor = int(d.get("floor"))
        except (TypeError, ValueError):
            return _err("floor is required and must be a number (use 0 for the ground floor).")
        branch_id = d.get("branch_id") or request.user.branch_id
        if Room.objects.filter(branch_id=branch_id, floor=floor, room_number__iexact=room_number).exists():
            return _err(f"Room {room_number} already exists on that floor.", status.HTTP_409_CONFLICT)

        benches = d.get("benches") if _is_pos_int(d.get("benches")) else DEFAULT_BENCHES
        spb = d.get("seats_per_bench") if _is_pos_int(d.get("seats_per_bench")) else DEFAULT_SEATS_PER_BENCH
        building = str(d.get("building") or "").strip() or "Main Academic Block"
        campus = str(d.get("campus") or "").strip()[:80] or None
        with transaction.atomic():
            room = Room.objects.create(
                id=prefixed_id("room"), branch_id=branch_id, room_number=room_number, floor=floor,
                building=building, capacity=benches * spb, campus=campus,
            )
            ExamRoomConfig.objects.create(
                room=room, benches=benches, seats_per_bench=spb,
                is_available_for_exams=d.get("is_available_for_exams") is not False,
            )
        log_audit(request, "EXAM_ROOM_CREATED", "rooms", room.id, {
            "room_number": room_number, "floor": floor, "building": building, "benches": benches, "seats_per_bench": spb,
        })
        return Response(
            {"success": True, "room_id": room.id, "message": f"Room {room_number} added to floor {floor}."},
            status=status.HTTP_201_CREATED,
        )


class ExamRoomConfigView(APIView):
    permission_classes = (IsExamDept,)

    @extend_schema(request=serializers.DictField(), responses=DICT_SCHEMA, tags=["exam-management"])
    def put(self, request, room_id: str):
        d = request.data
        room = Room.objects.filter(id=room_id).first()
        if not room:
            return _err("Room not found.", status.HTTP_404_NOT_FOUND)
        benches, spb = d.get("benches"), d.get("seats_per_bench")
        if benches is not None and not _is_pos_int(benches):
            return _err("benches must be a positive integer.")
        if spb is not None and not _is_pos_int(spb):
            return _err("seats_per_bench must be a positive integer.")

        has_class, has_section = "assigned_class_id" in d, "assigned_section_id" in d
        class_id = (d.get("assigned_class_id") or None) if has_class else None
        section_id = (d.get("assigned_section_id") or None) if has_section else None
        if has_section and section_id and not has_class:
            return _err("A class must be selected before assigning a section.")
        if class_id and not ClassRoom.objects.filter(id=class_id).exists():
            return _err("Selected class was not found.")
        if section_id:
            sec = Section.objects.filter(id=section_id).only("class_ref_id").first()
            if not sec:
                return _err("Selected section was not found.")
            if class_id and sec.class_ref_id != class_id:
                return _err("Selected section does not belong to the selected class.")

        with transaction.atomic():
            if "campus" in d:
                room.campus = str(d.get("campus") or "").strip()[:80] or None
                room.save(update_fields=["campus"])
            cfg, _ = ExamRoomConfig.objects.get_or_create(room=room)
            if benches is not None:
                cfg.benches = benches
            if spb is not None:
                cfg.seats_per_bench = spb
            if d.get("is_available_for_exams") is not None:
                cfg.is_available_for_exams = bool(d["is_available_for_exams"])
            if has_class:
                cfg.assigned_class_id = class_id
            if has_section:
                cfg.assigned_section_id = section_id
            cfg.save()
        log_audit(request, "EXAM_ROOM_CONFIGURED", "exam_room_configs", room_id, {
            "benches": benches, "seats_per_bench": spb, "is_available_for_exams": d.get("is_available_for_exams"),
            "assigned_class_id": class_id, "assigned_section_id": section_id,
        })
        return Response({"success": True, "message": "Room exam configuration saved."})


# ---------------------------------------------------------------------------
# Exams
# ---------------------------------------------------------------------------


class ExamSubjectsView(APIView):
    permission_classes = (IsExamDept,)

    @extend_schema(responses=DICT_SCHEMA, tags=["exam-management"])
    def get(self, request):
        from apps.academics.models import Subject

        subjects = Subject.objects.filter(department__branch_id=_branch(request)).order_by("name").values(
            "id", "name", "code", department_name=F("department__name")
        )
        return Response({"subjects": list(subjects)})


class ExamAcademicYearsView(APIView):
    permission_classes = (IsExamDept,)

    @extend_schema(responses=DICT_SCHEMA, tags=["exam-management"])
    def get(self, request):
        years = [as_row(y) for y in AcademicYear.objects.order_by("-is_current", "-name")]
        return Response({"academicYears": years})


class ExamDashboardView(APIView):
    permission_classes = (IsExamDept,)

    @extend_schema(responses=DICT_SCHEMA, tags=["exam-management"])
    def get(self, request):
        branch_id = _branch(request)
        today = timezone.localdate()
        exams = PuExam.objects.filter(branch_id=branch_id)
        by_status = dict(exams.values("status").annotate(n=Count("id")).values_list("status", "n"))
        upcoming = exams.filter(sessions__exam_date__gt=today).distinct().count()
        active = exams.filter(sessions__exam_date=today).distinct().count()
        pending_requests = ExamInvigilatorRequest.objects.filter(
            exam_session__exam__branch_id=branch_id, status__in=("PENDING", "PARTIAL")
        ).count()

        room_allocs = list(
            ExamRoomAllocation.objects.filter(exam_session__exam__branch_id=branch_id).values_list("room_id", flat=True)
        )
        cfgs = _room_configs(set(room_allocs))
        total_capacity = 0
        for rid in room_allocs:
            b, s, _ = _benches(cfgs.get(rid))
            total_capacity += b * s
        invigilators_assigned = ExamInvigilatorAssignment.objects.filter(exam_session__exam__branch_id=branch_id).count()
        seats = ExamStudentAllocation.objects.filter(exam_session__exam__branch_id=branch_id)
        seats_allocated = seats.count()
        dup_seats = (
            seats.values("exam_session_id", "room_id", "seat_number").annotate(n=Count("id")).filter(n__gt=1).count()
        )
        dup_students = seats.values("exam_session_id", "student_id").annotate(n=Count("id")).filter(n__gt=1).count()

        # Expected = sum over each exam's selected batches of students in that class+section.
        batch_keys = list(ExamBatch.objects.filter(exam__branch_id=branch_id).values_list("class_ref_id", "section_id"))
        counts = {
            (r["class_ref_id"], r["section_id"]): r["n"]
            for r in StudentProfile.objects.filter(class_ref__branch_id=branch_id)
            .values("class_ref_id", "section_id")
            .annotate(n=Count("id"))
        }
        students_expected = sum(counts.get(k, 0) for k in batch_keys)

        return Response({
            "upcomingExams": upcoming,
            "activeExams": active,
            "draftExams": by_status.get("DRAFT", 0),
            "publishedExams": by_status.get("PUBLISHED", 0),
            "readyToPublishExams": by_status.get("READY_TO_PUBLISH", 0),
            "pendingHodRequests": pending_requests,
            "invigilatorsRequired": len(room_allocs),
            "invigilatorsAssigned": invigilators_assigned,
            "studentsExpected": students_expected,
            "studentsAllocated": seats_allocated,
            "roomUtilizationPercent": round(seats_allocated / total_capacity * 100, 2) if total_capacity else 0,
            "conflicts": dup_seats + dup_students,
        })


class ExamListCreateView(APIView):
    permission_classes = (IsExamDept,)

    @extend_schema(responses=DICT_SCHEMA, tags=["exam-management"])
    def get(self, request):
        qs = (
            PuExam.objects.select_related("academic_year")
            .filter(branch_id=_branch(request))
            .annotate(session_count=Count("sessions", distinct=True), batch_count=Count("exam_batches", distinct=True))
            .order_by("-created_at")
        )
        exams = [
            as_row(e, academic_year_name=e.academic_year.name if e.academic_year_id else None,
                   session_count=e.session_count, batch_count=e.batch_count)
            for e in qs
        ]
        return Response({"exams": exams})

    @extend_schema(request=serializers.DictField(), responses=DICT_SCHEMA, tags=["exam-management"])
    def post(self, request):
        d = request.data
        batches, sessions = d.get("batches"), d.get("sessions")
        if not d.get("academic_year_id") or not d.get("name") or d.get("pu_level") not in ("1 PU", "2 PU"):
            return _err("academic_year_id, name and a valid pu_level (1 PU / 2 PU) are required.")
        if not isinstance(batches, list) or not batches:
            return _err("At least one batch (class + section) must be selected.")
        if not isinstance(sessions, list) or not sessions:
            return _err("At least one exam session (subject/date/time) is required.")
        for s in sessions:
            if not isinstance(s, dict) or not all(s.get(k) for k in ("subject_id", "exam_date", "start_time", "end_time")):
                return _err("Each session requires subject_id, exam_date, start_time and end_time.")
        for b in batches:
            if not isinstance(b, dict) or not b.get("class_id") or not b.get("section_id"):
                return _err("Each batch requires class_id and section_id.")

        exam_id = prefixed_id("exam")
        with transaction.atomic():
            PuExam.objects.create(
                id=exam_id,
                branch_id=d.get("branch_id") or request.user.branch_id,
                academic_year_id=d["academic_year_id"],
                name=d["name"],
                pu_level=d["pu_level"],
                instructions=d.get("instructions") or None,
                seating_layout="USHAPE" if d.get("seating_layout") == "USHAPE" else "ZIGZAG",
                separate_same_class=d.get("separate_same_class") is not False,
                status=PuExam.Status.DRAFT,
                created_by=request.user,
            )
            ExamBatch.objects.bulk_create([
                ExamBatch(id=prefixed_id("exbatch"), exam_id=exam_id, class_ref_id=b["class_id"], section_id=b["section_id"])
                for b in batches
            ])
            ExamSession.objects.bulk_create([
                ExamSession(
                    id=prefixed_id("exses"), exam_id=exam_id, subject_id=s["subject_id"],
                    exam_date=s["exam_date"], start_time=s["start_time"], end_time=s["end_time"],
                    reporting_time=s.get("reporting_time") or None,
                )
                for s in sessions
            ])
        log_audit(request, "EXAM_CREATED", "exams", exam_id, {
            "name": d["name"], "pu_level": d["pu_level"], "batchCount": len(batches), "sessionCount": len(sessions),
        })
        return Response({"success": True, "id": exam_id, "message": "Exam created successfully."}, status=status.HTTP_201_CREATED)


class ExamDetailView(APIView):
    permission_classes = (IsExamDept,)

    @extend_schema(responses=DICT_SCHEMA, tags=["exam-management"])
    def get(self, request, exam_id: str):
        exam = PuExam.objects.select_related("academic_year").filter(id=exam_id).first()
        if not exam:
            return _err("Exam not found.", status.HTTP_404_NOT_FOUND)
        batches_qs = list(
            ExamBatch.objects.select_related("class_ref", "section").filter(exam_id=exam_id).order_by("class_ref__name", "section__name")
        )
        gender_counts: dict[tuple[str, str], Counter] = defaultdict(Counter)
        if batches_qs:
            q = Q()
            for b in batches_qs:
                q |= Q(class_ref_id=b.class_ref_id, section_id=b.section_id)
            for row in StudentProfile.objects.filter(q).values("class_ref_id", "section_id", "gender").annotate(n=Count("id")):
                c = gender_counts[(row["class_ref_id"], row["section_id"])]
                c["total"] += row["n"]
                c[row["gender"] or ""] += row["n"]
        batches = []
        for b in batches_qs:
            c = gender_counts.get((b.class_ref_id, b.section_id), Counter())
            batches.append(as_row(
                b,
                class_name=b.class_ref.name,
                section_name=b.section.name,
                student_count=c["total"],
                male_count=c["MALE"],
                female_count=c["FEMALE"],
                label=f"{exam.pu_level} {b.class_ref.name} {b.section.name}",
            ))
        sessions = [
            as_row(s, subject_name=s.subject.name, rooms_allocated=s.rooms_allocated, students_allocated=s.students_allocated)
            for s in ExamSession.objects.select_related("subject")
            .filter(exam_id=exam_id)
            .annotate(
                rooms_allocated=Count("room_allocations", distinct=True),
                students_allocated=Count("student_allocations", distinct=True),
            )
            .order_by("exam_date", "start_time")
        ]
        return Response({
            "exam": as_row(exam, academic_year_name=exam.academic_year.name if exam.academic_year_id else None),
            "batches": batches,
            "sessions": sessions,
            "totalStudents": sum(b["student_count"] for b in batches),
        })

    @extend_schema(request=serializers.DictField(), responses=DICT_SCHEMA, tags=["exam-management"])
    def put(self, request, exam_id: str):
        exam = PuExam.objects.filter(id=exam_id).first()
        if not exam:
            return _err("Exam not found.", status.HTTP_404_NOT_FOUND)
        if exam.status == PuExam.Status.PUBLISHED:
            return _err("Cannot edit a published exam.")
        d = request.data
        for field in ("name", "instructions"):
            if d.get(field) is not None:
                setattr(exam, field, d[field])
        if d.get("seating_layout") in ("ZIGZAG", "USHAPE"):
            exam.seating_layout = d["seating_layout"]
        if d.get("separate_same_class") is not None:
            exam.separate_same_class = bool(d["separate_same_class"])
        exam.save()
        log_audit(request, "EXAM_UPDATED", "exams", exam_id, dict(d))
        return Response({"success": True, "message": "Exam updated successfully."})

    @extend_schema(responses=DICT_SCHEMA, tags=["exam-management"])
    def delete(self, request, exam_id: str):
        exam = PuExam.objects.filter(id=exam_id).first()
        if not exam:
            return _err("Exam not found.", status.HTTP_404_NOT_FOUND)
        if exam.status == PuExam.Status.PUBLISHED:
            return _err("Cannot delete a published exam.")
        exam.delete()
        log_audit(request, "EXAM_DELETED", "exams", exam_id, {})
        return Response({"success": True, "message": "Exam deleted successfully."})


# ---------------------------------------------------------------------------
# Room selection (automatic + manual)
# ---------------------------------------------------------------------------


def _room_dict(r: RoomInfo) -> dict:
    return {
        "roomId": r.room_id, "roomNumber": r.room_number, "floor": r.floor, "benches": r.benches,
        "seatsPerBench": r.seats_per_bench, "isAvailableForExams": r.is_available_for_exams,
        "campus": r.campus, "capacity": r.capacity,
    }


class SessionRoomOptionsView(APIView):
    permission_classes = (IsExamDept,)

    @extend_schema(responses=DICT_SCHEMA, tags=["exam-management"])
    def get(self, request, session_id: str):
        session = _session_with_exam(session_id)
        if not session:
            return _err("Exam session not found.", status.HTTP_404_NOT_FOUND)
        branch_id = session.exam.branch_id
        batches = load_session_batches(session.exam_id)
        prio = priority_room_map(branch_id, batches)
        conflicts = load_conflicting_room_ids(branch_id, session)
        prio_ids = set(prio.values())
        label_by_key = {f"{b.class_id}:{b.section_id}": b.label for b in batches}
        rooms = []
        for r in load_branch_rooms(branch_id):
            keys = [k for k, rid in prio.items() if rid == r.room_id]
            rooms.append({
                **_room_dict(r),
                "isAvailable": r.is_available_for_exams and r.room_id not in conflicts,
                "isPriorityFor": keys,
                "priorityLabels": [label_by_key[k] for k in keys if label_by_key.get(k)],
            })
        return Response({
            "priorityRooms": [r for r in rooms if r["roomId"] in prio_ids],
            "otherRooms": [r for r in rooms if r["roomId"] not in prio_ids],
            "requiredSeats": sum(len(b.student_ids) for b in batches),
        })


class SessionAutoAllocateRoomsView(APIView):
    permission_classes = (IsExamDept,)

    @extend_schema(request=serializers.DictField(), responses=DICT_SCHEMA, tags=["exam-management"])
    def post(self, request, session_id: str):
        session = _session_with_exam(session_id)
        if not session:
            return _err("Exam session not found.", status.HTTP_404_NOT_FOUND)
        branch_id = session.exam.branch_id
        batches = load_session_batches(session.exam_id)
        want_campus = str(request.data.get("campus") or "").strip()
        rooms = [r for r in load_branch_rooms(branch_id) if not want_campus or r.campus == want_campus]
        prio = priority_room_map(branch_id, batches)
        if want_campus:
            ok = {r.room_id for r in rooms}
            prio = {k: v for k, v in prio.items() if v in ok}
        result = select_rooms_automatic(batches, prio, rooms, load_conflicting_room_ids(branch_id, session))
        if result["unallocatedStudents"] > 0:
            return _err(
                f"Not enough exam-hall capacity: {result['unallocatedStudents']} student(s) could not be placed in any "
                "available room. Add more rooms or mark more rooms available for exams.",
                result=result,
            )
        persist_room_allocations(session_id, result["plan"])
        PuExam.objects.filter(id=session.exam_id, status=PuExam.Status.DRAFT).update(status=PuExam.Status.ROOMS_SELECTED)
        log_audit(request, "EXAM_ROOMS_AUTO_ALLOCATED", "exam_sessions", session_id, {
            "rooms": len(result["plan"]), "requiredSeats": result["requiredSeats"],
        })
        return Response({"success": True, **result})


class SessionManualRoomsView(APIView):
    permission_classes = (IsExamDept,)

    @extend_schema(request=serializers.DictField(), responses=DICT_SCHEMA, tags=["exam-management"])
    def put(self, request, session_id: str):
        room_ids = request.data.get("room_ids")
        if not isinstance(room_ids, list) or not room_ids:
            return _err("room_ids must be a non-empty array.")
        session = _session_with_exam(session_id)
        if not session:
            return _err("Exam session not found.", status.HTTP_404_NOT_FOUND)
        branch_id = session.exam.branch_id
        rooms_by_id = {r.room_id: r for r in load_branch_rooms(branch_id)}
        conflicts = load_conflicting_room_ids(branch_id, session)
        batches = load_session_batches(session.exam_id)
        prio_ids = set(priority_room_map(branch_id, batches).values())
        room_ids = list(dict.fromkeys(room_ids))
        for rid in room_ids:
            room = rooms_by_id.get(rid)
            if not room:
                return _err(f"Room {rid} does not belong to this branch.")
            if not room.is_available_for_exams:
                return _err(f"Room {room.room_number} is not marked available for exams.")
            if rid in conflicts:
                return _err(f"Room {room.room_number} is already booked for another exam at this time.")
        required = sum(len(b.student_ids) for b in batches)
        capacity = sum(rooms_by_id[rid].capacity for rid in room_ids)
        if capacity < required:
            return _err(f"Selected rooms provide {capacity} seats but {required} are required.")
        persist_room_allocations(session_id, [{"roomId": rid, "isPriorityRoom": rid in prio_ids} for rid in room_ids])
        PuExam.objects.filter(id=session.exam_id, status=PuExam.Status.DRAFT).update(status=PuExam.Status.ROOMS_SELECTED)
        log_audit(request, "EXAM_ROOMS_MANUALLY_SELECTED", "exam_sessions", session_id, {"room_ids": room_ids})
        return Response({"success": True, "message": "Rooms assigned to this session."})


# ---------------------------------------------------------------------------
# Seat allocation
# ---------------------------------------------------------------------------


class SessionAllocateSeatsView(APIView):
    permission_classes = (IsExamDept,)

    @extend_schema(request=None, responses=DICT_SCHEMA, tags=["exam-management"])
    def post(self, request, session_id: str):
        session = _session_with_exam(session_id)
        if not session:
            return _err("Exam session not found.", status.HTTP_404_NOT_FOUND)
        allocs = list(
            ExamRoomAllocation.objects.select_related("room")
            .filter(exam_session_id=session_id)
            .order_by("room__floor", "room__room_number")
        )
        if not allocs:
            return _err("Select exam rooms for this session before allocating seats.")
        cfgs = _room_configs(a.room_id for a in allocs)
        pending = sorted(
            (BatchInfo(b.class_id, b.section_id, b.label, list(b.student_ids)) for b in load_session_batches(session.exam_id)),
            key=lambda b: len(b.student_ids),
            reverse=True,
        )
        layout = "USHAPE" if session.exam.seating_layout == "USHAPE" else "ZIGZAG"
        separate = bool(session.exam.separate_same_class)

        seats: list[dict] = []
        for alloc in allocs:
            benches, spb, _ = _benches(cfgs.get(alloc.room_id))
            slots = generate_room_seat_slots(benches, spb, layout)
            prio_key = f"{alloc.priority_class_id}:{alloc.priority_section_id}" if alloc.priority_class_id else None
            groups = sorted(
                (b for b in pending if b.student_ids),
                key=lambda b: 0 if prio_key == f"{b.class_id}:{b.section_id}" else 1,
            )
            seated, _overflow = assign_seats_in_room(slots, groups, separate)
            for s in seated:
                seats.append({**s, "roomId": alloc.room_id})
            seated_ids = {s["studentId"] for s in seated}
            for b in pending:
                b.student_ids = [sid for sid in b.student_ids if sid not in seated_ids]

        still_pending = sum(len(b.student_ids) for b in pending)
        if still_pending > 0:
            return _err(
                f"{still_pending} student(s) could not be seated — selected rooms don't have enough capacity. "
                "Re-run automatic room allocation or add rooms."
            )
        with transaction.atomic():
            ExamStudentAllocation.objects.filter(exam_session_id=session_id).delete()
            ExamStudentAllocation.objects.bulk_create(
                [
                    ExamStudentAllocation(
                        id=prefixed_id("exsa"), exam_session_id=session_id, student_id=s["studentId"],
                        room_id=s["roomId"], class_ref_id=s["classId"], section_id=s["sectionId"],
                        bench_number=s["bench"], seat_number=s["seatNumber"], row_number=s["row"],
                    )
                    for s in seats
                ],
                batch_size=500,
            )
            PuExam.objects.filter(id=session.exam_id).update(status=PuExam.Status.STUDENTS_ALLOCATED)
        log_audit(request, "EXAM_SEATS_ALLOCATED", "exam_sessions", session_id, {"seated": len(seats)})
        return Response({"success": True, "seated": len(seats)})


def _seat_rows(qs) -> list[dict]:
    rows = []
    for sa in qs.select_related("student", "room", "class_ref", "section", "marked_by__user"):
        rows.append(as_row(
            sa,
            student_name=sa.student.name,
            register_number=sa.student.register_number,
            room_number=sa.room.room_number,
            floor=sa.room.floor,
            class_name=sa.class_ref.name,
            section_name=sa.section.name,
            marked_by_name=sa.marked_by.user.name if sa.marked_by_id else None,
            batch_color=batch_color(sa.class_ref_id, sa.section_id),
        ))
    return rows


class SessionSeatingView(APIView):
    permission_classes = (IsAuthenticated,)

    @extend_schema(responses=DICT_SCHEMA, tags=["exam-management"])
    def get(self, request, session_id: str):
        qs = ExamStudentAllocation.objects.filter(exam_session_id=session_id)
        role = request.user.role
        if role in ("STUDENT", "PARENT"):
            return _err("Use /my-seating or /child-seating.", status.HTTP_403_FORBIDDEN)
        if role not in EXAM_ROLES:
            # Teachers / HODs only see the rooms they invigilate in this session.
            teacher_id = user_teacher_id(request.user)
            rooms = ExamInvigilatorAssignment.objects.filter(exam_session_id=session_id, teacher_id=teacher_id).values_list("room_id", flat=True)
            qs = qs.filter(room_id__in=list(rooms))
        qs = qs.order_by("room__floor", "room__room_number", "seat_number")
        return Response({"seating": _seat_rows(qs)})


def _authorize_marker(request, session_id: str, room_id: str | None):
    """Return (ok, marked_by_teacher_id, error_response). Never trusts client-supplied teacher ids."""
    role = request.user.role
    teacher_id = user_teacher_id(request.user)
    if role in EXAM_ROLES:
        return True, teacher_id, None
    if role in ("TEACHER", "HOD"):
        if not teacher_id:
            return False, None, _err("Teacher profile not found.", status.HTTP_403_FORBIDDEN)
        if not room_id or not ExamInvigilatorAssignment.objects.filter(
            exam_session_id=session_id, room_id=room_id, teacher_id=teacher_id
        ).exists():
            return False, None, _err("You are not the assigned invigilator for this room and session.", status.HTTP_403_FORBIDDEN)
        return True, teacher_id, None
    return False, None, _err("You are not permitted to mark attendance for this exam.", status.HTTP_403_FORBIDDEN)


class SessionAttendanceView(APIView):
    permission_classes = (IsAuthenticated,)

    @extend_schema(request=serializers.DictField(), responses=DICT_SCHEMA, tags=["exam-management"])
    def post(self, request, session_id: str):
        d = request.data
        att = d.get("status")
        if att not in ("PRESENT", "ABSENT"):
            return _err("status must be 'PRESENT' or 'ABSENT'.")
        if not d.get("allocation_id") and not d.get("student_id"):
            return _err("allocation_id or student_id is required.")
        if not ExamSession.objects.filter(id=session_id).exists():
            return _err("Exam session not found.", status.HTTP_404_NOT_FOUND)
        qs = ExamStudentAllocation.objects.filter(exam_session_id=session_id)
        alloc = qs.filter(id=d["allocation_id"]).first() if d.get("allocation_id") else qs.filter(student_id=d["student_id"]).first()
        if not alloc:
            return _err("Seat allocation not found for this student in this session.", status.HTTP_404_NOT_FOUND)
        ok, marker, error = _authorize_marker(request, session_id, alloc.room_id)
        if not ok:
            return error
        alloc.attendance_status = att
        alloc.marked_by_id = marker
        alloc.marked_at = timezone.now()
        alloc.save(update_fields=["attendance_status", "marked_by", "marked_at", "updated_at"])
        log_audit(request, "EXAM_ATTENDANCE_MARKED", "exam_student_allocations", alloc.id, {"sessionId": session_id, "status": att})
        return Response({"success": True, "allocation": as_row(alloc)})


class SessionAttendanceBulkView(APIView):
    permission_classes = (IsAuthenticated,)

    @extend_schema(request=serializers.DictField(), responses=DICT_SCHEMA, tags=["exam-management"])
    def post(self, request, session_id: str):
        room_id, updates = request.data.get("room_id"), request.data.get("updates")
        if not isinstance(updates, list) or not updates:
            return _err("updates must be a non-empty array of { allocation_id, status }.")
        if not ExamSession.objects.filter(id=session_id).exists():
            return _err("Exam session not found.", status.HTTP_404_NOT_FOUND)
        if request.user.role in ("TEACHER", "HOD") and not room_id:
            return _err("room_id is required.")
        ok, marker, error = _authorize_marker(request, session_id, room_id)
        if not ok:
            return error
        restricted_room = room_id if request.user.role not in EXAM_ROLES else None

        wanted = {u["allocation_id"]: u["status"] for u in updates if isinstance(u, dict) and u.get("allocation_id") and u.get("status") in ("PRESENT", "ABSENT")}
        allocs = {a.id: a for a in ExamStudentAllocation.objects.filter(exam_session_id=session_id, id__in=list(wanted))}
        now = timezone.now()
        to_update = []
        for aid, st in wanted.items():
            a = allocs.get(aid)
            if not a or (restricted_room and a.room_id != restricted_room):
                continue
            a.attendance_status, a.marked_by_id, a.marked_at, a.updated_at = st, marker, now, now
            to_update.append(a)
        ExamStudentAllocation.objects.bulk_update(to_update, ["attendance_status", "marked_by", "marked_at", "updated_at"])
        updated_ids = {a.id for a in to_update}
        skipped = [u.get("allocation_id") if isinstance(u, dict) else None for u in updates if not (isinstance(u, dict) and u.get("allocation_id") in updated_ids)]
        log_audit(request, "EXAM_ATTENDANCE_BULK_MARKED", "exam_student_allocations", session_id, {
            "room_id": room_id, "updated": len(to_update), "skipped": len(skipped),
        })
        return Response({"success": True, "updated": len(to_update), "skipped": skipped})


class SessionSeatMoveView(APIView):
    permission_classes = (IsExamDept,)

    @extend_schema(request=serializers.DictField(), responses=DICT_SCHEMA, tags=["exam-management"])
    def put(self, request, session_id: str):
        d = request.data
        student_id, room_id = d.get("student_id"), d.get("room_id")
        if not student_id or not room_id or not d.get("seat_number") or not d.get("bench_number"):
            return _err("student_id, room_id, bench_number and seat_number are required.")
        if ExamStudentAllocation.objects.filter(
            exam_session_id=session_id, room_id=room_id, seat_number=d["seat_number"]
        ).exclude(student_id=student_id).exists():
            return _err("That seat is already taken.")
        if not ExamRoomAllocation.objects.filter(exam_session_id=session_id, room_id=room_id).exists():
            return _err("That room is not allocated to this exam session.")
        ExamStudentAllocation.objects.filter(exam_session_id=session_id, student_id=student_id).update(
            room_id=room_id, bench_number=d["bench_number"], seat_number=d["seat_number"],
            row_number=d.get("row_number") or None, updated_at=timezone.now(),
        )
        log_audit(request, "EXAM_SEAT_MOVED", "exam_student_allocations", student_id, {
            "sessionId": session_id, "room_id": room_id, "seat_number": d["seat_number"],
        })
        return Response({"success": True, "message": "Seat updated."})


class SessionSeatSwapView(APIView):
    permission_classes = (IsExamDept,)

    @extend_schema(request=serializers.DictField(), responses=DICT_SCHEMA, tags=["exam-management"])
    def put(self, request, session_id: str):
        a_id, b_id = request.data.get("student_id_a"), request.data.get("student_id_b")
        if not a_id or not b_id:
            return _err("student_id_a and student_id_b are required.")
        qs = ExamStudentAllocation.objects.filter(exam_session_id=session_id)
        a, b = qs.filter(student_id=a_id).first(), qs.filter(student_id=b_id).first()
        if not a or not b:
            return _err("Both students must already have a seat in this session.", status.HTTP_404_NOT_FOUND)
        a_pos = (a.room_id, a.bench_number, a.seat_number, a.row_number)
        b_pos = (b.room_id, b.bench_number, b.seat_number, b.row_number)
        now = timezone.now()
        with transaction.atomic():
            # Park A on a temporary seat so neither UPDATE violates UNIQUE(session, room, seat).
            qs.filter(id=a.id).update(seat_number=-1)
            qs.filter(id=b.id).update(room_id=a_pos[0], bench_number=a_pos[1], seat_number=a_pos[2], row_number=a_pos[3], updated_at=now)
            qs.filter(id=a.id).update(room_id=b_pos[0], bench_number=b_pos[1], seat_number=b_pos[2], row_number=b_pos[3], updated_at=now)
        log_audit(request, "EXAM_SEATS_SWAPPED", "exam_student_allocations", session_id, {
            "student_id_a": a_id, "student_id_b": b_id,
        })
        return Response({"success": True, "message": "Seats swapped."})


def _session_summary(session_id: str, expected_ids: list[str]) -> dict:
    allocations = [
        {"studentId": s, "roomId": r, "seatNumber": n}
        for s, r, n in ExamStudentAllocation.objects.filter(exam_session_id=session_id).values_list("student_id", "room_id", "seat_number")
    ]
    return summarize_allocation(expected_ids, allocations)


class SessionSummaryView(APIView):
    permission_classes = (IsExamDept,)

    @extend_schema(responses=DICT_SCHEMA, tags=["exam-management"])
    def get(self, request, session_id: str):
        session = ExamSession.objects.filter(id=session_id).only("exam_id").first()
        if not session:
            return _err("Exam session not found.", status.HTTP_404_NOT_FOUND)
        expected = [sid for b in load_session_batches(session.exam_id) for sid in b.student_ids]
        return Response({"summary": _session_summary(session_id, expected)})


# ---------------------------------------------------------------------------
# Reports, readiness, publish
# ---------------------------------------------------------------------------


class ExamInvigilatorReportView(APIView):
    permission_classes = (IsExamDept,)

    @extend_schema(responses=DICT_SCHEMA, tags=["exam-management"])
    def get(self, request, exam_id: str):
        exam = PuExam.objects.filter(id=exam_id).first()
        if not exam:
            return _err("Exam not found.", status.HTTP_404_NOT_FOUND)
        rows = (
            ExamInvigilatorAssignment.objects.filter(exam_session__exam_id=exam_id)
            .values(
                exam_date=F("exam_session__exam_date"),
                start_time=F("exam_session__start_time"),
                end_time=F("exam_session__end_time"),
                reporting_time=F("exam_session__reporting_time"),
                subject_name=F("exam_session__subject__name"),
                room_number=F("room__room_number"),
                floor=F("room__floor"),
                teacher_name=F("teacher__user__name"),
                department_name=F("teacher__assignments__department__name"),
            )
            .distinct()
            .order_by("exam_date", "floor", "room_number")
        )
        return Response({"exam": as_row(exam), "rows": list(rows)})


class ExamSeatingReportView(APIView):
    permission_classes = (IsExamDept,)

    @extend_schema(responses=DICT_SCHEMA, tags=["exam-management"])
    def get(self, request, exam_id: str):
        exam = PuExam.objects.filter(id=exam_id).first()
        if not exam:
            return _err("Exam not found.", status.HTTP_404_NOT_FOUND)
        qs = ExamStudentAllocation.objects.filter(exam_session__exam_id=exam_id)
        qp = request.query_params
        if qp.get("room_id"):
            qs = qs.filter(room_id=qp["room_id"])
        if qp.get("class_id"):
            qs = qs.filter(class_ref_id=qp["class_id"])
        if qp.get("section_id"):
            qs = qs.filter(section_id=qp["section_id"])
        rows = qs.values(
            "bench_number",
            "seat_number",
            exam_date=F("exam_session__exam_date"),
            start_time=F("exam_session__start_time"),
            end_time=F("exam_session__end_time"),
            subject_name=F("exam_session__subject__name"),
            room_number=F("room__room_number"),
            floor=F("room__floor"),
            student_name=F("student__name"),
            register_number=F("student__register_number"),
            class_name=F("class_ref__name"),
            section_name=F("section__name"),
        ).order_by("exam_session__exam_date", "room__floor", "room__room_number", "seat_number")
        return Response({"exam": as_row(exam), "rows": list(rows)})


class ExamSeatingVisualizationView(APIView):
    permission_classes = (IsExamDept,)

    @extend_schema(responses=DICT_SCHEMA, tags=["exam-management"])
    def get(self, request, exam_id: str):
        exam = PuExam.objects.filter(id=exam_id).first()
        if not exam:
            return _err("Exam not found.", status.HTTP_404_NOT_FOUND)
        sessions = list(ExamSession.objects.select_related("subject").filter(exam_id=exam_id).order_by("exam_date", "start_time"))
        session_ids = [s.id for s in sessions]
        room_allocs = list(
            ExamRoomAllocation.objects.select_related("room")
            .filter(exam_session_id__in=session_ids)
            .order_by("room__floor", "room__room_number")
        )
        cfgs = _room_configs({a.room_id for a in room_allocs})
        seats_by = defaultdict(list)
        for sa in ExamStudentAllocation.objects.select_related("student", "class_ref", "section", "marked_by__user").filter(
            exam_session_id__in=session_ids
        ):
            seats_by[(sa.exam_session_id, sa.room_id)].append({
                "allocation_id": sa.id, "room_id": sa.room_id, "student_id": sa.student_id,
                "class_id": sa.class_ref_id, "section_id": sa.section_id, "bench_number": sa.bench_number,
                "seat_number": sa.seat_number, "row_number": sa.row_number,
                "attendance_status": sa.attendance_status, "marked_at": sa.marked_at,
                "student_name": sa.student.name, "register_number": sa.student.register_number,
                "class_name": sa.class_ref.name, "section_name": sa.section.name,
                "marked_by_name": sa.marked_by.user.name if sa.marked_by_id else None,
                "batch_color": batch_color(sa.class_ref_id, sa.section_id),
            })
        rooms_by_session = defaultdict(list)
        for a in room_allocs:
            benches, spb, _ = _benches(cfgs.get(a.room_id))
            rooms_by_session[a.exam_session_id].append({
                "room_id": a.room_id, "room_number": a.room.room_number, "floor": a.room.floor,
                "benches": benches, "seats_per_bench": spb,
                "seats": seats_by.get((a.exam_session_id, a.room_id), []),
            })
        result = [
            {
                "session_id": s.id, "exam_date": s.exam_date, "start_time": s.start_time, "end_time": s.end_time,
                "subject_name": s.subject.name, "rooms": rooms_by_session.get(s.id, []),
            }
            for s in sessions
        ]
        return Response({"exam": as_row(exam), "sessions": result})


class ExamMarkReadyView(APIView):
    permission_classes = (IsExamDept,)

    @extend_schema(request=None, responses=DICT_SCHEMA, tags=["exam-management"])
    def post(self, request, exam_id: str):
        if not PuExam.objects.filter(id=exam_id).exists():
            return _err("Exam not found.", status.HTTP_404_NOT_FOUND)
        expected = [sid for b in load_session_batches(exam_id) for sid in b.student_ids]
        problems: list[str] = []
        for s in ExamSession.objects.filter(exam_id=exam_id).annotate(
            room_count=Count("room_allocations", distinct=True), invig_count=Count("invigilator_assignments", distinct=True)
        ):
            summary = _session_summary(s.id, expected)
            if summary["unallocated"] > 0:
                problems.append(f"Session {s.id}: {summary['unallocated']} student(s) unallocated.")
            problems.extend(f"Session {s.id}: {c}" for c in summary["conflicts"])
            if s.room_count > s.invig_count:
                problems.append(f"Session {s.id}: {s.room_count - s.invig_count} room(s) still need an invigilator.")
        if problems:
            return _err(f"Cannot mark ready — {'; '.join(problems)}", problems=problems)
        PuExam.objects.filter(id=exam_id).update(status=PuExam.Status.READY_TO_PUBLISH)
        log_audit(request, "EXAM_MARKED_READY", "exams", exam_id, {})
        return Response({"success": True, "message": "Exam marked ready to publish."})


class ExamPublishView(APIView):
    permission_classes = (IsExamDept,)

    @extend_schema(request=None, responses=DICT_SCHEMA, tags=["exam-management"])
    def post(self, request, exam_id: str):
        exam = PuExam.objects.filter(id=exam_id).first()
        if not exam:
            return _err("Exam not found.", status.HTTP_404_NOT_FOUND)
        if exam.status != PuExam.Status.READY_TO_PUBLISH:
            return _err("Mark the exam ready to publish first (all sessions must be fully, validly allocated).")
        PuExam.objects.filter(id=exam_id).update(status=PuExam.Status.PUBLISHED, published_at=timezone.now())
        log_audit(request, "EXAM_PUBLISHED", "exams", exam_id, {})
        # Fan-out to every invigilator/student/parent runs on the Celery worker.
        transaction.on_commit(lambda: dispatch_async(notify_exam_published_task, exam_id))
        return Response({"success": True, "message": "Exam published."})


class ExamNotifyChangesView(APIView):
    permission_classes = (IsExamDept,)

    @extend_schema(request=serializers.DictField(), responses=DICT_SCHEMA, tags=["exam-management"])
    def post(self, request, exam_id: str):
        from apps.exams.notifications import notify_exam_changes

        session_ids = request.data.get("session_ids")
        if not isinstance(session_ids, list) or not session_ids:
            return _err("session_ids is required.")
        if not PuExam.objects.filter(id=exam_id).exists():
            return _err("Exam not found.", status.HTTP_404_NOT_FOUND)
        notified = notify_exam_changes(exam_id, session_ids)
        log_audit(request, "EXAM_CHANGE_NOTIFIED", "exams", exam_id, {"session_ids": session_ids, "notified": notified})
        return Response({"success": True, "notified": notified})


# ---------------------------------------------------------------------------
# Invigilator allocation
# ---------------------------------------------------------------------------


def _mark_invigilators_allocated_if_complete(session: ExamSession) -> None:
    total = ExamRoomAllocation.objects.filter(exam_session_id=session.id).count()
    assigned = ExamInvigilatorAssignment.objects.filter(exam_session_id=session.id).count()
    if total > 0 and total == assigned:
        PuExam.objects.filter(id=session.exam_id).exclude(status=PuExam.Status.PUBLISHED).update(
            status=PuExam.Status.INVIGILATORS_ALLOCATED
        )


class SessionInvigilatorOptionsView(APIView):
    permission_classes = (IsExamDeptOrHod,)

    @extend_schema(responses=DICT_SCHEMA, tags=["exam-management"])
    def get(self, request, session_id: str):
        session = _session_with_exam(session_id)
        if not session:
            return _err("Exam session not found.", status.HTTP_404_NOT_FOUND)
        pool = load_approved_invigilator_pool(session_id)
        teachers = [
            {**t, "isInPool": t["teacherId"] in pool}
            for t in load_teacher_availability(session.exam.branch_id, session, request.query_params.get("department_id"))
        ]
        return Response({
            "teachers": teachers,
            "roomsNeedingInvigilators": _rooms_needing_invigilators(session_id),
            "poolSize": len(pool),
        })


class SessionAutoInvigilatorsView(APIView):
    permission_classes = (IsExamDept,)

    @extend_schema(request=None, responses=DICT_SCHEMA, tags=["exam-management"])
    def post(self, request, session_id: str):
        session = _session_with_exam(session_id)
        if not session:
            return _err("Exam session not found.", status.HTTP_404_NOT_FOUND)
        pool = load_approved_invigilator_pool(session_id)
        if not pool:
            return _err(
                "No HOD-approved invigilators yet for this session. Send an invigilator request to a department "
                "first, and wait for the HOD to select lecturers."
            )
        teachers = [t for t in load_teacher_availability(session.exam.branch_id, session) if t["teacherId"] in pool]
        rooms = [{"roomId": r["room_id"], "roomNumber": r["room_number"]} for r in _rooms_needing_invigilators(session_id)]
        plan, unfilled = select_invigilators_automatic(rooms, teachers)
        ExamInvigilatorAssignment.objects.bulk_create([
            ExamInvigilatorAssignment(
                id=prefixed_id("exinvasn"), exam_session_id=session_id, room_id=p["roomId"],
                teacher_id=p["teacherId"], assigned_via=ExamInvigilatorAssignment.AssignedVia.AUTO,
            )
            for p in plan
        ])
        _mark_invigilators_allocated_if_complete(session)
        log_audit(request, "EXAM_INVIGILATORS_AUTO_ASSIGNED", "exam_sessions", session_id, {
            "assigned": len(plan), "unfilled": len(unfilled),
        })
        return Response({"success": True, "assigned": len(plan), "unfilledRoomIds": unfilled})


class SessionManualInvigilatorView(APIView):
    permission_classes = (IsExamDept,)

    @extend_schema(request=serializers.DictField(), responses=DICT_SCHEMA, tags=["exam-management"])
    def put(self, request, session_id: str):
        room_id, teacher_id = request.data.get("room_id"), request.data.get("teacher_id")
        if not room_id or not teacher_id:
            return _err("room_id and teacher_id are required.")
        session = ExamSession.objects.filter(id=session_id).first()
        if not session:
            return _err("Exam session not found.", status.HTTP_404_NOT_FOUND)
        if not ExamRoomAllocation.objects.filter(exam_session_id=session_id, room_id=room_id).exists():
            return _err("That room is not allocated to this exam session.")
        if teacher_id not in load_approved_invigilator_pool(session_id):
            return _err(
                "That lecturer has not been approved by their HOD for this session yet. "
                "Send (or wait on) an invigilator request first."
            )
        if _overlapping_invigilation(teacher_id, session).exclude(exam_session_id=session_id, room_id=room_id).exists():
            return _err("This lecturer is already assigned elsewhere at an overlapping time.")
        with transaction.atomic():
            ExamInvigilatorAssignment.objects.filter(exam_session_id=session_id, room_id=room_id).delete()
            ExamInvigilatorAssignment.objects.create(
                id=prefixed_id("exinvasn"), exam_session_id=session_id, room_id=room_id, teacher_id=teacher_id,
                assigned_via=ExamInvigilatorAssignment.AssignedVia.MANUAL,
            )
        _mark_invigilators_allocated_if_complete(session)
        log_audit(request, "EXAM_INVIGILATOR_MANUALLY_ASSIGNED", "exam_sessions", session_id, {
            "room_id": room_id, "teacher_id": teacher_id,
        })
        return Response({"success": True, "message": "Invigilator assigned."})


class SessionInvigilatorsView(APIView):
    permission_classes = (IsAuthenticated,)

    @extend_schema(responses=DICT_SCHEMA, tags=["exam-management"])
    def get(self, request, session_id: str):
        assignments = [
            as_row(ia, teacher_name=ia.teacher.user.name, room_number=ia.room.room_number, floor=ia.room.floor)
            for ia in ExamInvigilatorAssignment.objects.select_related("teacher__user", "room").filter(exam_session_id=session_id)
        ]
        # QR tokens are bearer credentials for duty attendance; only the exam office sees them.
        if request.user.role not in EXAM_ROLES:
            for a in assignments:
                a.pop("qr_token", None)
        return Response({"assignments": assignments})


# ---------------------------------------------------------------------------
# HOD invigilator-request workflow
# ---------------------------------------------------------------------------


class InvigilatorRequestListCreateView(APIView):
    permission_classes = (IsExamDeptOrHod,)

    def get_permissions(self):
        if self.request.method == "POST":
            return [IsExamDept()]
        return super().get_permissions()

    @extend_schema(responses=DICT_SCHEMA, tags=["exam-management"])
    def get(self, request):
        qs = ExamInvigilatorRequest.objects.select_related(
            "department", "exam_session__subject", "exam_session__exam"
        ).annotate(selected_count=Count("selections"))
        if request.user.role == "HOD":
            dept_id = Department.objects.filter(hod_user_id=request.user.id).values_list("id", flat=True).first()
            if not dept_id:
                return Response({"requests": []})
            qs = qs.filter(department_id=dept_id)
        requests_out = [
            as_row(
                r,
                department_name=r.department.name,
                exam_date=r.exam_session.exam_date,
                start_time=r.exam_session.start_time,
                end_time=r.exam_session.end_time,
                subject_name=r.exam_session.subject.name,
                exam_name=r.exam_session.exam.name,
                selected_count=r.selected_count,
                remaining=r.required_count - r.selected_count,
            )
            for r in qs.order_by("-requested_at")
        ]
        return Response({"requests": requests_out})

    @extend_schema(request=serializers.DictField(), responses=DICT_SCHEMA, tags=["exam-management"])
    def post(self, request):
        d = request.data
        try:
            required = int(d.get("required_count") or 0)
        except (TypeError, ValueError):
            required = 0
        if not d.get("exam_session_id") or not d.get("department_id") or required < 1:
            return _err("exam_session_id, department_id and a positive required_count are required.")
        session = _session_with_exam(d["exam_session_id"])
        if not session:
            return _err("Exam session not found.", status.HTTP_404_NOT_FOUND)
        dept = Department.objects.filter(id=d["department_id"]).first()
        if not dept:
            return _err("Department not found.", status.HTTP_404_NOT_FOUND)
        req = ExamInvigilatorRequest.objects.create(
            id=prefixed_id("exinvreq"), exam_session=session, department=dept, required_count=required,
            status=ExamInvigilatorRequest.Status.PENDING, requested_by=request.user,
        )
        if dept.hod_user_id:
            message = (
                f"{session.exam.name} — {required} invigilator(s) needed from your department for the session on "
                f"{session.exam_date} at {session.start_time}."
            )
            create_notification(dept.hod_user_id, "Invigilator Request", message, "invigilator-requests")
            dispatch_async(send_push_to_users_task, [dept.hod_user_id], {
                "title": "Invigilator Request", "body": message, "data": {"type": "invigilator_request", "id": req.id},
            })
        log_audit(request, "EXAM_INVIGILATOR_REQUEST_CREATED", "exam_invigilator_requests", req.id, {
            "department_id": dept.id, "required_count": required,
        })
        return Response(
            {"success": True, "id": req.id, "message": "Invigilator request sent to the department HOD."},
            status=status.HTTP_201_CREATED,
        )


def _hod_owns_request(request, inv_request: ExamInvigilatorRequest) -> bool:
    if request.user.role != "HOD":
        return True
    return Department.objects.filter(id=inv_request.department_id, hod_user_id=request.user.id).exists()


class InvigilatorRequestCandidatesView(APIView):
    permission_classes = (IsExamDeptOrHod,)

    @extend_schema(responses=DICT_SCHEMA, tags=["exam-management"])
    def get(self, request, request_id: str):
        inv_req = ExamInvigilatorRequest.objects.select_related("exam_session__exam").filter(id=request_id).first()
        if not inv_req:
            return _err("Request not found.", status.HTTP_404_NOT_FOUND)
        if not _hod_owns_request(request, inv_req):
            return _err("This request belongs to another department.", status.HTTP_403_FORBIDDEN)
        candidates = load_teacher_availability(inv_req.exam_session.exam.branch_id, inv_req.exam_session, inv_req.department_id)
        selected = set(ExamInvigilatorRequestSelection.objects.filter(request_id=request_id).values_list("teacher_id", flat=True))
        return Response({
            "request": as_row(inv_req, branch_id=inv_req.exam_session.exam.branch_id),
            "candidates": [{**c, "isSelected": c["teacherId"] in selected} for c in candidates],
        })


class InvigilatorRequestFulfillView(APIView):
    permission_classes = (IsExamDeptOrHod,)

    @extend_schema(request=serializers.DictField(), responses=DICT_SCHEMA, tags=["exam-management"])
    def put(self, request, request_id: str):
        teacher_ids = request.data.get("teacher_ids")
        if not isinstance(teacher_ids, list):
            return _err("teacher_ids must be an array.")
        teacher_ids = list(dict.fromkeys(str(t) for t in teacher_ids))
        inv_req = ExamInvigilatorRequest.objects.select_related("exam_session").filter(id=request_id).first()
        if not inv_req:
            return _err("Request not found.", status.HTTP_404_NOT_FOUND)
        if not _hod_owns_request(request, inv_req):
            return _err("This request belongs to another department.", status.HTTP_403_FORBIDDEN)
        session = inv_req.exam_session
        if ExamInvigilatorAssignment.objects.filter(
            teacher_id__in=teacher_ids,
            exam_session__exam_date=session.exam_date,
            exam_session__start_time__lt=session.end_time,
            exam_session__end_time__gt=session.start_time,
        ).exists():
            return _err("One of the selected lecturers is already unavailable at this time. Refresh candidates and try again.")
        with transaction.atomic():
            ExamInvigilatorRequestSelection.objects.filter(request_id=request_id).delete()
            ExamInvigilatorRequestSelection.objects.bulk_create([
                ExamInvigilatorRequestSelection(id=prefixed_id("exinvsel"), request_id=request_id, teacher_id=t, selected_by=request.user)
                for t in teacher_ids
            ])
            n = len(teacher_ids)
            inv_req.status = "FULFILLED" if n >= inv_req.required_count else ("PARTIAL" if n > 0 else "PENDING")
            inv_req.save(update_fields=["status"])
        log_audit(request, "EXAM_INVIGILATOR_REQUEST_FULFILLED", "exam_invigilator_requests", request_id, {"teacher_ids": teacher_ids})
        return Response({"success": True, "message": "Selection submitted to the Exam Department."})


class InvigilatorRequestAssignRoomView(APIView):
    permission_classes = (IsExamDept,)

    @extend_schema(request=serializers.DictField(), responses=DICT_SCHEMA, tags=["exam-management"])
    def post(self, request, request_id: str):
        teacher_id, room_id = request.data.get("teacher_id"), request.data.get("room_id")
        if not teacher_id or not room_id:
            return _err("teacher_id and room_id are required.")
        inv_req = ExamInvigilatorRequest.objects.select_related("exam_session").filter(id=request_id).first()
        if not inv_req:
            return _err("Request not found.", status.HTTP_404_NOT_FOUND)
        if not ExamInvigilatorRequestSelection.objects.filter(request_id=request_id, teacher_id=teacher_id).exists():
            return _err("That lecturer was not approved by the HOD for this request.")
        session_id = inv_req.exam_session_id
        if not ExamRoomAllocation.objects.filter(exam_session_id=session_id, room_id=room_id).exists():
            return _err("That room is not allocated to this exam session.")
        with transaction.atomic():
            ExamInvigilatorAssignment.objects.filter(exam_session_id=session_id, room_id=room_id).delete()
            ExamInvigilatorAssignment.objects.create(
                id=prefixed_id("exinvasn"), exam_session_id=session_id, room_id=room_id, teacher_id=teacher_id,
                assigned_via=ExamInvigilatorAssignment.AssignedVia.HOD, request=inv_req,
            )
        _mark_invigilators_allocated_if_complete(inv_req.exam_session)
        log_audit(request, "EXAM_INVIGILATOR_ASSIGNED_FROM_POOL", "exam_invigilator_requests", request_id, {
            "teacher_id": teacher_id, "room_id": room_id,
        })
        return Response({"success": True, "message": "Invigilator assigned from the HOD-approved pool."})


# ---------------------------------------------------------------------------
# Student / parent seating, lecturer duties, QR invigilation attendance
# ---------------------------------------------------------------------------

SEATING_FIELDS = dict(
    exam_name=F("exam_session__exam__name"),
    pu_level=F("exam_session__exam__pu_level"),
    instructions=F("exam_session__exam__instructions"),
    exam_date=F("exam_session__exam_date"),
    start_time=F("exam_session__start_time"),
    end_time=F("exam_session__end_time"),
    reporting_time=F("exam_session__reporting_time"),
    subject_name=F("exam_session__subject__name"),
    room_number=F("room__room_number"),
    floor=F("room__floor"),
)


class MySeatingView(APIView):
    permission_classes = (IsAuthenticated,)

    @extend_schema(responses=DICT_SCHEMA, tags=["exam-management"])
    def get(self, request):
        sp = getattr(request.user, "student_profile", None)
        if not sp:
            return Response({"seating": []})
        rows = (
            ExamStudentAllocation.objects.filter(student_id=sp.id, exam_session__exam__status=PuExam.Status.PUBLISHED)
            .values("bench_number", "seat_number", **SEATING_FIELDS)
            .order_by("exam_session__exam_date", "exam_session__start_time")
        )
        return Response({"seating": list(rows)})


class ChildSeatingView(APIView):
    permission_classes = (IsAuthenticated,)

    @extend_schema(responses=DICT_SCHEMA, tags=["exam-management"])
    def get(self, request):
        child_ids = list(StudentProfile.objects.filter(parent_user_id=request.user.id).values_list("id", flat=True))
        if not child_ids:
            return Response({"seating": []})
        rows = (
            ExamStudentAllocation.objects.filter(student_id__in=child_ids, exam_session__exam__status=PuExam.Status.PUBLISHED)
            .values("student_id", "bench_number", "seat_number", student_name=F("student__name"), **SEATING_FIELDS)
            .order_by("exam_session__exam_date", "exam_session__start_time")
        )
        return Response({"seating": list(rows)})


class MyDutiesView(APIView):
    permission_classes = (IsAuthenticated,)

    @extend_schema(responses=DICT_SCHEMA, tags=["exam-management"])
    def get(self, request):
        teacher_id = user_teacher_id(request.user)
        if not teacher_id:
            return Response({"duties": []})
        qs = list(
            ExamInvigilatorAssignment.objects.select_related("room", "exam_session__subject", "exam_session__exam")
            .filter(teacher_id=teacher_id, exam_session__exam__status=PuExam.Status.PUBLISHED)
            .order_by("exam_session__exam_date", "exam_session__start_time")
        )
        cfgs = _room_configs({ia.room_id for ia in qs})
        duties = []
        for ia in qs:
            s = ia.exam_session
            benches, spb, _ = _benches(cfgs.get(ia.room_id))
            duties.append({
                "assignment_id": ia.id, "room_id": ia.room_id, "room_number": ia.room.room_number, "floor": ia.room.floor,
                "exam_date": s.exam_date, "start_time": s.start_time, "end_time": s.end_time,
                "reporting_time": s.reporting_time, "subject_name": s.subject.name, "exam_name": s.exam.name,
                "pu_level": s.exam.pu_level, "instructions": s.exam.instructions, "session_id": s.id,
                "duty_attendance_status": ia.duty_attendance_status, "duty_marked_at": ia.duty_marked_at,
                "benches": benches, "seats_per_bench": spb,
            })
        return Response({"duties": duties})


class DutyQrTokenView(APIView):
    permission_classes = (IsAuthenticated,)

    @extend_schema(request=None, responses=DICT_SCHEMA, tags=["exam-management"])
    def post(self, request, assignment_id: str):
        teacher_id = user_teacher_id(request.user)
        if not teacher_id:
            return _err("No teacher profile linked to this account.", status.HTTP_403_FORBIDDEN)
        ia = (
            ExamInvigilatorAssignment.objects.select_related("room", "exam_session__subject", "exam_session__exam")
            .filter(id=assignment_id)
            .first()
        )
        if not ia:
            return _err("Duty not found.", status.HTTP_404_NOT_FOUND)
        if ia.teacher_id != teacher_id:
            return _err("This duty is not assigned to you.", status.HTTP_403_FORBIDDEN)
        if ia.duty_attendance_status == "PRESENT":
            return _err("Your invigilation attendance for this duty is already marked present.")
        s = ia.exam_session
        start, end = _session_window(s.exam_date, s.start_time, s.end_time)
        now = timezone.now()
        if now < start or now > end:
            return _err(
                "This QR code can only be generated between 30 minutes before the exam starts and when it ends "
                f"({s.start_time}–{s.end_time} on {s.exam_date})."
            )
        token = secrets.token_hex(16)
        ia.qr_token, ia.qr_token_generated_at = token, now
        ia.save(update_fields=["qr_token", "qr_token_generated_at"])
        return Response({
            "token": token, "examName": s.exam.name, "subjectName": s.subject.name,
            "roomNumber": ia.room.room_number, "validUntil": s.end_time,
        })


class InvigilationScanView(APIView):
    permission_classes = (IsGateKeeperOfInvigilation,)

    @extend_schema(request=serializers.DictField(), responses=DICT_SCHEMA, tags=["exam-management"])
    def post(self, request):
        token = request.data.get("token")
        if not token:
            return _err("token is required.")
        ia = (
            ExamInvigilatorAssignment.objects.select_related("room", "teacher__user", "exam_session__subject", "exam_session__exam")
            .filter(qr_token=str(token))
            .first()
        )
        if not ia:
            return _err("Invalid or expired QR code.", status.HTTP_404_NOT_FOUND)
        s = ia.exam_session
        info = {
            "teacherName": ia.teacher.user.name, "roomNumber": ia.room.room_number,
            "subjectName": s.subject.name, "examName": s.exam.name,
        }
        if ia.duty_attendance_status == "PRESENT":
            return Response({
                "success": True, "alreadyMarked": True,
                "message": f"{info['teacherName']} was already marked present for this duty.", **info,
            })
        start, end = _session_window(s.exam_date, s.start_time, s.end_time)
        now = timezone.now()
        if now < start or now > end:
            return _err("This QR code has expired — it is only valid during the exam window.")
        ia.duty_attendance_status, ia.duty_marked_by, ia.duty_marked_at, ia.qr_token = "PRESENT", request.user, now, None
        ia.save(update_fields=["duty_attendance_status", "duty_marked_by", "duty_marked_at", "qr_token"])
        log_audit(request, "EXAM_INVIGILATION_ATTENDANCE_MARKED", "exam_invigilator_assignments", ia.id, {
            "teacher": info["teacherName"], "room": info["roomNumber"], "exam": info["examName"],
        })
        return Response({
            "success": True, "alreadyMarked": False,
            "message": f"{info['teacherName']} marked present for invigilation duty.", **info,
        })
