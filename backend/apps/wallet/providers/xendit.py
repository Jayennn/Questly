"""Xendit payment provider adapter.

The only file that knows Xendit's wire format. Its job is to turn a provider
callback into the normalised events of `base.py`, and to turn a top-up request
into the payment instructions returned to the caller.

Two modes, chosen by configuration and nothing else:

* `sandbox` issues deterministic instructions locally and never opens a socket,
  so the test suite and a demo run do not depend on the gateway being reachable.
* `live` calls the Xendit invoice API over HTTPS.

Callbacks are authenticated in two ways, because the provider offers both. A
signature covers `timestamp + "." + raw_body` with `HMAC-SHA256`, which proves
the body was not altered. The dashboard's callback token proves only that the
sender holds the token; it does not cover the body, which is why it is accepted
on a TLS connection and why the signature path remains the stronger one.
"""

from __future__ import annotations

import base64
import hmac
import json
import logging
import urllib.error
import urllib.request
from dataclasses import dataclass
from datetime import UTC, datetime
from enum import Enum
from typing import Any

from django.conf import settings
from django.core.exceptions import ImproperlyConfigured

from apps.accounts.exceptions import ApiError
from apps.wallet.providers.base import (
    CallbackCredentials,
    PaymentProvider,
    PayoutCallbackOutcome,
    PayoutEvent,
    PayoutOutcome,
    PayoutResult,
    SignatureError,
    TopUpEvent,
    TopUpOutcome,
    sign,
    timestamp_is_fresh,
)

logger = logging.getLogger(__name__)

#: The invoice API. One constant, because a second URL would mean a second
#: integration nobody has reviewed.
INVOICE_API_URL = "https://api.xendit.co/v2/invoices"

#: The disbursement API, which is what sends money away from the platform.
DISBURSEMENT_API_URL = "https://api.xendit.co/disbursements"

#: Submission words that mean the gateway has taken the request. None of them is a
#: settlement: the money is still on its way, and only a callback says where it
#: arrived. `QUEUED` is included because a payout that needs approval is queued
#: rather than accepted, and refusing it would read a working request as a fault.
_ACCEPTED_SUBMISSION_STATUSES = frozenset({"ACCEPTED", "PENDING", "QUEUED"})

#: The refusal reasons a caller is promised, and the whole set of them. It is closed
#: on purpose: a client branches on the reason, so the gateway's own error code must
#: never become one. The gateway's code is not lost — it stays in the log line and
#: the sentence beside the reason — but it never becomes a value a client must know.
DECLARED_REFUSAL_REASONS = frozenset(
    {"rejected_by_provider", "invalid_destination", "insufficient_provider_balance"}
)

#: Codes the gateway uses for a refusal that means more than "it refused". Anything
#: absent from this table is the general refusal rather than a new reason, which is
#: what keeps the declared set closed as the gateway adds codes of its own.
_REFUSAL_REASON_BY_GATEWAY_CODE = {
    "INVALID_DESTINATION": "invalid_destination",
    "INSUFFICIENT_BALANCE": "insufficient_provider_balance",
    "BALANCE_INSUFFICIENT": "insufficient_provider_balance",
    "INSUFFICIENT_PROVIDER_BALANCE": "insufficient_provider_balance",
    "PROVIDER_BALANCE_INSUFFICIENT": "insufficient_provider_balance",
}

#: The reason every refusal gets when the gateway's code is not one we can name.
GENERAL_REFUSAL_REASON = "rejected_by_provider"


def _declared_reason(gateway_code: str) -> str:
    """Map the gateway's refusal code onto the reason a caller is promised.

    The mapping is deliberately one-way and total: every input produces one of the
    declared reasons, so an unfamiliar code is the general refusal rather than a
    value nobody outside this module has agreed to.
    """
    return _REFUSAL_REASON_BY_GATEWAY_CODE.get(gateway_code.strip().upper(), GENERAL_REFUSAL_REASON)


