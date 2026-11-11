"""Settle top-ups the gateway already knows are paid.

Webhooks are not guaranteed. Xendit retries a delivery six times and then stops,
and a deployment that was down for longer than that window never learns the
payment happened. The user's money is at the gateway and their wallet says zero.

This command closes that gap by asking the gateway directly. It is the only place
that can credit without a callback, and it does so through the same `settle` the
callback uses — same idempotency key, same lock, so running it alongside live
callbacks cannot double-credit.

Run it on a schedule (cron, a task worker) and after any deploy that could have
missed callbacks.
"""

from datetime import timedelta
from typing import Any

from django.core.management.base import BaseCommand, CommandError
from django.utils import timezone

from apps.wallet.enums import TopUpStatus
from apps.wallet.models import TopUp
from apps.wallet.services import topup as topup_service
from apps.wallet.services import xendit
from config.errors import ServiceError

# How far back to look. A pending top-up older than its invoice can never settle,
# and an unbounded scan would re-check ancient rows forever.
DEFAULT_WINDOW_HOURS = 48


class Command(BaseCommand):
    help = "Settle pending top-ups the gateway reports as paid"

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
            help="Report what would be settled without posting anything",
        )
        parser.add_argument(
            "--id",
            dest="top_up_id",
            default="",
            help="Reconcile one top-up by its id, ignoring the window",
        )

    def handle(self, *args: Any, **options: Any) -> None:
        if not xendit.is_configured():
            raise CommandError("XENDIT_SECRET_KEY is not set")

        dry_run: bool = options["dry_run"]
        queryset = TopUp.objects.filter(status=TopUpStatus.PENDING)

        if options["top_up_id"]:
            queryset = queryset.filter(pk=options["top_up_id"])
        else:
            since = timezone.now() - timedelta(hours=options["hours"])
            queryset = queryset.filter(created_at__gte=since)

        checked = settled = expired = 0
        for top_up in queryset.iterator():
            checked += 1
            try:
                invoice = xendit.fetch_invoice(top_up.provider_ref)
            except ServiceError as exc:
                # One unreachable invoice should not stop the sweep: the rest may
                # still be settleable, and the next run will retry this one.
                self.stderr.write(f"{top_up.external_id}: {exc.message}")
                continue

            status = str(invoice.get("status", "")).upper()

            if status == xendit.EXPIRED:
                # The expiry callback is as losable as the paid one. Leaving the
                # row pending would show a top-up that can still be paid long
                # after its invoice stopped being payable.
                if not dry_run:
                    topup_service.expire(top_up.id)
                expired += 1
                self.stdout.write(f"expired {top_up.external_id}")
                continue

            if status != xendit.PAID:
                continue

            if dry_run:
                self.stdout.write(
                    f"would settle {top_up.external_id} "
                    f"for {invoice.get('paid_amount') or invoice.get('amount')}"
                )
                settled += 1
                continue

            try:
                topup_service.settle(
                    top_up.id,
                    paid_amount=invoice.get("paid_amount") or invoice.get("amount"),
                    paid_at=invoice.get("paid_at"),
                    payment_method=str(invoice.get("payment_method", "")),
                    payment_channel=str(invoice.get("payment_channel", "")),
                )
            except ServiceError as exc:
                self.stderr.write(f"{top_up.external_id}: {exc.message}")
                continue

            settled += 1
            self.stdout.write(
                self.style.SUCCESS(
                    f"settled {top_up.external_id} "
                    f"for {invoice.get('paid_amount') or invoice.get('amount')}"
                )
            )

        verb = "would settle" if dry_run else "settled"
        self.stdout.write(
            f"Checked {checked} pending, {verb} {settled}, expired {expired}."
        )
