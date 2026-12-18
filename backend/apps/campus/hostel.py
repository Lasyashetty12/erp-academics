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
    """Give a bed to a resident without one, or free the bed of someone who no longer stays."""
    bed = HostelBed.objects.filter(student=sp).first()
    if wants_bed(sp):
        if bed is None:
            free = free_bed_for(sp)
            if free is not None:
                free.student = sp
                free.save(update_fields=["student"])
    elif bed is not None:
        bed.student = None
        bed.save(update_fields=["student"])


def place_everyone() -> None:
    """After hostel rooms change: seat every resident who has no bed yet."""
    with transaction.atomic():
        waiting = (
            StudentProfile.objects.select_related("user")
            .filter(residence_status="RESIDENT", user__is_active=True, hostel_bed__isnull=True)
            .order_by("school_class__code", "roll_number")
        )
        for sp in waiting:
            place(sp)


def bed_name(beds_in_room: int, position: int) -> str:
    """The same names the Hostel screen uses."""
    if beds_in_room == 1:
        return "Single Cot"
    return "Bunk Lower Bed" if position % 2 == 0 else "Bunk Upper Bed"
