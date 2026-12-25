import django.db.models.deletion
import uuid
from django.db import migrations, models


class Migration(migrations.Migration):

    dependencies = [
        ('users', '0002_revokedtoken'),
        ('wallet', '0002_escrowhold'),
    ]

    operations = [
        migrations.CreateModel(
            name='TopUp',
            fields=[
                ('id', models.UUIDField(default=uuid.uuid4, editable=False, primary_key=True, serialize=False)),
                ('amount', models.DecimalField(decimal_places=2, max_digits=14)),
                ('status', models.CharField(choices=[('pending', 'Pending'), ('paid', 'Paid'), ('expired', 'Expired'), ('failed', 'Failed')], default='pending', max_length=16)),
                ('provider', models.CharField(default='xendit', max_length=32)),
                ('provider_ref', models.CharField(max_length=128, unique=True)),
                ('external_id', models.CharField(max_length=128, unique=True)),
                ('checkout_url', models.URLField(blank=True, max_length=512)),
                ('paid_amount', models.DecimalField(blank=True, decimal_places=2, max_digits=14, null=True)),
                ('paid_at', models.DateTimeField(blank=True, null=True)),
                ('payment_method', models.CharField(blank=True, max_length=64)),
                ('payment_channel', models.CharField(blank=True, max_length=64)),
                ('expires_at', models.DateTimeField(blank=True, null=True)),
                ('created_at', models.DateTimeField(auto_now_add=True)),
                ('updated_at', models.DateTimeField(auto_now=True)),
                ('user', models.ForeignKey(on_delete=django.db.models.deletion.PROTECT, related_name='top_ups', to='users.user')),
            ],
            options={
                'ordering': ('-created_at',),
                'indexes': [models.Index(fields=['user', '-created_at'], name='wallet_topu_user_id_c9a5a4_idx'), models.Index(fields=['status'], name='wallet_topu_status_e6fae9_idx')],
                'constraints': [models.CheckConstraint(condition=models.Q(('amount__gt', 0)), name='top_up_amount_positive')],
            },
        ),
    ]
