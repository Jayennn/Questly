"""The adapter asking the gateway to send money out.

A payout is the only direction where a wrong answer costs real rupiah twice: once
if we do not send it, once if we send it twice. So these tests care less about the
happy path than about the three ways a submission can fail to be a submission — a
refusal, a server error, and a timeout — and about the idempotency key that makes
a retry safe.
"""

from __future__ import annotations

import email
import io
import json
import urllib.error
import urllib.request
from pathlib import Path
from typing import Any, cast

import pytest

from apps.wallet import providers as providers_package
from apps.wallet.providers import xendit
from apps.wallet.providers.xendit import XenditProvider
from apps.wallet.withdrawals import Destination, PayoutOutcome

FIXTURES = Path(__file__).resolve().parent.parent / "fixtures" / "xendit"

SECRET = "xnd_development_disbursement_tests"
REFERENCE = "wd:0f6d1a52-1a4e-4d0f-9d4c-6f3a2f0d9b11"
IDEMPOTENCY_KEY = "withdraw-request-0001"


class _FakeResponse:
    """A minimal stand-in for the object `urlopen` returns."""

    def __init__(self, body: dict[str, Any], status: int = 200) -> None:
        self._body = json.dumps(body).encode()
        self.status = status

    def read(self) -> bytes:
        """Return the encoded body."""
        return self._body

    def __enter__(self) -> _FakeResponse:
        """Enter the response context manager."""
        return self

    def __exit__(self, *exc_info: object) -> None:
        """Leave the response context manager."""


def _destination() -> Destination:
    """Return the bank destination these tests pay out to."""
    return Destination(
        bank_code="BCA",
        account_number="1234567890",
        account_holder_name="Rani Puspita",
    )


def _capture(
    monkeypatch: pytest.MonkeyPatch, body: dict[str, Any], status: int = 200
) -> dict[str, Any]:
    """Replace the transport, record the request, and answer with `body`."""
    seen: dict[str, Any] = {}

    def fake_urlopen(request: urllib.request.Request, timeout: int = 0) -> _FakeResponse:
        seen["timeout"] = timeout
        seen["url"] = request.full_url
        seen["method"] = request.get_method()
        seen["headers"] = {k.lower(): v for k, v in request.headers.items()}
        seen["body"] = json.loads(cast("bytes", request.data).decode()) if request.data else {}
        return _FakeResponse(body, status)

    monkeypatch.setattr(urllib.request, "urlopen", fake_urlopen)
    return seen


def _submit(provider: XenditProvider) -> Any:
    """Ask the provider to send one payout."""
    return provider.submit_payout(
        amount=45_000,
        destination=_destination(),
        reference=REFERENCE,
        idempotency_key=IDEMPOTENCY_KEY,
    )


def test_a_submission_sends_the_documented_disbursement_request(
    monkeypatch: pytest.MonkeyPatch,
) -> None:
    """The request carries the destination the user asked to be paid to."""
    seen = _capture(monkeypatch, {"id": "disb_1", "status": "PENDING"})

    _submit(XenditProvider(secret=SECRET, mode="live"))

    assert seen["url"] == "https://api.xendit.co/disbursements"
    assert seen["method"] == "POST"
    assert seen["headers"]["authorization"].startswith("Basic ")
    assert seen["body"] == {
        "external_id": REFERENCE,
        "amount": 45_000,
        "bank_code": "BCA",
        "account_number": "1234567890",
        "account_holder_name": "Rani Puspita",
        "description": "Questly withdrawal",
    }


def test_a_submission_waits_only_as_long_as_the_configured_submission_timeout(
    monkeypatch: pytest.MonkeyPatch, settings: Any
) -> None:
    """The call is bounded by the declared withdrawal timeout, not the general one.

    That bound is what makes a timeout mean "unknown": past it the platform stops
    waiting and leaves the money in clearing for reconciliation, so it must be the
    value the product declared rather than whatever the adapter happens to use.
    """
    settings.WITHDRAWAL_SUBMIT_TIMEOUT_SECONDS = 7
    seen = _capture(monkeypatch, {"id": "disb_timeout", "status": "PENDING"})

    _submit(XenditProvider(secret=SECRET, mode="live"))

    assert seen["timeout"] == 7


