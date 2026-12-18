"""Academic operations endpoints: substitutions, floor attender, lectures, counselling, discipline."""
from __future__ import annotations

from django.db import transaction
from django.db.models import Count, Q
from django.utils import timezone
from drf_spectacular.utils import extend_schema
from rest_framework import serializers, status
from rest_framework.parsers import FormParser, MultiPartParser
from rest_framework.permissions import IsAuthenticated
from rest_framework.response import Response
from rest_framework.views import APIView

from apps.academics.models import (
    CounsellingRecord,
    DisciplineRecord,
    LectureConcept,
    LectureSession,
    SubstitutionAssignment,
    TeacherAbsence,
    TeacherProfile,
    TimetableEntry,
)
from apps.academics.utils import day_of_week_for_date, resolve_hod_department_id, today_iso
from apps.attendance.models import AttendanceRecord
from apps.common.audit import log_audit
from apps.common.permissions import IsManagement, make_role_permission
from apps.common.storage import save_uploaded_media
from apps.core.models import Room
from apps.core.views import create_notification
from apps.workers.tasks import dispatch_async, send_push_to_users_task

IsFloorOperator = make_role_permission("FLOOR_ATTENDER", "ADMIN", "PRINCIPAL", "HOD")
IsSessionEditor = make_role_permission("FLOOR_ATTENDER", "TEACHER", "HOD", "ADMIN")
IsSubActor = make_role_permission("HOD", "PRINCIPAL", "ADMIN", "TEACHER")
IsCounsellor = make_role_permission("TEACHER", "HOD", "ADMIN", "PRINCIPAL")
IsDisciplineRole = make_role_permission("WARDEN", "HEAD_WARDEN", "ADMIN", "PRINCIPAL", "HOD")


# ---------------------------------------------------------------------------
# Substitutions (/api/substitutions/*)
# ---------------------------------------------------------------------------


class MarkTeacherAbsenceView(APIView):
    permission_classes = (IsAuthenticated, IsSubActor)

    @extend_schema(responses={"200": serializers.DictField()}, tags=["substitutions"])
    def post(self, request):
        data = request.data or {}
        teacher_id = data.get("teacher_id")
        target_date = data.get("date")
        reason = data.get("reason") or "Absent/Leave"
        if not teacher_id or not target_date:
            return Response({"error": "teacher_id and date are required."}, status=status.HTTP_400_BAD_REQUEST)

        if request.user.role == "TEACHER":
            own = TeacherProfile.objects.filter(user_id=request.user.id).first()
            if not own or own.id != teacher_id:
                return Response({"error": "You can only mark yourself absent."}, status=status.HTTP_403_FORBIDDEN)

        day_of_week = day_of_week_for_date(target_date)
        absence, _ = TeacherAbsence.objects.update_or_create(
            teacher_id=teacher_id,
            date=target_date,
            defaults={"reason": reason, "status": "RECORDED"},
        )
        entries = (
            TimetableEntry.objects.select_related("subject", "class_ref", "section", "batch", "room", "teacher__user")
            .filter(teacher_id=teacher_id, day_of_week=day_of_week)
            .order_by("period_number")
        )
        affected_periods = [
            {
                "id": e.id,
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
                "class_name": e.class_ref.name,
                "section_name": e.section.name,
                "batch_name": e.batch.name,
                "room_number": e.room.room_number,
                "floor": e.room.floor,
                "teacher_name": e.teacher.user.name,
            }
            for e in entries
        ]
        log_audit(
            request,
            "TEACHER_MARKED_ABSENT",
            "teacher_absences",
            absence.id,
            {"teacher_id": teacher_id, "date": target_date, "affected_count": len(affected_periods)},
        )
        return Response(
            {
                "success": True,
                "message": f"Teacher marked absent. {len(affected_periods)} timetable period(s) require substitution.",
                "absenceId": absence.id,
                "affectedPeriods": affected_periods,
            }
        )


