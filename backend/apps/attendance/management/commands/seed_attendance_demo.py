"""Create TEST data for the Attendance screens: standards, sections, students, staff and 30 days
of daily attendance. For development and staging only. It never runs by itself.

Every seeded user has a username starting with "demo_", so --reset removes exactly that data.
"""

import random
from datetime import timedelta

from django.contrib.auth.hashers import make_password
from django.core.management.base import BaseCommand, CommandError
from django.db import transaction
from django.utils import timezone

from apps.academics.models import Room, SchoolClass, StaffType, StudentProfile, Subject, TeacherProfile
from apps.timetable.models import PeriodSlot
from apps.accounts.models import Role, User
from apps.attendance.models import DailyStaffAttendance, DailyStatus, DailyStudentAttendance

# standard, stream, section, students per section
SECTIONS = [
    ("11", "PCMB", "FTB", 30), ("11", "PCMB", "GTB", 30), ("11", "PCMC", "FTC", 30), ("11", "PCMC", "GTC", 30),
    ("12", "PCMB", "FTB", 30), ("12", "PCMB", "GTB", 30), ("12", "PCMC", "FTC", 30), ("12", "PCMC", "GTC", 30),
    ("LT", "PCMB", "LTB", 30), ("LT", "PCMC", "LTC", 30), ("LT", "PCMC", "LTJ", 30),
]
# Subject name -> code. Science streams take Biology (PCMB) or Computer Science (PCMC).
STREAM_CORE = {
    "PCMB": ["Physics", "Chemistry", "Mathematics", "Biology"],
    "PCMC": ["Physics", "Chemistry", "Mathematics", "Computer Science"],
}
CODES = {"Physics": "PHY", "Chemistry": "CHE", "Mathematics": "MAT", "Biology": "BIO", "Computer Science": "CS",
         "English": "ENG", "Kannada": "KAN", "Hindi": "HIN", "Sanskrit": "SAN"}
LANGUAGE_ROTATION = ["Kannada", "Hindi", "Sanskrit"]  # one second language per section, in turn
CORE_WEEKLY = 6  # one period a day over six working days
LANGUAGE_WEEKLY = 3  # three periods a week
TEACHING_DEPTS = ["Physics", "Chemistry", "Mathematics", "Biology", "Computer Science", "English", "Kannada", "Hindi", "Sanskrit"]
FIRST = ["Asha", "Ravi", "Meghana", "Sahana", "Ananya", "Shreyas", "Tejaswini", "Vinay", "Divya", "Bhavana", "Namratha", "Shreya"]
LAST = ["Rao", "Kumar", "Gowda", "Naik", "Patil", "Shetty", "Hegde", "Sharma", "K", "S", "G", "H"]
DAYS = 30
# Seven teaching periods. The gaps between them are the tea break (10:10-10:20) and lunch (12:00-12:50).
PERIOD_TIMES = [("08:30", "09:20"), ("09:20", "10:10"), ("10:20", "11:10"), ("11:10", "12:00"),
                ("12:50", "13:40"), ("13:40", "14:30"), ("14:30", "15:20")]


