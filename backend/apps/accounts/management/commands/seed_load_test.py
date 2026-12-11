from django.core.management.base import BaseCommand, CommandError
from django.db import transaction

from apps.academics.models import Room, SchoolClass, StudentProfile, Subject, TeacherProfile
from apps.accounts.models import Role, User
from apps.timetable.models import PeriodSlot


class Command(BaseCommand):
    """Create one class of N students with a teacher, six subjects, rooms and periods, then build the timetable.

    Students log in as stu1 .. stuN with the shared password. Use this only on a test database.
    """

    help = "Seed a load-test class (students, teacher, subjects, rooms, periods, timetable)."

    def add_arguments(self, parser):
        parser.add_argument("--students", type=int, default=300)
        parser.add_argument("--password", required=True)

    @transaction.atomic
    def handle(self, *args, **options):
        count = options["students"]
        if len(options["password"]) < 10:
            raise CommandError("Use a password of at least 10 characters.")

        school_class, _ = SchoolClass.objects.get_or_create(
            code="LOAD-11", defaults={"name": "Load Test Class", "academic_year": "2026-27"}
        )
        user, _ = User.objects.get_or_create(username="loadteacher", defaults={"role": Role.TEACHER})
        user.role = Role.TEACHER
        user.set_password(options["password"])
        user.save()
        teacher, _ = TeacherProfile.objects.get_or_create(user=user, defaults={"employee_code": "LOAD-T1"})

        for code in ("MAT", "PHY", "CHE", "ENG", "KAN", "BIO"):
            Subject.objects.get_or_create(
                school_class=school_class, code=code, defaults={"name": code, "teacher": teacher}
            )

        for n in range(1, 7):
            PeriodSlot.objects.get_or_create(number=n, defaults={"start_time": f"{7 + n}:00", "end_time": f"{7 + n}:45"})
        for i in range(1, 6):
            Room.objects.get_or_create(name=f"LOAD-R{i}", defaults={"capacity": 60})

        for n in range(1, count + 1):
            student_user, created = User.objects.get_or_create(
                username=f"stu{n}", defaults={"role": Role.STUDENT, "first_name": f"Student{n}"}
            )
            if created:
                student_user.set_password(options["password"])
                student_user.save()
            StudentProfile.objects.get_or_create(
                user=student_user, defaults={"school_class": school_class, "roll_number": n}
            )

        from apps.workers.tasks import generate_timetable_task

        result = generate_timetable_task.delay(school_class.id).get()
        self.stdout.write(self.style.SUCCESS(f"Seeded {count} students. Timetable: {result}"))
