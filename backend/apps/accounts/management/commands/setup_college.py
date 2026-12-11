from django.core.management.base import BaseCommand, CommandError
from django.db import transaction

from apps.accounts.models import Role, User


class Command(BaseCommand):
    """Create the first admin. Run once after migrate."""

    help = "Create or update the admin account for a new college database."

    def add_arguments(self, parser):
        parser.add_argument("--username", required=True)
        parser.add_argument("--password", required=True)
        parser.add_argument("--name", default="College Admin")

    @transaction.atomic
    def handle(self, *args, **options):
        if len(options["password"]) < 10:
            raise CommandError("Use a password of at least 10 characters.")
        first, _, last = options["name"].partition(" ")
        user, created = User.objects.get_or_create(
            username=options["username"],
            defaults={"role": Role.ADMIN, "first_name": first, "last_name": last, "is_staff": True},
        )
        user.role = Role.ADMIN
        user.is_staff = True
        user.set_password(options["password"])
        user.save()
        verb = "Created" if created else "Updated"
        self.stdout.write(self.style.SUCCESS(f"{verb} admin '{user.username}'."))
