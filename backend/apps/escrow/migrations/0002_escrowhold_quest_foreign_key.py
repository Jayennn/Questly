"""Make the escrow hold's link to its quest a real foreign key.

The column already holds quest identifiers and already carries a unique index,
so the only database change is the constraint itself; the state change is what
lets the ORM follow the relationship. `SeparateDatabaseAndState` keeps the two
apart, which avoids a field rename that would move the column and put existing
holds at risk for no benefit.
"""

import django.db.models.deletion
from django.db import migrations, models

ADD_FOREIGN_KEY = (
    "ALTER TABLE escrow_escrowhold "
    "ADD CONSTRAINT escrow_escrowhold_quest_id_fk "
    "FOREIGN KEY (quest_id) REFERENCES quests_quest (id) "
    "DEFERRABLE INITIALLY DEFERRED;"
)
DROP_FOREIGN_KEY = (
    "ALTER TABLE escrow_escrowhold "
    "DROP CONSTRAINT IF EXISTS escrow_escrowhold_quest_id_fk;"
)


class Migration(migrations.Migration):
    """Point the escrow hold at the quest table without moving any data."""

    dependencies = [
        ("escrow", "0001_initial"),
        ("quests", "0001_initial"),
    ]

    operations = [
        migrations.SeparateDatabaseAndState(
            state_operations=[
                migrations.RemoveField(model_name="escrowhold", name="quest_id"),
                migrations.AddField(
                    model_name="escrowhold",
                    name="quest",
                    field=models.OneToOneField(
                        db_column="quest_id",
                        on_delete=django.db.models.deletion.PROTECT,
                        related_name="escrow_hold",
                        to="quests.quest",
                    ),
                ),
            ],
            database_operations=[
                migrations.RunSQL(ADD_FOREIGN_KEY, reverse_sql=DROP_FOREIGN_KEY),
            ],
        ),
    ]
