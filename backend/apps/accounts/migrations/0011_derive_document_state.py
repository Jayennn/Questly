"""Derive `document_state` from `object_key` instead of storing a duplicate column.

`document_state` was a stored biconditional on `object_key`: `purged` meant the
key was NULL and `retained` meant it was not. Two columns encoding one fact is
the redundancy `UserVerification` rejects for `decision_status`, so the column
and its enum are dropped and the state becomes a property. The wire shape is
unchanged, because the property reports the same two values.

The retention rule survives as one constraint instead of two. Before, one
constraint kept the state and the key in agreement and another stopped a
decision from flipping the state; with no state column, "the document is always
there" is a single `NOT NULL` plus a non-empty check, enforcing permanent
document retention at the database.

Written by hand rather than autodetected: making `object_key` non-null is an
`ask_not_null_alteration` prompt, and the operations have to run in a fixed order
(drop the state-dependent constraints, drop the column, tighten the key, add the
surviving constraints) that the autodetector does not guarantee.
"""

from django.db import migrations, models


class Migration(migrations.Migration):
    """Drop the stored document_state column and enforce non-empty object keys."""

    dependencies = [
        ("accounts", "0010_userverification_verification_decision_keeps_the_document_and_more"),
    ]

    operations = [
        # Both depend on `document_state`, so they must go before the column.
        migrations.RemoveConstraint(
            model_name="userverification",
            name="verification_decision_keeps_the_document",
        ),
        migrations.RemoveConstraint(
            model_name="userverification",
            name="verification_object_key_matches_document_state",
        ),
        # Also keyed on the decision, but only on `reviewed_at`, so it survives
        # the column drop and is re-added below in its biconditional form.
        migrations.RemoveConstraint(
            model_name="userverification",
            name="verification_decision_has_a_timestamp",
        ),
        migrations.RemoveField(
            model_name="userverification",
            name="document_state",
        ),
        migrations.AlterField(
            model_name="userverification",
            name="object_key",
            field=models.CharField(max_length=255),
        ),
        migrations.AddConstraint(
            model_name="userverification",
            constraint=models.CheckConstraint(
                condition=~models.Q(("object_key", "")),
                name="verification_document_is_retained",
            ),
        ),
        migrations.AddConstraint(
            model_name="userverification",
            constraint=models.CheckConstraint(
                condition=models.Q(
                    models.Q(("reviewed_at__isnull", True), ("status", "pending")),
                    models.Q(
                        models.Q(("status", "pending"), _negated=True),
                        ("reviewed_at__isnull", False),
                    ),
                    _connector="OR",
                ),
                name="verification_decision_has_a_timestamp",
            ),
        ),
    ]
