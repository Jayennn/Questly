from django.db import migrations, models


class Migration(migrations.Migration):

    dependencies = [
        ('users', '0008_verificationsubmission_birth_date'),
        ('wallet', '0006_bankaccount_withdrawal_bank_account_and_more'),
    ]

    operations = [
        migrations.AddConstraint(
            model_name='withdrawal',
            constraint=models.UniqueConstraint(condition=models.Q(('status', 'processing')), fields=('user', 'amount', 'bank_code', 'account_number'), name='withdrawal_one_in_flight_per_request'),
        ),
    ]
