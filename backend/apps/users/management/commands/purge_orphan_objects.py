"""Delete identity documents that no submission row references.

An orphan is the residue of an upload whose row never committed. It is not a
submission: nothing points at it, nobody decided it, and it must not be kept —
an identity document with no record explaining why it exists is the worst thing
to leave lying in a bucket.

This is the compensating half of §3.11 step 5. The upload path deletes its own
object when the row fails, so the sweep exists for the case that path cannot
cover: the process dying between the write and the delete.
"""

from typing import Any

from django.core.management.base import BaseCommand, CommandParser

from apps.users.services import documents


class Command(BaseCommand):
    help = (
        "Delete identity documents with no submission row, older than the orphan bound"
    )

    def add_arguments(self, parser: CommandParser) -> None:
        parser.add_argument(
            "--dry-run",
            action="store_true",
            help="List what would be deleted without deleting anything",
        )

    def handle(self, *args: Any, **options: Any) -> None:
        if options["dry_run"]:
            orphans = documents.orphan_objects()
            if not orphans:
                self.stdout.write("No orphan objects.")
                return
            for key in orphans:
                self.stdout.write(f"Would delete: {key}")
            self.stdout.write(f"Would delete {len(orphans)} object(s).")
            return

        removed = documents.purge_orphans()

        if not removed:
            self.stdout.write("No orphan objects.")
            return

        for key in removed:
            # The key is logged, not the URL: there is no URL, and a key names a
            # document without granting access to it.
            self.stdout.write(f"Deleted: {key}")
        self.stdout.write(f"Deleted {len(removed)} object(s).")
