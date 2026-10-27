"""Tests for the error code catalogue, status mappings, and retired codes."""

from __future__ import annotations

import re
from pathlib import Path

import pytest
from django.conf import settings

from apps.accounts.exceptions import ApiError
from config.error_catalogue import (
    EMITTABLE_CODES,
    ERROR_STATUSES,
    RETIRED_CODES,
    ErrorCode,
    statuses_for,
)

CONTRACT_PATH = Path(settings.BASE_DIR).parent / "docs" / "api-contract.md"


# ---------------------------------------------------------------------------
# Error catalogue invariants
# ---------------------------------------------------------------------------


def test_every_catalogue_code_has_one_definition() -> None:
    """A code is never reused for a different meaning, structurally.

    One enum member per code: a second definition of the same name would be a
    duplicate member, and a member whose value differs from its name would stop
    the catalogue being a plain string mapping.
    """
    names = [member.name for member in ErrorCode]

    assert len(names) == len(set(names))
    assert {member.name: member.value for member in ErrorCode} == {name: name for name in names}


def test_only_the_two_documented_codes_have_more_than_one_status() -> None:
    """Verify that only the two context-dependent codes map to multiple statuses."""
    multi = {code.name: statuses for code, statuses in ERROR_STATUSES.items() if len(statuses) > 1}

    assert multi == {
        "INSUFFICIENT_BALANCE": frozenset({402, 400}),
        "LOCATION_TRACKING_INACTIVE": frozenset({409, 403}),
    }
    assert statuses_for("INSUFFICIENT_BALANCE", on="quest_publish") == 402
    assert statuses_for("INSUFFICIENT_BALANCE", on="withdrawal") == 400
    assert statuses_for("LOCATION_TRACKING_INACTIVE", on="write") == 409
    assert statuses_for("LOCATION_TRACKING_INACTIVE", on="read") == 403


def test_the_retired_code_is_documented_but_never_emitted() -> None:
    """Verify that QUEST_ALREADY_DELETED is retained in the enum but never emitted."""
    assert ErrorCode.QUEST_ALREADY_DELETED.value == "QUEST_ALREADY_DELETED"
    assert RETIRED_CODES == frozenset({ErrorCode.QUEST_ALREADY_DELETED})
    assert ErrorCode.QUEST_ALREADY_DELETED not in EMITTABLE_CODES
    assert len(EMITTABLE_CODES) == len(ErrorCode) - 1

    with pytest.raises(ValueError):
        ApiError("QUEST_ALREADY_DELETED", "Gone.")


def test_an_uncatalogued_code_cannot_be_raised() -> None:
    """A typo must fail at the definition site, not reach a client."""
    with pytest.raises(ValueError):
        ApiError("QUEST_NOT_AVALIABLE", "Typo.")


def test_a_two_status_code_needs_its_call_site_to_choose() -> None:
    """Verify that multi-status error codes require the caller to choose a context.

    The status is no longer a parameter, so an undocumented status is not
    expressible at all; only the path choice remains.
    """
    with pytest.raises(ValueError):
        ApiError("INSUFFICIENT_BALANCE", "Not enough.")

    error = ApiError("INSUFFICIENT_BALANCE", "Not enough.", on="quest_publish")

    assert error.status_code == 402
    assert ApiError("INSUFFICIENT_BALANCE", "Not enough.", on="withdrawal").status_code == 400


def _section_20_catalogue() -> dict[str, set[int]]:
    """Parse the error code catalogue table from the specification document."""
    text = CONTRACT_PATH.read_text(encoding="utf-8")
    start = text.index("## 20. Error Code Catalogue")
    end = text.index("## 21. Configurable")
    catalogue: dict[str, set[int]] = {}
    for line in text[start:end].splitlines():
        cells = [cell.strip() for cell in line.strip().strip("|").split("|")]
        if len(cells) < 2:
            continue
        code = re.fullmatch(r"`([A-Z][A-Z0-9_]+)`", cells[0])
        if code is None:
            continue
        statuses = {int(value) for value in re.findall(r"\b\d{3}\b", cells[1])}
        if statuses:
            catalogue[code.group(1)] = statuses
    return catalogue


def _section_20_retired() -> set[str]:
    """Parse the set of retired error codes from the specification document."""
    text = CONTRACT_PATH.read_text(encoding="utf-8")
    line = next(line for line in text.splitlines() if line.startswith("**Retired codes.**"))
    return set(re.findall(r"`([A-Z][A-Z0-9_]+)`", line))


@pytest.mark.skipif(not CONTRACT_PATH.exists(), reason="docs/ is not mounted in this container")
def test_the_catalogue_matches_the_contract_document() -> None:
    """Verify that the in-code error catalogue matches the specification table."""
    documented = _section_20_catalogue()
    retired = _section_20_retired()

    assert retired == {"QUEST_ALREADY_DELETED"}
    assert set(documented) == {member.name for member in ErrorCode} - retired
    for name, statuses in documented.items():
        assert ERROR_STATUSES[ErrorCode(name)] == frozenset(statuses), name
    assert ERROR_STATUSES[ErrorCode.QUEST_ALREADY_DELETED] == frozenset({409})
