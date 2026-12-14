"""Saving, freezing and restoring whole-college timetable versions.

A version is a snapshot of every TimetableEntry row. The live version is the one whose rows are in
TimetableEntry; restoring a version copies its snapshot back into that table.
"""

from django.db import transaction

from .models import TimetableEntry, TimetableVersion

FIELDS = ("school_class_id", "subject_id", "teacher_id", "room_id", "day_of_week", "period_number")


def snapshot_rows():
    return [dict(zip(FIELDS, row)) for row in TimetableEntry.objects.order_by("id").values_list(*FIELDS)]


def live_version():
    return TimetableVersion.objects.filter(is_live=True).first()


def record_version(label="", grid=None):
    """Save the current timetable as the new live version. Call after the entries are written."""
    with transaction.atomic():
        TimetableVersion.objects.filter(is_live=True).update(is_live=False)
        return TimetableVersion.objects.create(label=label, is_live=True, entries=snapshot_rows(), grid=grid or {})


def restore(version):
    """Make `version` the live timetable by replacing the current entries with its snapshot."""
    with transaction.atomic():
        TimetableEntry.objects.all().delete()
        TimetableEntry.objects.bulk_create([TimetableEntry(**row) for row in version.entries])
        TimetableVersion.objects.filter(is_live=True).update(is_live=False)
        version.is_live = True
        version.save(update_fields=["is_live", "updated_at"])


def is_blocked():
    """True when the live timetable is frozen, so a new generate or a different version may not replace it."""
    live = live_version()
    return bool(live and live.is_frozen)
