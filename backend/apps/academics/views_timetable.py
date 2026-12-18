"""Timetable generator & published timetable views (/api/timetable-generator/*)."""
from __future__ import annotations

import json

from django.db import transaction
from django.utils import timezone
from drf_spectacular.utils import extend_schema
from rest_framework import serializers, status
from rest_framework.permissions import IsAuthenticated
from rest_framework.response import Response
from rest_framework.views import APIView

from apps.academics.models import (
    StudentProfile,
    SubjectRequirement,
    TeacherAssignment,
    TeacherAvailability,
    TeacherProfile,
    TeacherUnavailablePeriod,
    TimetableConfig,
    TimetableDraft,
    TimetableDraftEntry,
    TimetableEntry,
)
from apps.academics.utils import DAY_ORDER
from apps.common.audit import log_audit
from apps.common.permissions import IsAdminOrPrincipal
from apps.core.models import AcademicYear, Room
from apps.core.views import create_notification
from apps.workers.engines.timetable import (
    AssignmentInput,
    AvailabilityInput,
    ConfigInput,
    RequirementInput,
    UnavailablePeriodInput,
    build_periods,
    compute_conflicts,
    compute_workload,
    generate_draft_entries,
)
from apps.workers.tasks import dispatch_async, send_push_to_users_task


def _parse_days(val) -> list[str]:
    if isinstance(val, list):
        return [str(v).strip() for v in val if str(v).strip()]
    if isinstance(val, str):
        return [s.strip() for s in val.split(",") if s.strip()]
    return []


def _to_config_input(cfg: TimetableConfig) -> ConfigInput:
    return ConfigInput(
        working_days=_parse_days(cfg.working_days),
        college_start_time=cfg.college_start_time,
        college_end_time=cfg.college_end_time,
        period_duration_minutes=cfg.period_duration_minutes,
        breaks=json.loads(cfg.breaks_json) if cfg.breaks_json else [],
        use_room_allocation=bool(cfg.use_room_allocation),
    )


def _load_generator_inputs(config_id: str):
    cfg = TimetableConfig.objects.filter(id=config_id).first()
    if not cfg:
        return None
    reqs = [
        RequirementInput(
            id=r.id,
            subject_id=r.subject_id,
            class_id=r.class_ref_id,
            section_id=r.section_id,
            periods_per_week=r.periods_per_week,
            avoid_repeat_same_day=r.avoid_repeat_same_day,
        )
        for r in SubjectRequirement.objects.filter(config_id=config_id)
    ]
    asgs = [
        AssignmentInput(
            subject_id=a.subject_id,
            class_id=a.class_ref_id,
            section_id=a.section_id,
            batch_id=a.batch_id,
            teacher_id=a.teacher_id,
        )
        for a in TeacherAssignment.objects.filter(class_ref__branch_id=cfg.branch_id)
    ]
    avails = [
        AvailabilityInput(
            teacher_id=a.teacher_id,
            available_days=_parse_days(a.available_days),
            max_hours_per_week=a.max_hours_per_week,
        )
        for a in TeacherAvailability.objects.filter(config_id=config_id)
    ]
    unavail = [
        UnavailablePeriodInput(teacher_id=u.teacher_id, day_of_week=u.day_of_week, period_number=u.period_number)
        for u in TeacherUnavailablePeriod.objects.filter(config_id=config_id)
    ]
    room_ids = list(Room.objects.filter(branch_id=cfg.branch_id).values_list("id", flat=True))
    return cfg, reqs, asgs, avails, unavail, room_ids


def _draft_entries_as_dicts(draft_id: str) -> list[dict]:
    return [
        {
            "id": e.id,
            "day_of_week": e.day_of_week,
            "period_number": e.period_number,
            "start_time": e.start_time,
            "end_time": e.end_time,
            "subject_id": e.subject_id,
            "class_id": e.class_ref_id,
            "section_id": e.section_id,
            "batch_id": e.batch_id,
            "room_id": e.room_id,
            "teacher_id": e.teacher_id,
        }
        for e in TimetableDraftEntry.objects.filter(draft_id=draft_id)
    ]


class AcademicYearsView(APIView):
    permission_classes = (IsAuthenticated, IsAdminOrPrincipal)

    @extend_schema(responses={"200": serializers.DictField()}, tags=["timetable"])
    def get(self, request):
        years = list(AcademicYear.objects.order_by("-is_current", "-name").values("id", "name", "is_current"))
        return Response({"academicYears": years})