#: Submission words that mean the gateway refused it, so it will never pay out.
_REJECTED_SUBMISSION_STATUSES = frozenset(
    {"REJECTED", "FAILED", "DENIED", "CANCELLED", "CANCELED", "VOIDED"}
)

SANDBOX_MODE = "sandbox"
LIVE_MODE = "live"


class Envelope(Enum):
    """Which callback envelope a payload is written in.

    Detection is by positive evidence only. An envelope that matches none of
    these is refused, because guessing would let a malformed body be read as a
    settlement.
    """

    #: This project's own envelope, used by tests and by the dual-mode fixtures:
    #: `transaction_status` decides the outcome, never the `event_type` label.
    INTERNAL = "internal"
    #: Xendit v2 invoice and disbursement callbacks: a flat object carrying
    #: `id`, `external_id`, and `status`.
    FLAT = "flat"
    #: Xendit event callbacks (QR payment, v3 payout): an `event` name plus a
    #: nested `data` object carrying the reference and the status.
    NESTED = "nested"


def envelope_of(payload: dict[str, Any]) -> Envelope:
    """Classify a callback body, or refuse it as unrecognisable."""
    if "transaction_status" in payload:
        return Envelope.INTERNAL
    if payload.get("event") and isinstance(payload.get("data"), dict):
        return Envelope.NESTED
    if payload.get("external_id") and payload.get("status"):
        return Envelope.FLAT
    raise ValueError("The callback body is not a recognised provider envelope.")


#: Statuses that mean the money moved. `CAPTURE` is included because a card
#: payment captures before it settles.
_SETTLED = frozenset({"PAID", "SETTLED", "SUCCEEDED", "COMPLETED", "CAPTURE", "CAPTURED"})

#: Statuses that mean it never will. `REFUNDED` is deliberately absent: a refund
#: is real money moving back, and turning it into a plain failure would hide it,
#: so an unrecognised refund arrives as an error a human has to read.
_FAILED = frozenset({"FAILED", "DENIED", "REJECTED", "CANCELLED", "CANCELED", "VOIDED"})

_EXPIRED = frozenset({"EXPIRED"})
_PENDING = frozenset({"PENDING", "INACTIVE", "PROCESSING"})

_TOP_UP_STATUSES: dict[str, TopUpOutcome] = {
    **dict.fromkeys(_SETTLED, TopUpOutcome.SETTLED),
    **dict.fromkeys(_FAILED, TopUpOutcome.FAILED),
    **dict.fromkeys(_EXPIRED, TopUpOutcome.EXPIRED),
    **dict.fromkeys(_PENDING, TopUpOutcome.PENDING),
}

_PAYOUT_STATUSES: dict[str, PayoutCallbackOutcome] = {
    **dict.fromkeys(_SETTLED, PayoutCallbackOutcome.SETTLED),
    **dict.fromkeys(_FAILED, PayoutCallbackOutcome.FAILED),
    **dict.fromkeys(_PENDING, PayoutCallbackOutcome.PENDING),
}

#: The internal envelope speaks the sandbox's own lowercase vocabulary, which is
#: narrower than the provider's and is kept separate so a rename upstream cannot
#: silently change what these fixtures mean.
_INTERNAL_TOP_UP_STATUSES: dict[str, TopUpOutcome] = {
    "settlement": TopUpOutcome.SETTLED,
    "capture": TopUpOutcome.SETTLED,
    "deny": TopUpOutcome.FAILED,
    "cancel": TopUpOutcome.FAILED,
    "failure": TopUpOutcome.FAILED,
    "expire": TopUpOutcome.EXPIRED,
    "pending": TopUpOutcome.PENDING,
}

_INTERNAL_PAYOUT_STATUSES: dict[str, PayoutCallbackOutcome] = {
    "settled": PayoutCallbackOutcome.SETTLED,
    "rejected": PayoutCallbackOutcome.FAILED,
    "failed": PayoutCallbackOutcome.FAILED,
    "deny": PayoutCallbackOutcome.FAILED,
    "pending": PayoutCallbackOutcome.PENDING,
}


