"""Store the auto-release deadline on the quest.

The ERD specifies `QUEST.confirmation_deadline_at` rather than a value derived at
read time, and the difference is behavioural: a quest completed under a 24-hour
window keeps that deadline even if the deployment later configures 48. Deriving
it from the current setting would silently move a promise already made.
"""

from django.db import migrations, models


class Migration(migrations.Migration):
    dependencies = [
        ("quests", "0003_quest_accepted_at_quest_cancellation_reason_and_more"),
    ]

    operations = [
        migrations.AddField(
            model_name="quest",
            name="confirmation_deadline_at",
            field=models.DateTimeField(blank=True, null=True),
        ),
    ]
