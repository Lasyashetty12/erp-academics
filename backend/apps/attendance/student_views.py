"""A student's own attendance for the Attendance screen of the student portal: a month calendar, and one day in detail.

The daily roll (P / A / L / H) is the main record. Days with no daily roll fall back to the lecture-by-lecture marks.
Holidays are left out of the percentage."""

from __future__ import annotations

import calendar
from collections import defaultdict
from datetime import date as date_cls

from django.shortcuts import get_object_or_404
from rest_framework import status
from rest_framework.permissions import IsAuthenticated
from rest_framework.response import Response
from rest_framework.views import APIView

from apps.academics.models import StudentProfile
from apps.accounts.models import Role
from apps.timetable.models import PeriodSlot

from .models import AttendanceRecord, DailyStatus, DailyStudentAttendance


def _student_for(request, student_id: int):
    student = get_object_or_404(StudentProfile.objects.select_related("user", "school_class"), pk=student_id)
    own = getattr(request.user, "student_profile", None)
    if request.user.role in (Role.ADMIN, Role.PRINCIPAL, Role.TEACHER, Role.HOD) or (own and own.id == student.id) or (
        request.user.role == Role.PARENT and student.parent_user_id == request.user.id
    ):
        return student, None
    return None, Response({"error": "You can only open your own attendance."}, status=status.HTTP_403_FORBIDDEN)


def _day(present: int, absent: int, late: int, excused: int) -> dict:
    total = present + absent + late + excused
    attended = present + late
    return {
        "total": total, "present": present, "absent": absent, "late": late, "excused": excused,
        "percentage": round(100 * attended / total) if total else 0,
        "status": "PRESENT" if absent == 0 and excused == 0 else "ABSENT" if absent and attended == 0 else "PARTIAL",
    }


class StudentCalendarView(APIView):
    permission_classes = (IsAuthenticated,)

    def get(self, request, student_id: int):
        student, denied = _student_for(request, student_id)
        if denied:
            return denied
        try:
            year, month = (int(x) for x in str(request.query_params.get("month", "")).split("-"))
            first = date_cls(year, month, 1)
        except (ValueError, TypeError):
            today = date_cls.today()
            year, month, first = today.year, today.month, today.replace(day=1)
        last = date_cls(year, month, calendar.monthrange(year, month)[1])

        days: dict[date_cls, dict] = {}
        for d in DailyStudentAttendance.objects.filter(student=student, date__range=(first, last)):
            if d.status == DailyStatus.HOLIDAY:
                continue
            days[d.date] = _day(int(d.status == DailyStatus.PRESENT), int(d.status == DailyStatus.ABSENT), 0, int(d.status == DailyStatus.LEAVE))
        # days with no daily roll: count the lectures marked that day
        by_date = defaultdict(lambda: defaultdict(int))
        for r in AttendanceRecord.objects.filter(student=student, session__date__range=(first, last)).select_related("session"):
            if r.session.date not in days:
                by_date[r.session.date][r.status] += 1
        for d, c in by_date.items():
            days[d] = _day(c["PRESENT"], c["ABSENT"], c["LATE"], c["EXCUSED"] + c["MEDICAL"] + c["ON_LEAVE"])

        rows = [{"date": d.isoformat(), **v} for d, v in sorted(days.items())]
        total = sum(r["total"] for r in rows)
        attended = sum(r["present"] + r["late"] for r in rows)
        return Response({
            "month": f"{year}-{month:02d}", "days": rows,
            "overallPercentage": round(100 * attended / total) if total else 0, "overallTotal": total, "overallAttended": attended,
        })


class StudentDayView(APIView):
    permission_classes = (IsAuthenticated,)

    def get(self, request, student_id: int):
        student, denied = _student_for(request, student_id)
        if denied:
            return denied
        try:
            day = date_cls.fromisoformat(str(request.query_params.get("date", ""))[:10])
        except ValueError:
            return Response({"error": "Choose a date."}, status=status.HTTP_400_BAD_REQUEST)
        slots = {s.number: s for s in PeriodSlot.objects.all()}
        periods = []
        records = AttendanceRecord.objects.filter(student=student, session__date=day).select_related("session__subject", "session__teacher__user")
        for r in sorted(records, key=lambda x: x.session.period_number):
            s = r.session
            slot = slots.get(s.period_number)
            periods.append({
                "lecture_session_id": str(s.id), "scheduled_start": slot.start_time if slot else "", "scheduled_end": slot.end_time if slot else "",
                "period_number": s.period_number, "subject_name": s.subject.name,
                "teacher_name": (s.teacher.user.get_full_name().strip() or s.teacher.user.username) if s.teacher_id else "",
                "room_number": "", "status": r.status, "attendance_remarks": None,
            })
        if not periods:
            # only the daily roll was taken: show it as one line for the whole day
            d = DailyStudentAttendance.objects.filter(student=student, date=day).first()
            if d and d.status != DailyStatus.HOLIDAY:
                periods.append({
                    "lecture_session_id": f"day-{day.isoformat()}", "scheduled_start": "", "scheduled_end": "", "period_number": 0,
                    "subject_name": "Whole day", "teacher_name": "", "room_number": "",
                    "status": {"P": "PRESENT", "A": "ABSENT", "L": "ON_LEAVE"}.get(d.status, "NOT_MARKED"), "attendance_remarks": None,
                })
        return Response({"date": day.isoformat(), "periods": periods})
