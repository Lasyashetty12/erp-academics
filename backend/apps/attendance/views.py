"""Classroom attendance and evening study endpoints (/api/attendance/*, /api/evening-study/*)."""
from __future__ import annotations

import json

from django.db import transaction
from django.db.models import Count, Q
from django.utils import timezone
from drf_spectacular.utils import extend_schema
from rest_framework import serializers, status
from rest_framework.permissions import IsAuthenticated
from rest_framework.response import Response
from rest_framework.views import APIView

from apps.academics.models import LectureSession, StudentProfile
from apps.academics.utils import today_iso
from apps.attendance.models import (
    AttendancePhoto,
    AttendanceRecord,
    EveningStudyAttendance,
    EveningStudySession,
)
from apps.common.audit import log_audit
from apps.common.permissions import make_role_permission
from apps.workers.engines.media_vision import process_classroom_photo_sync
from apps.workers.tasks import dispatch_async, send_sms_task

IsAttendanceMarker = make_role_permission("FLOOR_ATTENDER", "TEACHER", "HOD", "ADMIN")
IsEveningStudyMarker = make_role_permission(
    "WARDEN", "HEAD_WARDEN", "TEACHER", "HOD", "FLOOR_ATTENDER", "ADMIN", "PRINCIPAL"
)


class LectureAttendanceSheetView(APIView):
    permission_classes = (IsAuthenticated,)

    @extend_schema(responses={"200": serializers.DictField()}, tags=["attendance"])
    def get(self, request, lecture_session_id: str):
        lecture = (
            LectureSession.objects.select_related("class_ref", "section", "batch", "subject")
            .filter(id=lecture_session_id)
            .first()
        )
        if not lecture:
            return Response({"error": "Lecture session not found."}, status=status.HTTP_404_NOT_FOUND)

        records_by_student = {
            ar.student_id: ar for ar in AttendanceRecord.objects.filter(lecture_session_id=lecture_session_id)
        }
        students = (
            StudentProfile.objects.select_related("user")
            .filter(class_ref_id=lecture.class_ref_id, section_id=lecture.section_id, batch_id=lecture.batch_id)
            .order_by("name")
        )
        out_students = []
        for sp in students:
            ar = records_by_student.get(sp.id)
            out_students.append(
                {
                    "id": sp.id,
                    "register_number": sp.register_number,
                    "name": sp.name,
                    "photo_url": sp.photo_url,
                    "username": sp.user.username if sp.user else None,
                    "attendance_record_id": ar.id if ar else None,
                    "status": ar.status if ar else "PRESENT",
                    "match_status": (ar.match_status if ar and ar.match_status else "MANUAL"),
                    "detection_confidence": float(ar.detection_confidence) if ar and ar.detection_confidence is not None else 1.0,
                    "attendance_updated_at": ar.updated_at if ar else None,
                }
            )
        return Response(
            {
                "lecture": {
                    "id": lecture.id,
                    "branch_id": lecture.branch_id,
                    "date": lecture.date,
                    "scheduled_start": lecture.scheduled_start,
                    "scheduled_end": lecture.scheduled_end,
                    "finalization_status": lecture.finalization_status,
                    "classroom_photo_url": lecture.classroom_photo_url,
                    "class_id": lecture.class_ref_id,
                    "section_id": lecture.section_id,
                    "batch_id": lecture.batch_id,
                    "class_name": lecture.class_ref.name,
                    "section_name": lecture.section.name,
                    "batch_name": lecture.batch.name,
                    "subject_name": lecture.subject.name,
                },
                "isFinalized": lecture.finalization_status == LectureSession.FinalizationStatus.COMPLETED,
                "students": out_students,
            }
        )


def _upsert_attendance_records(lecture_session_id: str, records: list[dict], actor, verify: bool) -> None:
    with transaction.atomic():
        for rec in records:
            defaults = {
                "status": rec["status"],
                "detection_confidence": rec.get("confidence"),
                "match_status": rec.get("match_status") or "MANUAL",
                "marked_by": actor,
            }
            if verify:
                defaults["verified_by"] = actor
            AttendanceRecord.objects.update_or_create(
                lecture_session_id=lecture_session_id,
                student_id=rec["student_id"],
                defaults=defaults,
            )