@dataclass(frozen=True)
class _Fields:
    """The provider's own identifiers and outcome, read out of one envelope.

    One shape for both flat and nested callbacks, so the two parse methods differ
    only in the domain event they build and never in how they read a body.

    `reference` is the reference this platform minted and the gateway echoes
    back. `gateway_identifier` is the gateway's own identifier for the object,
    which is what a submission stores and therefore what a payout callback must
    be matched on; it is absent from an event that never names one.
    """

    event_id: str
    reference: str
    gateway_identifier: str | None
    status: str
    amount: int | None
    currency: str | None
    paid_at: datetime | None
    failure_reason: str


class XenditProvider(PaymentProvider):
    """The Xendit adapter, in sandbox or live mode as configured."""

    name = "xendit"

    def __init__(
        self,
        *,
        secret: str | None = None,
        webhook_token: str | None = None,
        mode: str | None = None,
    ) -> None:
        """Build an adapter from explicit arguments or from configuration.

        The secret is read from settings by default so it never appears at a call
        site. An empty secret is refused rather than defaulted, because the
        signature is the authentication on these endpoints and an HMAC under an
        empty key is computable by anyone who can read this repository.
        """
        resolved_secret = secret if secret is not None else settings.XENDIT_SECRET_KEY
        if not resolved_secret:
            raise ImproperlyConfigured(
                "XENDIT_SECRET_KEY is empty. Webhook signatures cannot be verified "
                "without it, so the adapter refuses to start."
            )
        resolved_mode = mode if mode is not None else settings.XENDIT_MODE
        if resolved_mode not in (SANDBOX_MODE, LIVE_MODE):
            raise ImproperlyConfigured(
                f"XENDIT_MODE must be {SANDBOX_MODE!r} or {LIVE_MODE!r}, got "
                f"{resolved_mode!r}. Whether the platform calls the gateway for "
                "real is a configuration decision, never an inference."
            )
        self._secret = resolved_secret
        self._webhook_token = (
            webhook_token if webhook_token is not None else settings.XENDIT_WEBHOOK_TOKEN
        )
        self._mode = resolved_mode

    @property
    def is_live(self) -> bool:
        """Whether instructions are issued by calling the gateway for real."""
        return self._mode == LIVE_MODE

    def verify(self, *, raw_body: bytes, credentials: CallbackCredentials) -> None:
        """Refuse a callback that authenticates by neither accepted mechanism.

        The token is checked first because it is the cheaper comparison and
        because the dashboard sends nothing else. Passing the token means the
        sender is the provider; it says nothing about the body, which is why the
        signature path exists and why a body signed with a stale timestamp is
        still refused.
        """
        if credentials.callback_token and self._webhook_token:
            if hmac.compare_digest(self._webhook_token, credentials.callback_token):
                return

        if credentials.signature and credentials.timestamp:
            if not timestamp_is_fresh(credentials.timestamp):
                raise SignatureError("The callback timestamp is outside the accepted window.")
            expected = sign(
                self._secret,
                timestamp=credentials.timestamp,
                raw_body=raw_body,
            )
            if hmac.compare_digest(expected, credentials.signature):
                return

        raise SignatureError("The callback authentication did not match.")

    def parse_top_up(self, payload: dict[str, Any]) -> TopUpEvent:
        """Normalise a top-up callback from any supported envelope.

        An unknown status raises rather than defaulting to pending: a status the
        adapter has never seen is a change upstream, and treating it as "keep
        waiting" would leave a customer's money unresolved with nothing to alert
        anyone.
        """
        envelope = envelope_of(payload)
        if envelope is Envelope.INTERNAL:
            return _internal_top_up(payload)

        fields = _callback_fields(payload, envelope)
        outcome = _map_status(fields.status, _TOP_UP_STATUSES, "top-up")
        return TopUpEvent(
            event_id=fields.event_id,
            event_type=f"payment.{outcome.value}",
            gateway_reference=fields.reference,
            outcome=outcome,
            amount=_require_amount(fields.amount),
            currency=_require_currency(fields.currency),
            paid_at=fields.paid_at,
        )

    def parse_payout(self, payload: dict[str, Any]) -> PayoutEvent:
        """Normalise a payout callback from any supported envelope.

        The anchor is the gateway's own identifier, because that is what a
        submission stored and therefore the only string a callback can be matched
        against. The reference this platform minted is carried alongside it for
        reconciliation and audit. An event that names no gateway identifier is
        refused: without one there is nothing the stored withdrawal could be
        matched against.
        """
        envelope = envelope_of(payload)
        if envelope is Envelope.INTERNAL:
            return _internal_payout(payload)

        fields = _callback_fields(payload, envelope)
        outcome = _map_status(fields.status, _PAYOUT_STATUSES, "payout")
        return PayoutEvent(
            event_id=fields.event_id,
            event_type=f"payout.{outcome.value}",
            provider_reference=_require_gateway_identifier(fields.gateway_identifier),
            outcome=outcome,
            failure_reason=fields.failure_reason,
            caller_reference=fields.reference,
        )

    def submit_payout(
        self,
        *,
        amount: int,
        destination: Any,
        reference: str,
        idempotency_key: str,
    ) -> PayoutResult:
        """Ask the gateway to send this withdrawal to the destination.

        Three answers are possible and only one of them justifies returning the
        money: a refusal proves the payout was never taken, while a server fault
        and a lost response prove nothing at all. So a refusal is `REJECTED` and
        everything else that is not a clear acceptance is `UNKNOWN`, which is the
        state that leaves funds in clearing for a human rather than guessing.

        Nothing here raises. A caller forced to catch would be deciding what a
        failure means for the ledger at the edge, which is where that decision is
        least informed.

        The idempotency key is forwarded to the gateway so that a retry after a
        lost response cannot pay the same person twice; it is the same key the
        caller already stored, so a reconciliation run and the gateway agree on
        which request this was.

        The wait is bounded by the configured submission timeout rather than the
        general gateway timeout, because reaching it is what turns this call into
        the unknown case: the money is left in clearing and a reconciliation run
        resolves it, which is only safe while the bound is the declared one.
        """
        if not self.is_live:
            # Local development and the test suite must exercise the whole flow
            # without a reachable gateway, so the acceptance is issued here and
            # the reference echoes the caller's own, which keeps a sandbox payout
            # traceable to the row that asked for it.
            return PayoutResult(
                outcome=PayoutOutcome.ACCEPTED,
                provider_reference=f"sandbox-{reference}",
            )

        body = json.dumps(
            {
                "external_id": reference,
                "amount": amount,
                "bank_code": destination.bank_code,
                "account_number": destination.account_number,
                "account_holder_name": destination.account_holder_name,
                "description": "Questly withdrawal",
            }
        ).encode()
        request = urllib.request.Request(
            DISBURSEMENT_API_URL,
            data=body,
            headers={
                "Authorization": _basic_auth(self._secret),
                "Content-Type": "application/json",
                "X-IDEMPOTENCY-KEY": idempotency_key,
            },
            method="POST",
        )
        try:
            with urllib.request.urlopen(
                request, timeout=settings.WITHDRAWAL_SUBMIT_TIMEOUT_SECONDS
            ) as response:
                answer = json.loads(response.read().decode())
        except urllib.error.HTTPError as exc:
            return _submission_refusal(exc)
        except (urllib.error.URLError, TimeoutError, OSError, json.JSONDecodeError) as exc:
            # The request may have been received and acted on, so this is the case
            # the `unknown` state exists for: no reversal, no settlement, and a
            # reconciliation run against the idempotency key.
            logger.warning("Gateway payout submission failed: %s", exc)
            return PayoutResult(
                outcome=PayoutOutcome.UNKNOWN,
                failure_reason="gateway_unreachable",
            )
        return _submission_answer(answer)

    def payment_instructions(
        self, *, amount: int, method: str, reference: str
    ) -> dict[str, object]:
        """Return the instructions for a top-up, in the configured mode.

        The caller's `reference` is what the gateway echoes back, so the callback
        can be matched to the payment row that asked for it.
        """
        if self.is_live:
            return self._live_instructions(amount=amount, method=method, reference=reference)
        return _sandbox_instructions(amount=amount, method=method)

    def _live_instructions(self, *, amount: int, method: str, reference: str) -> dict[str, object]:
        """Create an invoice at the gateway and return its payment page.

        Every method resolves to the same hosted invoice page: the gateway renders
        the QRIS code, the virtual account, or the e-wallet prompt on that page,
        so the client always receives a link rather than a locally invented QR
        string. A call that fails is refused, never approximated, because an
        instruction the gateway does not know about can never settle.
        """
        body = json.dumps(
            {
                "external_id": reference,
                "amount": amount,
                "currency": "IDR",
                "description": "Questly top-up",
            }
        ).encode()
        request = urllib.request.Request(
            INVOICE_API_URL,
            data=body,
            headers={
                "Authorization": _basic_auth(self._secret),
                "Content-Type": "application/json",
            },
            method="POST",
        )
        try:
            with urllib.request.urlopen(
                request, timeout=settings.XENDIT_REQUEST_TIMEOUT_SECONDS
            ) as response:
                created = json.loads(response.read().decode())
        except urllib.error.HTTPError as exc:
            # The provider's own error body is the only useful diagnostic, and it
            # is not secret: it describes a refused request, not a credential.
            detail = exc.read().decode(errors="replace")[:500]
            logger.warning("Gateway refused the invoice request: %s %s", exc.code, detail)
            raise _dependency_unavailable() from exc
        except (urllib.error.URLError, TimeoutError, json.JSONDecodeError) as exc:
            logger.warning("Gateway invoice request failed: %s", exc)
            raise _dependency_unavailable() from exc

        invoice_url = str(created.get("invoice_url") or "")
        if not invoice_url:
            logger.warning("Gateway returned an invoice without a payment URL: %s", created)
            raise _dependency_unavailable()
        return {
            "type": method,
            "qr_string": None,
            "deep_link": invoice_url,
            "display_text": "Open the payment page to complete the top-up.",
        }


