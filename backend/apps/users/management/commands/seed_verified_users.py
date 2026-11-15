from typing import Any

from django.core.management.base import BaseCommand, CommandParser

from apps.users.enums import VerificationStatus
from apps.users.models import User

from ._seeding import seed_accounts

# Accounts that have already passed identity verification.
#
# The phone numbers continue the +62812345678xx series but skip 01-05, so this
# roster and seed_users' roster can both be seeded without colliding on the
# unique phone_number column.
VERIFIED_USERS = [
    {
        "username": "verified_sarah",
        "email": "sarah.verified@questly.app",
        "legal_name": "Sarah Wijaya",
        "phone_number": "+6281234567811",
        "password": "Password123!",
        "verification_status": VerificationStatus.VERIFIED,
    },
    {
        "username": "verified_alex",
        "email": "alex.verified@questly.app",
        "legal_name": "Alex Pratama",
        "phone_number": "+6281234567812",
        "password": "Password123!",
        "verification_status": VerificationStatus.VERIFIED,
    },
    {
        "username": "verified_budi",
        "email": "budi.verified@questly.app",
        "legal_name": "Budi Santoso",
        "phone_number": "+6281234567813",
        "password": "Password123!",
        "verification_status": VerificationStatus.VERIFIED,
    },
    {
        "username": "verified_speedy",
        "email": "speedy.verified@questly.app",
        "legal_name": "Speedy Hartono",
        "phone_number": "+6281234567814",
        "password": "Password123!",
        "verification_status": VerificationStatus.VERIFIED,
    },
    {
        "username": "verified_dimas",
        "email": "dimas.verified@questly.app",
        "legal_name": "Dimas Nugroho",
        "phone_number": "+6281234567815",
        "password": "Password123!",
        "verification_status": VerificationStatus.VERIFIED,
    },
]


class Command(BaseCommand):
    help = "Seed accounts whose identity is already verified"

    def add_arguments(self, parser: CommandParser) -> None:
        parser.add_argument(
            "--remove",
            action="store_true",
            help="Delete the seeded verified accounts instead of creating them",
        )

    def handle(self, *args: Any, **options: Any) -> None:
        if options["remove"]:
            deleted_count, _ = User.objects.filter(
                email__in=[user["email"] for user in VERIFIED_USERS]
            ).delete()
            self.stdout.write(f"Removed {deleted_count} seeded verified accounts.")
            return

        seed_accounts(self, VERIFIED_USERS)
