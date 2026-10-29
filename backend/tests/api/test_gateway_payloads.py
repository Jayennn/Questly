"""The adapter against payloads the gateway actually sent.

Every other test in this suite builds its callback body by hand, which proves the
adapter agrees with whoever wrote the body. These fixtures are different: they are
bytes captured from the gateway itself, so a field the adapter invents, misspells,
or starts requiring has somewhere to fail.

The provenance of each file is recorded beside it; the values are the gateway's,
including the ones nobody would guess — `paid_amount` rather than merely `amount`,
a bank-transfer top-up carrying `adjusted_received_amount`, and a payout event
that names the money as `source_amount`/`source_currency` inside `data` with no
top-level `id` at all.
"""

from __future__ import annotations

import json
from datetime import UTC, datetime
from pathlib import Path
from typing import Any, cast

import pytest

from apps.wallet.providers.base import PayoutCallbackOutcome, TopUpOutcome
from apps.wallet.providers.xendit import Envelope, XenditProvider, envelope_of

FIXTURES = Path(__file__).resolve().parent.parent / "fixtures" / "xendit"

#: The keys the top-up parser reads out of a flat callback. A field added here is
#: a promise that the gateway sends it, so the fixture test below enforces it.
REQUIRED_TOP_UP_FIELDS = frozenset({"id", "external_id", "status", "amount", "currency"})

#: The keys the payout parser reads out of a flat disbursement callback. `id` is
#: the gateway's own payout identifier, which is what a submission stores in
#: `provider_reference` and therefore the only thing a callback can be matched
#: against; `external_id` is the reference this platform minted.
REQUIRED_FLAT_PAYOUT_FIELDS = frozenset({"id", "external_id", "status"})

#: The gateway's own payout identifier, as captured in the disbursement fixture.
GATEWAY_PAYOUT_ID = "6ae3cc96c1b996df4d49d71f"

#: The reference this platform minted for the payout, as captured in the fixture.
CALLER_PAYOUT_REFERENCE = "wd:57c9d945-bbb3-4433-8e59-b5b1b04729cd"


def load(name: str) -> dict[str, Any]:
    """Return one captured gateway payload, parsed from the file it arrived in."""
    return cast("dict[str, Any]", json.loads((FIXTURES / f"{name}.json").read_text()))


@pytest.fixture
def provider(settings: Any) -> XenditProvider:
    """Return an adapter that can read callbacks without calling the gateway."""
    settings.XENDIT_MODE = "live"
    settings.XENDIT_SECRET_KEY = "xnd_development_fixture_parsing_only"
    return XenditProvider()


def test_a_captured_invoice_callback_is_recognised_as_the_flat_envelope() -> None:
    """The invoice callback is a flat object, not the nested event form."""
    assert envelope_of(load("invoice_paid")) is Envelope.FLAT


def test_a_captured_invoice_callback_credits_the_reference_it_names(
    provider: XenditProvider,
) -> None:
    """The billing reference comes from `external_id`, which is what we sent."""
    event = provider.parse_top_up(load("invoice_paid"))

    assert event.gateway_reference == "gw:b45f3f8b-da87-42dd-8dca-393923f865f5"
    assert event.outcome is TopUpOutcome.SETTLED
    assert event.amount == 3_000_000
    assert event.currency == "IDR"


def test_a_captured_invoice_callback_carries_the_moment_the_money_arrived(
    provider: XenditProvider,
) -> None:
    """`paid_at` is the gateway's timestamp, not the moment we received it."""
    event = provider.parse_top_up(load("invoice_paid"))

    assert event.paid_at == datetime(2026, 10, 29, 20, 59, 47, 693000, tzinfo=UTC)
    assert event.event_id == "6ae3b14d8254f806882f87df"


