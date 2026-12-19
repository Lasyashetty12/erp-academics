"""Leave requests for one period, and the substitutes the head of department puts in.

A teacher picks a slot of their timetable and a date and sends it. Their head of department (or the principal or admin,
for a head's own request) accepts it by choosing a free teacher, or rejects it. An accepted request is a dated change:
that day the class shows the substitute's name, and the periods count in the substitute's workload for that week.
"""

from __future__ import annotations

from datetime import date, datetime

from django.db import transaction
from django.shortcuts import get_object_or_404
from django.utils import timezone
from rest_framework import status
from rest_framework.permissions import IsAuthenticated
from rest_framework.response import Response
from rest_framework.views import APIView

from apps.academics.models import Department, StaffType, TeacherProfile
from apps.accounts.models import Role

from .models import Day, LeaveRequest, TimetableEntry

DAYS = [d.value for d in Day]
LEAD = (Role.ADMIN, Role.PRINCIPAL)


def _profile(user):
    return getattr(user, "teacher_profile", None)


def _name(tp: TeacherProfile) -> str:
    return tp.user.get_full_name().strip() or tp.user.username


def _row(r: LeaveRequest) -> dict:
    return {
        "id": r.id, "status": r.status, "date": r.date.isoformat(), "day": DAYS.index(r.day_of_week), "period": r.period_number,
        "class_id": str(r.school_class_id), "class_name": r.school_class.name + (f" {r.school_class.section}" if r.school_class.section else ""),
        "subject": r.subject.name, "reason": r.reason, "note": r.note,
        "teacher_id": str(r.teacher_id), "teacher_name": _name(r.teacher), "department": r.teacher.department,
        "substitute_id": str(r.substitute_id) if r.substitute_id else None, "substitute_name": _name(r.substitute) if r.substitute_id else "",
        "decided_by": (r.decided_by.get_full_name().strip() or r.decided_by.username) if r.decided_by_id else "",
        "requested_at": r.created_at.isoformat(),
    }


def _headed_departments(profile: TeacherProfile) -> set[str]:
    names = set(Department.objects.filter(hod=profile).values_list("name", flat=True))
    return names


def _can_decide(user, request_row: LeaveRequest) -> bool:
    if user.role in LEAD:
        return True
    profile = _profile(user)
    if user.role == Role.HOD and profile and profile.id != request_row.teacher_id:
        return request_row.teacher.department in (_headed_departments(profile) | ({profile.department} if profile.department else set()))
    return False


def _busy(day: str, period: int, on: date) -> set[int]:
    """Teachers already teaching that period, or already covering it that day."""
    teaching = set(TimetableEntry.objects.filter(day_of_week=day, period_number=period).values_list("teacher_id", flat=True))
    covering = set(
        LeaveRequest.objects.filter(date=on, period_number=period, status=LeaveRequest.Status.APPROVED, substitute__isnull=False)
        .values_list("substitute_id", flat=True)
    )
    return teaching | covering


def _query(qs):
    return qs.select_related("teacher__user", "substitute__user", "school_class", "subject", "decided_by")


class LeaveRequestsView(APIView):
    permission_classes = (IsAuthenticated,)

    def get(self, request):
        user = request.user
        profile = _profile(user)
        base = _query(LeaveRequest.objects.all())
        mine = base.filter(teacher=profile) if profile else base.none()
        if user.role in LEAD:
            review = base.all()
        elif user.role == Role.HOD and profile:
            depts = _headed_departments(profile) | ({profile.department} if profile.department else set())
            review = base.filter(teacher__department__in=depts).exclude(teacher=profile)
        else:
            review = base.none()
        return Response({"mine": [_row(r) for r in mine], "review": [_row(r) for r in review.order_by("status", "date", "period_number")]})

    def post(self, request):
        profile = _profile(request.user)
        if request.user.role not in (Role.TEACHER, Role.HOD) or not profile:
            return Response({"error": "Only teaching staff can ask for leave."}, status=status.HTTP_403_FORBIDDEN)
        entry = TimetableEntry.objects.select_related("school_class", "subject").filter(id=request.data.get("entry_id")).first()
        if not entry or entry.teacher_id != profile.id:
            return Response({"error": "Pick one of your own periods."}, status=status.HTTP_400_BAD_REQUEST)
        try:
            on = datetime.strptime(str(request.data.get("date", "")), "%Y-%m-%d").date()
        except ValueError:
            return Response({"error": "Pick a date."}, status=status.HTTP_400_BAD_REQUEST)
        if on < timezone.localdate():
            return Response({"error": "That date has passed."}, status=status.HTTP_400_BAD_REQUEST)
        if on.weekday() >= 6 or DAYS[on.weekday()] != entry.day_of_week:
            return Response({"error": f"That period is on {entry.day_of_week}s; pick a {entry.day_of_week}."}, status=status.HTTP_400_BAD_REQUEST)
        if LeaveRequest.objects.filter(entry=entry, date=on, status__in=[LeaveRequest.Status.PENDING, LeaveRequest.Status.APPROVED]).exists():
            return Response({"error": "You have already asked for leave in this period."}, status=status.HTTP_409_CONFLICT)
        row = LeaveRequest.objects.create(
            teacher=profile, entry=entry, school_class=entry.school_class, subject=entry.subject, day_of_week=entry.day_of_week,
            period_number=entry.period_number, date=on, reason=str(request.data.get("reason", ""))[:300].strip(),
        )
        return Response(_row(_query(LeaveRequest.objects.filter(id=row.id)).get()), status=status.HTTP_201_CREATED)