def test_a_submission_carries_the_idempotency_key(
    monkeypatch: pytest.MonkeyPatch,
) -> None:
    """A retry after a lost response must not pay the same person twice."""
    seen = _capture(monkeypatch, {"id": "disb_2", "status": "PENDING"})

    _submit(XenditProvider(secret=SECRET, mode="live"))

    assert seen["headers"]["x-idempotency-key"] == IDEMPOTENCY_KEY


@pytest.mark.parametrize("gateway_status", ["ACCEPTED", "PENDING"])
def test_a_taken_submission_reports_the_provider_reference(
    monkeypatch: pytest.MonkeyPatch, gateway_status: str
) -> None:
    """Both acceptance words mean the gateway has the request, and neither is a settlement."""
    _capture(monkeypatch, {"id": "disb_3", "status": gateway_status})

    result = _submit(XenditProvider(secret=SECRET, mode="live"))

    assert result.outcome is PayoutOutcome.ACCEPTED
    assert result.provider_reference == "disb_3"


def test_a_refusal_is_reported_with_the_reason_the_gateway_gave(
    monkeypatch: pytest.MonkeyPatch,
) -> None:
    """A refused destination is a rejection, and its reason is the gateway's code."""
    reason = json.dumps(
        {"error_code": "INVALID_DESTINATION", "message": "Account does not exist"}
    ).encode()

    def fake_urlopen(request: urllib.request.Request, timeout: int = 0) -> None:
        raise urllib.error.HTTPError(
            request.full_url,
            400,
            "Bad Request",
            email.message.Message(),
            io.BytesIO(reason),
        )

    monkeypatch.setattr(urllib.request, "urlopen", fake_urlopen)

    result = _submit(XenditProvider(secret=SECRET, mode="live"))

    assert result.outcome is PayoutOutcome.REJECTED
    assert result.failure_reason == "invalid_destination"
    assert "does not exist" in result.failure_detail


@pytest.mark.parametrize(
    "captured",
    ["disbursement_refused_bank_code.json", "disbursement_refused_validation.json"],
)
def test_a_captured_refusal_reports_a_reason_from_the_declared_vocabulary(
    monkeypatch: pytest.MonkeyPatch, captured: str
) -> None:
    """A refusal carries one of the reasons the product declares, and the sentence.

    The gateway answers with codes of its own (`BANK_CODE_NOT_SUPPORTED_ERROR`,
    `API_VALIDATION_ERROR`), and neither is a reason a client is promised. Storing
    the gateway's word verbatim would leak its vocabulary into every consumer, so
    the reason is mapped to the declared set and the gateway's own sentence is kept
    beside it for a human to read. Both bodies here were captured from the gateway.
    """
    raw = (FIXTURES / captured).read_bytes()

    def fake_urlopen(request: urllib.request.Request, timeout: int = 0) -> None:
        raise urllib.error.HTTPError(
            request.full_url, 400, "Bad Request", email.message.Message(), io.BytesIO(raw)
        )

    monkeypatch.setattr(urllib.request, "urlopen", fake_urlopen)

    result = _submit(XenditProvider(secret=SECRET, mode="live"))

    assert result.outcome is PayoutOutcome.REJECTED
    assert result.failure_reason == "rejected_by_provider"
    assert result.failure_detail, "the gateway's own sentence must survive the mapping"


@pytest.mark.parametrize(
    ("gateway_code", "expected"),
    [
        ("INVALID_DESTINATION", "invalid_destination"),
        ("INSUFFICIENT_BALANCE", "insufficient_provider_balance"),
        ("BALANCE_INSUFFICIENT", "insufficient_provider_balance"),
        ("BANK_CODE_NOT_SUPPORTED_ERROR", "rejected_by_provider"),
        ("SOMETHING_NOBODY_HAS_SEEN", "rejected_by_provider"),
    ],
)
def test_every_refusal_reason_is_one_of_the_declared_ones(
    monkeypatch: pytest.MonkeyPatch, gateway_code: str, expected: str
) -> None:
    """A reason a client may branch on must come from the closed set, always.

    The set is closed on purpose: a client switching on the reason needs to know
    every value it can receive. An unrecognised gateway code is therefore not a new
    reason — it is the general refusal, with the gateway's own words kept in the
    detail.
    """
    raw = json.dumps({"error_code": gateway_code, "message": "refused"}).encode()

    def fake_urlopen(request: urllib.request.Request, timeout: int = 0) -> None:
        raise urllib.error.HTTPError(
            request.full_url, 400, "Bad Request", email.message.Message(), io.BytesIO(raw)
        )

    monkeypatch.setattr(urllib.request, "urlopen", fake_urlopen)

    result = _submit(XenditProvider(secret=SECRET, mode="live"))

    assert result.failure_reason == expected


