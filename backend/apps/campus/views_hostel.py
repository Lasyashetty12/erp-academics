"""Hostel hierarchy, attendance, room allotment, and maintenance views (/api/hostel/*)."""
from __future__ import annotations

from django.db import transaction
from django.db.models import Q
from django.utils import timezone
from drf_spectacular.utils import extend_schema
from rest_framework import serializers, status
from rest_framework.permissions import IsAuthenticated
from rest_framework.response import Response
from rest_framework.views import APIView

from apps.academics.issues import raise_issue, set_issue_status
from apps.academics.models import StudentProfile
from apps.academics.utils import DAY_ORDER, today_iso
from apps.attendance.models import HostelAttendance
from apps.campus.models import (
    Hostel,
    HostelBed,
    HostelBlock,
    HostelCleaningSchedule,
    HostelMaintenanceRequest,
    HostelRoom,
    Outpass,
)
from apps.common.audit import log_audit
from apps.common.permissions import IsHostelStaff


class HostelHierarchyView(APIView):
    permission_classes = (IsAuthenticated,)

    @extend_schema(responses={"200": serializers.DictField()}, tags=["hostel"])
    def get(self, request):
        branch_id = request.query_params.get("branch_id") or request.user.branch_id
        hostels = list(Hostel.objects.filter(branch_id=branch_id).values("id", "branch_id", "name", "type"))
        blocks = list(HostelBlock.objects.filter(hostel__branch_id=branch_id).values("id", "hostel_id", "name"))
        rooms = [
            {
                "id": r.id,
                "block_id": r.block_id,
                "room_number": r.room_number,
                "floor": r.floor,
                "capacity": r.capacity,
                "block_name": r.block.name,
                "hostel_id": r.block.hostel_id,
            }
            for r in HostelRoom.objects.select_related("block").filter(block__hostel__branch_id=branch_id).order_by("floor", "room_number")
        ]
        beds = []
        for bed in HostelBed.objects.select_related(
            "room", "student__class_ref", "student__section", "student__batch"
        ).filter(room__block__hostel__branch_id=branch_id):
            sp = bed.student
            beds.append(
                {
                    "id": bed.id,
                    "room_id": bed.room_id,
                    "bed_number": bed.bed_number,
                    "student_id": bed.student_id,
                    "room_number": bed.room.room_number,
                    "floor": bed.room.floor,
                    "block_id": bed.room.block_id,
                    "student_name": sp.name if sp else None,
                    "register_number": sp.register_number if sp else None,
                    "photo_url": sp.photo_url if sp else None,
                    "student_phone": sp.phone if sp else None,
                    "class_name": sp.class_ref.name if sp else None,
                    "section_name": sp.section.name if sp else None,
                    "batch_name": sp.batch.name if sp else None,
                }
            )
        return Response({"hostels": hostels, "blocks": blocks, "rooms": rooms, "beds": beds})


class HostelAttendanceView(APIView):
    permission_classes = (IsAuthenticated,)

    @extend_schema(responses={"200": serializers.DictField()}, tags=["hostel"])
    def get(self, request):
        branch_id = request.query_params.get("branch_id") or request.user.branch_id
        target_date = request.query_params.get("date") or today_iso()
        room_id = request.query_params.get("room_id")
        floor = request.query_params.get("floor")

        beds_qs = HostelBed.objects.select_related("room__block", "student").filter(
            room__block__hostel__branch_id=branch_id, student__isnull=False
        )
        if room_id:
            beds_qs = beds_qs.filter(room_id=room_id)
        if floor is not None:
            beds_qs = beds_qs.filter(room__floor=int(floor))
        beds = list(beds_qs.order_by("room__floor", "room__room_number", "bed_number"))

        att_map = {
            ha.student_id: ha
            for ha in HostelAttendance.objects.select_related("warden").filter(
                date=target_date, student_id__in=[b.student_id for b in beds]
            )
        }
        active_outpasses = set(
            Outpass.objects.filter(
                branch_id=branch_id, status__in=("OUT", "APPROVED"), requested_at__date=target_date
            ).values_list("student_id", flat=True)
        )
        records = []
        for bed in beds:
            sp = bed.student
            ha = att_map.get(sp.id)
            rec_status = ha.status if ha else "PRESENT"
            is_out = sp.id in active_outpasses
            if is_out and rec_status == "PRESENT":
                rec_status = "OUTPASS"
            records.append(
                {
                    "student_id": sp.id,
                    "student_name": sp.name,
                    "register_number": sp.register_number,
                    "photo_url": sp.photo_url,
                    "room_id": bed.room_id,
                    "room_number": bed.room.room_number,
                    "floor": bed.room.floor,
                    "block_name": bed.room.block.name,
                    "bed_number": bed.bed_number,
                    "attendance_id": ha.id if ha else None,
                    "status": rec_status,
                    "time": ha.time if ha else None,
                    "remarks": ha.remarks if ha else None,
                    "warden_name": ha.warden.name if (ha and ha.warden) else None,
                    "isOnOutpass": is_out,
                }
            )
        return Response({"date": target_date, "records": records})