class TimetableConfigListCreateView(APIView):
    permission_classes = (IsAuthenticated, IsAdminOrPrincipal)

    @extend_schema(responses={"200": serializers.DictField()}, tags=["timetable"])
    def get(self, request):
        branch_id = request.query_params.get("branch_id") or request.user.branch_id
        cfgs = TimetableConfig.objects.select_related("academic_year").filter(branch_id=branch_id).order_by("-created_at")
        return Response(
            {
                "configs": [
                    {
                        "id": c.id,
                        "branch_id": c.branch_id,
                        "academic_year_id": c.academic_year_id,
                        "academic_year_name": c.academic_year.name if c.academic_year else None,
                        "name": c.name,
                        "working_days": c.working_days,
                        "college_start_time": c.college_start_time,
                        "college_end_time": c.college_end_time,
                        "period_duration_minutes": c.period_duration_minutes,
                        "breaks_json": c.breaks_json,
                        "use_room_allocation": 1 if c.use_room_allocation else 0,
                        "status": c.status,
                        "created_at": c.created_at,
                    }
                    for c in cfgs
                ]
            }
        )

    @extend_schema(responses={"201": serializers.DictField()}, tags=["timetable"])
    def post(self, request):
        data = request.data or {}
        required = ("academic_year_id", "name", "working_days", "college_start_time", "college_end_time", "period_duration_minutes")
        if not all(data.get(k) for k in required):
            return Response(
                {"error": "academic_year_id, name, working_days, college_start_time, college_end_time and period_duration_minutes are required."},
                status=status.HTTP_400_BAD_REQUEST,
            )
        cfg = TimetableConfig.objects.create(
            branch_id=data.get("branch_id") or request.user.branch_id,
            academic_year_id=data["academic_year_id"],
            name=data["name"],
            working_days=",".join(_parse_days(data["working_days"])),
            college_start_time=data["college_start_time"],
            college_end_time=data["college_end_time"],
            period_duration_minutes=int(data["period_duration_minutes"]),
            breaks_json=json.dumps(data.get("breaks") or []),
            use_room_allocation=data.get("use_room_allocation") is not False,
            created_by=request.user,
        )
        log_audit(request, "TIMETABLE_CONFIG_CREATED", "timetable_configs", cfg.id, {"name": cfg.name})
        return Response({"success": True, "id": cfg.id}, status=status.HTTP_201_CREATED)


class TimetableConfigDetailView(APIView):
    permission_classes = (IsAuthenticated, IsAdminOrPrincipal)

    @extend_schema(responses={"200": serializers.DictField()}, tags=["timetable"])
    def get(self, request, config_id: str):
        cfg = TimetableConfig.objects.filter(id=config_id).first()
        if not cfg:
            return Response({"error": "Config not found."}, status=status.HTTP_404_NOT_FOUND)
        reqs = [
            {
                "id": r.id,
                "config_id": r.config_id,
                "subject_id": r.subject_id,
                "class_id": r.class_ref_id,
                "section_id": r.section_id,
                "periods_per_week": r.periods_per_week,
                "avoid_repeat_same_day": 1 if r.avoid_repeat_same_day else 0,
                "subject_name": r.subject.name,
                "subject_code": r.subject.code,
                "class_name": r.class_ref.name,
                "section_name": r.section.name,
            }
            for r in SubjectRequirement.objects.select_related("subject", "class_ref", "section").filter(config_id=config_id)
        ]
        avail = [
            {
                "id": a.id,
                "config_id": a.config_id,
                "teacher_id": a.teacher_id,
                "available_days": a.available_days,
                "max_hours_per_week": a.max_hours_per_week,
                "teacher_name": a.teacher.user.name,
                "employee_id": a.teacher.employee_id,
            }
            for a in TeacherAvailability.objects.select_related("teacher__user").filter(config_id=config_id)
        ]
        unavail = list(TeacherUnavailablePeriod.objects.filter(config_id=config_id).values())
        drafts = list(TimetableDraft.objects.filter(config_id=config_id).order_by("-created_at").values())
        return Response(
            {
                "config": {
                    "id": cfg.id,
                    "branch_id": cfg.branch_id,
                    "academic_year_id": cfg.academic_year_id,
                    "name": cfg.name,
                    "working_days": cfg.working_days,
                    "college_start_time": cfg.college_start_time,
                    "college_end_time": cfg.college_end_time,
                    "period_duration_minutes": cfg.period_duration_minutes,
                    "breaks_json": cfg.breaks_json,
                    "use_room_allocation": 1 if cfg.use_room_allocation else 0,
                    "status": cfg.status,
                },
                "requirements": reqs,
                "availability": avail,
                "unavailablePeriods": unavail,
                "drafts": drafts,
            }
        )

    @extend_schema(responses={"200": serializers.DictField()}, tags=["timetable"])
    def put(self, request, config_id: str):
        cfg = TimetableConfig.objects.filter(id=config_id).first()
        if not cfg:
            return Response({"error": "Config not found."}, status=status.HTTP_404_NOT_FOUND)
        data = request.data or {}
        for field in ("name", "college_start_time", "college_end_time", "academic_year_id"):
            if data.get(field) is not None:
                setattr(cfg, field, data[field])
        if data.get("working_days") is not None:
            cfg.working_days = ",".join(_parse_days(data["working_days"]))
        if data.get("period_duration_minutes") is not None:
            cfg.period_duration_minutes = int(data["period_duration_minutes"])
        if data.get("breaks") is not None:
            cfg.breaks_json = json.dumps(data["breaks"])
        if "use_room_allocation" in data:
            cfg.use_room_allocation = bool(data["use_room_allocation"])
        cfg.save()
        log_audit(request, "TIMETABLE_CONFIG_UPDATED", "timetable_configs", config_id, data)
        return Response({"success": True})

    @extend_schema(responses={"200": serializers.DictField()}, tags=["timetable"])
    def delete(self, request, config_id: str):
        TimetableConfig.objects.filter(id=config_id).delete()
        log_audit(request, "TIMETABLE_CONFIG_DELETED", "timetable_configs", config_id, {})
        return Response({"success": True})