def test_a_captured_bank_transfer_top_up_reads_the_same_fields(
    provider: XenditProvider,
) -> None:
    """A channel that transfers through a bank is still a top-up, not a payout.

    This payload carries `bank_code`, `adjusted_received_amount`, and
    `fees_paid_amount`, so an adapter that dispatched on the presence of banking
    words would post it as money leaving the platform.
    """
    event = provider.parse_top_up(load("invoice_paid_bank_transfer"))

    assert event.gateway_reference == "invoice_123124123"
    assert event.outcome is TopUpOutcome.SETTLED
    assert event.amount == 50_000
    assert event.currency == "IDR"


def test_a_captured_payout_callback_is_recognised_as_the_nested_envelope() -> None:
    """A payout event is an `event` name plus a `data` object, and no top-level id."""
    payload = load("v3_payout_succeeded")

    assert "id" not in payload
    assert envelope_of(payload) is Envelope.NESTED


def test_a_captured_payout_callback_resolves_its_reference_and_identifier(
    provider: XenditProvider,
) -> None:
    """The identifier is `data.payout_id` and the echoed platform reference is `data.reference_id`.

    The row stores the gateway's own identifier, so a callback can only be
    matched on `data.payout_id`; `data.reference_id` is the reference this
    platform minted, kept for reconciliation and audit.
    """
    event = provider.parse_payout(load("v3_payout_succeeded"))

    assert event.provider_reference == "po-4927b399-43d9-4b8e-bf04-6d32f05d778e"
    assert event.caller_reference == "ddddddddddd"
    assert event.event_id == "po-4927b399-43d9-4b8e-bf04-6d32f05d778e"
    assert event.outcome is PayoutCallbackOutcome.SETTLED


def test_a_captured_disbursement_callback_is_recognised_as_the_flat_envelope() -> None:
    """A disbursement callback is flat: `id`, `external_id`, and `status`."""
    assert envelope_of(load("disbursement_completed")) is Envelope.FLAT


def test_a_captured_disbursement_callback_anchors_on_the_gateway_identifier(
    provider: XenditProvider,
) -> None:
    """The payout is identified by the gateway's own `id`, which is what the row stores.

    `external_id` is the reference this platform minted, so reading the anchor
    from it would search a column holding the gateway's identifier and never
    match a real payout. The echoed platform reference stays available for
    reconciliation and audit.
    """
    event = provider.parse_payout(load("disbursement_completed"))

    assert event.provider_reference == GATEWAY_PAYOUT_ID
    assert event.caller_reference == CALLER_PAYOUT_REFERENCE
    assert event.outcome is PayoutCallbackOutcome.SETTLED


def test_a_captured_disbursement_callback_keeps_its_identifier_as_the_event_id(
    provider: XenditProvider,
) -> None:
    """The flat body carries one identifier, used as both the payout id and the event id.

    Replay protection needs a stable, unique event id per event; for a flat
    callback the gateway's own payout id is exactly that, and two payouts cannot
    share it.
    """
    event = provider.parse_payout(load("disbursement_completed"))

    assert event.event_id == GATEWAY_PAYOUT_ID


def test_no_required_flat_payout_field_is_absent_from_a_captured_callback() -> None:
    """Every field the payout parser insists on exists in the gateway's own body.

    A required field the gateway never sends would refuse every real callback
    while every hand-built test kept passing.
    """
    payload = load("disbursement_completed")

    missing = REQUIRED_FLAT_PAYOUT_FIELDS - set(payload)

    assert missing == set(), f"disbursement_completed is missing {sorted(missing)}"


def test_no_required_top_up_field_is_absent_from_a_captured_callback() -> None:
    """Every field the parser insists on exists in the gateway's own payload.

    A required field that the gateway never sends would refuse every real
    callback while every hand-built test kept passing.
    """
    for name in ("invoice_paid", "invoice_paid_bank_transfer"):
        payload = load(name)

        missing = REQUIRED_TOP_UP_FIELDS - set(payload)

        assert missing == set(), f"{name} is missing {sorted(missing)}"
