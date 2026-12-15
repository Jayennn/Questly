"""Delete signup rows nobody ever verified.

An unverified account cannot sign in (E-02 answers `EMAIL_NOT_VERIFIED`), holds
no money (the wallet is created lazily on first use), and has never quested.
Past the grace window it is a claim on an email address, a username and a
`+62` phone number that nobody has proven ownership of — and every identifier
it hoards is one a returning user is refused with, which is exactly the
lock-out `register_user`'s recovery path exists to undo. This command is the
other half: the sweep that reclaims what was abandoned without waiting for the
owner to come back.

Verified accounts are never touched, whatever their age.
"""

from datetime import timedelta
from typing import Any

from django.core.management.base import BaseCommand, CommandParser
from django.utils import timezone

from apps.users.models import User


class Command(BaseCommand):
    help = "Delete unverified accounts older than the signup grace window"

    def add_arguments(self, parser: CommandParser) -> None:
        parser.add_argument(
            "--dry-run",
            action="store_true",
            help="List what would be deleted without deleting anything",
        )

    def handle(self, *args: Any, **options: Any) -> None:
        cutoff = timezone.now() - timedelta(hours=User.UNVERIFIED_SIGNUP_MAX_AGE_HOURS)
        stale = (
            User.objects.filter(is_email_verified=False, created_at__lt=cutoff)
            # No financial or quest activity: a row holding any of these has a
            # history worth keeping and a PROTECT foreign key that forbids the
            # delete anyway. An unverified account cannot normally reach them
            # (it cannot sign in), so this guards imported or hand-made rows.
            .filter(
                wallet__isnull=True,
                ledger_accounts__isnull=True,
                top_ups__isnull=True,
                withdrawals__isnull=True,
                bank_accounts__isnull=True,
                quests__isnull=True,
                quest_applications__isnull=True,
                quest_evidence__isnull=True,
                xp_transactions__isnull=True,
                ratings_given__isnull=True,
                ratings_received__isnull=True,
            )
        )

        if options["dry_run"]:
            for user in stale:
                self.stdout.write(f"Would delete: {user.email} ({user.username})")
            self.stdout.write(f"Would delete {stale.count()} account(s).")
            return

        count = stale.count()
        # A bulk delete, not a loop: the rows the FK graph protects are
        # precisely the ones an unverified account cannot have (PROTECT on
        # wallet, quests, evidence, ratings, XP; CASCADE for verification
        # submissions and notifications), so there is nothing to walk.
        stale.delete()
        self.stdout.write(f"Deleted {count} unverified account(s).")
