from django.db import migrations, models


class Migration(migrations.Migration):

    dependencies = [
        ('wallet', '0009_bankaccount_is_default_and_more'),
    ]

    operations = [
        migrations.AlterField(
            model_name='ledgertransaction',
            name='event_type',
            field=models.CharField(choices=[('top_up', 'Top Up'), ('escrow_hold', 'Escrow Hold'), ('escrow_release', 'Escrow Release'), ('tip', 'Tip'), ('commission', 'Commission'), ('escrow_refund', 'Escrow Refund'), ('withdrawal_reserve', 'Withdrawal Reserve'), ('withdrawal_settle', 'Withdrawal Settle'), ('withdrawal_reversal', 'Withdrawal Reversal')], max_length=32),
        ),
    ]
