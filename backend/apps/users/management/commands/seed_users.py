from typing import Any

from django.core.management.base import BaseCommand, CommandParser

from apps.users.models import User

from ._seeding import seed_accounts

DEFAULT_USERS = [
    {
        "username": "questmaster_sarah",
        "email": "sarah@questly.app",
        "phone_number": "+6281234567801",
        "password": "Password123!",
    },
    {
        "username": "hero_alex",
        "email": "alex@questly.app",
        "phone_number": "+6281234567802",
        "password": "Password123!",
    },
    {
        "username": "adventurer_budi",
        "email": "budi@questly.app",
        "phone_number": "+6281234567803",
        "password": "Password123!",
    },
    {
        "username": "speedy_runner",
        "email": "speedy@questly.app",
        "phone_number": "+6281234567804",
        "password": "Password123!",
    },
    {
        "username": "craftsman_dimas",
        "email": "dimas@questly.app",
        "phone_number": "+6281234567805",
        "password": "Password123!",
    },
]


class Command(BaseCommand):
    help = "Seed initial users into the database"

    def add_arguments(self, parser: CommandParser) -> None:
        parser.add_argument(
            "--clear",
            action="store_true",
            help="Delete existing users before seeding",
        )

    def handle(self, *args: Any, **options: Any) -> None:
        if options["clear"]:
            # Deletes every account, including the verified roster and any
            # account registered through the API, because this command resets
            # the demo population rather than one roster.
            deleted_count, _ = User.objects.all().delete()
            self.stdout.write(f"Cleared {deleted_count} existing users.")

        seed_accounts(self, DEFAULT_USERS)