class LeaveRequestDetailView(APIView):
    permission_classes = (IsAuthenticated,)

    def delete(self, request, pk: int):
        row = get_object_or_404(LeaveRequest, pk=pk)
        profile = _profile(request.user)
        if not profile or row.teacher_id != profile.id or row.status != LeaveRequest.Status.PENDING:
            return Response({"error": "Only your own pending request can be withdrawn."}, status=status.HTTP_403_FORBIDDEN)
        row.delete()
        return Response(status=status.HTTP_204_NO_CONTENT)


class LeaveAvailableView(APIView):
    """Teachers free in that period on that date, the same department first."""

    permission_classes = (IsAuthenticated,)

    def get(self, request, pk: int):
        row = get_object_or_404(_query(LeaveRequest.objects.all()), pk=pk)
        if not _can_decide(request.user, row):
            return Response({"error": "You cannot decide this request."}, status=status.HTTP_403_FORBIDDEN)
        busy = _busy(row.day_of_week, row.period_number, row.date)
        pool = (
            TeacherProfile.objects.select_related("user")
            .filter(user__is_active=True, staff_type=StaffType.TEACHING)
            .exclude(id=row.teacher_id)
            .exclude(id__in=busy)
        )
        load = {}
        for tid in TimetableEntry.objects.filter(teacher__in=pool).values_list("teacher_id", flat=True):
            load[tid] = load.get(tid, 0) + 1
        out = [
            {"id": str(t.id), "name": _name(t), "department": t.department, "same_department": t.department == row.teacher.department, "periods_a_week": load.get(t.id, 0)}
            for t in pool
        ]
        out.sort(key=lambda t: (not t["same_department"], t["periods_a_week"], t["name"]))
        return Response({"teachers": out})


class LeaveDecideView(APIView):
    permission_classes = (IsAuthenticated,)

    @transaction.atomic
    def post(self, request, pk: int):
        row = get_object_or_404(_query(LeaveRequest.objects.select_for_update(of=("self",))), pk=pk)
        if not _can_decide(request.user, row):
            return Response({"error": "You cannot decide this request."}, status=status.HTTP_403_FORBIDDEN)
        if row.status != LeaveRequest.Status.PENDING:
            return Response({"error": "This request has already been decided."}, status=status.HTTP_409_CONFLICT)
        action = request.data.get("action")
        if action == "reject":
            row.status = LeaveRequest.Status.REJECTED
        elif action == "approve":
            sub = TeacherProfile.objects.select_related("user").filter(id=request.data.get("substitute_id"), user__is_active=True).first()
            if not sub or sub.id == row.teacher_id:
                return Response({"error": "Choose a substitute teacher."}, status=status.HTTP_400_BAD_REQUEST)
            if sub.id in _busy(row.day_of_week, row.period_number, row.date):
                return Response({"error": f"{_name(sub)} is not free in that period."}, status=status.HTTP_409_CONFLICT)
            row.status, row.substitute = LeaveRequest.Status.APPROVED, sub
        else:
            return Response({"error": "action must be approve or reject."}, status=status.HTTP_400_BAD_REQUEST)
        row.decided_by, row.decided_at = request.user, timezone.now()
        row.note = str(request.data.get("note", ""))[:300].strip()
        row.save()
        return Response(_row(_query(LeaveRequest.objects.filter(id=row.id)).get()))


class SubstitutionsView(APIView):
    """Approved substitutions between two dates: what changes in the timetables those days."""

    permission_classes = (IsAuthenticated,)

    def get(self, request):
        try:
            start = datetime.strptime(request.query_params.get("from", ""), "%Y-%m-%d").date()
            end = datetime.strptime(request.query_params.get("to", ""), "%Y-%m-%d").date()
        except ValueError:
            return Response({"error": "from and to are required (YYYY-MM-DD)."}, status=status.HTTP_400_BAD_REQUEST)
        rows = _query(LeaveRequest.objects.filter(status=LeaveRequest.Status.APPROVED, date__gte=start, date__lte=end))
        return Response({"substitutions": [_row(r) for r in rows]})