class TimetableRequirementsView(APIView):
    permission_classes = (IsAuthenticated, IsAdminOrPrincipal)

    @extend_schema(responses={"200": serializers.DictField()}, tags=["timetable"])
    def put(self, request, config_id: str):
        reqs = (request.data or {}).get("requirements")
        if not isinstance(reqs, list):
            return Response({"error": "requirements[] is required."}, status=status.HTTP_400_BAD_REQUEST)
        with transaction.atomic():
            SubjectRequirement.objects.filter(config_id=config_id).delete()
            SubjectRequirement.objects.bulk_create(
                [
                    SubjectRequirement(
                        config_id=config_id,
                        subject_id=r["subject_id"],
                        class_ref_id=r["class_id"],
                        section_id=r["section_id"],
                        periods_per_week=int(r["periods_per_week"]),
                        avoid_repeat_same_day=r.get("avoid_repeat_same_day") is not False,
                    )
                    for r in reqs
                ]
            )
        return Response({"success": True, "count": len(reqs)})


class SuggestedRequirementsView(APIView):
    permission_classes = (IsAuthenticated, IsAdminOrPrincipal)

    @extend_schema(responses={"200": serializers.DictField()}, tags=["timetable"])
    def get(self, request, config_id: str):
        cfg = TimetableConfig.objects.filter(id=config_id).first()
        if not cfg:
            return Response({"error": "Config not found."}, status=status.HTTP_404_NOT_FOUND)
        seen = set()
        suggestions = []
        for a in TeacherAssignment.objects.select_related("subject", "class_ref", "section").filter(
            class_ref__branch_id=cfg.branch_id
        ):
            key = (a.subject_id, a.class_ref_id, a.section_id)
            if key in seen:
                continue
            seen.add(key)
            suggestions.append(
                {
                    "subject_id": a.subject_id,
                    "class_id": a.class_ref_id,
                    "section_id": a.section_id,
                    "subject_name": a.subject.name,
                    "subject_code": a.subject.code,
                    "class_name": a.class_ref.name,
                    "section_name": a.section.name,
                    "periods_per_week": 4,
                    "avoid_repeat_same_day": True,
                }
            )
        return Response({"suggestions": suggestions})


class TimetableAvailabilityView(APIView):
    permission_classes = (IsAuthenticated, IsAdminOrPrincipal)

    @extend_schema(responses={"200": serializers.DictField()}, tags=["timetable"])
    def put(self, request, config_id: str):
        data = request.data or {}
        availability = data.get("availability")
        unavailable = data.get("unavailable_periods")
        if not isinstance(availability, list):
            return Response({"error": "availability[] is required."}, status=status.HTTP_400_BAD_REQUEST)
        with transaction.atomic():
            TeacherAvailability.objects.filter(config_id=config_id).delete()
            TeacherAvailability.objects.bulk_create(
                [
                    TeacherAvailability(
                        config_id=config_id,
                        teacher_id=a["teacher_id"],
                        available_days=",".join(_parse_days(a.get("available_days"))),
                        max_hours_per_week=int(a.get("max_hours_per_week") or 20),
                    )
                    for a in availability
                ]
            )
            if isinstance(unavailable, list):
                TeacherUnavailablePeriod.objects.filter(config_id=config_id).delete()
                TeacherUnavailablePeriod.objects.bulk_create(
                    [
                        TeacherUnavailablePeriod(
                            config_id=config_id,
                            teacher_id=u["teacher_id"],
                            day_of_week=u["day_of_week"],
                            period_number=int(u["period_number"]),
                        )
                        for u in unavailable
                    ]
                )
        return Response({"success": True})