class HostelMarkAttendanceView(APIView):
    permission_classes = (IsAuthenticated, IsHostelStaff)

    @extend_schema(responses={"200": serializers.DictField()}, tags=["hostel"])
    def post(self, request):
        data = request.data or {}
        target_date = data.get("date")
        time_str = data.get("time") or "21:30"
        records = data.get("records")
        if not target_date or not isinstance(records, list):
            return Response({"error": "date and records array are required."}, status=status.HTTP_400_BAD_REQUEST)
        with transaction.atomic():
            for rec in records:
                HostelAttendance.objects.update_or_create(
                    date=target_date,
                    student_id=rec["student_id"],
                    defaults={
                        "time": time_str,
                        "room_id": rec["room_id"],
                        "status": rec["status"],
                        "warden": request.user,
                        "remarks": rec.get("remarks") or "",
                    },
                )
        log_audit(request, "HOSTEL_ATTENDANCE_RECORDED", "hostel_attendance", target_date, {"totalRecords": len(records)})
        return Response({"success": True, "message": "Hostel attendance recorded successfully."})


class HostelReportsView(APIView):
    permission_classes = (IsAuthenticated,)

    @extend_schema(responses={"200": serializers.DictField()}, tags=["hostel"])
    def get(self, request):
        branch_id = request.query_params.get("branch_id") or request.user.branch_id
        start_date = request.query_params.get("start_date") or "2026-09-01"
        end_date = request.query_params.get("end_date") or "2026-09-30"
        qs = HostelAttendance.objects.select_related("student", "room__block", "warden").filter(
            room__block__hostel__branch_id=branch_id, date__range=(start_date, end_date)
        )
        if request.query_params.get("student_id"):
            qs = qs.filter(student_id=request.query_params["student_id"])
        report = [
            {
                "id": r.id,
                "date": r.date,
                "time": r.time,
                "student_id": r.student_id,
                "room_id": r.room_id,
                "status": r.status,
                "remarks": r.remarks,
                "student_name": r.student.name,
                "register_number": r.student.register_number,
                "room_number": r.room.room_number,
                "floor": r.room.floor,
                "block_name": r.room.block.name,
                "warden_name": r.warden.name if r.warden else None,
            }
            for r in qs.order_by("-date", "room__room_number")
        ]
        summary = {
            "total": len(report),
            "present": sum(1 for r in report if r["status"] == "PRESENT"),
            "absent": sum(1 for r in report if r["status"] == "ABSENT"),
            "outpass": sum(1 for r in report if r["status"] == "OUTPASS"),
            "leave": sum(1 for r in report if r["status"] == "LEAVE"),
            "medical": sum(1 for r in report if r["status"] == "MEDICAL"),
            "lateReturn": sum(1 for r in report if r["status"] == "LATE_RETURN"),
        }
        return Response({"summary": summary, "report": report})


