"""Add sample reported issues, one or more from every department, to see how the screen looks.

    python manage.py seed_demo_issues            # add (replaces earlier samples)
    python manage.py seed_demo_issues --clear    # remove
"""
from datetime import timedelta
from io import BytesIO

from django.conf import settings
from django.core.management.base import BaseCommand, CommandError
from django.db import connection, transaction
from django.utils import timezone
from PIL import Image, ImageDraw

from apps.academics.models import FloorIssue, IssueUpdate
from apps.common.storage import save_uploaded_media
from apps.core.models import Branch

# group, name, detail, title, category, location, description, status, hours ago, picture
SAMPLES = [
    ("STUDENT", "Ananya Rao", "I PUC - A", "Fan not working in class", "ELECTRICAL", "Room 102",
     "The ceiling fan above the last two benches has not worked since Monday. It gets very hot in the afternoon periods.", "OPEN", 2, "fan"),
    ("STUDENT", "Rohan Shetty", "II PUC - B, hostel resident", "Water leaking in the bathroom", "PLUMBING", "Boys hostel, 1st floor",
     "The tap in the common bathroom does not close fully and the floor stays wet all day.", "IN_PROGRESS", 20, "tap"),
    ("PARENT", "Suresh Kumar", "Parent of Meera S", "Bus arrives late every morning", "TRANSPORT", "Route 4",
     "The bus has reached our stop 20 minutes late this whole week, so my daughter is missing the first period.", "OPEN", 5, None),
    ("TEACHING", "Kavitha N", "Teacher, Physics Department", "Projector shows no display", "AV_EQUIPMENT", "Physics lab",
     "The projector turns on but nothing shows on the screen. I tried two laptops and another cable.", "OPEN", 26, "projector"),
    ("TEACHING", "Prakash Hegde", "HOD, Chemistry Department", "Lab chemicals running low", "SUPPLIES", "Chemistry lab",
     "Hydrochloric acid and litmus paper will run out before the practical exams. Please approve the order.", "RESOLVED", 98, None),
    ("NON_TEACHING", "Manjunath B", "Cleaning", "Cleaning supplies needed", "CLEANLINESS", "Ground floor store",
     "Floor cleaner and mops are finished. We have enough for only two more days.", "IN_PROGRESS", 49, None),
    ("NON_TEACHING", "Girish P", "Gate Staff", "CCTV camera is off", "SECURITY", "Main gate",
     "The camera facing the road has shown a black screen since last night.", "OPEN", 11, None),
    ("HOSTEL", "Lakshmi Devi", "Warden", "Broken cot in a room", "FURNITURE", "Girls hostel, Room 203",
     "One leg of the lower cot is broken. The student has moved to the next room for now.", "OPEN", 30, "cot"),
    ("EXAM", "Exam Office", "Exam Department", "Printer jams while printing papers", "AV_EQUIPMENT", "Exam office",
     "The large printer jams after every 10 to 15 pages. We need it working before the unit test.", "RESOLVED", 150, None),
]
MAROON, GOLD, GREY, BLUE = "#a3161b", "#c28535", "#64748b", "#3b82c4"


def _picture(kind: str) -> bytes:
    """A simple drawing, clearly marked as a sample."""
    img = Image.new("RGB", (800, 500), "#f4efe6")
    d = ImageDraw.Draw(img)
    if kind == "fan":
        d.rectangle((394, 0, 406, 190), fill=GREY)
        for box in ((150, 180, 390, 225), (410, 180, 650, 225), (375, 235, 425, 420)):
            d.rounded_rectangle(box, 18, fill=GOLD)
        d.ellipse((350, 155, 450, 255), fill=MAROON)
    elif kind == "tap":
        d.rounded_rectangle((200, 130, 520, 185), 20, fill=GREY)
        d.rounded_rectangle((465, 130, 520, 260), 16, fill=GREY)
        d.rectangle((320, 80, 400, 130), fill=MAROON)
        for y in (285, 335, 385):
            d.ellipse((478, y, 508, y + 38), fill=BLUE)
        d.ellipse((340, 430, 640, 475), fill="#a9cdea")
    elif kind == "projector":
        d.rectangle((180, 60, 620, 310), fill="#1e293b", outline=GREY, width=10)
        d.line((350, 145, 450, 235), fill=MAROON, width=14)
        d.line((450, 145, 350, 235), fill=MAROON, width=14)
        d.rounded_rectangle((310, 370, 490, 440), 14, fill=GREY)
        d.ellipse((430, 385, 470, 425), fill=GOLD)
    else:
        d.rounded_rectangle((130, 220, 670, 280), 12, fill=GOLD)
        d.rounded_rectangle((150, 180, 290, 220), 12, fill="white", outline=GREY, width=3)
        d.rectangle((150, 280, 175, 420), fill=GREY)
        d.line((640, 280, 715, 400), fill=MAROON, width=25)
    d.text((20, 470), "SAMPLE PICTURE", fill=GREY, font_size=18)
    out = BytesIO()
    img.save(out, "PNG")
    return out.getvalue()


class Command(BaseCommand):
    help = "Add or remove sample reported issues."

    def add_arguments(self, parser):
        parser.add_argument("--clear", action="store_true", help="Remove the sample issues instead of adding them.")
        parser.add_argument("--branch", help="Branch code. Not needed when there is only one branch.")

    def handle(self, *args, **options):
        if options["clear"]:
            removed = FloorIssue.objects.filter(is_demo=True).count()
            FloorIssue.objects.filter(is_demo=True).delete()
            self.stdout.write(self.style.SUCCESS(f"Removed {removed} sample issues."))
            return
        # A shared or live database must never get sample data by accident.
        if connection.vendor != "sqlite" and not settings.ALLOW_DEMO_SEED:
            raise CommandError("This is not the local database. Set DJANGO_ALLOW_SEED=True to add sample issues here.")
        branches = Branch.objects.filter(code=options["branch"]) if options["branch"] else Branch.objects.all()
        if branches.count() != 1:
            raise CommandError("Choose the branch with --branch CODE. Codes: " + ", ".join(Branch.objects.values_list("code", flat=True)))
        branch, now = branches.get(), timezone.now()
        with transaction.atomic():
            FloorIssue.objects.filter(is_demo=True).delete()
            for group, name, detail, title, category, location, description, state, hours, picture in SAMPLES:
                created = now - timedelta(hours=hours)
                changed = created + timedelta(hours=hours / 2)
                issue = FloorIssue.objects.create(
                    branch=branch, is_demo=True, reporter_group=group, reporter_name=name, reporter_detail=detail, title=title,
                    category=category, location=location, description=description, status=state, created_at=created,
                    resolved_at=changed if state == "RESOLVED" else None,
                    photo_url=save_uploaded_media("issue_photos", "sample.png", _picture(picture)) if picture else None,
                )
                IssueUpdate.objects.create(issue=issue, actor_name=name, action="REPORTED", created_at=created)
                if state != "OPEN":
                    IssueUpdate.objects.create(issue=issue, actor_name="Administrator", action=state, created_at=changed)
        self.stdout.write(self.style.SUCCESS(f"Added {len(SAMPLES)} sample issues to {branch.name}."))