class SubstitutionCenterView(APIView):
    permission_classes = (IsAuthenticated, IsManagement)

    @extend_schema(responses={"200": serializers.DictField()}, tags=["substitutions"])
    def get(self, request):
        branch_id = request.query_params.get("branch_id") or request.user.branch_id
        target_date = request.query_params.get("date") or today_iso()
        day_of_week = day_of_week_for_date(target_date)
        hod_dept_id = resolve_hod_department_id(request.user)

        teacher_qs = TeacherProfile.objects.select_related("user", "department").filter(
            user__branch_id=branch_id, user__is_active=True
        )
        if hod_dept_id:
            teacher_qs = teacher_qs.filter(department_id=hod_dept_id)
        all_branch_teachers = list(
            TeacherProfile.objects.select_related("user", "department")
            .filter(user__branch_id=branch_id, user__is_active=True)
            .order_by("user__name")
        )
        scoped_teachers = [
            {
                "teacher_id": t.id,
                "teacher_name": t.user.name,
                "employee_id": t.employee_id,
                "department_name": t.department.name if t.department else None,
                "department_id": t.department_id,
            }
            for t in (all_branch_teachers if not hod_dept_id else [t for t in all_branch_teachers if t.department_id == hod_dept_id])
        ]

        abs_qs = TeacherAbsence.objects.select_related("teacher__user", "teacher__department").filter(
            date=target_date, status="RECORDED", teacher__user__branch_id=branch_id
        )
        if hod_dept_id:
            abs_qs = abs_qs.filter(teacher__department_id=hod_dept_id)
        absences = [
            {
                "id": a.id,
                "teacher_id": a.teacher_id,
                "date": a.date,
                "reason": a.reason,
                "status": a.status,
                "teacher_name": a.teacher.user.name,
                "teacher_phone": a.teacher.user.phone,
                "employee_id": a.teacher.employee_id,
                "department_name": a.teacher.department.name if a.teacher.department else None,
                "department_id": a.teacher.department_id,
            }
            for a in abs_qs
        ]
        absent_ids = {a["teacher_id"] for a in absences}
        present_teachers = [t for t in scoped_teachers if t["teacher_id"] not in absent_ids]

        tt_busy_by_period: dict[int, set[str]] = {}
        for tid, pno in TimetableEntry.objects.filter(branch_id=branch_id, day_of_week=day_of_week).values_list(
            "teacher_id", "period_number"
        ):
            tt_busy_by_period.setdefault(pno, set()).add(tid)

        subs_by_entry = {}
        sub_busy_by_period: dict[int, set[str]] = {}
        for sa in SubstitutionAssignment.objects.select_related(
            "substitute_teacher__user", "timetable_entry"
        ).filter(date=target_date, timetable_entry__branch_id=branch_id):
            subs_by_entry[sa.timetable_entry_id] = {
                "id": sa.id,
                "timetable_entry_id": sa.timetable_entry_id,
                "date": sa.date,
                "original_teacher_id": sa.original_teacher_id,
                "substitute_teacher_id": sa.substitute_teacher_id,
                "status": sa.status,
                "remarks": sa.remarks,
                "substitute_teacher_name": sa.substitute_teacher.user.name,
                "substitute_employee_id": sa.substitute_teacher.employee_id,
            }
            sub_busy_by_period.setdefault(sa.timetable_entry.period_number, set()).add(sa.substitute_teacher_id)

        all_absent_branch = set(
            TeacherAbsence.objects.filter(date=target_date, status="RECORDED", teacher__user__branch_id=branch_id).values_list(
                "teacher_id", flat=True
            )
        )

        entries_by_teacher: dict[str, list[TimetableEntry]] = {}
        for entry in (
            TimetableEntry.objects.select_related("subject", "class_ref", "section", "batch", "room")
            .filter(teacher_id__in=absent_ids, day_of_week=day_of_week)
            .order_by("period_number")
        ):
            entries_by_teacher.setdefault(entry.teacher_id, []).append(entry)

        requirements = []
        for ab in absences:
            for entry in entries_by_teacher.get(ab["teacher_id"], []):
                existing_sub = subs_by_entry.get(entry.id)
                rec_sub = None
                if not existing_sub:
                    excluded = (
                        tt_busy_by_period.get(entry.period_number, set())
                        | sub_busy_by_period.get(entry.period_number, set())
                        | all_absent_branch
                    )
                    free_pool = [t for t in all_branch_teachers if t.id not in excluded]
                    free_pool.sort(key=lambda t: (0 if t.department_id == ab["department_id"] else 1, t.user.name))
                    if free_pool:
                        best = free_pool[0]
                        rec_sub = {
                            "teacher_id": best.id,
                            "teacher_name": best.user.name,
                            "employee_id": best.employee_id,
                            "department_name": best.department.name if best.department else None,
                        }
                requirements.append(
                    {
                        "absence": ab,
                        "timetableEntry": {
                            "id": entry.id,
                            "period_number": entry.period_number,
                            "start_time": entry.start_time,
                            "end_time": entry.end_time,
                            "subject_id": entry.subject_id,
                            "subject_name": entry.subject.name,
                            "subject_code": entry.subject.code,
                            "class_id": entry.class_ref_id,
                            "class_name": entry.class_ref.name,
                            "section_id": entry.section_id,
                            "section_name": entry.section.name,
                            "batch_id": entry.batch_id,
                            "batch_name": entry.batch.name,
                            "room_id": entry.room_id,
                            "room_number": entry.room.room_number,
                            "floor": entry.room.floor,
                        },
                        "dayOfWeek": day_of_week,
                        "date": target_date,
                        "substitutionAssignment": existing_sub,
                        "recommendedSubstitute": rec_sub,
                        "status": existing_sub["status"] if existing_sub else "SUBSTITUTION REQUIRED",
                    }
                )

        return Response(
            {
                "date": target_date,
                "dayOfWeek": day_of_week,
                "absentTeacherCount": len(absences),
                "absences": absences,
                "absentTeacherIds": list(absent_ids),
                "presentTeachers": present_teachers,
                "scopedToDepartment": hod_dept_id,
                "requirements": requirements,
            }
        )