class SuggestedAvailabilityView(APIView):
    permission_classes = (IsAuthenticated, IsAdminOrPrincipal)

    @extend_schema(responses={"200": serializers.DictField()}, tags=["timetable"])
    def get(self, request, config_id: str):
        cfg = TimetableConfig.objects.filter(id=config_id).first()
        if not cfg:
            return Response({"error": "Config not found."}, status=status.HTTP_404_NOT_FOUND)
        teachers = TeacherProfile.objects.select_related("user").filter(user__branch_id=cfg.branch_id).order_by("user__name")
        return Response(
            {
                "suggestions": [
                    {
                        "teacher_id": t.id,
                        "teacher_name": t.user.name,
                        "employee_id": t.employee_id,
                        "available_days": [],
                        "max_hours_per_week": 20,
                    }
                    for t in teachers
                ]
            }
        )


class PeriodsPreviewView(APIView):
    permission_classes = (IsAuthenticated, IsAdminOrPrincipal)

    @extend_schema(responses={"200": serializers.DictField()}, tags=["timetable"])
    def get(self, request, config_id: str):
        cfg = TimetableConfig.objects.filter(id=config_id).first()
        if not cfg:
            return Response({"error": "Config not found."}, status=status.HTTP_404_NOT_FOUND)
        return Response({"periods": build_periods(_to_config_input(cfg))})


class TimetableGenerateView(APIView):
    permission_classes = (IsAuthenticated, IsAdminOrPrincipal)

    @extend_schema(responses={"201": serializers.DictField()}, tags=["timetable"])
    def post(self, request, config_id: str):
        inputs = _load_generator_inputs(config_id)
        if not inputs:
            return Response({"error": "Config not found."}, status=status.HTTP_404_NOT_FOUND)
        cfg, reqs, asgs, avails, unavail, room_ids = inputs
        if not reqs:
            return Response({"error": "Add at least one subject requirement before generating."}, status=status.HTTP_400_BAD_REQUEST)

        entries, issues = generate_draft_entries(_to_config_input(cfg), reqs, asgs, avails, unavail, room_ids)
        draft_status = TimetableDraft.Status.CONFLICTS_FOUND if issues else TimetableDraft.Status.GENERATED
        with transaction.atomic():
            draft = TimetableDraft.objects.create(
                config=cfg,
                status=draft_status,
                issues_json=json.dumps(issues),
                generated_at=timezone.now(),
            )
            TimetableDraftEntry.objects.bulk_create(
                [
                    TimetableDraftEntry(
                        draft=draft,
                        day_of_week=e["day_of_week"],
                        period_number=e["period_number"],
                        start_time=e["start_time"],
                        end_time=e["end_time"],
                        subject_id=e["subject_id"],
                        class_ref_id=e["class_id"],
                        section_id=e["section_id"],
                        batch_id=e["batch_id"],
                        room_id=e["room_id"],
                        teacher_id=e["teacher_id"],
                    )
                    for e in entries
                ],
                batch_size=500,
            )
        log_audit(request, "TIMETABLE_GENERATED", "timetable_drafts", draft.id, {"config_id": config_id, "entries": len(entries), "issues": len(issues)})
        return Response(
            {"success": True, "draftId": draft.id, "status": draft_status, "entriesCreated": len(entries), "issues": issues},
            status=status.HTTP_201_CREATED,
        )


