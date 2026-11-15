from typing import Any

from django.core.management.base import BaseCommand, CommandParser

from apps.quests.services import (
    auto_release_enabled,
    auto_release_quests,
    due_for_auto_release,
)


class Command(BaseCommand):
    help = (
        "Release escrow for completed quests whose Quest Giver has not "
        "confirmed within AUTO_RELEASE_HOURS"
    )

    def add_arguments(self, parser: CommandParser) -> None:
        parser.add_argument(
            "--dry-run",
            action="store_true",
            help="Report what would be released without moving any money",
        )

    def handle(self, *args: Any, **options: Any) -> None:
        due = due_for_auto_release().order_by("completed_at")

        if not auto_release_enabled():
            # Reported as its own fact rather than as "nothing to release": a
            # deployment with the sweep switched off accumulates a backlog by
            # design, and an operator reading the log needs to tell that apart
            # from an empty queue.
            self.stdout.write(
                "Auto-release is disabled (AUTO_RELEASE_ENABLED=false); "
                f"{due.count()} quest(s) are waiting for confirmation."
            )
            return

        if options["dry_run"]:
            # This command moves money that has already been held, so seeing the
            # list first is worth the few lines. It reads the same query the
            # sweep does, so the two cannot disagree about which quests are due.
            count = due.count()
            if count == 0:
                self.stdout.write("Nothing to release.")
                return

            for quest in due:
                self.stdout.write(
                    f"Would release: {quest.title} "
                    f"(completed {quest.completed_at:%Y-%m-%d %H:%M}, "
                    f"amount {quest.payment_amount})"
                )
            self.stdout.write(f"Would release {count} quest(s).")
            return

        released = auto_release_quests()

        if not released:
            self.stdout.write("Nothing to release.")
            return

        for quest in released:
            self.stdout.write(f"Released: {quest.title} ({quest.id})")
        self.stdout.write(f"Released {len(released)} quest(s).")
