"""Shared account seeding for the users management commands.

Both ``seed_users`` and ``seed_verified_users`` create the same shape of row and
differ only in the roster and the verification status, so the loop lives here
instead of being copied into each command.
"""

from collections.abc import Iterable, Mapping
from typing import Any

from django.contrib.auth.hashers import make_password
from django.core.management.base import BaseCommand

from apps.users.models import User


def seed_accounts(
    command: BaseCommand,
    accounts: Iterable[Mapping[str, Any]],
) -> None:
    """Create or update every account, keyed by email, and report the counts.

    Keyed by email because it is the login identifier and unique in the schema,
    so running a command twice updates the same rows instead of duplicating
    them or failing on the unique constraint.
    """
    created_count = 0
    updated_count = 0

    for account in accounts:
        fields: dict[str, Any] = dict(account)
        fields["password"] = make_password(fields["password"])
        email = fields.pop("email")

        user, created = User.objects.update_or_create(
            email=email,
            defaults=fields,
        )

        if created:
            created_count += 1
            command.stdout.write(
                f"Created user: {user.username} ({user.email}) "
                f"[{user.verification_status}]"
            )
        else:
            updated_count += 1
            command.stdout.write(
                f"Updated user: {user.username} ({user.email}) "
                f"[{user.verification_status}]"
            )

    command.stdout.write(
        f"Seeding completed. {created_count} created, {updated_count} updated."
    )
