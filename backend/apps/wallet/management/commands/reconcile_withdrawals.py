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
            queryset = Withdrawal.objects.filter(pk=options["withdrawal_id"])
        else:
            since = timezone.now() - timedelta(hours=options["hours"])
            queryset = Withdrawal.objects.filter(
                status=WithdrawalStatus.PROCESSING, created_at__gte=since
            )

        checked = settled = failed = would_replay = 0
        for withdrawal in queryset.iterator():
            checked += 1

            if dry_run and withdrawal.provider_ref == withdrawal.external_id:
                would_replay += 1
                self.stdout.write(
                    f"would replay {withdrawal.external_id} "
                    "(unknown provider outcome; no payout id recorded)"
                )
                continue

            try:
                payout = _resolve(withdrawal)
            except ServiceError as exc:
                self.stderr.write(f"{withdrawal.external_id}: {exc.message}")
                continue

            status = str(payout.get("status", "")).upper()
            failure_code = str(payout.get("failure_code", ""))

            learned_ref = str(payout.get("payout_id") or payout.get("id") or "")
            if (
                not dry_run
                and learned_ref
                and withdrawal.provider_ref == withdrawal.external_id
            ):
                Withdrawal.objects.filter(pk=withdrawal.pk).update(
                    provider_ref=learned_ref
                )
                withdrawal.provider_ref = learned_ref

            if status == xendit.PAYOUT_SUCCEEDED:
                if not dry_run:
                    withdrawal_service.settle(withdrawal.id)
                settled += 1
                self.stdout.write(
                    self.style.SUCCESS(f"settled {withdrawal.external_id}")
                )
            elif status in xendit.PAYOUT_TERMINAL_FAILURES:
                if not dry_run:
                    withdrawal_service.fail(withdrawal.id, code=failure_code or status)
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
        summary = f"Checked {checked} in flight, {verb} {settled}, reversed {failed}."
        if would_replay:
            summary += f" {would_replay} would be replayed (not in a dry run)."
        self.stdout.write(summary)


def _resolve(withdrawal: Withdrawal) -> dict[str, Any]:
    """The gateway's view of one withdrawal, replaying the request if needed.

    A withdrawal whose `provider_ref` is still its own reference id never learned
    a payout id: the create call timed out, or the gateway answered 5xx or a
    duplicate-key 409. Asking `fetch_payout` about it would query a payout id that
    does not exist, so the original request is replayed instead.

    **The replay is only for rows still in flight.** A row can hold the sentinel
    without being unresolved: a withdrawal created in test mode keeps it forever,
    because `simulate_payout` settles the row without ever calling the gateway.
    `--id` is deliberately unfiltered by status so an operator can ask about a
    settled row, so without this gate `reconcile_withdrawals --id <simulated row>`
    would issue a real `POST /v3/payouts` and send money for a payout that was
    only ever simulated. A row that is already terminal is reported from its own
    status and no request is made.

    The replay is safe because it sends the **same** `reference_id`, which
    `create_payout` also uses as the provider idempotency key: the gateway answers
    with the payout it already made rather than sending a second one. That is what
    makes an unknown outcome recoverable rather than a choice between double
    spending and writing the money off.

    Every field comes from the row's own snapshot, so the replayed body is
    byte-identical to the original — a different amount or destination under the
    same key would be a `DUPLICATE_ERROR` rather than a match.
    """
    if withdrawal.provider_ref != withdrawal.external_id:
        return xendit.fetch_payout(withdrawal.provider_ref)

    if withdrawal.status != WithdrawalStatus.PROCESSING:
        return {
            "status": (
                xendit.PAYOUT_SUCCEEDED
                if withdrawal.status == WithdrawalStatus.SUCCEEDED
                else xendit.PAYOUT_FAILED
            ),
            "failure_code": withdrawal.failure_code or withdrawal.status.upper(),
            "_from_row": True,
        }

    return xendit.create_payout(
        reference_id=withdrawal.external_id,
        amount=withdrawal.amount,
        bank_code=withdrawal.bank_code,
        account_number=withdrawal.account_number,
        account_holder_name=withdrawal.account_holder_name,
        description=f"Questly withdrawal {withdrawal.external_id}",
    )
