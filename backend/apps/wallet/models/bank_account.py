"""A destination the user saved, so a withdrawal is two fields."""

import uuid

from django.db import models

from apps.users.models import User
from apps.wallet.enums import NameCheckedBy


class BankAccount(models.Model):
    """A destination the user saved once, so a withdrawal is two fields.

    Three things this row is **not**:

    - Not the record of where money went. `Withdrawal` copies the destination onto
      itself at creation, so editing or deleting this row cannot rewrite a payout
      that already happened. This is the saved *input*.
    - Not a default. There is no `is_default` column: the user picks the account
      for each withdrawal, because a silent default is how money reaches the wrong
      place when someone is in a hurry.
    - Not proof of ownership beyond `name_checked_by`. Today that is `identity`,
      which means the holder name matched the verified legal name — a string
      comparison against a document a person reviewed, not an inquiry to the bank.
    """

    objects = models.Manager()

    id = models.UUIDField(primary_key=True, default=uuid.uuid4, editable=False)
    user = models.ForeignKey(
        User,
        on_delete=models.PROTECT,
        related_name="bank_accounts",
    )

    bank_code = models.CharField(max_length=16)
    account_number = models.CharField(max_length=32)
    account_holder_name = models.CharField(max_length=150)
    name_checked_by = models.CharField(max_length=16, choices=NameCheckedBy.choices)

    created_at = models.DateTimeField(auto_now_add=True)
    updated_at = models.DateTimeField(auto_now=True)

    class Meta:
        ordering = ("-created_at",)
        indexes = [models.Index(fields=["user", "-created_at"])]
        constraints = [
            # The same destination saved twice would show as two identical rows in
            # a picker, and a user choosing between them has no way to tell which
            # is which. The number alone is not unique across banks, so the bank
            # is part of the key.
            models.UniqueConstraint(
                fields=["user", "bank_code", "account_number"],
                name="bank_account_unique_destination",
            ),
        ]

    def __str__(self) -> str:
        return f"BankAccount({self.bank_code} ****{self.account_number[-4:]})"