class SubstitutionAvailableTeachersView(APIView):
    permission_classes = (IsAuthenticated, IsSubActor)

    @extend_schema(responses={"200": serializers.DictField()}, tags=["substitutions"])
    def get(self, request):
        branch_id = request.query_params.get("branch_id") or request.user.branch_id
        target_date = request.query_params.get("date") or today_iso()
        day_of_week = request.query_params.get("day_of_week") or "Monday"
        period_number = int(request.query_params.get("period_number") or 1)
        hod_dept_id = resolve_hod_department_id(request.user)
        department_id = hod_dept_id or request.query_params.get("department_id")
        exclude_teacher_id = request.query_params.get("exclude_teacher_id")

        qs = TeacherProfile.objects.select_related("user", "department").filter(user__branch_id=branch_id, user__is_active=True)
        if department_id:
            qs = qs.filter(department_id=department_id)
        if exclude_teacher_id:
            qs = qs.exclude(id=exclude_teacher_id)
        all_teachers = qs.order_by("user__name")

        busy_tt = set(
            TimetableEntry.objects.filter(
                branch_id=branch_id, day_of_week=day_of_week, period_number=period_number
            ).values_list("teacher_id", flat=True)
        )
        busy_subs = set(
            SubstitutionAssignment.objects.filter(
                timetable_entry__branch_id=branch_id, date=target_date, timetable_entry__period_number=period_number
            ).values_list("substitute_teacher_id", flat=True)
        )
        absent = set(TeacherAbsence.objects.filter(date=target_date, status="RECORDED").values_list("teacher_id", flat=True))

        evaluated = []
        for t in all_teachers:
            is_abs = t.id in absent
            in_class = t.id in busy_tt
            on_sub = t.id in busy_subs
            is_free = not is_abs and not in_class and not on_sub
            evaluated.append(
                {
                    "teacher_id": t.id,
                    "employee_id": t.employee_id,
                    "name": t.user.name,
                    "phone": t.user.phone,
                    "avatar_url": t.user.avatar_url,
                    "department_id": t.department_id,
                    "department_name": t.department.name if t.department else None,
                    "department_code": t.department.code if t.department else None,
                    "designation": t.designation,
                    "qualification": t.qualification,
                    "isFree": is_free,
                    "isAbsent": is_abs,
                    "hasTimetableClass": in_class,
                    "hasSubDuty": on_sub,
                    "statusLabel": "ABSENT" if is_abs else ("IN CLASS" if in_class else ("ON SUB DUTY" if on_sub else "FREE PERIOD")),
                }
            )
        evaluated.sort(key=lambda item: 0 if item["isFree"] else 1)
        return Response({"periodNumber": period_number, "dayOfWeek": day_of_week, "date": target_date, "teachers": evaluated})


class SubstitutionAssignView(APIView):
    permission_classes = (IsAuthenticated, IsSubActor)

    @extend_schema(responses={"200": serializers.DictField()}, tags=["substitutions"])
    def post(self, request):
        data = request.data or {}
        entry_id = data.get("timetable_entry_id")
        target_date = data.get("date")
        orig_id = data.get("original_teacher_id")
        sub_id = data.get("substitute_teacher_id")
        remarks = data.get("remarks") or "Assigned by HOD"

        if not all((entry_id, target_date, orig_id, sub_id)):
            return Response({"error": "Missing required parameters for substitution assignment."}, status=status.HTTP_400_BAD_REQUEST)

        if request.user.role == "TEACHER":
            own = TeacherProfile.objects.filter(user_id=request.user.id).first()
            if not own or own.id != orig_id:
                return Response({"error": "You can only assign a substitute for your own periods."}, status=status.HTTP_403_FORBIDDEN)

        tt = TimetableEntry.objects.select_related("room", "subject", "class_ref", "section").filter(id=entry_id).first()
        with transaction.atomic():
            sub_obj = SubstitutionAssignment.objects.create(
                timetable_entry_id=entry_id,
                date=target_date,
                original_teacher_id=orig_id,
                substitute_teacher_id=sub_id,
                assigned_by=request.user,
                status=SubstitutionAssignment.Status.ASSIGNED,
                remarks=remarks,
            )
            if tt:
                lec = LectureSession.objects.filter(timetable_entry_id=entry_id, date=target_date).first()
                if lec:
                    lec.substitute_teacher_id = sub_id
                    lec.teacher_status = LectureSession.TeacherStatus.SUBSTITUTE
                    lec.save(update_fields=["substitute_teacher", "teacher_status"])
                else:
                    LectureSession.objects.create(
                        branch_id=tt.branch_id,
                        timetable_entry=tt,
                        date=target_date,
                        academic_year="2026-27",
                        class_ref_id=tt.class_ref_id,
                        section_id=tt.section_id,
                        batch_id=tt.batch_id,
                        subject_id=tt.subject_id,
                        teacher_id=orig_id,
                        substitute_teacher_id=sub_id,
                        room_id=tt.room_id,
                        floor=tt.room.floor if tt.room else 1,
                        scheduled_start=tt.start_time,
                        scheduled_end=tt.end_time,
                        teacher_status=LectureSession.TeacherStatus.SUBSTITUTE,
                        finalization_status=LectureSession.FinalizationStatus.PENDING,
                    )

        log_audit(request, "SUBSTITUTION_ASSIGNED", "substitution_assignments", sub_obj.id, {"timetable_entry_id": entry_id, "date": target_date, "substitute_teacher_id": sub_id})

        sub_tp = TeacherProfile.objects.filter(id=sub_id).first()
        if sub_tp and tt:
            msg = (
                f"You've been assigned as a substitute on {target_date}, period {tt.period_number}"
                f" ({tt.start_time}-{tt.end_time}): {tt.subject.name} — {tt.class_ref.name}{tt.section.name}."
            )
            create_notification(sub_tp.user_id, "Substitution Duty Assigned", msg, "my-schedule")
            dispatch_async(
                send_push_to_users_task,
                [sub_tp.user_id],
                {"title": "Substitution Duty Assigned", "body": msg, "data": {"type": "substitution", "id": sub_obj.id}},
            )

        return Response(
            {
                "success": True,
                "message": "Substitute teacher assigned successfully and the substitute has been notified.",
                "substitutionId": sub_obj.id,
            }
        )


