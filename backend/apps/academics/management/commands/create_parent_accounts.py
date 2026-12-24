from django.core.management.base import BaseCommand
from django.db import transaction

from apps.academics.models import StudentProfile
from apps.academics.parents import ensure_parent_account, login_number


class Command(BaseCommand):
    help = "Give every student's parent a login (their mobile number, password 123456) and link it. Dry run unless --apply."

    def add_arguments(self, parser):
        parser.add_argument("--apply", action="store_true")

    def handle(self, *args, **opts):
        todo, skipped, numbers = 0, [], set()
        for sp in StudentProfile.objects.select_related("parent_user", "user").all():
            n = login_number(sp.parent_phone)
            if not n:
                skipped.append(f"{sp.register_number or sp.id} {sp.user.full_name}: parent phone '{sp.parent_phone}'")
                continue
            if sp.parent_user_id is None:
                todo += 1
            numbers.add(n)
        self.stdout.write(f"{todo} students to link, {len(numbers)} distinct parent numbers, {len(skipped)} skipped (no valid mobile number).")
        for line in skipped[:20]:
            self.stdout.write("  skipped: " + line)
        if not opts["apply"]:
            self.stdout.write("Dry run. Run again with --apply to create the accounts.")
            return
        with transaction.atomic():
            linked = sum(1 for sp in StudentProfile.objects.all() if sp.parent_user_id is None and ensure_parent_account(sp))
        self.stdout.write(f"Linked {linked} students.")
