from typing import Any

from django.core.management.base import BaseCommand, CommandParser

from apps.quests.services import due_for_assignment_timeout, timeout_assignments


class Command(BaseCommand):
    help = (
        "Time out accepted quests whose start window has closed, reopening or "
        "expiring them"
    )

    def add_arguments(self, parser: CommandParser) -> None:
        parser.add_argument(
            "--dry-run",
            action="store_true",
            help="Report what would be timed out without changing anything",
        )

    def handle(self, *args: Any, **options: Any) -> None:
        due = due_for_assignment_timeout().order_by("start_by")

        if options["dry_run"]:
            # This command moves a quest and can refund escrow, so the list is
            # worth seeing first. It reads the same query the sweep does, so the
            # two cannot disagree about which assignments are due.
            count = due.count()
            if count == 0:
                self.stdout.write("Nothing to time out.")
                return

            for quest in due:
                self.stdout.write(
                    f"Would time out: {quest.title} "
                    f"(start window closed, deadline "
                    f"{quest.expires_at:%Y-%m-%d %H:%M})"
                )
            self.stdout.write(f"Would time out {count} assignment(s).")
            return

        timed_out = timeout_assignments()

        if not timed_out:
            self.stdout.write("Nothing to time out.")
            return

        for quest in timed_out:
            # The status distinguishes the two outcomes: a reopened quest is
            # still payable, an expired one has been refunded.
            self.stdout.write(f"Timed out: {quest.title} ({quest.status})")
        self.stdout.write(f"Timed out {len(timed_out)} assignment(s).")
