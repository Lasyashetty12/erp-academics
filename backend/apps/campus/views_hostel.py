"""Hostel room allotment for the Hostel "Records" tab (/api/hostel/*).

The screen thinks in hostels > blocks > rooms > beds. Here a hostel campus from the Blueprint is both the
hostel and its only block, so the rooms and beds it shows are the same ones the Blueprint and the room
shuffle use.
"""

from django.db import transaction
from django.db.models import Q
from rest_framework import status
from rest_framework.response import Response
from rest_framework.views import APIView

from apps.academics.models import StudentProfile
from apps.accounts.models import Role
from apps.common.permissions import roles

from .common import IsStaff, error
from .hostel import free_bed_for, bed_problem
from .models import Campus, HostelBed, HostelRoom

CanAllot = roles(Role.ADMIN, Role.PRINCIPAL, Role.WARDEN, Role.HEAD_WARDEN)
# Only a warden puts a student in a room: a hostel request waits for the warden's approval.
CanApprove = roles(Role.WARDEN, Role.HEAD_WARDEN)


def _student_row(sp):
    sc = sp.school_class
    return {
        "student_name": sp.user.full_name,
        "register_number": sp.register_number,
        "photo_url": sp.photo_url or None,
        "student_phone": sp.parent_phone or None,
        "class_name": sc.name,
        "section_name": sc.section or sc.name,
        "batch_name": sp.batch.name if sp.batch else None,
    }


class HierarchyView(APIView):
    permission_classes = [IsStaff]

    def get(self, request):
        hostels = list(Campus.objects.filter(kind=Campus.Kind.HOSTEL).order_by("name"))
        rooms = list(HostelRoom.objects.filter(campus__kind=Campus.Kind.HOSTEL).select_related("campus").order_by("floor", "name"))
        beds = HostelBed.objects.filter(room__in=rooms).select_related(
            "room", "student__user", "student__school_class", "student__batch"
        ).order_by("room_id", "position")
        out_beds = []
        for b in beds:
            row = {
                "id": str(b.id), "room_id": str(b.room_id), "bed_number": f"Bed {b.position + 1}",
                "student_id": str(b.student_id) if b.student_id else None,
                "room_number": b.room.name, "floor": b.room.floor, "block_id": str(b.room.campus_id),
                "student_name": None, "register_number": None, "photo_url": None, "student_phone": None,
                "class_name": None, "section_name": None, "batch_name": None,
            }
            if b.student_id:
                row.update(_student_row(b.student))
            out_beds.append(row)
        return Response({
            "hostels": [{"id": str(h.id), "branch_id": "branch-default", "name": h.name, "type": h.hostel_type} for h in hostels],
            "blocks": [{"id": str(h.id), "hostel_id": str(h.id), "name": h.name} for h in hostels],
            "rooms": [
                {"id": str(r.id), "block_id": str(r.campus_id), "room_number": r.name, "floor": r.floor, "capacity": r.beds,
                 "block_name": r.campus.name, "hostel_id": str(r.campus_id)}
                for r in rooms
            ],
            "beds": out_beds,
        })


class RoomCreateView(APIView):
    permission_classes = [CanAllot]

    def post(self, request):
        data = request.data or {}
        block_id, number, floor = str(data.get("block_id") or ""), str(data.get("room_number") or "").strip(), data.get("floor")
        try:
            cap = int(data.get("capacity") or 0)
            floor = int(floor)
        except (TypeError, ValueError):
            return error("block_id, room_number and floor are required.")
        if not block_id.isdigit() or not number:
            return error("block_id, room_number and floor are required.")
        if cap not in (1, 2, 3, 4):
            return error("capacity must be 1, 2, 3 or 4 sharing.")
        campus = Campus.objects.filter(pk=int(block_id), kind=Campus.Kind.HOSTEL).first()
        if campus is None:
            return error("Hostel block not found.", status.HTTP_404_NOT_FOUND)
        if not 0 <= floor < max(campus.floors, 1):
            return error(f"{campus.name} has floors 0 to {max(campus.floors, 1) - 1} in the Blueprint.")
        if HostelRoom.objects.filter(campus=campus, name__iexact=number).exists():
            return error(f"{campus.name} already has a room {number}.")
        with transaction.atomic():
            room = HostelRoom.objects.create(campus=campus, name=number, floor=floor, beds=cap)
            HostelBed.objects.bulk_create([HostelBed(room=room, position=p) for p in range(cap)])
        return Response(
            {"success": True, "id": str(room.id), "message": f"Room {number} ({cap}-sharing) created with {cap} beds."},
            status=status.HTTP_201_CREATED,
        )


