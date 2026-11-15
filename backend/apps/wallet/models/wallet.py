"""A user's wallet, and the ledger account that holds its balance."""

import uuid

from django.db import models

from apps.users.models import User
from apps.wallet.enums import AccountType


class Wallet(models.Model):
    """One per user. Carries no balance; see the package docstring."""

    objects = models.Manager()

    id = models.UUIDField(primary_key=True, default=uuid.uuid4, editable=False)
    user = models.OneToOneField(
        User,
        on_delete=models.PROTECT,
        related_name="wallet",
    )
    created_at = models.DateTimeField(auto_now_add=True)

    def __str__(self) -> str:
        return f"Wallet({self.user.id})"


class LedgerAccount(models.Model):
    """One pot of money.

    `code` is the identity: `USER_AVAILABLE:<user_id>` and so on. It is unique so
    that a second account for the same holder cannot be created by accident,
    which would split a balance across two rows that each look correct.
    """

    objects = models.Manager()

    id = models.UUIDField(primary_key=True, default=uuid.uuid4, editable=False)
    code = models.CharField(max_length=128, unique=True)
    account_type = models.CharField(max_length=32, choices=AccountType.choices)
    user = models.ForeignKey(
        User,
        on_delete=models.PROTECT,
        null=True,
        blank=True,
        related_name="ledger_accounts",
    )
    created_at = models.DateTimeField(auto_now_add=True)

    class Meta:
        ordering = ("code",)

    def __str__(self) -> str:
        return self.code

    @staticmethod
    def code_for_user_available(user_id: uuid.UUID) -> str:
        return f"USER_AVAILABLE:{user_id}"
