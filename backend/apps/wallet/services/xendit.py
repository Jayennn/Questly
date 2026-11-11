"""Xendit adapter.

The only module that knows Xendit exists. Everything above it deals in `TopUp`
rows, so replacing the gateway means replacing this file rather than editing the
wallet.

Three things about the gateway shape this code:

- **It is asynchronous.** Creating an invoice returns immediately; the money is
  known to have arrived only when a callback says so. Nothing here credits a
  balance.
- **It retries callbacks up to six times.** Every callback is therefore a
  candidate duplicate, and the caller must be idempotent. The idempotency key is
  the invoice id, which is stable across retries.
- **It authenticates callbacks with a shared token in a header, not a
  signature.** The token is compared in constant time; a `==` here would leak
  the expected value one byte at a time to a caller willing to measure.

The HTTP call is `urllib` rather than a client library: one POST does not justify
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

# Xendit's invoice endpoint. The same URL serves sandbox and live; which one you
# reach is decided by the key, not the host.
INVOICES_PATH = "/v2/invoices"

# The header Xendit puts its configured callback token in.
CALLBACK_TOKEN_HEADER = "x-callback-token"

# Invoice statuses, as the gateway spells them.
PAID = "PAID"
EXPIRED = "EXPIRED"


def is_configured() -> bool:
    return bool(settings.XENDIT_SECRET_KEY)


def _authorization() -> str:
    """Xendit's scheme: HTTP Basic, secret key as username, empty password."""
    if not is_configured():
        raise ServiceError("The payment gateway is not configured", 503)
    raw = f"{settings.XENDIT_SECRET_KEY}:".encode()
    return f"Basic {base64.b64encode(raw).decode()}"


def _get(path: str) -> dict[str, Any]:
    """GET JSON from the gateway, translating failures like `_post` does."""
    url = f"{settings.XENDIT_API_URL}{path}"
    request = urllib.request.Request(url, method="GET")
    request.add_header("Authorization", _authorization())
    request.add_header("Accept", "application/json")

    try:
        with urllib.request.urlopen(request, timeout=30) as response:
            return json.loads(response.read().decode())
    except urllib.error.HTTPError as exc:
        detail = exc.read().decode(errors="replace")
        logger.error("Xendit refused GET %s (%s): %s", path, exc.code, detail)
        raise ServiceError("The payment gateway refused the request", 502) from exc
    except urllib.error.URLError as exc:
        logger.error("Xendit unreachable at %s: %s", url, exc.reason)
        raise ServiceError("The payment gateway is unreachable", 503) from exc
    except json.JSONDecodeError as exc:
        logger.error("Xendit returned something that is not JSON: %s", exc)
        raise ServiceError(
            "The payment gateway returned an unreadable answer", 502
        ) from exc


def _post(path: str, payload: Mapping[str, Any]) -> dict[str, Any]:
    """POST JSON to the gateway and return the decoded answer.

    Errors are translated rather than propagated: an `HTTPError` carries the
    gateway's response body, which can quote the request, so the body goes to the
    log and the client gets a message that says what happened without repeating
    it.
    """
    url = f"{settings.XENDIT_API_URL}{path}"
    request = urllib.request.Request(
        url,
        data=json.dumps(payload).encode(),
        method="POST",
    )
    request.add_header("Authorization", _authorization())
    request.add_header("Content-Type", "application/json")
    request.add_header("Accept", "application/json")

    try:
        with urllib.request.urlopen(request, timeout=30) as response:
            return json.loads(response.read().decode())
    except urllib.error.HTTPError as exc:
        detail = exc.read().decode(errors="replace")
        logger.error("Xendit refused %s (%s): %s", path, exc.code, detail)
        raise ServiceError(
            "The payment gateway refused the request",
            502,
        ) from exc
    except urllib.error.URLError as exc:
        logger.error("Xendit unreachable at %s: %s", url, exc.reason)
        raise ServiceError("The payment gateway is unreachable", 503) from exc
    except json.JSONDecodeError as exc:
        logger.error("Xendit returned something that is not JSON: %s", exc)
        raise ServiceError(
            "The payment gateway returned an unreadable answer", 502
        ) from exc


def create_invoice(
    *,
    external_id: str,
    amount: Any,
    description: str,
    payer_email: str = "",
    success_url: str = "",
    failure_url: str = "",
) -> dict[str, Any]:
    """Ask the gateway for a payable invoice.

    `external_id` is ours and is echoed back on every callback, so it is the
    join key even if the callback arrives out of order or for an invoice we
    have already settled.
    """
    payload: dict[str, Any] = {
        "external_id": external_id,
        "amount": int(amount),
        "currency": "IDR",
        "description": description,
        # Our own expiry, not the gateway's 24-hour default: a pending top-up
        # that nobody pays should stop being payable within the hour.
        "invoice_duration": settings.XENDIT_INVOICE_TTL_SECONDS,
    }
    if payer_email:
        payload["payer_email"] = payer_email
    if success_url:
        payload["success_redirect_url"] = success_url
    if failure_url:
        payload["failure_redirect_url"] = failure_url

    invoice = _post(INVOICES_PATH, payload)

    if not invoice.get("id") or not invoice.get("invoice_url"):
        logger.error("Xendit invoice response missing id or url: %s", invoice)
        raise ServiceError("The payment gateway returned an incomplete invoice", 502)

    return invoice


def verify_callback(headers: Mapping[str, str]) -> None:
    """Refuse a callback that did not come from the gateway.

    Without this check the endpoint is a public "credit any wallet" button: the
    payload names the invoice and the amount, and nothing else proves who sent
    it.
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
    """The invoice status a callback reports, uppercased for comparison."""
    return str(payload.get("status", "")).upper()


def fetch_invoice(invoice_id: str) -> dict[str, Any]:
    """The gateway's own view of one invoice.

    Reconciliation reads this rather than trusting our row: a callback can be
    lost, delivered late, or never sent, and the gateway's answer is the only
    one that settles the question of whether the money arrived.
    """
    return _get(f"{INVOICES_PATH}/{urllib.parse.quote(invoice_id, safe='')}")
