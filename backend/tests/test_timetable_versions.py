from django.core.management import call_command

from apps.timetable.models import TimetableEntry, TimetableVersion
from apps.timetable.versions import record_version
from tests.conftest import login_client


def _post(client, url, data=None):
    return client.post(url, data or {}, format="json", HTTP_X_CSRFTOKEN=client.csrf_token)


def test_generate_saves_a_timestamped_version(db, admin):
    call_command("seed_attendance_demo", "--reset", "--seed", "1")
    client = login_client(admin)
    assert _post(client, "/api/timetable/generate").status_code == 202
    live = TimetableVersion.objects.get(is_live=True)
    assert live.label.startswith("Generated ")
    assert len(live.entries) == TimetableEntry.objects.count() > 0


def test_frozen_timetable_blocks_generate_and_switching(db, admin):
    call_command("seed_attendance_demo", "--reset", "--seed", "1")
    client = login_client(admin)
    _post(client, "/api/timetable/generate")
    live = TimetableVersion.objects.get(is_live=True)
    other = TimetableVersion.objects.create(label="Older copy", entries=live.entries)
    assert _post(client, f"/api/timetable/versions/{live.id}/freeze").json()["is_frozen"] is True

    assert _post(client, "/api/timetable/generate").status_code == 409
    assert _post(client, f"/api/timetable/versions/{other.id}/activate").status_code == 409
    assert _post(client, f"/api/timetable/versions/{live.id}/unfreeze").json()["is_frozen"] is False
    assert _post(client, f"/api/timetable/versions/{other.id}/activate").status_code == 200


def test_take_it_force_restores_an_old_version(db, admin):
    call_command("seed_attendance_demo", "--reset", "--seed", "1")
    client = login_client(admin)
    _post(client, "/api/timetable/generate")
    old = TimetableVersion.objects.get(is_live=True)
    old_count = TimetableEntry.objects.count()

    TimetableEntry.objects.all().delete()
    newer = record_version("Newer, empty")
    assert TimetableEntry.objects.count() == 0

    response = _post(client, f"/api/timetable/versions/{old.id}/activate")
    assert response.status_code == 200
    assert TimetableEntry.objects.count() == old_count
    assert TimetableVersion.objects.get(is_live=True).id == old.id
    assert TimetableVersion.objects.get(pk=newer.id).is_live is False


def test_version_entries_are_returned_with_names(db, admin):
    call_command("seed_attendance_demo", "--reset", "--seed", "1")
    client = login_client(admin)
    _post(client, "/api/timetable/generate")
    live = TimetableVersion.objects.get(is_live=True)
    rows = client.get(f"/api/timetable/versions/{live.id}/entries").json()
    assert len(rows) == len(live.entries)
    assert all(r["subject_name"] for r in rows)
