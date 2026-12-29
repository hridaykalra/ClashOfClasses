from getpass import getpass

from django.contrib.auth import get_user_model, password_validation
from django.contrib.auth.models import Permission
from django.core.exceptions import ValidationError
from django.core.management.base import BaseCommand, CommandError
from django.db import transaction


class Command(BaseCommand):
    help = "Create a regular Django user with timetable coordinator permission."

    def add_arguments(self, parser):
        parser.add_argument("username")

    @transaction.atomic
    def handle(self, username, **options):
        user_model = get_user_model()
        if user_model.objects.filter(username=username).exists():
            raise CommandError("That user already exists. Use grant_coordinator.")
        user = user_model(username=username)
        password = getpass("Password: ")
        if password != getpass("Password again: "):
            raise CommandError("The passwords differ.")
        try:
            user.full_clean(exclude=["password"])
            password_validation.validate_password(password, user)
        except ValidationError as exc:
            raise CommandError("; ".join(exc.messages)) from exc
        user.set_password(password)
        user.save()
        user.user_permissions.add(Permission.objects.get(
            content_type__app_label="timetable", codename="coordinate_timetables",
        ))
        self.stdout.write(self.style.SUCCESS(f"Created coordinator {username}."))