class TimetableRegenerateConflictsView(APIView):
    permission_classes = (IsAuthenticated, IsAdminOrPrincipal)

    @extend_schema(responses={"200": serializers.DictField()}, tags=["timetable"])
    def post(self, request, draft_id: str):
        draft = TimetableDraft.objects.filter(id=draft_id).first()
        if not draft:
            return Response({"error": "Draft not found."}, status=status.HTTP_404_NOT_FOUND)
        inputs = _load_generator_inputs(draft.config_id)
        if not inputs:
            return Response({"error": "Config not found."}, status=status.HTTP_404_NOT_FOUND)
        cfg, reqs, asgs, avails, unavail, room_ids = inputs

        all_entries = _draft_entries_as_dicts(draft_id)
        conflicts = compute_conflicts(all_entries)
        conflicting_ids = {e["id"] for c in conflicts for e in c["entries"]}
        if not conflicting_ids:
            return Response({"success": True, "message": "No conflicts to regenerate.", "regenerated": 0})

        keep = [e for e in all_entries if e["id"] not in conflicting_ids]
        to_regen = [e for e in all_entries if e["id"] in conflicting_ids]
        adjusted_reqs = []
        for r in reqs:
            touched = any(e["class_id"] == r.class_id and e["section_id"] == r.section_id and e["subject_id"] == r.subject_id for e in to_regen)
            if not touched:
                continue
            kept = sum(1 for e in keep if e["class_id"] == r.class_id and e["section_id"] == r.section_id and e["subject_id"] == r.subject_id)
            needed = max(0, r.periods_per_week - kept)
            if needed > 0:
                adjusted_reqs.append(RequirementInput(r.id, r.subject_id, r.class_id, r.section_id, needed, r.avoid_repeat_same_day))

        with transaction.atomic():
            TimetableDraftEntry.objects.filter(id__in=conflicting_ids).delete()
            new_entries, new_issues = generate_draft_entries(_to_config_input(cfg), adjusted_reqs, asgs, avails, unavail, room_ids)
            TimetableDraftEntry.objects.bulk_create(
                [
                    TimetableDraftEntry(
                        draft=draft,
                        day_of_week=e["day_of_week"],
                        period_number=e["period_number"],
                        start_time=e["start_time"],
                        end_time=e["end_time"],
                        subject_id=e["subject_id"],
                        class_ref_id=e["class_id"],
                        section_id=e["section_id"],
                        batch_id=e["batch_id"],
                        room_id=e["room_id"],
                        teacher_id=e["teacher_id"],
                    )
                    for e in new_entries
                ]
            )
            remaining_conflicts = compute_conflicts(_draft_entries_as_dicts(draft_id))
            draft.status = TimetableDraft.Status.CONFLICTS_FOUND if (remaining_conflicts or new_issues) else TimetableDraft.Status.GENERATED
            draft.issues_json = json.dumps(new_issues)
            draft.save(update_fields=["status", "issues_json"])

        log_audit(request, "TIMETABLE_REGENERATED_CONFLICTS", "timetable_drafts", draft_id, {"regenerated": len(conflicting_ids)})
        return Response({"success": True, "regenerated": len(conflicting_ids), "newEntries": len(new_entries), "issues": new_issues})


class TimetableDraftDetailView(APIView):
    permission_classes = (IsAuthenticated, IsAdminOrPrincipal)

    @extend_schema(responses={"200": serializers.DictField()}, tags=["timetable"])
    def get(self, request, draft_id: str):
        draft = TimetableDraft.objects.filter(id=draft_id).first()
        if not draft:
            return Response({"error": "Draft not found."}, status=status.HTTP_404_NOT_FOUND)
        entries_qs = list(
            TimetableDraftEntry.objects.select_related("subject", "class_ref", "section", "batch", "room", "teacher__user")
            .filter(draft_id=draft_id)
        )
        entries_qs.sort(key=lambda e: (DAY_ORDER.get(e.day_of_week, 9), e.period_number))
        entries = [
            {
                "id": e.id,
                "draft_id": e.draft_id,
                "day_of_week": e.day_of_week,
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
                "subject_code": e.subject.code,
                "class_name": e.class_ref.name,
                "section_name": e.section.name,
                "batch_name": e.batch.name,
                "room_number": e.room.room_number if e.room else None,
                "teacher_name": e.teacher.user.name,
                "employee_id": e.teacher.employee_id,
            }
            for e in entries_qs
        ]
        return Response(
            {
                "draft": {
                    "id": draft.id,
                    "config_id": draft.config_id,
                    "status": draft.status,
                    "issues_json": draft.issues_json,
                    "generated_at": draft.generated_at,
                    "published_at": draft.published_at,
                },
                "entries": entries,
                "issues": json.loads(draft.issues_json) if draft.issues_json else [],
            }
        )


class TimetableDraftConflictsView(APIView):
    permission_classes = (IsAuthenticated, IsAdminOrPrincipal)

    @extend_schema(responses={"200": serializers.DictField()}, tags=["timetable"])
    def get(self, request, draft_id: str):
        draft = TimetableDraft.objects.filter(id=draft_id).first()
        entries_map = {
            e.id: {
                "id": e.id,
                "draft_id": e.draft_id,
                "day_of_week": e.day_of_week,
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
                "teacher_name": e.teacher.user.name,
            }
            for e in TimetableDraftEntry.objects.select_related("subject", "class_ref", "section", "teacher__user").filter(draft_id=draft_id)
        }
        conflicts = compute_conflicts(list(entries_map.values()))
        for c in conflicts:
            c["entries"] = [entries_map[e["id"]] for e in c["entries"] if e["id"] in entries_map]
        issues = json.loads(draft.issues_json) if (draft and draft.issues_json) else []
        return Response({"conflicts": conflicts, "issues": issues})


