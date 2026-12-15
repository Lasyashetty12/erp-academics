from django.core.management import call_command

from apps.academics.models import SchoolClass
from apps.timetable.models import SectionTimetable
from tests.conftest import login_client


def _post(client, url, data):
    return client.post(url, data, format="json", HTTP_X_CSRFTOKEN=client.csrf_token)


def test_save_section_timetable_is_listed_for_that_section(db, admin):
    call_command("seed_attendance_demo", "--reset", "--seed", "1")
    client = login_client(admin)
    cls = SchoolClass.objects.first()
    cells = {"Mon|1|P1": {"text": "Physics · Ravi S", "teacher": 1}}
    response = _post(client, "/api/timetable/sections", {"school_class": cls.id, "cells": cells, "label": "11th PCMB - FTB"})
    assert response.status_code == 201
    listed = client.get(f"/api/timetable/sections?school_class={cls.id}").json()
    assert listed[0]["label"] == "11th PCMB - FTB"
    assert listed[0]["cells"] == cells
    assert SectionTimetable.objects.filter(school_class=cls).count() == 1


def test_save_rejects_unknown_class_and_bad_cells(db, admin):
    client = login_client(admin)
    assert _post(client, "/api/timetable/sections", {"school_class": 999999, "cells": {}}).status_code == 400
    cls = SchoolClass.objects.create(name="X", code="X1", academic_year="2026-27")
    assert _post(client, "/api/timetable/sections", {"school_class": cls.id, "cells": []}).status_code == 400
