"""Xendit adapter — QRIS payment requests.

The only module that knows Xendit exists. Everything above it deals in `TopUp`
rows, so replacing the gateway means replacing this file rather than editing the
wallet.

**Why payment requests and not invoices.** An invoice sends the payer to a page
Xendit hosts, which means leaving the app to top up. A payment request returns
the payment instrument itself — for QRIS, the QR payload — so the code can be
drawn on our own screen. That is the whole reason this module talks to
`/v3/payment_requests`.

Three things about the gateway shape this code:

- **It is asynchronous.** Creating a request returns `REQUIRES_ACTION`; the money
  is known to have arrived only when the status becomes `SUCCEEDED`, whether we
  learn that from a callback or by asking. Nothing here credits a balance.
- **It retries callbacks up to six times.** Every callback is therefore a
  candidate duplicate, and the caller must be idempotent. The idempotency key is
  the payment request id, which is stable across retries.
- **It authenticates callbacks with a shared token in a header, not a
  signature.** The token is compared in constant time; `==` would leak the
  expected value one byte at a time to a caller willing to measure.

The HTTP call is `urllib` rather than a client library: two verbs do not justify
a dependency, and the standard library is already a place an exception cannot
hide.
"""

import base64
import hmac
import json
import logging
import urllib.error
import urllib.parse
import urllib.request
from collections.abc import Mapping
from typing import Any

from django.conf import settings

from config.errors import ServiceError

logger = logging.getLogger(__name__)

PAYMENT_REQUESTS_PATH = "/v3/payment_requests"

# Xendit versions this API by header. Sending the version we were written
# against means a later default cannot silently change a field's meaning.
API_VERSION = "2024-11-11"

# The header Xendit puts its configured callback token in.
CALLBACK_TOKEN_HEADER = "x-callback-token"

# The payment method this build offers. QRIS is the Indonesian standard and
# covers mobile banking and every consumer e-wallet, so one code serves almost
# everyone. Stored per row, so adding a channel later is additive.
CHANNEL_QRIS = "QRIS"

# Payment request statuses, as the gateway spells them.
REQUIRES_ACTION = "REQUIRES_ACTION"
PENDING = "PENDING"
SUCCEEDED = "SUCCEEDED"
EXPIRED = "EXPIRED"
FAILED = "FAILED"

# The descriptor that identifies the QR payload among a request's actions.
QR_STRING = "QR_STRING"


def is_configured() -> bool:
    return bool(settings.XENDIT_SECRET_KEY)


def _authorization() -> str:
    """Xendit's scheme: HTTP Basic, secret key as username, empty password."""
    if not is_configured():
        raise ServiceError("The payment gateway is not configured", 503)
    raw = f"{settings.XENDIT_SECRET_KEY}:".encode()
    return f"Basic {base64.b64encode(raw).decode()}"


def _request(
    method: str,
    path: str,
    payload: Mapping[str, Any] | None = None,
) -> dict[str, Any]:
    """Call the gateway and return the decoded answer.

    Errors are translated rather than propagated: an `HTTPError` carries the
    gateway's response body, which can quote the request, so the body goes to the
    log and the client gets a message that says what happened without repeating
    it.
    """
    url = f"{settings.XENDIT_API_URL}{path}"
    request = urllib.request.Request(
        url,
        data=json.dumps(payload).encode() if payload is not None else None,
        method=method,
    )
    request.add_header("Authorization", _authorization())
    request.add_header("api-version", API_VERSION)
    request.add_header("Content-Type", "application/json")
    request.add_header("Accept", "application/json")

    try:
        with urllib.request.urlopen(request, timeout=30) as response:
            return json.loads(response.read().decode())
    except urllib.error.HTTPError as exc:
        detail = exc.read().decode(errors="replace")
        logger.error("Xendit refused %s %s (%s): %s", method, path, exc.code, detail)
        raise ServiceError("The payment gateway refused the request", 502) from exc
    except urllib.error.URLError as exc:
        logger.error("Xendit unreachable at %s: %s", url, exc.reason)
        raise ServiceError("The payment gateway is unreachable", 503) from exc
    except json.JSONDecodeError as exc:
        logger.error("Xendit returned something that is not JSON: %s", exc)
        raise ServiceError(
            "The payment gateway returned an unreadable answer", 502
        ) from exc


