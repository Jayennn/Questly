"""Response helpers shared by the quest views."""

from typing import Any


def isoformat(value: Any) -> str | None:
    return value.isoformat() if value is not None else None
