import django.db.models.deletion
import uuid
from django.db import migrations, models


class Migration(migrations.Migration):

    dependencies = [
        ('users', '0003_user_role_verificationsubmission'),
        ('wallet', '0004_remove_topup_checkout_url_topup_channel_code_and_more'),
    ]

    operations = [
        migrations.CreateModel(
            name='Withdrawal',
            fields=[
                ('id', models.UUIDField(default=uuid.uuid4, editable=False, primary_key=True, serialize=False)),
                ('amount', models.DecimalField(decimal_places=2, max_digits=14)),
                ('fee', models.DecimalField(decimal_places=2, default=0, max_digits=14)),
                ('total_debited', models.DecimalField(decimal_places=2, max_digits=14)),
                ('bank_code', models.CharField(max_length=16)),
                ('account_number', models.CharField(max_length=32)),
                ('account_holder_name', models.CharField(max_length=150)),
                ('status', models.CharField(choices=[('processing', 'Processing'), ('succeeded', 'Succeeded'), ('failed', 'Failed'), ('reversed', 'Reversed')], default='processing', max_length=16)),
                ('provider', models.CharField(default='xendit', max_length=32)),
                ('provider_ref', models.CharField(max_length=128, unique=True)),
                ('external_id', models.CharField(max_length=128, unique=True)),
                ('failure_code', models.CharField(blank=True, max_length=64)),
                ('settled_at', models.DateTimeField(blank=True, null=True)),
                ('created_at', models.DateTimeField(auto_now_add=True)),
                ('updated_at', models.DateTimeField(auto_now=True)),
                ('user', models.ForeignKey(on_delete=django.db.models.deletion.PROTECT, related_name='withdrawals', to='users.user')),
            ],
            options={
                'ordering': ('-created_at',),
                'indexes': [models.Index(fields=['user', '-created_at'], name='wallet_with_user_id_1a2d32_idx'), models.Index(fields=['status'], name='wallet_with_status_e9e494_idx')],
                'constraints': [models.CheckConstraint(condition=models.Q(('amount__gt', 0)), name='withdrawal_amount_positive'), models.CheckConstraint(condition=models.Q(('fee__gte', 0)), name='withdrawal_fee_not_negative')],
            },
        ),
    ]
