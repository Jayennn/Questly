"""Shared assertions about refusals.

Two kinds of refusal are asserted across the suites, and each has one shape. A
schema rule answers with a database integrity error, because the constraint lives
in the table; a boundary rule answers with a validation error, because it is
checked before a row is written. Keeping both here means a test says what it
expects rather than re-deriving the exception list.
"""

from __future__ import annotations

from collections.abc import Callable
from typing import Any

import pytest
from django.db import DataError, IntegrityError, transaction
from rest_framework import serializers


def assert_row_refused(factory: Callable[..., Any], *args: Any, **kwargs: Any) -> None:
    """Assert that writing this row is refused by the database schema."""
    with pytest.raises((IntegrityError, DataError)):
        with transaction.atomic():
            factory(*args, **kwargs)


def assert_value_refused(validator: Callable[..., Any], *args: Any) -> None:
    """Assert that a boundary validator refuses these arguments."""
    with pytest.raises(serializers.ValidationError):
        validator(*args)