# ---------------------------------------------------------------------------
# Floor Attender & Lectures (/api/floor-attender/*, /api/lectures/*)
# ---------------------------------------------------------------------------


class FloorAttenderDashboardView(APIView):
    permission_classes = (IsAuthenticated, IsFloorOperator)

    @extend_schema(responses={"200": serializers.DictField()}, tags=["lectures"])
    def get(self, request):
        branch_id = request.query_params.get("branch_id") or request.user.branch_id
        floor = int(request.query_params.get("floor") or 2)
        target_date = request.query_params.get("date") or today_iso()
        day_of_week = day_of_week_for_date(target_date)

        rooms = list(Room.objects.filter(branch_id=branch_id, floor=floor).order_by("room_number"))
        room_ids = [r.id for r in rooms]
        scheduled = []
        if room_ids:
            scheduled = list(
                TimetableEntry.objects.select_related(
                    "subject", "class_ref", "section", "batch", "room", "teacher__user"
                )
                .filter(branch_id=branch_id, day_of_week=day_of_week, room_id__in=room_ids)
                .order_by("period_number", "room__room_number")
            )

        tt_ids = [e.id for e in scheduled]
        sessions_by_tt = {
            ls.timetable_entry_id: ls
            for ls in LectureSession.objects.select_related(
                "substitute_teacher__user", "floor_attender", "concept_log"
            )
            .annotate(
                total_students=Count("attendance_records"),
                present_students=Count("attendance_records", filter=Q(attendance_records__status="PRESENT")),
                absent_students=Count("attendance_records", filter=Q(attendance_records__status="ABSENT")),
                late_students=Count("attendance_records", filter=Q(attendance_records__status="LATE")),
            )
            .filter(timetable_entry_id__in=tt_ids, date=target_date)
        }
        absences_by_teacher = {
            ta.teacher_id: ta
            for ta in TeacherAbsence.objects.filter(
                teacher_id__in=[e.teacher_id for e in scheduled], date=target_date, status="RECORDED"
            )
        }
        subs_by_tt = {
            sa.timetable_entry_id: sa
            for sa in SubstitutionAssignment.objects.select_related("substitute_teacher__user").filter(
                timetable_entry_id__in=tt_ids, date=target_date
            )
        }

        lectures_out = []
        for entry in scheduled:
            sess = sessions_by_tt.get(entry.id)
            absence = absences_by_teacher.get(entry.teacher_id)
            sub_asg = subs_by_tt.get(entry.id)
            concept = getattr(sess, "concept_log", None) if sess else None
            sess_dict = None
            if sess:
                sess_dict = {
                    "id": sess.id,
                    "timetable_entry_id": sess.timetable_entry_id,
                    "date": sess.date,
                    "teacher_time_in": sess.teacher_time_in,
                    "lecture_start_time": sess.lecture_start_time,
                    "lecture_end_time": sess.lecture_end_time,
                    "teacher_time_out": sess.teacher_time_out,
                    "teacher_status": sess.teacher_status,
                    "classroom_photo_url": sess.classroom_photo_url,
                    "recording_url": sess.recording_url,
                    "remarks": sess.remarks,
                    "finalization_status": sess.finalization_status,
                    "substitute_teacher_name": sess.substitute_teacher.user.name if sess.substitute_teacher else None,
                    "floor_attender_name": sess.floor_attender.name if sess.floor_attender else None,
                    "chapter": concept.chapter if concept else None,
                    "concept": concept.concept if concept else None,
                    "topic_taught": concept.topic_taught if concept else None,
                    "total_students": sess.total_students,
                    "present_students": sess.present_students,
                    "absent_students": sess.absent_students,
                    "late_students": sess.late_students,
                }
            computed_status = sess.teacher_status if sess else ("ABSENT" if absence else "PENDING")
            lectures_out.append(
                {
                    "timetableEntry": {
                        "id": entry.id,
                        "branch_id": entry.branch_id,
                        "day_of_week": entry.day_of_week,
                        "period_number": entry.period_number,
                        "start_time": entry.start_time,
                        "end_time": entry.end_time,
                        "subject_id": entry.subject_id,
                        "class_id": entry.class_ref_id,
                        "section_id": entry.section_id,
                        "batch_id": entry.batch_id,
                        "room_id": entry.room_id,
                        "teacher_id": entry.teacher_id,
                        "subject_name": entry.subject.name,
                        "subject_code": entry.subject.code,
                        "class_name": entry.class_ref.name,
                        "section_name": entry.section.name,
                        "batch_name": entry.batch.name,
                        "room_number": entry.room.room_number,
                        "floor": entry.room.floor,
                        "employee_id": entry.teacher.employee_id,
                        "teacher_name": entry.teacher.user.name,
                        "teacher_phone": entry.teacher.user.phone,
                    },
                    "session": sess_dict,
                    "isAbsent": absence is not None,
                    "substituteAssignment": (
                        {
                            "id": sub_asg.id,
                            "substitute_teacher_id": sub_asg.substitute_teacher_id,
                            "substitute_name": sub_asg.substitute_teacher.user.name,
                            "status": sub_asg.status,
                        }
                        if sub_asg
                        else None
                    ),
                    "computedTeacherStatus": computed_status,
                }
            )

        started = sum(1 for item in lectures_out if item["session"] and item["session"]["teacher_time_in"])
        completed = sum(1 for item in lectures_out if item["session"] and item["session"]["finalization_status"] == "COMPLETED")
        pending = sum(1 for item in lectures_out if not item["session"] or item["session"]["finalization_status"] == "PENDING")
        abs_cnt = sum(1 for item in lectures_out if item["isAbsent"])
        return Response(
            {
                "floor": floor,
                "date": target_date,
                "dayOfWeek": day_of_week,
                "rooms": [
                    {"id": r.id, "room_number": r.room_number, "floor": r.floor, "building": r.building, "capacity": r.capacity}
                    for r in rooms
                ],
                "stats": {
                    "totalClasses": len(scheduled),
                    "classesStarted": started,
                    "classesCompleted": completed,
                    "attendancePending": pending,
                    "teachersAbsent": abs_cnt,
                },
                "lectures": lectures_out,
            }
        )


