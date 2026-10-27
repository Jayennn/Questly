"""Tests for the management-only Admin account provisioning path."""

from io import StringIO
from typing import Any

import pytest
from django.core.management import call_command
from django.core.management.base import CommandError

from apps.accounts.models import User


def create_account(email: str, **overrides: object) -> User:
    """Create a baseline registered user for Admin promotion tests."""
    values: dict[str, Any] = {
        "email": email,
        "phone_number": "+6281234502001",
        "full_name": "First Admin",
        "password": "campus123",
        "verification_status": "pending_review",
    }
    values.update(overrides)
    return User.objects.create_user(**values)


@pytest.mark.django_db
def test_seed_admin_promotes_an_existing_account() -> None:
    """Promoting an active user sets the Admin role without altering verification."""
    user = create_account("First.Admin@example.com")
    stdout = StringIO()

    call_command("seed_admin", user.email, stdout=stdout)

    user.refresh_from_db()
    assert user.role == "admin"
    assert user.account_status == "active"
    assert user.verification_status == "pending_review"
    assert stdout.getvalue() == "Promoted first.admin@example.com to Admin.\n"


@pytest.mark.django_db
def test_seed_admin_normalises_the_supplied_email() -> None:
    """The message names the stored address, not the caller's spelling."""
    user = create_account("mixed.case@example.com")
    stdout = StringIO()

    call_command("seed_admin", "  MIXED.CASE@Example.COM  ", stdout=stdout)

    user.refresh_from_db()
    assert user.role == "admin"
    assert stdout.getvalue() == "Promoted mixed.case@example.com to Admin.\n"


@pytest.mark.django_db
def test_seed_admin_is_idempotent_and_leaves_other_state_alone() -> None:
    """Re-running the command on an existing Admin succeeds without side effects."""
    user = create_account("first.admin@example.com")

    call_command("seed_admin", user.email)
    stdout = StringIO()
    call_command("seed_admin", user.email, stdout=stdout)

    user.refresh_from_db()
    assert user.role == "admin"
    assert user.account_status == "active"
    assert user.verification_status == "pending_review"
    assert User.objects.count() == 1
    assert stdout.getvalue() == "first.admin@example.com is already an Admin.\n"


@pytest.mark.django_db
def test_seed_admin_refuses_a_missing_user_without_creating_one() -> None:
    """The command promotes only registered users and never creates a new account."""
    with pytest.raises(CommandError, match="No existing account found"):
        call_command("seed_admin", "missing@example.com")

    assert not User.objects.filter(email="missing@example.com").exists()


@pytest.mark.django_db
@pytest.mark.parametrize("account_status", ["suspended", "banned"])
def test_seed_admin_refuses_a_sanctioned_account(account_status: str) -> None:
    """Suspended or banned accounts cannot be promoted to Admin."""
    user = create_account(
        f"{account_status}@example.com",
        account_status=account_status,
        verification_status="verified",
    )

    with pytest.raises(CommandError) as error:
        call_command("seed_admin", user.email)

    assert f"account is {account_status}" in str(error.value)

    user.refresh_from_db()
    assert user.role == "user"
    assert user.account_status == account_status
    assert user.verification_status == "verified"


@pytest.mark.django_db
def test_seed_admin_does_not_grant_django_permissions() -> None:
    """Questly Admin is the role claim; Django's permission surface is absent."""
    user = create_account("permissions@example.com")

    call_command("seed_admin", user.email)

    user.refresh_from_db()
    assert not hasattr(user, "is_superuser")
    assert not hasattr(user, "is_staff")
    assert not hasattr(user, "groups")
