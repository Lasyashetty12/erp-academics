from django.core.management.base import BaseCommand, CommandError
from django.db import transaction

from apps.academics.models import Department, SchoolClass, StaffType, StudentProfile, TeacherProfile
from apps.accounts.models import Role, User

# One demo login per role: username, role, shown name.
DEMO_USERS = [
    ("demo_admin", Role.ADMIN, "Demo Administrator"),
    ("demo_principal", Role.PRINCIPAL, "Demo Principal"),
    ("demo_hod", Role.HOD, "Demo HOD"),
    ("demo_faculty", Role.TEACHER, "Demo Faculty"),
    ("demo_staff", Role.STAFF, "Demo Office Staff"),
    ("demo_student", Role.STUDENT, "Demo Student"),
    ("demo_parent", Role.PARENT, "Demo Parent"),
    ("demo_exam", Role.EXAM_DEPARTMENT, "Demo Exam Office"),
    ("demo_warden", Role.WARDEN, "Demo Warden"),
    ("demo_headwarden", Role.HEAD_WARDEN, "Demo Head Warden"),
    ("demo_floor", Role.FLOOR_ATTENDER, "Demo Floor Attender"),
    ("demo_gate", Role.GATE_STAFF, "Demo Gate Security"),
]


class Command(BaseCommand):
    """Create (or remove) one demo login per role for the one-click demo buttons on the login page.

    Anyone who can open the site can use these logins, so run this only on a demo database,
    never on one that holds real students.
    """

    help = "Create one demo login per role (demo_admin, demo_principal, demo_hod, demo_faculty, demo_staff, demo_student, demo_parent, demo_exam, demo_warden, demo_headwarden, demo_floor, demo_gate)."

    def add_arguments(self, parser):
        parser.add_argument("--password", help="Shared password for every demo login (at least 8 characters).")
        parser.add_argument("--remove", action="store_true", help="Delete the demo logins and the data made for them.")

    @transaction.atomic
    def handle(self, *args, **options):
        if options["remove"]:
            removed = User.objects.filter(username__in=[u[0] for u in DEMO_USERS]).delete()[0]
            SchoolClass.objects.filter(code="DEMO-11", students__isnull=True).delete()
            self.stdout.write(self.style.SUCCESS(f"Removed {removed} rows of demo data."))
            return
        password = options.get("password") or ""
        if len(password) < 8:
            raise CommandError("Give --password with at least 8 characters.")

        for username, role, full_name in DEMO_USERS:
            first, _, last = full_name.partition(" ")
            user, _ = User.objects.get_or_create(username=username, defaults={"role": role})
            user.role, user.first_name, user.last_name, user.is_active = role, first, last, True
            user.set_password(password)
            user.save()

            if role in (Role.TEACHER, Role.HOD):
                # Their own department, so the college's real departments and their heads are never touched.
                dept, _ = Department.objects.get_or_create(code="DEMO", defaults={"name": "Demo Department"})
                profile, _ = TeacherProfile.objects.get_or_create(
                    user=user, defaults={"employee_code": f"DEMO-{username[5:].upper()}"}
                )
                profile.department = dept.name
                profile.designation = "Head of Department" if role == Role.HOD else "Faculty"
                profile.save()
                if role == Role.HOD:
                    dept.hod = profile
                    dept.save()
            elif role == Role.STAFF:
                profile, _ = TeacherProfile.objects.get_or_create(user=user, defaults={"employee_code": "DEMO-STAFF"})
                profile.staff_type = StaffType.NON_TEACHING
                profile.designation = "Office Staff"
                profile.staff_category = "Office"
                profile.save()
            elif role == Role.STUDENT and not StudentProfile.objects.filter(user=user).exists():
                section, _ = SchoolClass.objects.get_or_create(
                    code="DEMO-11", defaults={"name": "Demo Class", "academic_year": "2026-27"}
                )
                last_roll = section.students.order_by("-roll_number").values_list("roll_number", flat=True).first() or 0
                StudentProfile.objects.create(user=user, school_class=section, roll_number=last_roll + 1)
        self.stdout.write(self.style.SUCCESS(f"Demo logins ready: {', '.join(u[0] for u in DEMO_USERS)}"))