class LectureSessionUpsertView(APIView):
    permission_classes = (IsAuthenticated, IsSessionEditor)

    @extend_schema(responses={"200": serializers.DictField()}, tags=["lectures"])
    def post(self, request):
        data = request.data or {}
        existing_id = data.get("id")
        if existing_id:
            sess = LectureSession.objects.filter(id=existing_id).first()
            if not sess:
                return Response({"error": "Lecture session not found."}, status=status.HTTP_404_NOT_FOUND)
            for field in (
                "teacher_time_in", "lecture_start_time", "lecture_end_time", "teacher_time_out",
                "teacher_status", "substitute_teacher_id", "classroom_photo_url", "recording_url",
                "remarks", "finalization_status",
            ):
                if data.get(field) is not None:
                    setattr(sess, field, data[field])
            sess.floor_attender = sess.floor_attender or request.user
            sess.save()
        else:
            sess = LectureSession.objects.create(
                branch_id=request.user.branch_id,
                timetable_entry_id=data.get("timetable_entry_id") or None,
                date=data.get("date") or today_iso(),
                academic_year=data.get("academic_year") or "2026-27",
                class_ref_id=data["class_id"],
                section_id=data["section_id"],
                batch_id=data["batch_id"],
                subject_id=data["subject_id"],
                teacher_id=data["teacher_id"],
                substitute_teacher_id=data.get("substitute_teacher_id") or None,
                room_id=data["room_id"],
                floor=int(data.get("floor") or 1),
                scheduled_start=data.get("scheduled_start") or "09:00",
                scheduled_end=data.get("scheduled_end") or "09:45",
                teacher_time_in=data.get("teacher_time_in"),
                lecture_start_time=data.get("lecture_start_time"),
                lecture_end_time=data.get("lecture_end_time"),
                teacher_time_out=data.get("teacher_time_out"),
                teacher_status=data.get("teacher_status") or "PRESENT",
                classroom_photo_url=data.get("classroom_photo_url"),
                recording_url=data.get("recording_url"),
                floor_attender=request.user,
                remarks=data.get("remarks"),
                finalization_status=data.get("finalization_status") or "PENDING",
            )

        if any(data.get(k) for k in ("chapter", "concept", "topic_taught")):
            LectureConcept.objects.update_or_create(
                lecture_session=sess,
                defaults={
                    "chapter": data.get("chapter") or "",
                    "concept": data.get("concept") or "",
                    "topic_taught": data.get("topic_taught") or "",
                },
            )
        log_audit(request, "LECTURE_SESSION_UPDATED", "lecture_sessions", sess.id, {"teacher_status": sess.teacher_status, "finalization_status": sess.finalization_status})
        return Response({"success": True, "message": "Lecture session recorded successfully.", "sessionId": sess.id})