class TimetableDraftWorkloadView(APIView):
    permission_classes = (IsAuthenticated, IsAdminOrPrincipal)

    @extend_schema(responses={"200": serializers.DictField()}, tags=["timetable"])
    def get(self, request, draft_id: str):
        draft = TimetableDraft.objects.filter(id=draft_id).first()
        if not draft:
            return Response({"error": "Draft not found."}, status=status.HTTP_404_NOT_FOUND)
        inputs = _load_generator_inputs(draft.config_id)
        if not inputs:
            return Response({"error": "Config not found."}, status=status.HTTP_404_NOT_FOUND)
        _, reqs, asgs, _, _, _ = inputs
        workload = compute_workload(reqs, asgs, _draft_entries_as_dicts(draft_id))
        name_map = {
            t.id: t.user.name
            for t in TeacherProfile.objects.select_related("user").filter(id__in=[w["teacher_id"] for w in workload])
        }
        return Response({"workload": [{**w, "teacher_name": name_map.get(w["teacher_id"], "Unknown")} for w in workload]})


class TimetableDraftEntryCreateView(APIView):
    permission_classes = (IsAuthenticated, IsAdminOrPrincipal)

    @extend_schema(responses={"201": serializers.DictField()}, tags=["timetable"])
    def post(self, request, draft_id: str):
        body = request.data or {}
        others = _draft_entries_as_dicts(draft_id)
        candidate = {
            "id": "candidate",
            "day_of_week": body.get("day_of_week"),
            "period_number": int(body.get("period_number") or 1),
            "subject_id": body.get("subject_id"),
            "class_id": body.get("class_id"),
            "section_id": body.get("section_id"),
            "batch_id": body.get("batch_id"),
            "room_id": body.get("room_id"),
            "teacher_id": body.get("teacher_id"),
        }
        conflicts = [c for c in compute_conflicts([*others, candidate]) if any(e["id"] == "candidate" for e in c["entries"])]
        if conflicts:
            return Response({"error": "This slot conflicts with an existing hard constraint.", "conflicts": conflicts}, status=status.HTTP_409_CONFLICT)
        entry = TimetableDraftEntry.objects.create(
            draft_id=draft_id,
            day_of_week=body["day_of_week"],
            period_number=int(body["period_number"]),
            start_time=body["start_time"],
            end_time=body["end_time"],
            subject_id=body["subject_id"],
            class_ref_id=body["class_id"],
            section_id=body["section_id"],
            batch_id=body["batch_id"],
            room_id=body.get("room_id") or None,
            teacher_id=body["teacher_id"],
        )
        log_audit(request, "TIMETABLE_ENTRY_ADDED", "timetable_draft_entries", entry.id, body)
        return Response({"success": True, "id": entry.id}, status=status.HTTP_201_CREATED)


class TimetableDraftEntryDetailView(APIView):
    permission_classes = (IsAuthenticated, IsAdminOrPrincipal)

    @extend_schema(responses={"200": serializers.DictField()}, tags=["timetable"])
    def put(self, request, draft_id: str, entry_id: str):
        entry = TimetableDraftEntry.objects.filter(id=entry_id, draft_id=draft_id).first()
        if not entry:
            return Response({"error": "Entry not found."}, status=status.HTTP_404_NOT_FOUND)
        body = request.data or {}
        candidate = {
            "id": entry.id,
            "day_of_week": body.get("day_of_week", entry.day_of_week),
            "period_number": int(body.get("period_number", entry.period_number)),
            "start_time": body.get("start_time", entry.start_time),
            "end_time": body.get("end_time", entry.end_time),
            "subject_id": body.get("subject_id", entry.subject_id),
            "class_id": body.get("class_id", entry.class_ref_id),
            "section_id": body.get("section_id", entry.section_id),
            "batch_id": body.get("batch_id", entry.batch_id),
            "room_id": body.get("room_id", entry.room_id),
            "teacher_id": body.get("teacher_id", entry.teacher_id),
        }
        others = [e for e in _draft_entries_as_dicts(draft_id) if e["id"] != entry_id]
        conflicts = [c for c in compute_conflicts([*others, candidate]) if any(e["id"] == entry_id for e in c["entries"])]
        if conflicts:
            return Response(
                {"error": "This change conflicts with an existing hard constraint (teacher, class, or room already booked at that time).", "conflicts": conflicts},
                status=status.HTTP_409_CONFLICT,
            )
        entry.day_of_week = candidate["day_of_week"]
        entry.period_number = candidate["period_number"]
        entry.start_time = candidate["start_time"]
        entry.end_time = candidate["end_time"]
        entry.subject_id = candidate["subject_id"]
        entry.class_ref_id = candidate["class_id"]
        entry.section_id = candidate["section_id"]
        entry.batch_id = candidate["batch_id"]
        entry.room_id = candidate["room_id"] or None
        entry.teacher_id = candidate["teacher_id"]
        entry.save()

        draft = TimetableDraft.objects.filter(id=draft_id).first()
        all_conflicts = compute_conflicts(_draft_entries_as_dicts(draft_id))
        issues = json.loads(draft.issues_json) if (draft and draft.issues_json) else []
        if draft:
            draft.status = TimetableDraft.Status.CONFLICTS_FOUND if (all_conflicts or issues) else TimetableDraft.Status.GENERATED
            draft.save(update_fields=["status"])
        log_audit(request, "TIMETABLE_ENTRY_EDITED", "timetable_draft_entries", entry_id, body)
        return Response({"success": True})

    @extend_schema(responses={"200": serializers.DictField()}, tags=["timetable"])
    def delete(self, request, draft_id: str, entry_id: str):
        TimetableDraftEntry.objects.filter(id=entry_id, draft_id=draft_id).delete()
        log_audit(request, "TIMETABLE_ENTRY_REMOVED", "timetable_draft_entries", entry_id, {})
        return Response({"success": True})


