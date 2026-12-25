"""Run every scheduled transition, in the order the contract requires.

This is the entry point a timer calls. The individual commands still exist and
still work — this one exists because the *order* between them is a rule, and a
rule that lives in a crontab is a rule nobody can read or test.

The order is not arbitrary. The contract evaluates the start-window timeout
(T13) before the deadline sweep (T14) so that a quest which was accepted and
never started is recorded as `timed_out` rather than `expired` — the two mean
different things to the Adventurer's completion rate. The sweeps also guard
against each other, so either order gives the same answer; running them in the
documented order means the guards are a safety net rather than the mechanism.

Deliberately **not** here: the gateway reconciliation. Each of those runs makes
outbound calls to Xendit, and a network dependency must not be able to delay a
quest from expiring. They have their own command and their own cadence.

Pending chat images are reviewed last so provider latency cannot delay the
expiry and payment decisions in this run.
"""

from typing import Any

from django.core.management.base import BaseCommand, CommandParser

from apps.chat.services import pending_images, review_pending
from apps.quests.services import (
    auto_release_enabled,
    auto_release_quests,
    due_for_assignment_timeout,
    due_for_auto_release,
    due_for_expiry,
    expire_quests,
    timeout_assignments,
)
from apps.users.services import expire_stale, expire_suspensions
from config.errors import ServiceError


class Command(BaseCommand):
    help = "Run quest, assignment, auto-release, sanction, verification and chat sweeps"

    def add_arguments(self, parser: CommandParser) -> None:
        parser.add_argument(
            "--dry-run",
            action="store_true",
            help="Report what each sweep would do, without changing anything",
        )

    def handle(self, *args: Any, **options: Any) -> None:
        if options["dry_run"]:
            self._report()
            return

        # Each step runs in its own try block: a failure in one must not stop the
        # others. A stuck auto-release, for instance, must not prevent a quest
        # from expiring and refunding its escrow.
        self._run("assignments timed out", self._timeout_assignments)
        self._run("quests expired", self._expire_quests)
        self._run("quests auto-released", self._auto_release)
        self._run("sanctions expired", self._expire_sanctions)
        self._run("verifications expired", self._expire_verifications)
        self._run("chat images reviewed", review_pending)

        if not auto_release_enabled():
            # Reported on the real run too, not only in a dry run: an operator
            # reading the journal needs to know that completed quests are
            # accumulating by configuration rather than because nothing was due.
            self.stdout.write(
                "auto-release is disabled (AUTO_RELEASE_ENABLED=false); "
                "completed quests are waiting for their Quest Giver"
            )

    def _report(self) -> None:
        """What each sweep would do, from the same queries the sweeps use."""
        counts = {
            "assignments timed out": due_for_assignment_timeout().count(),
            "quests expired": due_for_expiry().count(),
            "quests auto-released": (
                due_for_auto_release().count() if auto_release_enabled() else 0
            ),
            "sanctions expired": self._due_sanctions(),
            "verifications expired": self._due_verifications(),
            "chat images awaiting review": pending_images().count(),
        }
        total = sum(counts.values())

        for label, count in counts.items():
            self.stdout.write(f"{label}: {count}")
        if not auto_release_enabled():
            self.stdout.write(
                "auto-release is disabled (AUTO_RELEASE_ENABLED=false); "
                "completed quests are waiting for their Quest Giver"
            )
        self.stdout.write(f"Would change {total} row(s).")

    def _run(self, label: str, step: Any) -> None:
        try:
            count = step()
        except ServiceError as exc:
            # A domain refusal here means one row could not be resolved; the
            # sweeps already log the individual quest. Reported so the operator
            # sees it in the timer's journal rather than only in the app log.
            self.stderr.write(f"{label}: failed ({exc.message})")
            return
        self.stdout.write(f"{label}: {count}")

    def _timeout_assignments(self) -> int:
        return len(timeout_assignments())

    def _expire_quests(self) -> int:
        return len(expire_quests())

    def _auto_release(self) -> int:
        return len(auto_release_quests())

    def _expire_sanctions(self) -> int:
        return len(expire_suspensions())

    def _expire_verifications(self) -> int:
        # An undecided submission past twice `PENDING_MAX_AGE_HOURS` expires, so
        # the account returns to `unverified` and can submit again. Without this
        # the account sits at `pending_review` forever — a lock with no key,
        # because `pending_review` can neither publish nor withdraw.
        return len(expire_stale())

    def _due_verifications(self) -> int:
        from apps.users.services import stale_pending

        _, due = stale_pending()
        return due.count()

    def _due_sanctions(self) -> int:
        from django.utils import timezone

        from apps.users.enums import AccountStatus
        from apps.users.models import User

        return User.objects.filter(
            account_status=AccountStatus.SUSPENDED,
            sanction_expires_at__lte=timezone.now(),
        ).count()