class FloorPhotoUploadView(APIView):
    permission_classes = (IsAuthenticated,)
    parser_classes = (MultiPartParser, FormParser)

    @extend_schema(responses={"200": serializers.DictField()}, tags=["lectures"])
    def post(self, request):
        file = request.FILES.get("photo")
        if not file:
            return Response({"error": "No photo uploaded."}, status=status.HTTP_400_BAD_REQUEST)
        url = save_uploaded_media("classroom_photos", file.name, file)
        return Response({"success": True, "photoUrl": url})


class LecturesListView(APIView):
    permission_classes = (IsAuthenticated,)

    @extend_schema(responses={"200": serializers.DictField()}, tags=["lectures"])
    def get(self, request):
        branch_id = request.query_params.get("branch_id") or request.user.branch_id
        qs = LectureSession.objects.select_related(
            "class_ref", "section", "batch", "subject", "room", "teacher__user", "substitute_teacher__user", "concept_log"
        ).filter(branch_id=branch_id)
        for qp, field in (
            ("date", "date"),
            ("subject_id", "subject_id"),
            ("class_id", "class_ref_id"),
            ("section_id", "section_id"),
            ("batch_id", "batch_id"),
            ("room_id", "room_id"),
        ):
            val = request.query_params.get(qp)
            if val:
                qs = qs.filter(**{field: val})
        teacher_id = request.query_params.get("teacher_id")
        if teacher_id:
            qs = qs.filter(Q(teacher_id=teacher_id) | Q(substitute_teacher_id=teacher_id))
        qs = qs.order_by("-date", "-scheduled_start")[:100]
        lectures = []
        for ls in qs:
            concept = getattr(ls, "concept_log", None)
            lectures.append(
                {
                    "id": ls.id,
                    "branch_id": ls.branch_id,
                    "date": ls.date,
                    "scheduled_start": ls.scheduled_start,
                    "scheduled_end": ls.scheduled_end,
                    "teacher_status": ls.teacher_status,
                    "finalization_status": ls.finalization_status,
                    "recording_url": ls.recording_url,
                    "classroom_photo_url": ls.classroom_photo_url,
                    "class_name": ls.class_ref.name,
                    "section_name": ls.section.name,
                    "batch_name": ls.batch.name,
                    "subject_name": ls.subject.name,
                    "subject_code": ls.subject.code,
                    "room_number": ls.room.room_number,
                    "room_floor": ls.room.floor,
                    "original_teacher_name": ls.teacher.user.name,
                    "substitute_teacher_name": ls.substitute_teacher.user.name if ls.substitute_teacher else None,
                    "chapter": concept.chapter if concept else None,
                    "concept": concept.concept if concept else None,
                }
            )
        return Response({"lectures": lectures})


class StudentMissedClassesView(APIView):
    permission_classes = (IsAuthenticated,)

    @extend_schema(responses={"200": serializers.DictField()}, tags=["lectures"])
    def get(self, request):
        own_sp = getattr(request.user, "student_profile", None)
        req_id = request.query_params.get("student_id") or (own_sp.id if own_sp else None)
        if not req_id:
            return Response({"error": "Student ID required."}, status=status.HTTP_400_BAD_REQUEST)
        if request.user.role == "STUDENT" and (not own_sp or own_sp.id != req_id):
            return Response({"error": "Access denied. You can only view your own missed classes."}, status=status.HTTP_403_FORBIDDEN)

        recs = (
            AttendanceRecord.objects.select_related(
                "lecture_session__subject",
                "lecture_session__class_ref",
                "lecture_session__section",
                "lecture_session__batch",
                "lecture_session__room",
                "lecture_session__teacher__user",
                "lecture_session__concept_log",
            )
            .filter(student_id=req_id, status__in=("ABSENT", "MEDICAL", "ON_LEAVE"))
            .order_by("-lecture_session__date", "-lecture_session__scheduled_start")
        )
        missed = []
        for ar in recs:
            ls = ar.lecture_session
            concept = getattr(ls, "concept_log", None)
            rec_url = ls.recording_url or ""
            missed.append(
                {
                    "attendance_status": ar.status,
                    "marked_time": ar.updated_at,
                    "lecture_session_id": ls.id,
                    "date": ls.date,
                    "scheduled_start": ls.scheduled_start,
                    "scheduled_end": ls.scheduled_end,
                    "recording_url": ls.recording_url,
                    "subject_name": ls.subject.name,
                    "subject_code": ls.subject.code,
                    "class_name": ls.class_ref.name,
                    "section_name": ls.section.name,
                    "batch_name": ls.batch.name,
                    "room_number": ls.room.room_number,
                    "teacher_name": ls.teacher.user.name,
                    "chapter": concept.chapter if concept else None,
                    "concept": concept.concept if concept else None,
                    "topic_taught": concept.topic_taught if concept else None,
                    "hasRecording": len(rec_url.strip()) > 0,
                }
            )
        return Response({"missedClasses": missed})