class SaveAttendanceDraftView(APIView):
    permission_classes = (IsAuthenticated, IsAttendanceMarker)

    @extend_schema(responses={"200": serializers.DictField()}, tags=["attendance"])
    def post(self, request):
        data = request.data or {}
        lecture_id = data.get("lecture_session_id")
        records = data.get("records")
        if not lecture_id or not isinstance(records, list):
            return Response({"error": "lecture_session_id and records array are required."}, status=status.HTTP_400_BAD_REQUEST)

        lecture = LectureSession.objects.filter(id=lecture_id).first()
        if not lecture:
            return Response({"error": "Lecture session not found."}, status=status.HTTP_404_NOT_FOUND)
        if lecture.finalization_status == LectureSession.FinalizationStatus.COMPLETED and request.user.role not in ("ADMIN", "PRINCIPAL"):
            return Response({"error": "Attendance has already been finalized and locked."}, status=status.HTTP_400_BAD_REQUEST)

        _upsert_attendance_records(lecture_id, records, request.user, verify=False)
        log_audit(
            request,
            "ATTENDANCE_DRAFT_SAVED",
            "attendance_records",
            lecture_id,
            {"count": len(records), "presentCount": sum(1 for r in records if r.get("status") == "PRESENT")},
        )
        return Response({"success": True, "message": "Attendance draft saved successfully."})


class AttendancePhotoSuggestionsView(APIView):
    permission_classes = (IsAuthenticated, IsAttendanceMarker)

    @extend_schema(responses={"200": serializers.DictField()}, tags=["attendance"])
    def post(self, request):
        data = request.data or {}
        lecture_id = data.get("lecture_session_id")
        photo_url = data.get("photo_url") or ""
        if not lecture_id:
            return Response({"error": "lecture_session_id is required."}, status=status.HTTP_400_BAD_REQUEST)
        try:
            analysis = process_classroom_photo_sync(lecture_id, photo_url)
        except ValueError as exc:
            return Response({"error": str(exc)}, status=status.HTTP_404_NOT_FOUND)

        AttendancePhoto.objects.create(
            lecture_session_id=lecture_id,
            photo_url=photo_url or "/media/classroom_photos/default.jpg",
            detections_json=json.dumps(analysis),
        )
        if photo_url:
            LectureSession.objects.filter(id=lecture_id).update(classroom_photo_url=photo_url)

        return Response(
            {
                "success": True,
                "message": "Photo processed through vision attendance worker. Human verification required before finalization.",
                "analysis": analysis,
            }
        )


class FinalizeAttendanceView(APIView):
    permission_classes = (IsAuthenticated, IsAttendanceMarker)

    @extend_schema(responses={"200": serializers.DictField()}, tags=["attendance"])
    def post(self, request):
        data = request.data or {}
        lecture_id = data.get("lecture_session_id")
        records = data.get("records")
        remarks = data.get("remarks")
        if not lecture_id:
            return Response({"error": "lecture_session_id is required."}, status=status.HTTP_400_BAD_REQUEST)
        lecture = LectureSession.objects.filter(id=lecture_id).first()
        if not lecture:
            return Response({"error": "Lecture session not found."}, status=status.HTTP_404_NOT_FOUND)

        if isinstance(records, list) and records:
            _upsert_attendance_records(lecture_id, records, request.user, verify=True)

        lecture.finalization_status = LectureSession.FinalizationStatus.COMPLETED
        if remarks is not None:
            lecture.remarks = remarks
        lecture.save(update_fields=["finalization_status", "remarks"])

        if isinstance(records, list):
            absent_ids = [r["student_id"] for r in records if r.get("status") == "ABSENT"]
            if absent_ids:
                today_label = timezone.localdate().strftime("%d/%m/%Y")
                for sp in StudentProfile.objects.filter(id__in=absent_ids):
                    if not sp.parent_phone:
                        continue
                    dispatch_async(
                        send_sms_task,
                        sp.branch_id,
                        sp.parent_phone,
                        f"Demo ERP: {sp.name} was marked ABSENT for a lecture today ({today_label}). Please contact the class teacher if this is unexpected.",
                        "ATTENDANCE_ABSENT",
                        f"{sp.parent_name or 'Parent'} ({sp.name})",
                        "student",
                        sp.id,
                        request.user.id,
                    )

        agg = AttendanceRecord.objects.filter(lecture_session_id=lecture_id).aggregate(
            total=Count("id"),
            present=Count("id", filter=Q(status="PRESENT")),
            absent=Count("id", filter=Q(status="ABSENT")),
            late=Count("id", filter=Q(status="LATE")),
        )
        log_audit(request, "ATTENDANCE_FINALIZED", "lecture_sessions", lecture_id, agg)
        return Response({"success": True, "message": "Attendance successfully finalized and locked.", "counts": agg})


