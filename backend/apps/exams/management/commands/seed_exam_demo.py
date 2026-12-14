"""Create TEST exam results for the Leaderboard: three exams, every subject of every demo class,
and a mark for every demo student. The rows go into the same tables real marks use
(Exam, ExamSubject, StudentMark), so --reset removes only exams whose names start with "Demo ".

Run seed_attendance_demo first (it creates the demo_ students). For development and staging only.
Never run it against the live database unless the college has asked for test data there.
"""

import random
from datetime import date
from decimal import Decimal

from django.core.management.base import BaseCommand, CommandError
from django.db import transaction

from apps.academics.models import StudentProfile, Subject
from apps.exams.models import Exam, ExamSubject, StudentMark

EXAMS = [
    ("Demo Unit Test 1", "Unit Test", date(2026, 7, 15), date(2026, 7, 16)),
    ("Demo Unit Test 2", "Unit Test", date(2026, 9, 20), date(2026, 9, 21)),
    ("Demo Mid Term", "Mid Term", date(2026, 11, 10), date(2026, 11, 14)),
]
ACADEMIC_YEAR = "2026-27"
MAX_MARKS = Decimal("100")
PASS_MARKS = Decimal("35")
ABSENT_CHANCE = 0.03


class Command(BaseCommand):
    help = "Create test exam results (Demo exams) for the Leaderboard. Use --reset to remove them first."

    def add_arguments(self, parser):
        parser.add_argument("--reset", action="store_true", help="Delete existing Demo exams first.")
        parser.add_argument("--seed", type=int, default=7, help="Random seed, so the marks repeat.")

    def handle(self, *args, **options):
        if options["reset"]:
            Exam.objects.filter(name__startswith="Demo ").delete()
        elif Exam.objects.filter(name__startswith="Demo ").exists():
            raise CommandError("Demo exams already exist. Run again with --reset to replace them.")

        students = list(
            StudentProfile.objects.filter(user__username__startswith="demo_").select_related("school_class")
        )
        if not students:
            raise CommandError("No demo students found. Run seed_attendance_demo first.")

        rng = random.Random(options["seed"])
        subjects_by_class = {}
        with transaction.atomic():
            for name, exam_type, start, end in EXAMS:
                exam = Exam.objects.create(
                    name=name, exam_type=exam_type, academic_year=ACADEMIC_YEAR, start_date=start, end_date=end
                )
                exam_subject_by_subject = {}
                marks = []
                for student in students:
                    class_id = student.school_class_id
                    if class_id not in subjects_by_class:
                        subjects_by_class[class_id] = list(Subject.objects.filter(school_class_id=class_id))
                    for subject in subjects_by_class[class_id]:
                        if subject.id not in exam_subject_by_subject:
                            exam_subject_by_subject[subject.id] = ExamSubject.objects.create(
                                exam=exam, subject=subject, max_marks=MAX_MARKS, passing_marks=PASS_MARKS
                            )
                        absent = rng.random() < ABSENT_CHANCE
                        marks.append(
                            StudentMark(
                                exam_subject=exam_subject_by_subject[subject.id],
                                student=student,
                                marks=None if absent else Decimal(rng.randint(20, 100)),
                                is_absent=absent,
                            )
                        )
                StudentMark.objects.bulk_create(marks, batch_size=1000)
                self.stdout.write(f"{name}: {len(marks)} marks for {len(students)} students")