class UnallocatedView(APIView):
    permission_classes = [CanAllot]

    def get(self, request):
        search = (request.query_params.get("search") or "").strip()
        qs = StudentProfile.objects.select_related("user", "school_class", "batch").filter(
            residence_status="RESIDENT", hostel_bed__isnull=True, user__is_active=True
        )
        if search:
            qs = qs.filter(Q(user__first_name__icontains=search) | Q(user__last_name__icontains=search) | Q(register_number__icontains=search))
        return Response({"students": [
            {"id": str(sp.id), "name": sp.user.full_name, "register_number": sp.register_number, "phone": sp.parent_phone,
             "residence_status": sp.residence_status, "photo_url": sp.photo_url or None, "class_name": sp.school_class.name,
             "section_name": sp.school_class.section or sp.school_class.name, "batch_name": sp.batch.name if sp.batch else None}
            for sp in qs.order_by("user__first_name", "user__last_name")[:200]
        ]})


class BedAllocateView(APIView):
    permission_classes = [CanApprove]

    def post(self, request, pk):
        sid = str((request.data or {}).get("student_id") or "")
        if not sid.isdigit():
            return error("student_id is required.")
        with transaction.atomic():
            bed = HostelBed.objects.select_for_update().select_related("room__campus").filter(pk=pk).first()
            if bed is None:
                return error("Bed not found.", status.HTTP_404_NOT_FOUND)
            if bed.student_id and bed.student_id != int(sid):
                return error("This bed is already occupied. Vacate it first.")
            sp = StudentProfile.objects.filter(pk=int(sid)).first()
            if sp is None:
                return error("Student not found.", status.HTTP_404_NOT_FOUND)
            want = {"MALE": "BOYS", "FEMALE": "GIRLS"}.get((sp.gender or "").strip().upper())
            if want and bed.room.campus.hostel_type and bed.room.campus.hostel_type != want:
                return error(f"{bed.room.campus.name} is a {bed.room.campus.hostel_type.lower()} hostel.")
            HostelBed.objects.filter(student_id=sp.id).exclude(pk=bed.pk).update(student=None)
            # update() skips the signal that would otherwise pick a bed by itself
            StudentProfile.objects.filter(pk=sp.pk).update(residence_status="RESIDENT")
            HostelBed.objects.filter(pk=bed.pk).update(student_id=sp.id)
        return Response({"success": True, "message": "Student allocated to the room successfully."})


class BedVacateView(APIView):
    permission_classes = [CanAllot]

    def post(self, request, pk):
        with transaction.atomic():
            bed = HostelBed.objects.select_for_update().filter(pk=pk).first()
            if bed is None:
                return error("Bed not found.", status.HTTP_404_NOT_FOUND)
            if bed.student_id:
                # the student leaves the hostel; set them as a resident again in Students to give a new bed
                StudentProfile.objects.filter(pk=bed.student_id).update(residence_status="NON_RESIDENT")
            HostelBed.objects.filter(pk=bed.pk).update(student=None)
        return Response({"success": True, "message": "Bed vacated successfully."})


class RequestApproveView(APIView):
    """The warden approves a hostel request: the student gets the chosen bed, or the first free one in a matching hostel."""

    permission_classes = [CanApprove]

    def post(self, request, pk):
        bed_id = str((request.data or {}).get("bed_id") or "")
        with transaction.atomic():
            sp = StudentProfile.objects.select_for_update().select_related("user", "school_class").filter(pk=pk).first()
            if sp is None:
                return error("Student not found.", status.HTTP_404_NOT_FOUND)
            if sp.residence_status != "RESIDENT" or not sp.user.is_active:
                return error("This student has no hostel request.")
            if HostelBed.objects.filter(student=sp).exists():
                return error("This student already has a bed.")
            if bed_id:
                if not bed_id.isdigit():
                    return error("bed_id must be a number.")
                bed = HostelBed.objects.select_for_update().select_related("room__campus").filter(pk=int(bed_id)).first()
                if bed is None:
                    return error("Bed not found.", status.HTTP_404_NOT_FOUND)
                problem = bed_problem(sp, bed)
                if problem:
                    return error(problem)
            else:
                bed = free_bed_for(sp)
                if bed is None:
                    return error("No free bed in a matching hostel. Add rooms in Blueprint, or choose a bed.")
            HostelBed.objects.filter(pk=bed.pk).update(student_id=sp.id)
        where = f"{bed.room.campus.name}, Room {bed.room.name}, Bed {bed.position + 1}"
        return Response({"success": True, "message": f"Approved. {sp.user.full_name} is in {where}.", "bed": where})


class RequestRejectView(APIView):
    """The warden turns a hostel request down: the student is no longer marked as staying in the hostel."""

    permission_classes = [CanApprove]

    def post(self, request, pk):
        sp = StudentProfile.objects.select_related("user").filter(pk=pk).first()
        if sp is None:
            return error("Student not found.", status.HTTP_404_NOT_FOUND)
        if sp.residence_status != "RESIDENT" or HostelBed.objects.filter(student=sp).exists():
            return error("This student has no waiting hostel request.")
        StudentProfile.objects.filter(pk=sp.pk).update(residence_status="NON_RESIDENT")
        return Response({"success": True, "message": f"Request of {sp.user.full_name} rejected."})
