from django.core.management import call_command
from rest_framework.test import APIClient

from apps.accounts.models import User


def test_seed_makes_one_login_per_role_and_is_repeatable(db):
    call_command("seed_demo_roles", password="Demo@12345")
    call_command("seed_demo_roles", password="Demo@12345")  # running twice makes no duplicates
    roles = dict(User.objects.filter(username__startswith="demo_").values_list("username", "role"))
    assert roles == {
        "demo_admin": "ADMIN", "demo_principal": "PRINCIPAL", "demo_hod": "HOD", "demo_faculty": "TEACHER",
        "demo_staff": "STAFF", "demo_student": "STUDENT", "demo_parent": "PARENT",
        "demo_exam": "EXAM_DEPARTMENT", "demo_warden": "WARDEN", "demo_headwarden": "HEAD_WARDEN",
        "demo_floor": "FLOOR_ATTENDER", "demo_gate": "GATE_STAFF",
    }
    for name in roles:
        c = APIClient()
        res = c.post("/api/auth/login", {"username": name, "password": "Demo@12345"}, format="json")
        assert res.status_code == 200, (name, res.content)


def test_remove_deletes_them(db):
    call_command("seed_demo_roles", password="Demo@12345")
    call_command("seed_demo_roles", remove=True)
    assert not User.objects.filter(username__startswith="demo_").exists()
