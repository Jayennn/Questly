"""Xendit sandbox adapter.

The only file that knows Xendit's wire format. Its job is to turn a provider
body into the normalised events of `base.py` and to turn a top-up request into
the payment instructions returned to the caller.

The signature scheme is the sandbox's own: `HMAC-SHA256` over
`timestamp + "." + raw_body`, hex encoded, which is what `base.sign` produces.
A live integration would swap `verify` for Xendit's callback verification scheme
and change nothing else, because nothing outside this file reads a Xendit field.
"""

from __future__ import annotations

import base64
import hmac
import json
import urllib.error
import urllib.request
import uuid
from datetime import UTC, datetime
from typing import Any

from django.conf import settings
from django.core.exceptions import ImproperlyConfigured

from apps.accounts.exceptions import ApiError
from apps.wallet.providers.base import (
    PaymentProvider,
    PayoutCallbackOutcome,
    PayoutEvent,
    SignatureError,
    TopUpEvent,
    TopUpOutcome,
    sign,
    timestamp_is_fresh,
)

#: Sandbox `transaction_status` values that mean the money arrived. `capture` is
#: included because a card payment captures before it settles.
_SUCCESS_STATUSES = frozenset({"settlement", "capture"})

#: Values that mean it will never arrive.
_FAILURE_STATUSES = frozenset({"deny", "cancel", "expire", "failure"})

#: The same for a payout, whose vocabulary is narrower.
_PAYOUT_FAILURE_STATUSES = frozenset({"rejected", "failed", "deny"})


