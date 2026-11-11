"""Grant or revoke the admin role.

There is no HTTP path to becoming an admin, and there should not be: the first
one has to come from someone with shell access to the database. Every later one
is this command, run by a person who already has that access.

Promotion is a one-field write, so it takes an email and nothing else. It prints
what changed so the action leaves a record in the terminal it was run from.
"""

from typing import Any

from django.core.management.base import BaseCommand, CommandError, CommandParser

from apps.users.enums import Role
from apps.users.models import User


class Command(BaseCommand):
    help = "Grant or revoke the admin role for an account"

    def add_arguments(self, parser: CommandParser) -> None:
        parser.add_argument("email", help="The account to change")
        parser.add_argument(
            "--revoke",
            action="store_true",
            help="Remove the admin role instead of granting it",
        )

    def handle(self, *args: Any, **options: Any) -> None:
        email = str(options["email"])
        user = User.objects.filter(email__iexact=email).first()
        if user is None:
            raise CommandError(f"No account with email {email}")

        target = Role.USER if options["revoke"] else Role.ADMIN
        if user.role == target:
            self.stdout.write(f"{email} already has role {target}")
            return

        previous = user.role
        user.role = target
        user.save(update_fields=["role", "updated_at"])

        self.stdout.write(self.style.SUCCESS(f"{email}: {previous} -> {target}"))
