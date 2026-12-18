"""Create the college (branch) and its first admin login.

    python manage.py setup_college --name "ABC College" --code ABC --city Pune \
        --username admin --password "StrongPass123" [--email a@b.com]
"""
from django.core.management.base import BaseCommand, CommandError

from apps.accounts.models import User
from apps.core.models import Branch


class Command(BaseCommand):
    help = "Create the first branch and an ADMIN account tied to it (safe to re-run)."

    def add_arguments(self, p):
        p.add_argument("--name", required=True)
        p.add_argument("--code", required=True)
        p.add_argument("--city", default="")
        p.add_argument("--address", default="")
        p.add_argument("--phone", default="")
        p.add_argument("--email", default="")
        p.add_argument("--principal", default="")
        p.add_argument("--username", required=True)
        p.add_argument("--password", required=True)

    def handle(self, *a, **o):
        if len(o["password"]) < 8:
            raise CommandError("Password must be at least 8 characters.")
        branch, _ = Branch.objects.get_or_create(
            code=o["code"],
            defaults=dict(name=o["name"], city=o["city"], address=o["address"], phone=o["phone"],
                          email=o["email"], principal_name=o["principal"]),
        )
        user = User.objects.filter(username=o["username"].lower()).first()
        if user:
            user.role, user.branch, user.is_active = "ADMIN", branch, True
            user.set_password(o["password"])
            user.save()
        else:
            User.objects.create_user(username=o["username"], password=o["password"], role="ADMIN",
                                     branch=branch, name="Administrator", email=o["email"] or None, is_active=True)
        self.stdout.write(self.style.SUCCESS(f"Branch '{branch.name}' ready; admin '{o['username']}' can log in."))
