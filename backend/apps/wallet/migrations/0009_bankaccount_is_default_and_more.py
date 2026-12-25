from django.db import migrations, models


class Migration(migrations.Migration):
    dependencies = [
        ("users", "0008_verificationsubmission_birth_date"),
        ("wallet", "0008_withdrawal_reconciled_at_withdrawal_reconciled_by_and_more"),
    ]

    operations = [
        migrations.AddField(
            model_name="bankaccount",
            name="is_default",
            field=models.BooleanField(default=False),
        ),
        migrations.AddConstraint(
            model_name="bankaccount",
            constraint=models.UniqueConstraint(
                condition=models.Q(("is_default", True)),
                fields=("user",),
                name="bank_account_single_default",
            ),
        ),
    ]