class MyHostelRoomView(APIView):
    permission_classes = (IsAuthenticated,)

    @extend_schema(responses={"200": serializers.DictField()}, tags=["hostel"])
    def get(self, request):
        own_sp = getattr(request.user, "student_profile", None)
        req_id = request.query_params.get("student_id") or (own_sp.id if own_sp else None)
        if not req_id:
            return Response({"error": "No student profile linked to this account."}, status=status.HTTP_400_BAD_REQUEST)
        if request.user.role == "STUDENT" and (not own_sp or own_sp.id != req_id):
            return Response({"error": "Access denied: you can only view your own room."}, status=status.HTTP_403_FORBIDDEN)

        bed = HostelBed.objects.select_related("room__block__hostel").filter(student_id=req_id).first()
        if not bed:
            return Response({"allotted": False, "room": None, "roommates": []})
        room = bed.room
        block = room.block
        hostel = block.hostel
        roommates = [
            {
                "bed_number": b.bed_number,
                "student_id": b.student_id,
                "name": b.student.name,
                "register_number": b.student.register_number,
                "photo_url": b.student.photo_url,
                "phone": b.student.phone,
            }
            for b in HostelBed.objects.select_related("student")
            .filter(room=room, student__isnull=False)
            .exclude(student_id=req_id)
            .order_by("bed_number")
        ]
        sched = list(HostelCleaningSchedule.objects.filter(block=block))
        sched.sort(key=lambda s: DAY_ORDER.get(s.day_of_week, 9))
        return Response(
            {
                "allotted": True,
                "room": {
                    "bed_id": bed.id,
                    "bed_number": bed.bed_number,
                    "room_id": room.id,
                    "room_number": room.room_number,
                    "floor": room.floor,
                    "capacity": room.capacity,
                    "block_id": block.id,
                    "block_name": block.name,
                    "hostel_id": hostel.id,
                    "hostel_name": hostel.name,
                    "hostel_type": hostel.type,
                },
                "roommates": roommates,
                "cleaningSchedule": [
                    {"day_of_week": s.day_of_week, "task": s.task, "time_slot": s.time_slot} for s in sched
                ],
            }
        )


class HostelMaintenanceListCreateView(APIView):
    def get_permissions(self):
        if self.request.method == "GET":
            return [IsAuthenticated(), IsHostelStaff()]
        return [IsAuthenticated()]

    @extend_schema(responses={"200": serializers.DictField()}, tags=["hostel"])
    def get(self, request):
        branch_id = request.query_params.get("branch_id") or request.user.branch_id
        qs = HostelMaintenanceRequest.objects.select_related("room__block", "student").filter(branch_id=branch_id)
        if request.query_params.get("status"):
            qs = qs.filter(status=request.query_params["status"])
        return Response(
            {
                "requests": [
                    {
                        "id": r.id,
                        "branch_id": r.branch_id,
                        "student_id": r.student_id,
                        "room_id": r.room_id,
                        "category": r.category,
                        "description": r.description,
                        "status": r.status,
                        "resolved_at": r.resolved_at,
                        "created_at": r.created_at,
                        "room_number": r.room.room_number,
                        "block_name": r.room.block.name,
                        "student_name": r.student.name,
                        "register_number": r.student.register_number,
                    }
                    for r in qs.order_by("-created_at")
                ]
            }
        )

    @extend_schema(responses={"201": serializers.DictField()}, tags=["hostel"])
    def post(self, request):
        own_sp = getattr(request.user, "student_profile", None)
        if not own_sp:
            return Response({"error": "Only a student account can file a room maintenance request."}, status=status.HTTP_403_FORBIDDEN)
        data = request.data or {}
        description = data.get("description")
        if not description:
            return Response({"error": "description is required."}, status=status.HTTP_400_BAD_REQUEST)
        bed = HostelBed.objects.filter(student_id=own_sp.id).first()
        if not bed:
            return Response({"error": "You are not currently allotted a hostel room."}, status=status.HTTP_400_BAD_REQUEST)
        req_obj = HostelMaintenanceRequest.objects.create(
            branch_id=own_sp.branch_id,
            student=own_sp,
            room_id=bed.room_id,
            category=data.get("category") or "MAINTENANCE",
            description=description,
        )
        raise_issue(
            request.user, branch_id=req_obj.branch_id, title=f"{req_obj.category.capitalize()} in hostel room", description=description,
            category=req_obj.category, location=f"{bed.room.block.name}, Room {bed.room.room_number}"[:160], maintenance_request=req_obj,
        )
        log_audit(request, "HOSTEL_MAINTENANCE_REQUESTED", "hostel_maintenance_requests", req_obj.id, {"category": req_obj.category})
        return Response(
            {"success": True, "id": req_obj.id, "message": "Maintenance request submitted to the Warden."},
            status=status.HTTP_201_CREATED,
        )


