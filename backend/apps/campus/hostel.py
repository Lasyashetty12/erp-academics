"""Hostel beds follow the student records: a resident student gets the first free bed of a hostel for their
gender, and a student who leaves the hostel (or is deactivated) frees their bed. No HTTP here."""

from django.db import transaction

from apps.academics.models import StudentProfile

from .models import Campus, HostelBed

GENDER_HOSTEL = {"MALE": Campus.HostelType.BOYS, "FEMALE": Campus.HostelType.GIRLS}


def wants_bed(sp: StudentProfile) -> bool:
    return sp.residence_status == "RESIDENT" and sp.user.is_active


def hostel_type_for(sp: StudentProfile):
    return GENDER_HOSTEL.get((sp.gender or "").strip().upper())


def free_bed_for(sp: StudentProfile):
    beds = HostelBed.objects.filter(student__isnull=True, room__campus__kind=Campus.Kind.HOSTEL)
    kind = hostel_type_for(sp)
    if kind:
        beds = beds.filter(room__campus__hostel_type=kind)
    return beds.select_related("room").order_by("room__campus__name", "room__floor", "room__id", "position").first()


def place(sp: StudentProfile) -> None:
    """Free the bed of a student who no longer stays in the hostel (or was deactivated).

    A resident without a bed is a hostel request: the warden approves it (``approve_request``), and only then
    is a bed given. Nothing here ever seats a student by itself."""
    if wants_bed(sp):
        return
    bed = HostelBed.objects.filter(student=sp).first()
    if bed is not None:
        bed.student = None
        bed.save(update_fields=["student"])


def bed_problem(sp: StudentProfile, bed: HostelBed):
    """Why this student cannot take this bed, or None."""
    if bed.student_id and bed.student_id != sp.id:
        return "This bed is already occupied."
    kind = hostel_type_for(sp)
    if kind and bed.room.campus.hostel_type and bed.room.campus.hostel_type != kind:
        return f"{bed.room.campus.name} is a {bed.room.campus.hostel_type.lower()} hostel."
    return None


def bed_name(beds_in_room: int, position: int) -> str:
    """The same names the Hostel screen uses."""
    if beds_in_room == 1:
        return "Single Cot"
    return "Bunk Lower Bed" if position % 2 == 0 else "Bunk Upper Bed"