def _submission_refusal(exc: urllib.error.HTTPError) -> PayoutResult:
    """Turn the gateway's error answer to a submission into a normalised result.

    A refusal names a reason the destination can be fixed for, so it is reported
    as a rejection. A fault on the gateway's side says nothing about whether the
    payout was taken, so it is reported as unknown and a human decides.
    """
    raw = exc.read().decode(errors="replace")[:500]
    if exc.code >= 500:
        logger.warning("Gateway could not take the payout: %s %s", exc.code, raw)
        return PayoutResult(
            outcome=PayoutOutcome.UNKNOWN,
            failure_reason="gateway_error",
            failure_detail=raw,
        )
    code, message = _error_fields(raw)
    logger.warning("Gateway refused the payout: %s %s", exc.code, raw)
    return PayoutResult(
        outcome=PayoutOutcome.REJECTED,
        failure_reason=_declared_reason(code),
        failure_detail=message,
    )


def _error_fields(raw: str) -> tuple[str, str]:
    """Read the gateway's error code and the sentence it answered with.

    The code is returned as the gateway wrote it, because it is looked up in the
    table that decides which declared reason a refusal gets; the sentence is what a
    person reads beside that reason.
    """
    fallback = raw[:255]
    try:
        parsed = json.loads(raw)
    except json.JSONDecodeError:
        return "", fallback
    if not isinstance(parsed, dict):
        return "", fallback
    code = str(parsed.get("error_code") or "").strip()
    message = str(parsed.get("message") or "").strip()
    return code, (message or fallback)


