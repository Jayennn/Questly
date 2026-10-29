"""Provider boundary for the payment gateway.

This module defines an internal adapter schema and makes the adapter the only
component that knows a provider's wire format. Everything here is that boundary:
a provider returns one of the normalised values below, and nothing downstream
ever sees a provider's own JSON.

Three rules shape this module:

* Authenticity is verified **before** parsing. The signature covers the raw body
  bytes and the timestamp, so verification happens on bytes, not on a dict.
* `event_id` is the provider's own identifier and is what makes a repeated
  delivery recoverable rather than merely tolerable.
* A callback is matched on whatever the row stores, and the two directions store
  different things. A payment stores the reference this platform minted, which the
  gateway echoes back, so `TopUpEvent.gateway_reference` is *our* reference. A
  payout stores the gateway's own identifier, so `PayoutEvent.provider_reference`
  is *theirs* and the echoed reference of ours is carried separately for audit.
  Anchoring either on the other finds nothing: the callback arrives, and the row
  it belongs to is never touched.

Adding a provider means adding a subclass. Changing a provider's wire format
means changing its subclass. Neither touches the handlers.
"""

from __future__ import annotations

import hmac
from abc import ABC, abstractmethod
from dataclasses import dataclass
from datetime import UTC, datetime, timedelta
from enum import Enum
from typing import Any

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
    """One normalised payout callback.

    `provider_reference` is the gateway's own identifier for the payout. That is
    what a submission stores, so it is the only string a callback can be matched
    against. `caller_reference` is the reference this platform minted for the
    payout and the gateway echoes back; it exists for reconciliation and audit
    and is never used to find the row.
    """

    event_id: str
    event_type: str
    provider_reference: str
    outcome: PayoutCallbackOutcome
    failure_reason: str = ""
    caller_reference: str = ""


class PayoutOutcome(Enum):
    """What the gateway said about money leaving the platform.

    `UNKNOWN` is not an error case bolted on: it is the honest answer when the
    platform does not know whether the payout was taken, and it is the only
    outcome that leaves the money in clearing while a human looks.
    """

    ACCEPTED = "accepted"
    REJECTED = "rejected"
    UNKNOWN = "unknown"


@dataclass(frozen=True)
class PayoutResult:
    """One gateway answer to a submission, already normalised by the adapter.

    Named distinctly from `PayoutCallbackOutcome`, which is what a later callback
    says about the same payout. A submission is an answer to "did you take it";
    a callback is an answer to "where did it end up".
    """

    outcome: PayoutOutcome
    provider_reference: str | None = None
    failure_reason: str = ""
    failure_detail: str = ""


@dataclass(frozen=True)
class CallbackCredentials:
    """The authentication material a callback arrived with.

    Built once, at the edge, from the headers the provider sent. Every field is
    required at the call site so a handler cannot silently forget one: which of
    them a given provider actually uses is the adapter's decision, not the
    caller's.
    """

    #: `HMAC-SHA256(secret, timestamp + "." + raw_body)`, hex encoded.
    signature: str
    #: Unix seconds, as sent by the provider. Signed material, so it cannot be
    #: refreshed by an attacker replaying a captured body.
    timestamp: str
    #: The provider's own callback verification token, sent as a header. It
    #: authenticates the *sender* only: unlike the signature it does not cover
    #: the body, so a token-only callback has no integrity check.
    callback_token: str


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
    def verify(self, *, raw_body: bytes, credentials: CallbackCredentials) -> None:
        """Raise `SignatureError` unless this callback is authentic.

        Runs on the raw bytes, because a signature covers the body exactly as the
        provider sent it and `request.data` has already been parsed. An adapter
        decides which of the credentials it accepts; a handler never does.
        """

    @abstractmethod
    def parse_top_up(self, payload: dict[str, object]) -> TopUpEvent:
        """Normalise a top-up callback body, or raise `ValueError`."""

    @abstractmethod
    def parse_payout(self, payload: dict[str, object]) -> PayoutEvent:
        """Normalise a payout callback body, or raise `ValueError`."""

    @abstractmethod
    def submit_payout(
        self,
        *,
        amount: int,
        destination: Any,
        reference: str,
        idempotency_key: str,
    ) -> PayoutResult:
        """Ask the gateway to send this withdrawal to the destination.

        Never raises for a gateway problem: a refusal, a server error, and a
        timeout are three different answers about money that may or may not have
        left, and the caller decides what each means for the ledger. An adapter
        that raised would push that decision into a bare `except` at the edge.
        """

    @abstractmethod
    def payment_instructions(
        self, *, amount: int, method: str, reference: str
    ) -> dict[str, object]:
        """Return the payment instructions for a new top-up request.

        `reference` is the caller's own identifier for this payment and is what
        the gateway must echo back in its callbacks, so a callback can be matched
        to the row that requested it. An adapter that invents its own identifier
        instead breaks that match silently: the payment exists, the callback
        arrives, and nothing connects them.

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