class StudentAttendanceCalendarView(APIView):
    permission_classes = (IsAuthenticated,)

    @extend_schema(responses={"200": serializers.DictField()}, tags=["attendance"])
    def get(self, request, student_id: str):
        own_sp = getattr(request.user, "student_profile", None)
        if request.user.role == "STUDENT" and (not own_sp or own_sp.id != student_id):
            return Response({"error": "Access denied: you can only view your own attendance."}, status=status.HTTP_403_FORBIDDEN)
        target_id = own_sp.id if (request.user.role == "STUDENT" and own_sp) else student_id
        month = request.query_params.get("month") or today_iso()[:7]

        rows = (
            AttendanceRecord.objects.filter(student_id=target_id, lecture_session__date__startswith=month)
            .values("lecture_session__date")
            .annotate(
                total=Count("id"),
                present=Count("id", filter=Q(status="PRESENT")),
                absent=Count("id", filter=Q(status="ABSENT")),
                late=Count("id", filter=Q(status="LATE")),
                excused=Count("id", filter=Q(status__in=("EXCUSED", "MEDICAL", "ON_LEAVE"))),
            )
            .order_by("lecture_session__date")
        )
        days = []
        for r in rows:
            total = r["total"]
            attended = r["present"] + r["late"]
            pct = round((attended / total) * 1000) / 10 if total > 0 else 0
            day_status = "ABSENT" if r["absent"] == total else ("PRESENT" if attended == total else "PARTIAL")
            days.append(
                {
                    "date": r["lecture_session__date"],
                    "total": total,
                    "present": r["present"],
                    "absent": r["absent"],
                    "late": r["late"],
                    "excused": r["excused"],
                    "percentage": pct,
                    "status": day_status,
                }
            )
        overall_total = AttendanceRecord.objects.filter(student_id=target_id).count()
        overall_attended = AttendanceRecord.objects.filter(student_id=target_id, status__in=("PRESENT", "LATE")).count()
        overall_pct = round((overall_attended / overall_total) * 1000) / 10 if overall_total > 0 else 0
        return Response(
            {
                "month": month,
                "days": days,
                "overallPercentage": overall_pct,
                "overallTotal": overall_total,
                "overallAttended": overall_attended,
            }
        )


class StudentAttendanceDayView(APIView):
    permission_classes = (IsAuthenticated,)

    @extend_schema(responses={"200": serializers.DictField()}, tags=["attendance"])
    def get(self, request, student_id: str):
        own_sp = getattr(request.user, "student_profile", None)
        if request.user.role == "STUDENT" and (not own_sp or own_sp.id != student_id):
            return Response({"error": "Access denied: you can only view your own attendance."}, status=status.HTTP_403_FORBIDDEN)
        target_id = own_sp.id if (request.user.role == "STUDENT" and own_sp) else student_id
        target_date = request.query_params.get("date")
        if not target_date:
            return Response({"error": "date is required (YYYY-MM-DD)."}, status=status.HTTP_400_BAD_REQUEST)
        student = StudentProfile.objects.filter(id=target_id).first()
        if not student:
            return Response({"date": target_date, "periods": []})

        sessions = (
            LectureSession.objects.select_related("subject", "teacher__user", "room", "timetable_entry")
            .filter(
                date=target_date,
                class_ref_id=student.class_ref_id,
                section_id=student.section_id,
                batch_id=student.batch_id,
            )
            .order_by("timetable_entry__period_number", "scheduled_start")
        )
        recs = {
            ar.lecture_session_id: ar
            for ar in AttendanceRecord.objects.filter(student_id=target_id, lecture_session_id__in=[s.id for s in sessions])
        }
        periods = [
            {
                "lecture_session_id": s.id,
                "scheduled_start": s.scheduled_start,
                "scheduled_end": s.scheduled_end,
                "period_number": s.timetable_entry.period_number if s.timetable_entry else None,
                "subject_name": s.subject.name,
                "teacher_name": s.teacher.user.name,
                "room_number": s.room.room_number,
                "status": recs[s.id].status if s.id in recs else "NOT_MARKED",
            }
            for s in sessions
        ]
        return Response({"date": target_date, "periods": periods})


# ---------------------------------------------------------------------------
# Evening Study (/api/evening-study/*)
# ---------------------------------------------------------------------------