def _submission_answer(answer: dict[str, Any]) -> PayoutResult:
    """Read the gateway's answer to a submission, or refuse to call it an answer.

    An acceptance without an identifier cannot be reconciled later, so it is not
    an acceptance: it is the unknown case, where the payout may exist and nothing
    can match it to the row that asked for it.
    """
    status = str(answer.get("status") or "").upper()
    identifier = answer.get("id")
    if status in _ACCEPTED_SUBMISSION_STATUSES and isinstance(identifier, str) and identifier:
        return PayoutResult(
            outcome=PayoutOutcome.ACCEPTED,
            provider_reference=identifier,
        )
    if status in _REJECTED_SUBMISSION_STATUSES:
        return PayoutResult(
            outcome=PayoutOutcome.REJECTED,
            failure_reason=_declared_reason(str(answer.get("failure_code") or "")),
            failure_detail=str(answer.get("failure_code") or answer.get("message") or "")[:255],
        )
    logger.warning("Gateway answered a payout submission with %r", answer)
    return PayoutResult(
        outcome=PayoutOutcome.UNKNOWN,
        failure_reason="unreadable_answer",
    )


def _dependency_unavailable() -> ApiError:
    """Build the refusal used whenever the gateway cannot produce instructions."""
    return ApiError(
        "DEPENDENCY_UNAVAILABLE",
        "The payment gateway did not return any payment instructions.",
    )


