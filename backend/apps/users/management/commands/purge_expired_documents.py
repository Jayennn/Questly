"""Delete identity documents whose retention period has run out.

`retention_until` is set when a reviewer decides, and it is a promise: UU 27/2022
Pasal 21 requires the period to be stated and Pasal 43 requires the data to be
deleted once it is no longer needed. A stored deadline nothing acts on is the
first half of that requirement only, which is why this command exists.

The submission row survives. What expires is the image; the record that a decision
was made, by whom and when, is what an audit trail is for.
"""

from typing import Any

from django.core.management.base import BaseCommand, CommandParser

from apps.users.services import due_for_purge, purge_expired_documents


class Command(BaseCommand):
    help = "Delete identity documents past their retention period"

    def add_arguments(self, parser: CommandParser) -> None:
        parser.add_argument(
            "--dry-run",
            action="store_true",
            help="List what would be purged without deleting anything",
        )

    def handle(self, *args: Any, **options: Any) -> None:
        if options["dry_run"]:
            due = list(due_for_purge())
            if not due:
                self.stdout.write("No documents past their retention period.")
                return
            for submission in due:
                self.stdout.write(
                    f"Would purge: {submission.object_key} "
                    f"(retention ended {submission.retention_until:%Y-%m-%d})"
                )
            self.stdout.write(f"Would purge {len(due)} document(s).")
            return

        purged = purge_expired_documents()

        if not purged:
            self.stdout.write("No documents past their retention period.")
            return

        for submission in purged:
            # The submission id, not the key: after this the object is gone, and
            # the id is what someone would look up to see why.
            self.stdout.write(f"Purged: {submission.id}")
        self.stdout.write(f"Purged {len(purged)} document(s).")