class HostelMaintenanceMineView(APIView):
    permission_classes = (IsAuthenticated,)

    @extend_schema(responses={"200": serializers.DictField()}, tags=["hostel"])
    def get(self, request):
        own_sp = getattr(request.user, "student_profile", None)
        target_id = request.query_params.get("student_id") or (own_sp.id if own_sp else None)
        if not target_id:
            return Response({"error": "No student profile linked to this account."}, status=status.HTTP_400_BAD_REQUEST)
        if request.user.role == "STUDENT" and (not own_sp or own_sp.id != target_id):
            return Response({"error": "Access denied: you can only view your own requests."}, status=status.HTTP_403_FORBIDDEN)
        reqs = HostelMaintenanceRequest.objects.select_related("room").filter(student_id=target_id).order_by("-created_at")
        return Response(
            {
                "requests": [
                    {
                        "id": r.id,
                        "category": r.category,
                        "description": r.description,
                        "status": r.status,
                        "resolved_at": r.resolved_at,
                        "created_at": r.created_at,
                        "room_number": r.room.room_number,
                    }
                    for r in reqs
                ]
            }
        )


class HostelMaintenanceUpdateView(APIView):
    permission_classes = (IsAuthenticated, IsHostelStaff)

    @extend_schema(responses={"200": serializers.DictField()}, tags=["hostel"])
    def put(self, request, req_id: str):
        new_status = (request.data or {}).get("status")
        if new_status not in ("OPEN", "IN_PROGRESS", "RESOLVED"):
            return Response({"error": "status must be OPEN, IN_PROGRESS or RESOLVED."}, status=status.HTTP_400_BAD_REQUEST)
        req_obj = HostelMaintenanceRequest.objects.filter(id=req_id).first()
        if not req_obj:
            return Response({"error": "Maintenance request not found."}, status=status.HTTP_404_NOT_FOUND)
        req_obj.status = new_status
        if new_status == "RESOLVED":
            req_obj.resolved_at = timezone.now()
        req_obj.save()
        if hasattr(req_obj, "issue"):
            set_issue_status(req_obj.issue, request.user, new_status)
        log_audit(request, "HOSTEL_MAINTENANCE_UPDATED", "hostel_maintenance_requests", req_id, {"status": new_status})
        return Response({"success": True, "message": "Maintenance request updated."})


class HostelRoomCreateView(APIView):
    permission_classes = (IsAuthenticated, IsHostelStaff)

    @extend_schema(responses={"201": serializers.DictField()}, tags=["hostel"])
    def post(self, request):
        data = request.data or {}
        block_id = data.get("block_id")
        room_number = data.get("room_number")
        floor = data.get("floor")
        cap = int(data.get("capacity") or 0)
        if not block_id or not room_number or floor is None:
            return Response({"error": "block_id, room_number and floor are required."}, status=status.HTTP_400_BAD_REQUEST)
        if cap not in (2, 3, 4):
            return Response({"error": "capacity must be 2 (double), 3 (triple) or 4 (quad) sharing."}, status=status.HTTP_400_BAD_REQUEST)
        if not HostelBlock.objects.filter(id=block_id).exists():
            return Response({"error": "Hostel block not found."}, status=status.HTTP_404_NOT_FOUND)
        with transaction.atomic():
            room = HostelRoom.objects.create(block_id=block_id, room_number=room_number, floor=int(floor), capacity=cap)
            HostelBed.objects.bulk_create([HostelBed(room=room, bed_number=f"Bed {i}") for i in range(1, cap + 1)])
        log_audit(request, "HOSTEL_ROOM_CREATED", "hostel_rooms", room.id, {"room_number": room_number, "floor": floor, "capacity": cap})
        return Response(
            {"success": True, "id": room.id, "message": f"Room {room_number} ({cap}-sharing) created with {cap} beds."},
            status=status.HTTP_201_CREATED,
        )


