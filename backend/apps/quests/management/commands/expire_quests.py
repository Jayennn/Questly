from typing import Any

from django.core.management.base import BaseCommand, CommandParser

from apps.quests.services import due_for_expiry, expire_quests


class Command(BaseCommand):
    help = "Expire quests whose deadline has passed without completion"

    def add_arguments(self, parser: CommandParser) -> None:
        parser.add_argument(
            "--dry-run",
            action="store_true",
            help="Report what would expire without changing anything",
        )

    def handle(self, *args: Any, **options: Any) -> None:
        if options["dry_run"]:
            # A dry run exists because this command changes state that money will
            # depend on: seeing the list before it happens is worth the few lines.
            # It reads the same query the sweep does, so the two cannot disagree
            # about which quests are due.
            due = due_for_expiry().order_by("expires_at")
            count = due.count()
            if count == 0:
                self.stdout.write("Nothing to expire.")
                return

            for quest in due:
                self.stdout.write(
                    f"Would expire: {quest.title} "
                    f"({quest.status}, deadline {quest.expires_at:%Y-%m-%d %H:%M})"
                )
            self.stdout.write(f"Would expire {count} quest(s).")
            return

        expired = expire_quests()

        if not expired:
            self.stdout.write("Nothing to expire.")
            return

        for quest in expired:
            self.stdout.write(f"Expired: {quest.title} ({quest.id})")
        self.stdout.write(f"Expired {len(expired)} quest(s).")
