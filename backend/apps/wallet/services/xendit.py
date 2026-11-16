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

from config.errors import ErrorCode, ServiceError

logger = logging.getLogger(__name__)

PAYMENT_REQUESTS_PATH = "/v3/payment_requests"
PAYOUTS_PATH = "/v3/payouts"

# Payouts are versioned separately from payments: the header value differs, so
# each call site names the version it was written against rather than one
# constant pretending to cover both.
PAYOUT_API_VERSION = "2025-09-01"

# Xendit versions this API by header. Sending the version we were written
# against means a later default cannot silently change a field's meaning.
API_VERSION = "2024-11-11"

# The header Xendit puts its configured callback token in.
CALLBACK_TOKEN_HEADER = "x-callback-token"

# The payment method this build offers. QRIS is the Indonesian standard and
# covers mobile banking and every consumer e-wallet, so one code serves almost
# everyone. Stored per row, so adding a channel later is additive.
CHANNEL_QRIS = "QRIS"

# Payout statuses, as the gateway spells them. The full set from the v3 payout
# webhook contract: ACCEPTED, PENDING_COMPLIANCE_ASSESSMENT, REJECTED, ROUTING,
# REQUESTED, READY, LOCKED, EXPIRED, FAILED, SUCCEEDED, CANCELLED, REVERSED.
# Only the terminal ones are named here; the in-flight ones need no constant
# because the correct action for all of them is the same — do nothing and let the
# next callback or the sweep decide.
PAYOUT_ACCEPTED = "ACCEPTED"
PAYOUT_SUCCEEDED = "SUCCEEDED"
PAYOUT_FAILED = "FAILED"
PAYOUT_REVERSED = "REVERSED"
PAYOUT_REJECTED = "REJECTED"
PAYOUT_CANCELLED = "CANCELLED"
PAYOUT_EXPIRED = "EXPIRED"
PAYOUT_PENDING_COMPLIANCE = "PENDING_COMPLIANCE_ASSESSMENT"

# The payout statuses after which no money will ever move again, and the funds
# must therefore go back to the user. `REVERSED` is handled separately because it
# is terminal in the opposite direction: the money left and then came back.
PAYOUT_TERMINAL_FAILURES = frozenset(
    {PAYOUT_FAILED, PAYOUT_REJECTED, PAYOUT_CANCELLED, PAYOUT_EXPIRED}
)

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
        raise ServiceError(
            "The payment gateway is not configured",
            503,
            code=ErrorCode.PAYMENT_GATEWAY_NOT_CONFIGURED,
        )
    raw = f"{settings.XENDIT_SECRET_KEY}:".encode()
    return f"Basic {base64.b64encode(raw).decode()}"


