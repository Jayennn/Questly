from typing import Any

from django.core.management.base import BaseCommand, CommandParser

from apps.users.services import expire_suspensions


class Command(BaseCommand):
    help = "Restore suspended accounts whose sanction period has run out"

    def add_arguments(self, parser: CommandParser) -> None:
        parser.add_argument(
            "--dry-run",
            action="store_true",
            help="Report what would be restored without changing anything",
        )

    def handle(self, *args: Any, **options: Any) -> None:
        if options["dry_run"]:
            from django.utils import timezone

            from apps.users.enums import AccountStatus
            from apps.users.models import User

            due = User.objects.filter(
                account_status=AccountStatus.SUSPENDED,
                sanction_expires_at__lte=timezone.now(),
            ).order_by("sanction_expires_at")

            count = due.count()
            if count == 0:
                self.stdout.write("Nothing to restore.")
                return
            for user in due:
                self.stdout.write(
                    f"Would restore: {user.username} "
                    f"(suspended until {user.sanction_expires_at:%Y-%m-%d %H:%M})"
                )
            self.stdout.write(f"Would restore {count} account(s).")
            return

        restored = expire_suspensions()

        if not restored:
            self.stdout.write("Nothing to restore.")
            return

        for user in restored:
            self.stdout.write(f"Restored: {user.username} ({user.id})")
        self.stdout.write(f"Restored {len(restored)} account(s).")
