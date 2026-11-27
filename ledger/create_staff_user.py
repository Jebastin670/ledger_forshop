"""
Create a helper (staff) login:   python manage.py create_staff_user ravi
Staff can add bills and payments and look up customers. They cannot see totals,
reports, expenses, exports or the admin site. (The owner is a superuser.)
"""
from getpass import getpass

from django.contrib.auth import get_user_model
from django.contrib.auth.password_validation import validate_password
from django.core.exceptions import ValidationError
from django.core.management.base import BaseCommand, CommandError


class Command(BaseCommand):
    help = "Create a staff (helper) login with no admin access."

    def add_arguments(self, parser):
        parser.add_argument("username")

    def handle(self, *args, **options):
        User = get_user_model()
        username = options["username"]
        if User.objects.filter(username=username).exists():
            raise CommandError(f"User '{username}' already exists.")
        password = getpass("Password: ")
        if password != getpass("Password (again): "):
            raise CommandError("Passwords did not match.")
        try:
            validate_password(password)
        except ValidationError as e:
            raise CommandError(" ".join(e.messages))
        User.objects.create_user(username=username, password=password,
                                 is_staff=False, is_superuser=False)
        self.stdout.write(self.style.SUCCESS(f"Staff user '{username}' created."))