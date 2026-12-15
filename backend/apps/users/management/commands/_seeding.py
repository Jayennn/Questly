"""Shared account seeding for the users management commands.

Both ``seed_users`` and ``seed_verified_users`` create the same shape of row and
differ only in the roster and the verification status, so the loop lives here
instead of being copied into each command.
"""

from collections.abc import Iterable, Mapping
from typing import Any

from django.contrib.auth.hashers import make_password
from django.core.management.base import BaseCommand

from apps.users.enums import VerificationDecision, VerificationStatus
from apps.users.models import User, VerificationSubmission


def seed_accounts(
    command: BaseCommand,
    accounts: Iterable[Mapping[str, Any]],
) -> None:
    """Create or update every account, keyed by email, and report the counts.

    Keyed by email because it is the login identifier and unique in the schema,
    so running a command twice updates the same rows instead of duplicating
    them or failing on the unique constraint.

    A roster entry may carry `legal_name`. A verified account without an approved
    identity on file is an inconsistent state: withdrawals compare the destination
    name against it, so a verified account that has no name on file can never
    withdraw. Seeding one keeps the demo data coherent.
    """
    created_count = 0
    updated_count = 0

    for account in accounts:
        fields: dict[str, Any] = dict(account)
        fields["password"] = make_password(fields["password"])
        # Seeded demo accounts skip the OTP step; they are already in use and
        # no mailbox receives their code.
        fields.setdefault("is_email_verified", True)
        email = fields.pop("email")
        legal_name = fields.pop("legal_name", "")

        user, created = User.objects.update_or_create(
            email=email,
            defaults=fields,
        )

        if legal_name and user.verification_status == VerificationStatus.VERIFIED:
            VerificationSubmission.objects.update_or_create(
                user=user,
                status=VerificationDecision.APPROVED,
                defaults={
                    "legal_name": legal_name,
                    # A fixed, obviously-fake number. A real NIK is not something
                    # a seeder should invent, and this one is not a valid NIK
                    # check digit either.
                    "id_number": "0000000000000000",
                },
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