class XenditSandbox(PaymentProvider):
    """The sandbox provider supporting deterministic local tests and live Xendit API calls."""

    name = "xendit"

    def __init__(
        self,
        secret: str | None = None,
        webhook_token: str | None = None,
        live: bool | None = None,
    ) -> None:
        """Initialise the adapter with explicit or configured credentials."""
        # Read from settings so the secret never appears in a call site, and so a
        # test can inject one without touching the environment.
        resolved = secret if secret is not None else settings.XENDIT_SECRET_KEY
        if not resolved:
            # Fail closed. The signature *is* the authentication on these
            # endpoints, and `HMAC` with an empty key is computable by anyone who
            # reads this repository. Refusing at construction turns a silently
            # forgeable webhook into a startup error.
            raise ImproperlyConfigured(
                "XENDIT_SECRET_KEY is empty. Webhook signatures cannot be "
                "verified without it, so the adapter refuses to start."
            )
        self._secret = resolved
        self._webhook_token = (
            webhook_token
            if webhook_token is not None
            else getattr(settings, "XENDIT_WEBHOOK_TOKEN", "")
        )
        self._live = (
            live
            if live is not None
            else bool(
                getattr(settings, "XENDIT_LIVE_SANDBOX", False) and resolved.startswith("xnd_")
            )
        )

    def verify(
        self,
        *,
        raw_body: bytes,
        signature: str = "",
        timestamp: str = "",
        callback_token: str = "",
    ) -> None:
        """Refuse a callback that fails both native webhook token and HMAC signature checks."""
        # 1. Native Xendit dashboard verification token check via `x-callback-token` header.
        if callback_token and self._webhook_token:
            if hmac.compare_digest(self._webhook_token, callback_token):
                return

        # 2. HMAC-SHA256 signature verification over `timestamp + "." + raw_body`.
        if signature and timestamp:
            if not timestamp_is_fresh(timestamp):
                raise SignatureError("The callback timestamp is outside the accepted window.")
            expected = sign(self._secret, timestamp=timestamp, raw_body=raw_body)
            if hmac.compare_digest(expected, signature or ""):
                return

        raise SignatureError("The callback authentication did not match.")

    def parse_top_up(self, payload: dict[str, Any]) -> TopUpEvent:
        """Normalise a top-up callback.

        Accepts both the internal event envelope and the native Xendit invoice and
        QR callbacks, so one handler covers what the dashboard actually sends.
        """
        # Handle native Xendit QR code callbacks (`event: "qr.payment"`).
        if payload.get("event") == "qr.payment" and isinstance(payload.get("data"), dict):
            data = payload["data"]
            event_id = str(payload.get("id") or data.get("id") or uuid.uuid4())
            ref = _require_str(data, "reference_id")
            st = str(data.get("status") or "").upper()
            outcome = (
                TopUpOutcome.SETTLED
                if st in ("COMPLETED", "SETTLED", "SUCCEEDED", "PAID")
                else TopUpOutcome.PENDING
            )
            amount = _require_int(data, "amount")
            currency = str(data.get("currency") or "IDR")
            paid_at = _optional_time(data.get("created"))
            return TopUpEvent(
                event_id=event_id,
                event_type="payment.settled",
                gateway_reference=ref,
                outcome=outcome,
                amount=amount,
                currency=currency,
                paid_at=paid_at,
            )

        # Handle native Xendit Invoice callbacks (`external_id` + `status`).
        if "external_id" in payload and "status" in payload and "transaction_status" not in payload:
            event_id = _require_str(payload, "id")
            ref = _require_str(payload, "external_id")
            st = str(payload["status"]).upper()
            if st in ("PAID", "SETTLED"):
                outcome = TopUpOutcome.SETTLED
            elif st == "EXPIRED":
                outcome = TopUpOutcome.EXPIRED
            elif st in ("FAILED", "DENIED"):
                outcome = TopUpOutcome.FAILED
            elif st == "PENDING":
                outcome = TopUpOutcome.PENDING
            else:
                raise ValueError(f"Unknown invoice status {st!r}.")
            amount = _require_int(payload, "amount")
            currency = str(payload.get("currency") or "IDR")
            paid_at = _optional_time(payload.get("paid_at"))
            return TopUpEvent(
                event_id=event_id,
                event_type="payment.settled",
                gateway_reference=ref,
                outcome=outcome,
                amount=amount,
                currency=currency,
                paid_at=paid_at,
            )

        event_type = _require_str(payload, "event_type")
        status = _require_str(payload, "transaction_status")

        if status in _SUCCESS_STATUSES:
            outcome = TopUpOutcome.SETTLED
        elif status in _FAILURE_STATUSES:
            outcome = TopUpOutcome.EXPIRED if status == "expire" else TopUpOutcome.FAILED
        elif status == "pending":
            outcome = TopUpOutcome.PENDING
        else:
            raise ValueError(f"Unknown transaction_status {status!r}.")

        return TopUpEvent(
            event_id=_require_str(payload, "event_id"),
            event_type=event_type,
            gateway_reference=_require_str(payload, "gateway_reference"),
            outcome=outcome,
            amount=_require_int(payload, "amount"),
            currency=_require_str(payload, "currency"),
            paid_at=_optional_time(payload.get("paid_at")),
        )

    def parse_payout(self, payload: dict[str, Any]) -> PayoutEvent:
        """Normalise a payout callback.

        Accepts both the internal event envelope and the native Xendit disbursement
        and payout callbacks, so one handler covers what the dashboard actually sends.
        """
        # Handle native Xendit v3 payout callbacks (`event: "v3_payout.succeeded"`).
        if str(payload.get("event") or "").startswith("v3_payout") and isinstance(
            payload.get("data"), dict
        ):
            data = payload["data"]
            event_id = str(data.get("payout_id") or payload.get("id") or uuid.uuid4())
            ref = str(data.get("reference_id") or "")
            st = str(data.get("status") or "").upper()
            if st in ("SUCCEEDED", "COMPLETED", "SETTLED"):
                outcome = PayoutCallbackOutcome.SETTLED
            elif st in ("FAILED", "REJECTED"):
                outcome = PayoutCallbackOutcome.FAILED
            else:
                outcome = PayoutCallbackOutcome.PENDING
            return PayoutEvent(
                event_id=event_id,
                event_type="payout.settled",
                provider_reference=ref,
                outcome=outcome,
                failure_reason=str(data.get("failure_code") or ""),
            )

        # Handle native Xendit disbursement callbacks.
        if "external_id" in payload and "status" in payload and "transaction_status" not in payload:
            event_id = _require_str(payload, "id")
            ref = _require_str(payload, "external_id")
            st = str(payload["status"]).upper()
            if st in ("COMPLETED", "SETTLED", "SUCCEEDED"):
                outcome = PayoutCallbackOutcome.SETTLED
            elif st in ("FAILED", "REJECTED"):
                outcome = PayoutCallbackOutcome.FAILED
            elif st == "PENDING":
                outcome = PayoutCallbackOutcome.PENDING
            else:
                raise ValueError(f"Unknown disbursement status {st!r}.")
            return PayoutEvent(
                event_id=event_id,
                event_type="payout.settled",
                provider_reference=ref,
                outcome=outcome,
                failure_reason=str(payload.get("failure_code") or ""),
            )

        event_type = _require_str(payload, "event_type")
        status = _require_str(payload, "transaction_status")

        if status == "settled":
            outcome = PayoutCallbackOutcome.SETTLED
        elif status in _PAYOUT_FAILURE_STATUSES:
            outcome = PayoutCallbackOutcome.FAILED
        elif status == "pending":
            outcome = PayoutCallbackOutcome.PENDING
        else:
            raise ValueError(f"Unknown payout status {status!r}.")

        return PayoutEvent(
            event_id=_require_str(payload, "event_id"),
            event_type=event_type,
            provider_reference=_require_str(payload, "provider_reference"),
            outcome=outcome,
            failure_reason=str(payload.get("failure_reason") or ""),
        )

    def payment_instructions(self, *, amount: int, method: str) -> dict[str, object]:
        """Return the payment instructions for a top-up request.

        Calls the live Xendit Invoice API when live credentials are configured,
        and otherwise issues deterministic sandbox instructions with no network
        call, so tests never depend on the gateway being reachable.
        """
        if self._live:
            return self._issue_live_instructions(amount=amount, method=method)

        if method == "qris":
            return {
                "type": "qris",
                "qr_string": f"00020101021226SANDBOX{amount:012d}5802ID",
                "deep_link": None,
                "display_text": (
                    "Scan the QR code with any Indonesian banking or e-wallet application."
                ),
            }
        if method == "bank_transfer":
            return {
                "type": "bank_transfer",
                "qr_string": None,
                "deep_link": None,
                "display_text": (
                    f"Transfer exactly {amount} rupiah to the sandbox virtual "
                    "account shown in the app."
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

    def _issue_live_instructions(self, *, amount: int, method: str) -> dict[str, object]:
        """Call the live Xendit Invoice API to generate payment instructions."""
        external_id = f"gw:{uuid.uuid4()}"
        auth_header = "Basic " + base64.b64encode(f"{self._secret}:".encode()).decode()
        req_body = json.dumps(
            {
                "external_id": external_id,
                "amount": amount,
                "currency": "IDR",
                "description": "Questly top-up",
            }
        ).encode()

        req = urllib.request.Request(
            "https://api.xendit.co/v2/invoices",
            data=req_body,
            headers={
                "Authorization": auth_header,
                "Content-Type": "application/json",
            },
            method="POST",
        )
        try:
            with urllib.request.urlopen(req, timeout=10) as resp:
                resp_data = json.loads(resp.read().decode())
                invoice_url = str(resp_data.get("invoice_url") or "")
                return {
                    "type": method,
                    "deep_link": invoice_url or None,
                    "qr_string": invoice_url or None,
                    "display_text": f"Complete payment via Xendit invoice: {invoice_url}",
                }
        except (
            urllib.error.URLError,
            urllib.error.HTTPError,
            TimeoutError,
            json.JSONDecodeError,
        ) as exc:
            raise ApiError(
                "DEPENDENCY_UNAVAILABLE",
                "The payment gateway did not return any payment instructions.",
            ) from exc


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