class TimetableMarkReadyView(APIView):
    permission_classes = (IsAuthenticated, IsAdminOrPrincipal)

    @extend_schema(responses={"200": serializers.DictField()}, tags=["timetable"])
    def post(self, request, draft_id: str):
        draft = TimetableDraft.objects.filter(id=draft_id).first()
        if not draft:
            return Response({"error": "Draft not found."}, status=status.HTTP_404_NOT_FOUND)
        conflicts = compute_conflicts(_draft_entries_as_dicts(draft_id))
        issues = json.loads(draft.issues_json) if draft.issues_json else []
        if conflicts or issues:
            return Response(
                {"error": "Cannot mark ready — unresolved conflicts or unfulfilled subject hours remain.", "conflicts": conflicts, "issues": issues},
                status=status.HTTP_400_BAD_REQUEST,
            )
        draft.status = TimetableDraft.Status.READY_FOR_APPROVAL
        draft.save(update_fields=["status"])
        return Response({"success": True})


class TimetablePublishView(APIView):
    permission_classes = (IsAuthenticated, IsAdminOrPrincipal)

    @extend_schema(responses={"200": serializers.DictField()}, tags=["timetable"])
    def post(self, request, draft_id: str):
        draft = TimetableDraft.objects.select_related("config").filter(id=draft_id).first()
        if not draft:
            return Response({"error": "Draft not found."}, status=status.HTTP_404_NOT_FOUND)
        entries = list(
            TimetableDraftEntry.objects.select_related("subject", "class_ref", "section").filter(draft_id=draft_id)
        )
        if not entries:
            return Response({"error": "This draft has no entries to publish."}, status=status.HTTP_400_BAD_REQUEST)
        conflicts = compute_conflicts(_draft_entries_as_dicts(draft_id))
        if conflicts:
            return Response({"error": "Cannot publish while conflicts remain unresolved.", "conflicts": conflicts}, status=status.HTTP_400_BAD_REQUEST)

        cfg = draft.config
        pairs = {(e.class_ref_id, e.section_id) for e in entries}
        prev_teachers = set()
        for cls_id, sec_id in pairs:
            prev_teachers.update(
                TimetableEntry.objects.filter(branch_id=cfg.branch_id, class_ref_id=cls_id, section_id=sec_id).values_list(
                    "teacher_id", flat=True
                )
            )

        with transaction.atomic():
            for cls_id, sec_id in pairs:
                TimetableEntry.objects.filter(branch_id=cfg.branch_id, class_ref_id=cls_id, section_id=sec_id).delete()
            TimetableEntry.objects.bulk_create(
                [
                    TimetableEntry(
                        branch_id=cfg.branch_id,
                        day_of_week=e.day_of_week,
                        period_number=e.period_number,
                        start_time=e.start_time,
                        end_time=e.end_time,
                        subject_id=e.subject_id,
                        class_ref_id=e.class_ref_id,
                        section_id=e.section_id,
                        batch_id=e.batch_id,
                        room_id=e.room_id,
                        teacher_id=e.teacher_id,
                    )
                    for e in entries
                ],
                batch_size=500,
            )
            draft.status = TimetableDraft.Status.PUBLISHED
            draft.published_at = timezone.now()
            draft.published_by = request.user
            draft.save(update_fields=["status", "published_at", "published_by"])

        affected_teacher_ids = prev_teachers | {e.teacher_id for e in entries}
        user_by_teacher = {
            t.id: t.user_id
            for t in TeacherProfile.objects.filter(id__in=affected_teacher_ids)
        }
        push_uids = []
        for tid in affected_teacher_ids:
            uid = user_by_teacher.get(tid)
            if not uid:
                continue
            sample = next((e for e in entries if e.teacher_id == tid), None)
            msg = "Your timetable has been updated."
            if sample:
                msg = (
                    f"Your timetable has been updated. {sample.day_of_week.title()} {sample.start_time}:"
                    f" {sample.subject.name} — {sample.class_ref.name}{sample.section.name}."
                )
            create_notification(uid, "Timetable Updated", msg, "timetable")
            push_uids.append(uid)
        if push_uids:
            dispatch_async(
                send_push_to_users_task,
                push_uids,
                {"title": "Timetable Updated", "body": "Your campus timetable has been published.", "data": {"type": "timetable", "id": draft_id}},
            )

        log_audit(request, "TIMETABLE_PUBLISHED", "timetable_drafts", draft_id, {"config_id": draft.config_id, "entries": len(entries)})
        return Response({"success": True, "entriesPublished": len(entries), "teachersNotified": len(affected_teacher_ids)})