def _basic_auth(secret: str) -> str:
    """Build the HTTP basic authentication header the invoice API expects."""
    return "Basic " + base64.b64encode(f"{secret}:".encode()).decode()


def _sandbox_instructions(*, amount: int, method: str) -> dict[str, object]:
    """Return deterministic instructions with no network call.

    A sandbox has no real QR to render, so the string encodes the amount: a test
    can assert the instruction matches the request, and a demonstration shows
    something stable.
    """
    if method == "qris":
        return {
            "type": "qris",
            "qr_string": f"00020101021226SANDBOX{amount:012d}5802ID",
            "deep_link": None,
            "display_text": "Scan the QR code with any Indonesian banking or e-wallet application.",
        }
    if method == "bank_transfer":
        return {
            "type": "bank_transfer",
            "qr_string": None,
            "deep_link": None,
            "display_text": (
                f"Transfer exactly {amount} rupiah to the sandbox virtual account shown in the app."
            ),
        }
    if method == "ewallet":
        return {
            "type": "ewallet",
            "qr_string": None,
            "deep_link": f"https://sandbox.xendit.example/pay/{amount}",
            "display_text": "Open the e-wallet app to complete the payment.",
        }
    raise ValueError(f"Unknown payment method {method!r}.")


def _callback_fields(payload: dict[str, Any], envelope: Envelope) -> _Fields:
    """Read the identifiers and status out of a flat or nested callback."""
    if envelope is Envelope.FLAT:
        source: dict[str, Any] = payload
        # A flat body carries one identifier, the gateway's own, which serves as
        # both the payout identifier and the event id.
        event_id = _require_str(payload, "id")
        gateway_identifier: str | None = event_id
        reference = _require_str(payload, "external_id")
    else:
        data = payload["data"]
        source = data
        event_id = _event_id(payload, data)
        # An event envelope names the gateway's own identifier in `payout_id`; a
        # payment event has none, which is why this is optional here and enforced
        # only where a payout needs an anchor.
        gateway_identifier = _optional_str(data.get("payout_id"))
        reference = _require_str(data, "reference_id")
    return _Fields(
        event_id=event_id,
        reference=reference,
        gateway_identifier=gateway_identifier,
        status=_require_str(source, "status").upper(),
        amount=_optional_int(source.get("amount")),
        currency=_optional_str(source.get("currency")),
        paid_at=_optional_time(source.get("paid_at") or source.get("created")),
        failure_reason=str(source.get("failure_code") or ""),
    )


def _event_id(payload: dict[str, Any], data: dict[str, Any]) -> str:
    """Return the provider's event identifier, or refuse the callback.

    The identifier is what makes a repeated delivery detectable, so inventing one
    would disable replay protection rather than tolerate a missing field: two
    deliveries of the same payment would look like two different events and both
    would be credited.
    """
    for candidate in (payload.get("id"), data.get("id"), data.get("payout_id")):
        if isinstance(candidate, str) and candidate:
            return candidate
    raise ValueError(
        "The callback carries no provider event id, so a repeated delivery could not be recognised."
    )