class Command(BaseCommand):
    help = "Create test data for the Attendance screens (demo_ usernames). Use --reset to remove it first."

    def add_arguments(self, parser):
        parser.add_argument("--reset", action="store_true", help="Delete existing demo_ data first.")
        parser.add_argument("--seed", type=int, default=7, help="Random seed, so the numbers repeat.")

    def handle(self, *args, **options):
        rng = random.Random(options["seed"])
        with transaction.atomic():
            if options["reset"]:
                User.objects.filter(username__startswith="demo_").delete()
                SchoolClass.objects.filter(code__startswith="DEMO-").delete()
            elif User.objects.filter(username__startswith="demo_").exists():
                raise CommandError("Demo data already exists. Run again with --reset to replace it.")

            for number, (start, end) in enumerate(PERIOD_TIMES, start=1):
                PeriodSlot.objects.update_or_create(number=number, defaults={"start_time": start, "end_time": end})
            for n in range(1, 13):
                Room.objects.get_or_create(name=f"Room {100 + n}", defaults={"capacity": 60})

            # Hash the shared demo password once; hashing it per user makes the seed very slow.
            demo_password = make_password("demo-only-password")
            classes = []
            for std, stream, section, count in SECTIONS:
                label = f"{std} {stream} {section}".strip()
                classes.append(
                    (
                        SchoolClass.objects.create(
                            name=label,
                            code=f"DEMO-{label.replace(' ', '-')}",
                            academic_year="2026-27",
                            standard=std,
                            stream=stream,
                            section=section,
                        ),
                        count,
                    )
                )

            students = []
            for school_class, count in classes:
                for roll in range(1, count + 1):
                    user = User.objects.create(
                        username=f"demo_s_{school_class.code}_{roll}".lower(),
                        password=demo_password,
                        role=Role.STUDENT,
                        first_name=rng.choice(FIRST),
                        last_name=rng.choice(LAST),
                    )
                    students.append(StudentProfile.objects.create(user=user, school_class=school_class, roll_number=roll))

            staff = []
            for n in range(1, 56):
                teaching = n <= 40
                dept = TEACHING_DEPTS[(n - 1) % len(TEACHING_DEPTS)] if teaching else "Administration"
                user = User.objects.create(
                    username=f"demo_t_{n:03d}",
                    password=demo_password,
                    role=Role.TEACHER,
                    first_name=rng.choice(FIRST),
                    last_name=rng.choice(LAST),
                )
                staff.append(
                    TeacherProfile.objects.create(
                        user=user,
                        employee_code=f"DEMO-T{n:03d}",
                        staff_type=StaffType.TEACHING if teaching else StaffType.NON_TEACHING,
                        department=dept,
                    )
                )

            faculty_by_dept = {}
            for t in staff:
                faculty_by_dept.setdefault(t.department, []).append(t)
            subject_rows = []
            for n, (school_class, _count) in enumerate(classes):
                stream = school_class.stream
                names = STREAM_CORE.get(stream, STREAM_CORE["PCMB"]) + ["English", LANGUAGE_ROTATION[n % 3]]
                for name in names:
                    is_language = name in ("English", "Kannada", "Hindi", "Sanskrit")
                    pool = faculty_by_dept.get(name, [])  # track 1 and track 2 teachers come from the same department
                    subject_rows.append(
                        Subject(
                            school_class=school_class,
                            name=name,
                            code=CODES[name],
                            weekly_periods=LANGUAGE_WEEKLY if is_language else CORE_WEEKLY,
                            teacher=pool[0] if pool else None,
                            teacher2=pool[1] if len(pool) > 1 else None,
                        )
                    )
            Subject.objects.bulk_create(subject_rows)

            today = timezone.localdate()
            student_rows, staff_rows = [], []
            for back in range(DAYS):
                day = today - timedelta(days=back)
                if day.weekday() == 6:  # Sunday is a holiday for everyone
                    student_rows += [DailyStudentAttendance(student=s, date=day, status=DailyStatus.HOLIDAY) for s in students]
                    staff_rows += [DailyStaffAttendance(teacher=t, date=day, status=DailyStatus.HOLIDAY) for t in staff]
                    continue
                student_rows += [DailyStudentAttendance(student=s, date=day, status=self._pick(rng, 0.90, 0.06)) for s in students]
                staff_rows += [DailyStaffAttendance(teacher=t, date=day, status=self._pick(rng, 0.95, 0.02)) for t in staff]
            DailyStudentAttendance.objects.bulk_create(student_rows, batch_size=1000)
            DailyStaffAttendance.objects.bulk_create(staff_rows, batch_size=1000)

        self.stdout.write(
            self.style.SUCCESS(
                f"Created {len(classes)} sections, {len(subject_rows)} subjects, {len(students)} students, {len(staff)} staff, "
                f"{len(PERIOD_TIMES)} periods, 12 rooms, "
                f"{len(student_rows)} student and {len(staff_rows)} staff attendance rows for {DAYS} days."
            )
        )

    @staticmethod
    def _pick(rng, present_p, absent_p):
        x = rng.random()
        if x < present_p:
            return DailyStatus.PRESENT
        if x < present_p + absent_p:
            return DailyStatus.ABSENT
        return DailyStatus.LEAVE
