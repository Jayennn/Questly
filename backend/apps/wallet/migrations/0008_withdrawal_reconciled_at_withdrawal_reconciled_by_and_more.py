import django.db.models.deletion
from django.db import migrations, models


class Migration(migrations.Migration):

    dependencies = [
        ('users', '0008_verificationsubmission_birth_date'),
        ('wallet', '0007_withdrawal_one_in_flight'),
    ]

    operations = [
        migrations.AddField(
            model_name='withdrawal',
            name='reconciled_at',
            field=models.DateTimeField(blank=True, null=True),
        ),
        migrations.AddField(
            model_name='withdrawal',
            name='reconciled_by',
            field=models.ForeignKey(blank=True, null=True, on_delete=django.db.models.deletion.PROTECT, related_name='withdrawals_reconciled', to='users.user'),
        ),
        migrations.AddField(
            model_name='withdrawal',
            name='reconciliation_note',
            field=models.CharField(blank=True, max_length=500),
        ),
        migrations.AddField(
            model_name='withdrawal',
            name='reconciliation_reference',
            field=models.CharField(blank=True, max_length=128),
        ),
    ]
