"""Request serializers for top-up and withdrawal endpoints."""

from __future__ import annotations

import re
from typing import Any

from rest_framework import serializers

from apps.accounts.serializers import BodyPolicy, full_name_validator
from apps.wallet.models import (
    MAX_TOP_UP_AMOUNT,
    MIN_TOP_UP_AMOUNT,
    MIN_WITHDRAWAL_AMOUNT,
    PaymentMethod,
)

ACCOUNT_NUMBER_PATTERN = re.compile(r"^\d{6,20}$")
ALLOWED_BANK_CODES = frozenset({"BCA", "BNI", "BRI", "MANDIRI"})


def account_number_validator(value: str) -> str:
    """Validate that a bank account number contains 6 to 20 digits."""
    normalized = value.strip()
    if not ACCOUNT_NUMBER_PATTERN.match(normalized):
        raise serializers.ValidationError("must be 6 to 20 digits")
    return normalized


def bank_code_validator(value: str) -> str:
    """Validate that the bank code belongs to the configured gateway bank codes."""
    normalized = value.strip().upper()
    if normalized not in ALLOWED_BANK_CODES:
        allowed = ", ".join(sorted(ALLOWED_BANK_CODES))
        raise serializers.ValidationError(f"must be one of: {allowed}")
    return normalized


class StrictIntegerField(serializers.IntegerField):
    """Integer field that rejects booleans and fractional numbers."""

    def to_internal_value(self, data: Any) -> int:
        """Refuse boolean values and non-integral floats before integer conversion."""
        if isinstance(data, bool):
            self.fail("invalid")
        if isinstance(data, float):
            self.fail("invalid")
        if isinstance(data, str) and not re.match(r"^-?\d+$", data.strip()):
            self.fail("invalid")
        return super().to_internal_value(data)


class TopUpRequestSerializer(BodyPolicy):
    """Validate a top-up creation payload."""

    strict = True

    amount = StrictIntegerField(
        min_value=MIN_TOP_UP_AMOUNT,
        max_value=MAX_TOP_UP_AMOUNT,
    )
    payment_method = serializers.ChoiceField(choices=PaymentMethod.choices)


class WithdrawalRequestSerializer(BodyPolicy):
    """Validate a withdrawal request payload."""

    strict = True

    amount = StrictIntegerField(min_value=MIN_WITHDRAWAL_AMOUNT)
    bank_code = serializers.CharField(max_length=16, trim_whitespace=False)
    account_number = serializers.CharField(max_length=20, trim_whitespace=False)
    account_holder_name = serializers.CharField(max_length=80, trim_whitespace=False)

    def validate_bank_code(self, value: str) -> str:
        """Normalise and validate the destination bank code."""
        return bank_code_validator(value)

    def validate_account_number(self, value: str) -> str:
        """Normalise and validate the destination bank account number."""
        return account_number_validator(value)

    def validate_account_holder_name(self, value: str) -> str:
        """Trim and validate the destination account holder name."""
        return full_name_validator(value)