class EveningStudySessionView(APIView):
    permission_classes = (IsAuthenticated,)

    @extend_schema(responses={"200": serializers.DictField()}, tags=["evening-study"])
    def get(self, request):
        branch_id = request.query_params.get("branch_id") or request.user.branch_id
        target_date = request.query_params.get("date") or today_iso()
        study_hall = request.query_params.get("study_hall") or "Study Hall 1 (Main Block)"

        session = (
            EveningStudySession.objects.select_related("supervisor")
            .filter(branch_id=branch_id, date=target_date, study_hall=study_hall)
            .first()
        )
        if not session:
            session = EveningStudySession.objects.create(
                branch_id=branch_id,
                date=target_date,
                study_hall=study_hall,
                floor=2,
                start_time="18:30",
                end_time="21:00",
                supervisor=request.user,
                remarks="Evening study session",
            )

        att_map = {a.student_id: a for a in EveningStudyAttendance.objects.filter(session=session)}
        students = (
            StudentProfile.objects.select_related("class_ref", "section", "batch")
            .filter(branch_id=branch_id)
            .order_by("name")
        )
        out_students = []
        for sp in students:
            att = att_map.get(sp.id)
            out_students.append(
                {
                    "id": sp.id,
                    "register_number": sp.register_number,
                    "name": sp.name,
                    "class_name": sp.class_ref.name,
                    "section_name": sp.section.name,
                    "batch_name": sp.batch.name,
                    "attendance_id": att.id if att else None,
                    "entry_time": att.entry_time if att else None,
                    "exit_time": att.exit_time if att else None,
                    "duration_minutes": att.duration_minutes if att else None,
                    "status": att.status if att else "PRESENT",
                    "student_remarks": att.remarks if att else None,
                }
            )
        return Response(
            {
                "session": {
                    "id": session.id,
                    "branch_id": session.branch_id,
                    "date": session.date,
                    "study_hall": session.study_hall,
                    "floor": session.floor,
                    "start_time": session.start_time,
                    "end_time": session.end_time,
                    "supervisor_name": session.supervisor.name if session.supervisor else None,
                    "remarks": session.remarks,
                },
                "students": out_students,
            }
        )


class EveningStudyMarkView(APIView):
    permission_classes = (IsAuthenticated, IsEveningStudyMarker)

    @extend_schema(responses={"200": serializers.DictField()}, tags=["evening-study"])
    def post(self, request):
        data = request.data or {}
        session_id = data.get("session_id")
        records = data.get("records")
        if not session_id or not isinstance(records, list):
            return Response({"error": "session_id and records array are required."}, status=status.HTTP_400_BAD_REQUEST)
        with transaction.atomic():
            for rec in records:
                EveningStudyAttendance.objects.update_or_create(
                    session_id=session_id,
                    student_id=rec["student_id"],
                    defaults={
                        "entry_time": rec.get("entry_time") or "18:30",
                        "exit_time": rec.get("exit_time") or "21:00",
                        "duration_minutes": rec.get("duration_minutes") or 150,
                        "status": rec.get("status") or "PRESENT",
                        "remarks": rec.get("remarks") or "",
                    },
                )
        log_audit(request, "EVENING_STUDY_ATTENDANCE_MARKED", "evening_study_sessions", session_id, {"totalRecords": len(records)})
        return Response({"success": True, "message": "Evening study attendance saved successfully."})


class EveningStudyReportsView(APIView):
    permission_classes = (IsAuthenticated,)

    @extend_schema(responses={"200": serializers.DictField()}, tags=["evening-study"])
    def get(self, request):
        branch_id = request.query_params.get("branch_id") or request.user.branch_id
        start_date = request.query_params.get("start_date") or "2026-09-01"
        end_date = request.query_params.get("end_date") or "2026-09-30"
        qs = EveningStudyAttendance.objects.select_related(
            "session", "student__class_ref", "student__section", "student__batch"
        ).filter(session__branch_id=branch_id, session__date__range=(start_date, end_date))
        if request.query_params.get("student_id"):
            qs = qs.filter(student_id=request.query_params["student_id"])
        if request.query_params.get("study_hall"):
            qs = qs.filter(session__study_hall=request.query_params["study_hall"])
        report = [
            {
                "id": r.id,
                "session_id": r.session_id,
                "student_id": r.student_id,
                "entry_time": r.entry_time,
                "exit_time": r.exit_time,
                "duration_minutes": r.duration_minutes,
                "status": r.status,
                "remarks": r.remarks,
                "date": r.session.date,
                "study_hall": r.session.study_hall,
                "floor": r.session.floor,
                "student_name": r.student.name,
                "register_number": r.student.register_number,
                "is_hostelite": 1 if r.student.is_hostelite else 0,
                "class_name": r.student.class_ref.name,
                "section_name": r.student.section.name,
                "batch_name": r.student.batch.name,
            }
            for r in qs.order_by("-session__date", "student__name")
        ]
        summary = {
            "totalSessions": len({r["session_id"] for r in report}),
            "totalRecords": len(report),
            "present": sum(1 for r in report if r["status"] == "PRESENT"),
            "absent": sum(1 for r in report if r["status"] == "ABSENT"),
            "late": sum(1 for r in report if r["status"] == "LATE"),
            "leftEarly": sum(1 for r in report if r["status"] == "LEFT_EARLY"),
            "onLeave": sum(1 for r in report if r["status"] == "ON_LEAVE"),
        }
        return Response({"summary": summary, "report": report})
