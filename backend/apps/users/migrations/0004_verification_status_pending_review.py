"""Rename the account's pending verification value to `pending_review`.

The account field and the submission row both had a `pending`, so a response
carrying both could not be read: `"pending"` was the answer to two different
questions. The contract fixes the account's vocabulary as `pending_review`
(§3.5, §4.5) and leaves the submission's as `pending`.

The data step is not optional. Code after this migration compares against
`pending_review`, so a row left as `pending` matches no branch: it would read as
"not verified" while sitting in the review queue, and `submit()` — which only
refuses an account that is already `verified` — would let it open a second
submission, hitting the one-pending-row constraint as an IntegrityError instead
of the intended 409.
"""

from django.db import migrations, models


def pending_to_pending_review(apps, schema_editor):
    User = apps.get_model("users", "User")
    User.objects.filter(verification_status="pending").update(
        verification_status="pending_review"
    )


def pending_review_to_pending(apps, schema_editor):
    User = apps.get_model("users", "User")
    User.objects.filter(verification_status="pending_review").update(
        verification_status="pending"
    )


class Migration(migrations.Migration):
    dependencies = [
        ("users", "0003_user_role_verificationsubmission"),
    ]

    operations = [
        # The value is written before the choices change, so no row is ever in a
        # state the new field definition does not list.
        migrations.RunPython(pending_to_pending_review, pending_review_to_pending),
        migrations.AlterField(
            model_name="user",
            name="verification_status",
            field=models.CharField(
                choices=[
                    ("verified", "Verified"),
                    ("pending_review", "Pending Review"),
                    ("unverified", "Unverified"),
                    ("rejected", "Rejected"),
                ],
                default="unverified",
                max_length=15,
            ),
        ),
    ]
