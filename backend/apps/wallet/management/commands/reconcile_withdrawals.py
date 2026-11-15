"""Settle or reverse withdrawals the gateway has already decided.

The mirror of `reconcile_top_ups`, and for the same reason: a callback that never
arrives leaves the money sitting in a clearing account with the user unable to
spend it. For a withdrawal that is worse than for a top-up — the funds are
already out of the user's available balance, so they look lost.

The direction differs, which is the point of a separate command: a top-up can
only ever move forward (credit), while a payout can end either way. The gateway's
status is the only thing that decides which.
"""

from datetime import timedelta
from typing import Any

from django.core.management.base import BaseCommand, CommandError
from django.utils import timezone

from apps.wallet.enums import WithdrawalStatus
from apps.wallet.models import Withdrawal
from apps.wallet.services import withdrawals as withdrawal_service
from apps.wallet.services import xendit
from config.errors import ServiceError

# A payout the gateway accepted more than two days ago and never reported on is
# one whose callback is gone. An unbounded scan would re-check ancient rows
# forever.
DEFAULT_WINDOW_HOURS = 48


class Command(BaseCommand):
    help = "Settle or reverse in-flight withdrawals using the gateway's own status"

    def add_arguments(self, parser: Any) -> None:
        parser.add_argument(
            "--hours",
            type=int,
            default=DEFAULT_WINDOW_HOURS,
            help="How far back to scan (default: %(default)s)",
        )
        parser.add_argument(
            "--dry-run",
            action="store_true",
            help="Report what would change without posting anything",
        )
        parser.add_argument(
            "--id",
            dest="withdrawal_id",
            default="",
            help="Reconcile one withdrawal by its id, ignoring the window",
        )

    def handle(self, *args: Any, **options: Any) -> None:
        if not xendit.is_configured():
            raise CommandError("XENDIT_SECRET_KEY is not set")

        dry_run: bool = options["dry_run"]

        if options["withdrawal_id"]:
            # Deliberately unfiltered by status. A bounceback arrives *after* a
            # payout succeeded, so an operator asking about one specific
            # withdrawal needs the gateway's answer regardless of what we
            # currently believe — otherwise the `reversed` case is unreachable
            # from here.
            queryset = Withdrawal.objects.filter(pk=options["withdrawal_id"])
        else:
            # The sweep is the other way round: only in-flight rows, because
            # re-asking about every settled payout ever would be a request per
            # historical row for an answer that cannot change.
            since = timezone.now() - timedelta(hours=options["hours"])
            queryset = Withdrawal.objects.filter(
                status=WithdrawalStatus.PROCESSING, created_at__gte=since
            )

        checked = settled = failed = 0
        for withdrawal in queryset.iterator():
            checked += 1
            try:
                payout = xendit.fetch_payout(withdrawal.provider_ref)
            except ServiceError as exc:
                # One unreachable payout should not stop the sweep: the rest may
                # still be settleable, and the next run retries this one.
                self.stderr.write(f"{withdrawal.external_id}: {exc.message}")
                continue

            status = str(payout.get("status", "")).upper()
            failure_code = str(payout.get("failure_code", ""))

            if status == xendit.PAYOUT_SUCCEEDED:
                if not dry_run:
                    withdrawal_service.settle(withdrawal.id)
                settled += 1
                self.stdout.write(
                    self.style.SUCCESS(f"settled {withdrawal.external_id}")
                )
            elif status in (xendit.PAYOUT_FAILED, xendit.PAYOUT_REJECTED):
                if not dry_run:
                    withdrawal_service.fail(withdrawal.id, code=failure_code)
                failed += 1
                self.stdout.write(f"failed {withdrawal.external_id}")
            elif status == xendit.PAYOUT_REVERSED:
                if not dry_run:
                    withdrawal_service.fail(
                        withdrawal.id,
                        code=failure_code,
                        reversed_after_settlement=True,
                    )
                failed += 1
                self.stdout.write(f"reversed {withdrawal.external_id}")

        verb = "would settle" if dry_run else "settled"
        self.stdout.write(
            f"Checked {checked} in flight, {verb} {settled}, reversed {failed}."
        )