def qr_string_from(request: Mapping[str, Any]) -> str:
    """Pull the QR payload out of a payment request's actions.

    The payload lives in `actions[]` rather than a top-level field, because the
    same array carries virtual account numbers and redirect URLs for other
    channels. Reading it by descriptor means adding a channel later does not
    require guessing which field holds the instrument.
    """
    for action in request.get("actions") or []:
        if action.get("descriptor") == QR_STRING and action.get("value"):
            return str(action["value"])
    return ""


def create_qris_payment(
    *,
    reference_id: str,
    amount: Any,
    expires_at: str,
    description: str = "",
) -> dict[str, Any]:
    """Ask the gateway for a payable QRIS code.

    `reference_id` is ours and is echoed back on every callback, so it is the
    join key even if a callback arrives out of order.
    """
    payload: dict[str, Any] = {
        "reference_id": reference_id,
        "type": "PAY",
        "country": "ID",
        "currency": "IDR",
        "request_amount": int(amount),
        "channel_code": CHANNEL_QRIS,
        "channel_properties": {"expires_at": expires_at},
    }
    if description:
        payload["description"] = description

    request = _request("POST", PAYMENT_REQUESTS_PATH, payload)

    if not request.get("payment_request_id"):
        logger.error("Xendit payment request missing an id: %s", request)
        raise ServiceError("The payment gateway returned an incomplete request", 502)
    if not qr_string_from(request):
        # A request with no QR payload cannot be shown, and a row we cannot show
        # is a row the user will stare at forever.
        logger.error("Xendit payment request has no QR action: %s", request)
        raise ServiceError("The payment gateway returned no QR code", 502)

    return request


def fetch_payment_request(payment_request_id: str) -> dict[str, Any]:
    """The gateway's own view of one payment request.

    Reconciliation reads this rather than trusting our row: a callback can be
    lost, delivered late, or never sent, and the gateway's answer is the only one
    that settles the question of whether the money arrived.
    """
    quoted = urllib.parse.quote(payment_request_id, safe="")
    return _request("GET", f"{PAYMENT_REQUESTS_PATH}/{quoted}")


def simulate_payment(payment_request_id: str, amount: Any) -> dict[str, Any]:
    """Mark a payment request paid without any money moving.

    Test mode only. Guarded here as well as at the endpoint, because this is the
    one function in the codebase that can create money out of nothing, and a
    second guard costs a line.
    """
    if settings.XENDIT_MODE != "test":
        raise ServiceError("Simulated payments are only available in test mode", 403)

    quoted = urllib.parse.quote(payment_request_id, safe="")
    return _request(
        "POST",
        f"{PAYMENT_REQUESTS_PATH}/{quoted}/simulate",
        {"amount": int(amount)},
    )


def verify_callback(headers: Mapping[str, str]) -> None:
    """Refuse a callback that did not come from the gateway.

    Without this check the endpoint is a public "credit any wallet" button: the
    payload names the payment request and the amount, and nothing else proves who
    sent it.
    """
    expected = settings.XENDIT_WEBHOOK_TOKEN
    if not expected:
        # Failing closed. An endpoint that accepts unverified callbacks when the
        # token is missing is worse than one that is down.
        logger.error("XENDIT_WEBHOOK_TOKEN is not set; refusing every callback")
        raise ServiceError("The payment gateway is not configured", 503)

    received = headers.get(CALLBACK_TOKEN_HEADER, "")
    if not hmac.compare_digest(received, expected):
        raise ServiceError("Invalid callback token", 401)


def callback_status(payload: Mapping[str, Any]) -> str:
    """The payment status a callback reports, uppercased for comparison.

    The status sits in `data`, not at the top level: the envelope is
    `{event, business_id, created, data}` and only `data` describes the payment.
    """
    data = payload.get("data")
    if not isinstance(data, Mapping):
        return ""
    return str(data.get("status", "")).upper()