class LectureDetailView(APIView):
    permission_classes = (IsAuthenticated,)

    @extend_schema(responses={"200": serializers.DictField()}, tags=["lectures"])
    def get(self, request, lecture_id: str):
        ls = (
            LectureSession.objects.select_related(
                "branch", "class_ref", "section", "batch", "subject", "room",
                "teacher__user", "substitute_teacher__user", "floor_attender", "concept_log"
            )
            .filter(id=lecture_id)
            .first()
        )
        if not ls:
            return Response({"error": "Lecture session record not found."}, status=status.HTTP_404_NOT_FOUND)
        concept = getattr(ls, "concept_log", None)
        records_qs = AttendanceRecord.objects.select_related("student").filter(lecture_session_id=lecture_id).order_by("student__name")
        att_records = [
            {
                "id": ar.id,
                "student_id": ar.student_id,
                "status": ar.status,
                "detection_confidence": ar.detection_confidence,
                "match_status": ar.match_status,
                "student_name": ar.student.name,
                "register_number": ar.student.register_number,
                "student_photo": ar.student.photo_url,
                "is_hostelite": 1 if ar.student.is_hostelite else 0,
            }
            for ar in records_qs
        ]
        total = len(att_records)
        present = sum(1 for r in att_records if r["status"] == "PRESENT")
        late = sum(1 for r in att_records if r["status"] == "LATE")
        return Response(
            {
                "lecture": {
                    "id": ls.id,
                    "branch_id": ls.branch_id,
                    "date": ls.date,
                    "academic_year": ls.academic_year,
                    "scheduled_start": ls.scheduled_start,
                    "scheduled_end": ls.scheduled_end,
                    "teacher_time_in": ls.teacher_time_in,
                    "lecture_start_time": ls.lecture_start_time,
                    "lecture_end_time": ls.lecture_end_time,
                    "teacher_time_out": ls.teacher_time_out,
                    "teacher_status": ls.teacher_status,
                    "classroom_photo_url": ls.classroom_photo_url,
                    "recording_url": ls.recording_url,
                    "remarks": ls.remarks,
                    "finalization_status": ls.finalization_status,
                    "class_name": ls.class_ref.name,
                    "section_name": ls.section.name,
                    "batch_name": ls.batch.name,
                    "subject_name": ls.subject.name,
                    "subject_code": ls.subject.code,
                    "room_number": ls.room.room_number,
                    "room_floor": ls.room.floor,
                    "original_teacher_name": ls.teacher.user.name,
                    "original_teacher_empid": ls.teacher.employee_id,
                    "substitute_teacher_name": ls.substitute_teacher.user.name if ls.substitute_teacher else None,
                    "substitute_teacher_empid": ls.substitute_teacher.employee_id if ls.substitute_teacher else None,
                    "floor_attender_name": ls.floor_attender.name if ls.floor_attender else None,
                    "floor_attender_phone": ls.floor_attender.phone if ls.floor_attender else None,
                    "branch_name": ls.branch.name,
                    "branch_code": ls.branch.code,
                    "branch_city": ls.branch.city,
                    "principal_name": ls.branch.principal_name,
                },
                "concept": (
                    {"chapter": concept.chapter, "concept": concept.concept, "topic_taught": concept.topic_taught}
                    if concept
                    else {"chapter": "Not Specified", "concept": "Not Specified", "topic_taught": "Not Specified"}
                ),
                "attendanceSummary": {
                    "total": total,
                    "present": present,
                    "absent": sum(1 for r in att_records if r["status"] == "ABSENT"),
                    "late": late,
                    "excused": sum(1 for r in att_records if r["status"] == "EXCUSED"),
                    "medical": sum(1 for r in att_records if r["status"] == "MEDICAL"),
                    "onLeave": sum(1 for r in att_records if r["status"] == "ON_LEAVE"),
                    "attendancePercentage": f"{((present + late) / total * 100):.1f}" if total > 0 else 0,
                },
                "attendanceRecords": att_records,
                "hasRecording": bool(ls.recording_url and ls.recording_url.strip()),
            }
        )


# ---------------------------------------------------------------------------
# Counselling, Discipline, Floor Issues
# ---------------------------------------------------------------------------


