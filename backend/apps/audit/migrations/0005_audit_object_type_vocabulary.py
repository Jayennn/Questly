"""Close the `object_type` vocabulary and make the actor FK honest.

Two corrections to the audit table:

* `object_type` was a free string while `action` was a guarded vocabulary. The
  Admin audit log endpoint filters on both and rejects an unknown value with
  `400 VALIDATION_ERROR`, so an unguarded `object_type` produced the same
  unreachable row the `action` guard exists to prevent. It becomes a closed
  vocabulary with the matching check constraint, and nullable rather than
  blank-defaulted: an action either names the object it touched or names none,
  and the empty string was a third state the catalogue cannot describe.

* `actor` used `SET_NULL`, which the append-only trigger makes unexecutable:
  Django's collector issues an `UPDATE`, the trigger refuses it, and a user
  deletion died with a database error naming a table the caller never touched.
  `PROTECT` raises `ProtectedError` before anything is collected, which states
  the same impossibility truthfully.

Also adds the `(object_type, object_id, -created_at)` index that an object's
full history query needs; the two existing indexes cover `actor` and `action`
but not the object pair.

Precondition, stated because it cannot be repaired in place: this migration
fails on a table that already holds a legacy `object_type` value — the old empty
string default, or the `session` value the replay writer used. The append-only
trigger refuses both `UPDATE` and `DELETE`, so the offending rows cannot be
corrected by this or any later migration. Both reachable databases held zero
audit rows when this ran. A database that does hold them must be rebuilt from a
dump, which is the deliberate cost of making the table immutable.
"""

import django.db.models.deletion
from django.db import migrations, models


class Migration(migrations.Migration):
    """Constrain audit object types to the closed catalogue and protect actors."""

    dependencies = [
        ("audit", "0004_alter_auditlog_action_and_more"),
    ]

    operations = [
        migrations.AlterField(
            model_name="auditlog",
            name="actor",
            field=models.ForeignKey(
                blank=True,
                null=True,
                on_delete=django.db.models.deletion.PROTECT,
                related_name="audit_entries",
                to="accounts.user",
            ),
        ),
        migrations.AlterField(
            model_name="auditlog",
            name="object_type",
            field=models.CharField(
                blank=True,
                choices=[
                    ("quest", "Quest"),
                    ("user", "User"),
                    ("user_verification", "User verification"),
                    ("report", "Report"),
                    ("payment_transaction", "Payment transaction"),
                    ("withdrawal", "Withdrawal"),
                    ("ledger_transaction", "Ledger transaction"),
                    ("message", "Message"),
                ],
                max_length=64,
                null=True,
            ),
        ),
        migrations.AddConstraint(
            model_name="auditlog",
            constraint=models.CheckConstraint(
                condition=(
                    models.Q(("object_type__isnull", True))
                    | models.Q(
                        (
                            "object_type__in",
                            [
                                "quest",
                                "user",
                                "user_verification",
                                "report",
                                "payment_transaction",
                                "withdrawal",
                                "ledger_transaction",
                                "message",
                            ],
                        )
                    )
                ),
                name="audit_object_type_is_from_the_catalogue",
            ),
        ),
        migrations.AddIndex(
            model_name="auditlog",
            index=models.Index(
                fields=["object_type", "object_id", "-created_at"],
                name="audit_object_created_idx",
            ),
        ),
        migrations.AddConstraint(
            model_name="auditlog",
            constraint=models.CheckConstraint(
                condition=models.Q(
                    models.Q(
                        ("object_id__isnull", True), ("object_type__isnull", True)
                    ),
                    models.Q(
                        ("object_id__isnull", False), ("object_type__isnull", False)
                    ),
                    _connector="OR",
                ),
                name="audit_object_is_named_in_full_or_not_at_all",
            ),
        ),
    ]
