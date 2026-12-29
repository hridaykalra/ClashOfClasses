from django.contrib.auth import get_user_model
from django.contrib.auth.models import Permission
from django.core.management.base import BaseCommand, CommandError


class Command(BaseCommand):
    help = "Grant the timetable coordinator permission to an existing user."

    def add_arguments(self, parser):
        parser.add_argument("username")

    def handle(self, username, **options):
        try:
            user = get_user_model().objects.get(username=username)
        except get_user_model().DoesNotExist as exc:
            raise CommandError("Create the user first with manage.py create_coordinator.") from exc
        user.user_permissions.add(Permission.objects.get(
            content_type__app_label="timetable", codename="coordinate_timetables",
        ))
        self.stdout.write(self.style.SUCCESS(f"Granted coordinator permission to {username}."))