def _request(
    method: str,
    path: str,
    payload: Mapping[str, Any] | None = None,
    *,
    api_version: str = API_VERSION,
    idempotency_key: str = "",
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
    request.add_header("api-version", api_version)
    request.add_header("Content-Type", "application/json")
    request.add_header("Accept", "application/json")
    if idempotency_key:
        # The gateway deduplicates on this. It is our own withdrawal id, so a
        # retried request cannot send the money twice — which is the one mistake
        # in this system that costs real money.
        request.add_header("idempotency-key", idempotency_key)

    try:
        with urllib.request.urlopen(request, timeout=30) as response:
            return json.loads(response.read().decode())
    except urllib.error.HTTPError as exc:
        detail = exc.read().decode(errors="replace")
        logger.error("Xendit refused %s %s (%s): %s", method, path, exc.code, detail)
        raise ServiceError(
            "The payment gateway refused the request",
            502,
            code=ErrorCode.PAYMENT_GATEWAY_REJECTED,
            # Carried through because a caller cannot otherwise tell a request
            # the gateway refused outright from one it may have accepted before
            # the answer was lost. See `outcome_is_unknown`.
            provider_status=exc.code,
            provider_error_code=_error_code_from(detail),
        ) from exc
    except urllib.error.URLError as exc:
        # No response at all: a timeout, a reset, or DNS. The request may still
        # have been processed, so this is the ambiguous case by construction.
        logger.error("Xendit unreachable at %s: %s", url, exc.reason)
        raise ServiceError(
            "The payment gateway is unreachable",
            503,
            code=ErrorCode.PAYMENT_GATEWAY_UNREACHABLE,
        ) from exc
    except json.JSONDecodeError as exc:
        logger.error("Xendit returned something that is not JSON: %s", exc)
        raise ServiceError(
            "The payment gateway returned an unreadable answer",
            502,
            code=ErrorCode.PAYMENT_GATEWAY_INVALID_RESPONSE,
        ) from exc


def _error_code_from(detail: str) -> str:
    """The provider's machine-readable error code from a refusal body.

    Xendit answers `{"error_code": "DUPLICATE_ERROR", "message": "..."}`. The
    status alone is not enough to classify a refusal: a 409 on a payout means
    "this idempotency key already exists", but a 409 on a payment request may
    mean `ACCOUNT_ALREADY_LINKED`, which is not a duplicate at all. The body is
    the only place that distinction lives.

    Returns "" when the body is not the shape we expect, which callers must treat
    as "unknown" rather than "no code".
    """
    try:
        parsed = json.loads(detail)
    except (json.JSONDecodeError, TypeError):
        return ""
    if not isinstance(parsed, Mapping):
        return ""
    code = parsed.get("error_code") or parsed.get("errorCode") or ""
    return str(code)


# The provider error code that means "we already have a payout for this
# idempotency key". Re-sending with the same key and body returns the original
# payout; re-sending with a different body is a bug on our side.
DUPLICATE_ERROR = "DUPLICATE_ERROR"


def outcome_is_unknown(exc: ServiceError) -> bool:
    """Whether a failed provider call might nevertheless have taken effect.

    The distinction decides whether money may be given back. A `400` is the
    gateway saying it never accepted the request, so reversing is safe and
    correct. A timeout, a `5xx`, or a `409 DUPLICATE_ERROR` all mean a payout may
    exist at the provider while we hold no id for it — reversing then credits the
    user *and* pays the bank, which is unrecoverable.

    Anything unrecognised is treated as unknown. The cost of guessing "refused"
    wrongly is a double spend; the cost of guessing "unknown" wrongly is a
    withdrawal that stays in flight until reconciliation settles it, which is
    recoverable by design.
    """
    status = exc.provider_status

    if status is None:
        # No HTTP response at all: timeout, reset, DNS. The request may have
        # been sent and processed.
        return True

    if status == 409 and exc.provider_error_code == DUPLICATE_ERROR:
        # A payout already exists under this idempotency key.
        return True

    if status >= 500:
        # The gateway failed while handling it; it may have done the work first.
        return True

    # 4xx: the gateway rejected the request before acting on it. A 409 with any
    # other error code is a real conflict (for example `ACCOUNT_ALREADY_LINKED`),
    # not evidence that our payout exists.
    return not (400 <= status < 500)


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
        raise ServiceError(
            "The payment gateway returned an incomplete request",
            502,
            code=ErrorCode.PAYMENT_GATEWAY_INVALID_RESPONSE,
        )
    if not qr_string_from(request):
        # A request with no QR payload cannot be shown, and a row we cannot show
        # is a row the user will stare at forever.
        logger.error("Xendit payment request has no QR action: %s", request)
        raise ServiceError(
            "The payment gateway returned no QR code",
            502,
            code=ErrorCode.PAYMENT_GATEWAY_INVALID_RESPONSE,
        )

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
        raise ServiceError(
            "Simulated payments are only available in test mode",
            403,
            code=ErrorCode.SIMULATION_DISABLED,
        )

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
        raise ServiceError(
            "The payment gateway is not configured",
            503,
            code=ErrorCode.PAYMENT_GATEWAY_NOT_CONFIGURED,
        )

    received = headers.get(CALLBACK_TOKEN_HEADER, "")
    if not hmac.compare_digest(received, expected):
        raise ServiceError(
            "Invalid callback token", 401, code=ErrorCode.WEBHOOK_TOKEN_INVALID
        )


def callback_status(payload: Mapping[str, Any]) -> str:
    """The payment status a callback reports, uppercased for comparison.

    The status sits in `data`, not at the top level: the envelope is
    `{event, business_id, created, data}` and only `data` describes the payment.
    """
    data = payload.get("data")
    if not isinstance(data, Mapping):
        return ""
    return str(data.get("status", "")).upper()


def create_payout(
    *,
    reference_id: str,
    amount: Any,
    bank_code: str,
    account_number: str,
    account_holder_name: str,
    description: str = "",
) -> dict[str, Any]:
    """Ask the gateway to send money to a bank account.

    Domestic IDR, so the routing is the bank code the user typed. The holder name
    is sent as given: the gateway checks it against the account at the bank, and
    the service has already checked it against the verified identity.

    A `reference_id` is ours, echoed on every callback and used as the
    idempotency key, so a retried request returns the first payout instead of
    sending twice.
    """
    payload: dict[str, Any] = {
        "reference_id": reference_id,
        "recipient": {
            "type": "INDIVIDUAL",
            "given_name": account_holder_name,
            # `relationship` is required by the API and has no default; every
            # recipient here is a customer of the platform.
            "relationship": "CUSTOMER",
            "account_details": {
                "currency": "IDR",
                "account_country": "ID",
                "account_holder_name": account_holder_name,
                "account_number": account_number,
                "routing_type_1": "BANK",
                "routing_value_1": bank_code,
            },
        },
        "payout_details": {
            "source_currency": "IDR",
            "source_amount": int(amount),
            "destination_currency": "IDR",
        },
        "source_of_fund": "BUSINESS_REVENUE",
        "purpose_code": "SALARY",
    }
    if description:
        payload["description"] = description

    payout = _request(
        "POST",
        PAYOUTS_PATH,
        payload,
        api_version=PAYOUT_API_VERSION,
        idempotency_key=reference_id,
    )

    payout_id = payout.get("payout_id") or payout.get("id")
    if not payout_id:
        logger.error("Xendit payout response missing an id: %s", payout)
        raise ServiceError(
            "The payment gateway returned an incomplete payout",
            502,
            code=ErrorCode.PAYMENT_GATEWAY_INVALID_RESPONSE,
        )

    return payout


def fetch_payout(payout_id: str) -> dict[str, Any]:
    """The gateway's own view of one payout.

    Reconciliation reads this rather than trusting our row: a callback can be
    lost, and the gateway's answer is the only one that settles the question of
    whether the money reached the bank.
    """
    quoted = urllib.parse.quote(payout_id, safe="")
    return _request(
        "GET",
        f"{PAYOUTS_PATH}/{quoted}",
        api_version=PAYOUT_API_VERSION,
    )


def payout_status(payload: Mapping[str, Any]) -> str:
    """The payout status a callback reports, uppercased for comparison.

    The status sits in `data`, like the payment webhook: the envelope is
    `{event, business_id, created, data}`.
    """
    data = payload.get("data")
    if not isinstance(data, Mapping):
        return ""
    return str(data.get("status", "")).upper()