class UnallocatedHostelStudentsView(APIView):
    permission_classes = (IsAuthenticated, IsHostelStaff)

    @extend_schema(responses={"200": serializers.DictField()}, tags=["hostel"])
    def get(self, request):
        branch_id = request.query_params.get("branch_id") or request.user.branch_id
        search = request.query_params.get("search")
        qs = StudentProfile.objects.select_related("class_ref", "section", "batch").filter(
            branch_id=branch_id, residence_status="RESIDENT", hostel_bed__isnull=True
        )
        if search:
            qs = qs.filter(Q(name__icontains=search) | Q(register_number__icontains=search))
        return Response(
            {
                "students": [
                    {
                        "id": sp.id,
                        "name": sp.name,
                        "register_number": sp.register_number,
                        "phone": sp.phone,
                        "residence_status": sp.residence_status,
                        "photo_url": sp.photo_url,
                        "class_name": sp.class_ref.name,
                        "section_name": sp.section.name,
                        "batch_name": sp.batch.name,
                    }
                    for sp in qs.order_by("name")
                ]
            }
        )


class HostelBedAllocateView(APIView):
    permission_classes = (IsAuthenticated, IsHostelStaff)

    @extend_schema(responses={"200": serializers.DictField()}, tags=["hostel"])
    def post(self, request, bed_id: str):
        student_id = (request.data or {}).get("student_id")
        if not student_id:
            return Response({"error": "student_id is required."}, status=status.HTTP_400_BAD_REQUEST)
        bed = HostelBed.objects.filter(id=bed_id).first()
        if not bed:
            return Response({"error": "Bed not found."}, status=status.HTTP_404_NOT_FOUND)
        if bed.student_id and bed.student_id != student_id:
            return Response({"error": "This bed is already occupied. Vacate it first."}, status=status.HTTP_400_BAD_REQUEST)
        if not StudentProfile.objects.filter(id=student_id).exists():
            return Response({"error": "Student not found."}, status=status.HTTP_404_NOT_FOUND)
        with transaction.atomic():
            HostelBed.objects.filter(student_id=student_id).exclude(id=bed_id).update(student=None)
            bed.student_id = student_id
            bed.save(update_fields=["student"])
            StudentProfile.objects.filter(id=student_id).update(
                residence_status="RESIDENT", is_hostelite=True, hostel_room_id=bed.room_id
            )
        log_audit(request, "HOSTEL_BED_ALLOCATED", "hostel_beds", bed_id, {"student_id": student_id, "room_id": bed.room_id})
        return Response({"success": True, "message": "Student allocated to the room successfully."})


class HostelBedVacateView(APIView):
    permission_classes = (IsAuthenticated, IsHostelStaff)

    @extend_schema(responses={"200": serializers.DictField()}, tags=["hostel"])
    def post(self, request, bed_id: str):
        bed = HostelBed.objects.filter(id=bed_id).first()
        if not bed:
            return Response({"error": "Bed not found."}, status=status.HTTP_404_NOT_FOUND)
        prev = bed.student_id
        with transaction.atomic():
            if prev:
                StudentProfile.objects.filter(id=prev).update(
                    residence_status="NON_RESIDENT", is_hostelite=False, hostel_room=None
                )
            bed.student = None
            bed.save(update_fields=["student"])
        log_audit(request, "HOSTEL_BED_VACATED", "hostel_beds", bed_id, {"previous_student_id": prev})
        return Response({"success": True, "message": "Bed vacated successfully."})