class MyTimetableView(APIView):
    permission_classes = (IsAuthenticated,)

    @extend_schema(responses={"200": serializers.DictField()}, tags=["timetable"])
    def get(self, request):
        own_sp = getattr(request.user, "student_profile", None)
        if request.user.role == "STUDENT" and not own_sp:
            return Response({"error": "No student profile linked to this account."}, status=status.HTTP_400_BAD_REQUEST)
        cls_id = own_sp.class_ref_id if own_sp else request.query_params.get("class_id")
        sec_id = own_sp.section_id if own_sp else request.query_params.get("section_id")
        batch_id = own_sp.batch_id if own_sp else request.query_params.get("batch_id")
        if not cls_id or not sec_id or not batch_id:
            return Response({"error": "class_id, section_id and batch_id are required (or a linked student profile)."}, status=status.HTTP_400_BAD_REQUEST)

        rows = list(
            TimetableEntry.objects.select_related("subject", "room", "teacher__user").filter(
                class_ref_id=cls_id, section_id=sec_id, batch_id=batch_id
            )
        )
        rows.sort(key=lambda e: (DAY_ORDER.get(e.day_of_week, 9), e.period_number))
        return Response(
            {
                "entries": [
                    {
                        "id": e.id,
                        "day_of_week": e.day_of_week,
                        "period_number": e.period_number,
                        "start_time": e.start_time,
                        "end_time": e.end_time,
                        "subject_id": e.subject_id,
                        "subject_name": e.subject.name,
                        "room_id": e.room_id,
                        "room_number": e.room.room_number,
                        "teacher_id": e.teacher_id,
                        "teacher_name": e.teacher.user.name,
                    }
                    for e in rows
                ]
            }
        )


class AllClassesTimetableView(APIView):
    permission_classes = (IsAuthenticated, IsAdminOrPrincipal)

    @extend_schema(responses={"200": serializers.DictField()}, tags=["timetable"])
    def get(self, request):
        branch_id = request.query_params.get("branch_id") or request.user.branch_id
        rows = list(
            TimetableEntry.objects.select_related(
                "subject", "room", "teacher__user", "class_ref", "section", "batch"
            ).filter(branch_id=branch_id)
        )
        rows.sort(key=lambda e: (e.class_ref.name, e.section.name, e.batch.name, DAY_ORDER.get(e.day_of_week, 9), e.period_number))
        groups: dict[tuple[str, str, str], dict] = {}
        for e in rows:
            key = (e.class_ref_id, e.section_id, e.batch_id)
            if key not in groups:
                groups[key] = {
                    "class_id": e.class_ref_id,
                    "section_id": e.section_id,
                    "batch_id": e.batch_id,
                    "class_name": e.class_ref.name,
                    "section_name": e.section.name,
                    "batch_name": e.batch.name,
                    "entries": [],
                }
            groups[key]["entries"].append(
                {
                    "id": e.id,
                    "day_of_week": e.day_of_week,
                    "period_number": e.period_number,
                    "start_time": e.start_time,
                    "end_time": e.end_time,
                    "subject_name": e.subject.name,
                    "subject_code": e.subject.code,
                    "room_number": e.room.room_number,
                    "teacher_name": e.teacher.user.name,
                }
            )
        return Response({"groups": list(groups.values())})
