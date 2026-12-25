from typing import Any

from django.core.management.base import BaseCommand, CommandParser
from django.db import transaction

from apps.gamification.models import XpTransaction
from apps.gamification.services import award_quest_xp, recalculate
from apps.quests.enums import ApplicationStatus, QuestStatus
from apps.quests.models import QuestApplication


class Command(BaseCommand):
    help = (
        "Award the XP that paid quests earned before XP existed, and recompute "
        "every affected account's level and Trust Score"
    )

    def add_arguments(self, parser: CommandParser) -> None:
        parser.add_argument(
            "--dry-run",
            action="store_true",
            help="Report what would be awarded without writing anything",
        )

    def handle(self, *args: Any, **options: Any) -> None:
        assignments = QuestApplication.objects.filter(
            status=ApplicationStatus.ACCEPTED,
            quest__status=QuestStatus.PAID,
        ).select_related("quest", "adventurer")

        missing = [
            application
            for application in assignments
            if not XpTransaction.objects.filter(
                user=application.adventurer,
                quest=application.quest,
            ).exists()
        ]

        if not missing:
            self.stdout.write("Every paid quest already has its XP award.")
            return

        if options["dry_run"]:
            for application in missing:
                self.stdout.write(
                    f"Would award: {application.adventurer.username} "
                    f"for {application.quest.title} "
                    f"({application.quest.id})"
                )
            self.stdout.write(f"Would award XP for {len(missing)} quest(s).")
            return

        users = set()
        for application in missing:
            with transaction.atomic():
                award_quest_xp(application.quest, application.adventurer)
                users.add(application.adventurer)

        for user in users:
            recalculate(user)

        self.stdout.write(
            f"Awarded XP for {len(missing)} quest(s) across {len(users)} account(s)."
        )
