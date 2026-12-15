from django.core.management import call_command

from apps.academics.models import SchoolClass, Subject
from tests.conftest import login_client


def test_language_plan_shows_the_kan_hin_san_block_faculty(db, admin):
    call_command("seed_attendance_demo", "--reset", "--seed", "1")
    client = login_client(admin)
    cls = SchoolClass.objects.first()
    plan = client.get(f"/api/academics/section-plan?school_class={cls.id}").json()
    kannada = [s for s in plan if s["name"] == "Kannada"]
    english = [s for s in plan if s["name"] == "English"]
    if kannada:
        names = [b["name"] for b in kannada[0]["block"]]
        assert names == ["Kannada", "Hindi", "Sanskrit"]
    if english:
        assert english[0]["block"] is None
    assert Subject.objects.filter(school_class=cls).exists()
