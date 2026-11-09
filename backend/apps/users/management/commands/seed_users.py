from typing import Any

from django.contrib.auth.hashers import make_password
from django.core.management.base import BaseCommand, CommandParser

from apps.users.models import User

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
            deleted_count, _ = User.objects.all().delete()
            self.stdout.write(f"Cleared {deleted_count} existing users.")

        created_count = 0
        updated_count = 0

        for user_data in DEFAULT_USERS:
            hashed_password = make_password(user_data["password"])
            user, created = User.objects.update_or_create(
                email=user_data["email"],
                defaults={
                    "username": user_data["username"],
                    "phone_number": user_data["phone_number"],
                    "password": hashed_password,
                },
            )
            if created:
                created_count += 1
                self.stdout.write(f"Created user: {user.username} ({user.email})")
            else:
                updated_count += 1
                self.stdout.write(f"Updated user: {user.username} ({user.email})")

        self.stdout.write(
            f"Seeding completed. {created_count} created, {updated_count} updated."
        )