class CounsellingListCreateView(APIView):
    permission_classes = (IsAuthenticated, IsCounsellor)

    @extend_schema(responses={"200": serializers.DictField()}, tags=["academics"])
    def get(self, request):
        branch_id = request.query_params.get("branch_id") or request.user.branch_id
        qs = CounsellingRecord.objects.select_related("student", "counsellor").filter(branch_id=branch_id)
        if request.query_params.get("student_id"):
            qs = qs.filter(student_id=request.query_params["student_id"])
        if request.query_params.get("mine") == "true":
            qs = qs.filter(counsellor_id=request.user.id)
        records = [
            {
                "id": r.id,
                "branch_id": r.branch_id,
                "student_id": r.student_id,
                "counsellor_id": r.counsellor_id,
                "session_date": r.session_date,
                "reason": r.reason,
                "notes": r.notes,
                "follow_up_date": r.follow_up_date,
                "status": r.status,
                "created_at": r.created_at,
                "student_name": r.student.name,
                "register_number": r.student.register_number,
                "counsellor_name": r.counsellor.name,
            }
            for r in qs.order_by("-session_date")
        ]
        return Response({"records": records})

    @extend_schema(responses={"201": serializers.DictField()}, tags=["academics"])
    def post(self, request):
        data = request.data or {}
        if not data.get("student_id") or not data.get("session_date"):
            return Response({"error": "student_id and session_date are required."}, status=status.HTTP_400_BAD_REQUEST)
        rec = CounsellingRecord.objects.create(
            branch_id=data.get("branch_id") or request.user.branch_id,
            student_id=data["student_id"],
            counsellor=request.user,
            session_date=data["session_date"],
            reason=data.get("reason"),
            notes=data.get("notes"),
            follow_up_date=data.get("follow_up_date") or None,
        )
        log_audit(request, "COUNSELLING_LOGGED", "counselling_records", rec.id, {"student_id": data["student_id"]})
        return Response(
            {"success": True, "id": rec.id, "message": "Counselling session logged successfully."},
            status=status.HTTP_201_CREATED,
        )


class CounsellingUpdateView(APIView):
    permission_classes = (IsAuthenticated, IsCounsellor)

    @extend_schema(responses={"200": serializers.DictField()}, tags=["academics"])
    def put(self, request, record_id: str):
        rec = CounsellingRecord.objects.filter(id=record_id).first()
        if not rec:
            return Response({"error": "Counselling record not found."}, status=status.HTTP_404_NOT_FOUND)
        if rec.counsellor_id != request.user.id and request.user.role not in ("ADMIN", "PRINCIPAL", "HOD"):
            return Response({"error": "You can only update your own counselling records."}, status=status.HTTP_403_FORBIDDEN)
        data = request.data or {}
        if data.get("notes") is not None:
            rec.notes = data["notes"]
        if "follow_up_date" in data:
            rec.follow_up_date = data.get("follow_up_date") or None
        if data.get("status"):
            rec.status = data["status"]
        rec.save()
        log_audit(request, "COUNSELLING_UPDATED", "counselling_records", record_id, {"status": rec.status})
        return Response({"success": True, "message": "Counselling record updated successfully."})


class DisciplineListCreateView(APIView):
    permission_classes = (IsAuthenticated, IsDisciplineRole)

    @extend_schema(responses={"200": serializers.DictField()}, tags=["academics"])
    def get(self, request):
        branch_id = request.query_params.get("branch_id") or request.user.branch_id
        qs = DisciplineRecord.objects.select_related("student", "reported_by").filter(branch_id=branch_id)
        if request.query_params.get("student_id"):
            qs = qs.filter(student_id=request.query_params["student_id"])
        records = [
            {
                "id": r.id,
                "branch_id": r.branch_id,
                "student_id": r.student_id,
                "incident_date": r.incident_date,
                "category": r.category,
                "description": r.description,
                "action_taken": r.action_taken,
                "status": r.status,
                "created_at": r.created_at,
                "student_name": r.student.name,
                "register_number": r.student.register_number,
                "reported_by_name": r.reported_by.name if r.reported_by else None,
            }
            for r in qs.order_by("-incident_date")
        ]
        return Response({"records": records})

    @extend_schema(responses={"201": serializers.DictField()}, tags=["academics"])
    def post(self, request):
        data = request.data or {}
        if not data.get("student_id") or not data.get("incident_date") or not data.get("description"):
            return Response(
                {"error": "student_id, incident_date and description are required."},
                status=status.HTTP_400_BAD_REQUEST,
            )
        rec = DisciplineRecord.objects.create(
            branch_id=data.get("branch_id") or request.user.branch_id,
            student_id=data["student_id"],
            incident_date=data["incident_date"],
            category=data.get("category"),
            description=data["description"],
            action_taken=data.get("action_taken"),
            reported_by=request.user,
        )
        log_audit(request, "DISCIPLINE_RECORD_LOGGED", "discipline_records", rec.id, {"student_id": data["student_id"]})
        return Response(
            {"success": True, "id": rec.id, "message": "Discipline record logged successfully."},
            status=status.HTTP_201_CREATED,
        )


class DisciplineUpdateView(APIView):
    permission_classes = (IsAuthenticated, IsDisciplineRole)

    @extend_schema(responses={"200": serializers.DictField()}, tags=["academics"])
    def put(self, request, record_id: str):
        rec = DisciplineRecord.objects.filter(id=record_id).first()
        if not rec:
            return Response({"error": "Discipline record not found."}, status=status.HTTP_404_NOT_FOUND)
        data = request.data or {}
        if data.get("action_taken") is not None:
            rec.action_taken = data["action_taken"]
        if data.get("status"):
            rec.status = data["status"]
        rec.save()
        log_audit(request, "DISCIPLINE_RECORD_UPDATED", "discipline_records", record_id, {"status": rec.status})
        return Response({"success": True, "message": "Discipline record updated successfully."})