def test_a_terminal_rejection_in_the_answer_is_a_general_refusal(
    monkeypatch: pytest.MonkeyPatch,
) -> None:
    """A rejection the gateway reports in the body is refused, not an unknown.

    The answer is unambiguous: the gateway named a terminal state rather than
    failing, so the money is provably untouched and the reason is a declared one.
    """
    _capture(
        monkeypatch, {"id": "disb_9", "status": "FAILED", "failure_code": "INVALID_DESTINATION"}
    )

    result = _submit(XenditProvider(secret=SECRET, mode="live"))

    assert result.outcome is PayoutOutcome.REJECTED
    assert result.failure_reason in {
        "rejected_by_provider",
        "invalid_destination",
        "insufficient_provider_balance",
    }


def test_the_refusal_table_cannot_produce_a_reason_outside_the_declared_set() -> None:
    """The set stays closed as the table grows, which is the point of the table.

    Adding a row is the natural change here, and a row whose value nobody agreed to
    would silently hand clients a value they do not know. Only the declared reasons
    may appear on either side of the mapping.
    """
    assert set(xendit._REFUSAL_REASON_BY_GATEWAY_CODE.values()) <= set(
        xendit.DECLARED_REFUSAL_REASONS
    )
    assert xendit.GENERAL_REFUSAL_REASON in xendit.DECLARED_REFUSAL_REASONS


def test_a_server_error_leaves_the_outcome_unknown(
    monkeypatch: pytest.MonkeyPatch,
) -> None:
    """A gateway fault says nothing about whether the payout was taken.

    Answering `rejected` here would post the reversal and tell the user the money
    never left, which is exactly the claim we cannot make.
    """
    _capture(monkeypatch, {"error_code": "SERVER_ERROR"}, status=500)

    result = _submit(XenditProvider(secret=SECRET, mode="live"))

    assert result.outcome is PayoutOutcome.UNKNOWN


def test_a_timeout_leaves_the_outcome_unknown(monkeypatch: pytest.MonkeyPatch) -> None:
    """A lost response is the case the `unknown` state exists for."""

    def fake_urlopen(request: urllib.request.Request, timeout: int = 0) -> None:
        raise TimeoutError("read timed out")

    monkeypatch.setattr(urllib.request, "urlopen", fake_urlopen)

    result = _submit(XenditProvider(secret=SECRET, mode="live"))

    assert result.outcome is PayoutOutcome.UNKNOWN


def test_an_acceptance_without_an_identifier_is_unknown(
    monkeypatch: pytest.MonkeyPatch,
) -> None:
    """Without an identifier nothing can reconcile the payout, so it is not an acceptance."""
    _capture(monkeypatch, {"status": "ACCEPTED"})

    result = _submit(XenditProvider(secret=SECRET, mode="live"))

    assert result.outcome is PayoutOutcome.UNKNOWN


def test_sandbox_mode_accepts_without_calling_the_gateway(
    monkeypatch: pytest.MonkeyPatch,
) -> None:
    """Local development must not need a reachable gateway to exercise the flow."""

    def refuse(*args: object, **kwargs: object) -> None:
        raise AssertionError("sandbox mode must not reach the network")

    monkeypatch.setattr(urllib.request, "urlopen", refuse)

    result = _submit(XenditProvider(secret=SECRET, mode="sandbox"))

    assert result.outcome is PayoutOutcome.ACCEPTED
    assert result.provider_reference and result.provider_reference.startswith("sandbox-")


def test_the_adapter_declares_the_submission_it_implements() -> None:
    """Every adapter must answer the submission question, not inherit a silence.

    A provider that only implemented callbacks would raise `AttributeError` at the
    moment a user's withdrawal is submitted, which is the worst possible time.
    """
    base = providers_package.base

    assert getattr(base.PaymentProvider.submit_payout, "__isabstractmethod__", False)
    assert not getattr(XenditProvider.submit_payout, "__isabstractmethod__", False)