def _map_status[OutcomeT: (TopUpOutcome, PayoutCallbackOutcome)](
    status: str, table: dict[str, OutcomeT], kind: str
) -> OutcomeT:
    """Translate a provider status, or raise so a human reads the new value."""
    try:
        return table[status]
    except KeyError:
        raise ValueError(f"Unknown {kind} status {status!r}.") from None


def _require_amount(amount: int | None) -> int:
    """Return the callback amount, refusing a body that omits it."""
    if amount is None:
        raise ValueError("amount is required.")
    return amount


def _require_currency(currency: str | None) -> str:
    """Return the callback currency, refusing to assume one.

    Crediting rupiah against a callback denominated in something else would be a
    silent loss, so the currency is required even though the MVP has one.
    """
    if not currency:
        raise ValueError("currency is required.")
    return currency


def _require_gateway_identifier(identifier: str | None) -> str:
    """Return the gateway's own payout identifier, refusing a body without one.

    The identifier is what a stored withdrawal is matched against, so an event
    that names none cannot be reconciled to any row and is refused rather than
    stored as an unmatched event nothing can resolve.
    """
    if not identifier:
        raise ValueError("The payout callback carries no gateway identifier.")
    return identifier


def _internal_top_up(payload: dict[str, Any]) -> TopUpEvent:
    """Normalise this project's own top-up envelope."""
    status = _require_str(payload, "transaction_status")
    outcome = _map_status(status, _INTERNAL_TOP_UP_STATUSES, "transaction_status")
    return TopUpEvent(
        event_id=_require_str(payload, "event_id"),
        event_type=_require_str(payload, "event_type"),
        gateway_reference=_require_str(payload, "gateway_reference"),
        outcome=outcome,
        amount=_require_int(payload, "amount"),
        currency=_require_str(payload, "currency"),
        paid_at=_optional_time(payload.get("paid_at")),
    )


def _internal_payout(payload: dict[str, Any]) -> PayoutEvent:
    """Normalise this project's own payout envelope."""
    status = _require_str(payload, "transaction_status")
    outcome = _map_status(status, _INTERNAL_PAYOUT_STATUSES, "payout status")
    return PayoutEvent(
        event_id=_require_str(payload, "event_id"),
        event_type=_require_str(payload, "event_type"),
        provider_reference=_require_str(payload, "provider_reference"),
        outcome=outcome,
        failure_reason=str(payload.get("failure_reason") or ""),
    )


def _require_str(payload: dict[str, Any], field: str) -> str:
    """Extract a required non-empty string field from `payload`."""
    value = payload.get(field)
    if not isinstance(value, str) or not value:
        raise ValueError(f"{field} is required.")
    return value


def _require_int(payload: dict[str, Any], field: str) -> int:
    """Extract a required integer field (excluding booleans) from `payload`."""
    value = payload.get(field)
    # A bool is an int in Python, and `True` must not become 1 rupiah.
    if isinstance(value, bool) or not isinstance(value, int):
        raise ValueError(f"{field} must be an integer.")
    return value


def _optional_int(value: object) -> int | None:
    """Return an integer amount when present and well formed, else `None`."""
    if isinstance(value, bool) or not isinstance(value, int):
        return None
    return value


def _optional_str(value: object) -> str | None:
    """Return a non-empty string when present, else `None`."""
    if not isinstance(value, str) or not value:
        return None
    return value


def _optional_time(value: object) -> datetime | None:
    """Parse an ISO 8601 timestamp, or `None`.

    A settlement without a parseable time is still a settlement, so an unreadable
    value is not a refusal — but it must not be silently treated as "now" either,
    which is why the caller stores `None` and the constraint on
    `PaymentTransaction` refuses a `paid` row without one.
    """
    if not isinstance(value, str) or not value:
        return None
    try:
        return datetime.fromisoformat(value.replace("Z", "+00:00")).astimezone(UTC)
    except ValueError:
        return None
