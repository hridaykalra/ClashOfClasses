"""Provision a demo coordinator from an ephemeral deployment variable."""
import os

from django.contrib.auth import get_user_model
from django.contrib.auth.models import Permission
from django.core.management import BaseCommand, CommandError, call_command
from django.db import transaction

from timetable.models import AcademicTerm, Workspace


class Command(BaseCommand):
    help = "Seed the synthetic demo and provision its coordinator when the demo password is set."

    @transaction.atomic
    def handle(self, *args, **options):
        password = os.environ.get("CLASHOFCLASSES_DEMO_PASSWORD")
        if not password:
            return
        Workspace.objects.select_for_update().get(pk=1)
        terms = set(AcademicTerm.objects.values_list("pk", flat=True))
        if not terms:
            call_command("seed_demo")
        elif terms != {"demo-term"}:
            raise CommandError("Demo provisioning requires an empty database or the synthetic demo term.")

        users = get_user_model().objects
        account = users.filter(username="coordinator").first()
        if account:
            if not account.check_password(password):
                raise CommandError("The existing coordinator has a different password.")
        else:
            account = users.create_user(username="coordinator", password=password)
        account.user_permissions.add(Permission.objects.get(codename="coordinate_timetables"))
        self.stdout.write(self.style.SUCCESS("Demo coordinator is ready."))
