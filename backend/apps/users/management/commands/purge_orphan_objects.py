"""Delete uploaded objects that no row references.

An orphan is the residue of an upload whose row never committed. It is not a
submission and not evidence of anything: nothing points at it, nobody decided it,
and it must not be kept — an identity document, a photo of somebody's home, or a
profile photo nothing points at, with no record explaining why it exists, is the
worst thing to leave lying in a bucket.

This is the compensating half of §3.11 step 5. The upload path deletes its own
object when the row fails, so the sweep exists for the case that path cannot
cover: the process dying between the write and the delete.

**All three buckets, in one run.** They are separate policies, not separate jobs
— a deployment that remembers one timer and forgets the others is the failure
this command is shaped to prevent, and a bucket left out of this tuple grows
forever because nothing else ever deletes from it.
"""

from typing import Any

from django.core.management.base import BaseCommand, CommandParser

from apps.chat import content
from apps.quests.services import evidence
from apps.users.services import avatars, documents


class Command(BaseCommand):
    help = "Delete uploaded objects with no row, older than the orphan bound"

    def add_arguments(self, parser: CommandParser) -> None:
        parser.add_argument(
            "--dry-run",
            action="store_true",
            help="List what would be deleted without deleting anything",
        )

    def handle(self, *args: Any, **options: Any) -> None:
        sweeps = (
            ("ktp", documents),
            ("evidence", evidence),
            ("chat", content),
            ("avatar", avatars),
        )

        if options["dry_run"]:
            total = 0
            for label, service in sweeps:
                for key in service.orphan_objects():
                    self.stdout.write(f"Would delete [{label}]: {key}")
                    total += 1
            self.stdout.write(f"Would delete {total} object(s).")
            return

        total = 0
        for label, service in sweeps:
            for key in service.purge_orphans():
                # The key is logged, not the URL: there is no URL, and a key names
                # an object without granting access to it.
                self.stdout.write(f"Deleted [{label}]: {key}")
                total += 1
        self.stdout.write(f"Deleted {total} object(s).")
