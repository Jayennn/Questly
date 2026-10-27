"""Promote an existing active account to the Admin principal.

There is no HTTP path that creates an Admin and no Django Admin interface, so
this management command is the only way an Admin principal comes into existence.
It promotes an account that already registered; it never creates one, never
writes a credential, and never touches verification or sanction state, because
a role change is neither a verification decision nor a sanction.
"""

from typing import Any

from django.core.management.base import BaseCommand, CommandError, CommandParser

from apps.accounts.models import AccountStatus, User, UserRole


class Command(BaseCommand):
    """Management command that promotes an existing active account to Admin."""

    help = "Promote an existing active user to Admin by email."

    def add_arguments(self, parser: CommandParser) -> None:
        """Register the required email positional argument on the command parser."""
        parser.add_argument("email", help="Email of the existing account to promote.")

    def handle(self, *args: Any, **options: Any) -> None:
        """Verify the target account exists and is active, then promote it to Admin."""
        email = str(options["email"]).strip().lower()
        user = User.objects.filter(email=email).first()

        if user is None:
            raise CommandError(f"No existing account found for {email}.")
        if user.account_status != AccountStatus.ACTIVE:
            raise CommandError(f"Cannot promote {email}: the account is {user.account_status}.")
        if user.is_admin:
            self.stdout.write(f"{email} is already an Admin.")
            return

        user.role = UserRole.ADMIN
        user.save(update_fields=["role"])
        self.stdout.write(self.style.SUCCESS(f"Promoted {email} to Admin."))
