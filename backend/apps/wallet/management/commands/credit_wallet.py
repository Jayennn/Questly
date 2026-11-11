"""Credit a wallet without a payment gateway.

This is the stand-in for a settled top-up: the ledger does not care where money
came from, only that the entry balances, so a manual credit exercises the same
code path a webhook will.
"""

from decimal import Decimal, InvalidOperation
from typing import Any

from django.core.management.base import BaseCommand, CommandError, CommandParser

from apps.users.models import User
from apps.wallet.models import LedgerTransaction
from apps.wallet.services import credit


class Command(BaseCommand):
    help = "Credit a user's wallet, as a settled top-up would"

    def add_arguments(self, parser: CommandParser) -> None:
        parser.add_argument("email", help="The account to credit")
        parser.add_argument("amount", help="Whole rupiah, for example 50000")
        parser.add_argument(
            "--reference",
            default="",
            help=(
                "Idempotency reference. Reusing one credits nothing a second "
                "time; omit it and a fresh reference is generated per run."
            ),
        )

    def handle(self, *args: Any, **options: Any) -> None:
        email = str(options["email"])
        user = User.objects.filter(email__iexact=email).first()
        if user is None:
            raise CommandError(f"No account with email {email}")

        try:
            amount = Decimal(str(options["amount"]))
        except InvalidOperation:
            raise CommandError(f"{options['amount']!r} is not an amount") from None
        if amount <= 0:
            raise CommandError("The amount must be greater than zero")

        reference = str(options["reference"])
        key = (
            f"top_up:manual:{reference}"
            if reference
            else f"top_up:manual:{user.id}:{amount}:{_now_stamp()}"
        )

        # Checked before posting so the command can tell "credited" from
        # "already credited": an operator who reads "Credited" on a second run
        # would believe the balance moved when it did not.
        already_posted = LedgerTransaction.objects.filter(idempotency_key=key).exists()

        journal = credit(user, amount, idempotency_key=key)

        if already_posted:
            self.stdout.write(
                f"Already credited under key {key}; nothing changed "
                f"(transaction {journal.id})."
            )
            return

        self.stdout.write(
            f"Credited {amount} to {user.email} (transaction {journal.id}, key {key})."
        )


def _now_stamp() -> str:
    from django.utils import timezone

    return timezone.now().isoformat(timespec="microseconds")
