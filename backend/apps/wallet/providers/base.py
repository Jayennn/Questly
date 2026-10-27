"""Provider boundary for the payment gateway.

This module defines an internal adapter schema and makes the adapter the only
component that knows a provider's wire format. Everything here is that boundary:
a provider returns one of the normalised values below, and nothing downstream
ever sees a provider's own JSON.

Two rules shape this module:

* Authenticity is verified **before** parsing. The signature covers the raw body
  bytes and the timestamp, so verification happens on bytes, not on a dict.
* `event_id` is the provider's own identifier and is what makes a repeated
  delivery recoverable rather than merely tolerable.

Adding a provider means adding a subclass. Changing a provider's wire format
means changing its subclass. Neither touches the handlers.
"""

from __future__ import annotations

import hmac
from abc import ABC, abstractmethod
from dataclasses import dataclass
from datetime import UTC, datetime, timedelta
from enum import Enum

#: A callback more than this far from server time is refused regardless of its
#: signature, so a captured body cannot be replayed indefinitely.
MAX_CLOCK_SKEW = timedelta(minutes=5)


class TopUpOutcome(Enum):
    """What a top-up callback means, reduced to the four things it can say.

    `PENDING` is a real answer, not a non-event: the gateway is telling the
    platform the payment exists and has not settled, which is recorded so a later
    event can be matched to it.
    """

    SETTLED = "settled"
    FAILED = "failed"
    EXPIRED = "expired"
    PENDING = "pending"


class PayoutCallbackOutcome(Enum):
    """What a payout callback means.

    Named distinctly from `withdrawals.PayoutOutcome`, which is what a *submission*
    returned. The two vocabularies overlap but are not the same: a submission can
    answer "accepted", which no callback ever says.
    """

    SETTLED = "settled"
    FAILED = "failed"
    PENDING = "pending"


@dataclass(frozen=True)
class TopUpEvent:
    """One normalised top-up callback."""

    event_id: str
    event_type: str
    gateway_reference: str
    outcome: TopUpOutcome
    amount: int
    currency: str
    paid_at: datetime | None


@dataclass(frozen=True)
class PayoutEvent:
    """One normalised payout callback."""

    event_id: str
    event_type: str
    provider_reference: str
    outcome: PayoutCallbackOutcome
    failure_reason: str = ""


class SignatureError(Exception):
    """The callback did not prove it came from the provider.

    Separate from a validation error because the answer differs: a bad signature
    is `400 INVALID_SIGNATURE` and the provider may retry with correct signing,
    while a bad body is a client bug.
    """


class PaymentProvider(ABC):
    """The only component that knows a provider's wire format."""

    name: str

    @abstractmethod
    def verify(
        self,
        *,
        raw_body: bytes,
        signature: str = "",
        timestamp: str = "",
        callback_token: str = "",
    ) -> None:
        """Raise `SignatureError` unless this callback is authentic.

        Supports HMAC-SHA256 signature verification over raw body bytes and
        timestamp, as well as native gateway callback verification tokens.
        """

    @abstractmethod
    def parse_top_up(self, payload: dict[str, object]) -> TopUpEvent:
        """Normalise a top-up callback body, or raise `ValueError`."""

    @abstractmethod
    def parse_payout(self, payload: dict[str, object]) -> PayoutEvent:
        """Normalise a payout callback body, or raise `ValueError`."""

    @abstractmethod
    def payment_instructions(self, *, amount: int, method: str) -> dict[str, object]:
        """Return the payment instructions for a new top-up request.

        Returning nothing means the gateway could not create an instruction,
        which raises `503 DEPENDENCY_UNAVAILABLE` and leaves no usable payment
        row behind.
        """


def timestamp_is_fresh(timestamp: str, *, now: datetime | None = None) -> bool:
    """Whether a callback timestamp is inside the accepted skew window.

    Shared by every adapter because the window is a platform security rule, not
    a provider preference.
    """
    try:
        moment = datetime.fromtimestamp(int(timestamp), tz=UTC)
    except (TypeError, ValueError):
        return False
    current = now or datetime.now(tz=UTC)
    return abs(current - moment) <= MAX_CLOCK_SKEW


def sign(secret: str, *, timestamp: str, raw_body: bytes) -> str:
    """The signature scheme the sandbox adapter verifies.

    `HMAC-SHA256(secret, timestamp + "." + raw_body)`, hex encoded. Kept here so a
    test and the adapter agree by construction rather than by coincidence.
    """
    material = timestamp.encode() + b"." + raw_body
    return hmac.new(secret.encode(), material, "sha256").hexdigest()
