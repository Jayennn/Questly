import django.db.models.deletion
import uuid
from django.db import migrations, models


class Migration(migrations.Migration):

    dependencies = [
        ('quests', '0003_quest_accepted_at_quest_cancellation_reason_and_more'),
        ('wallet', '0001_initial'),
    ]

    operations = [
        migrations.CreateModel(
            name='EscrowHold',
            fields=[
                ('id', models.UUIDField(default=uuid.uuid4, editable=False, primary_key=True, serialize=False)),
                ('amount', models.DecimalField(decimal_places=2, max_digits=14)),
                ('status', models.CharField(choices=[('held', 'Held'), ('released', 'Released'), ('refunded', 'Refunded')], default='held', max_length=16)),
                ('held_at', models.DateTimeField(auto_now_add=True)),
                ('released_at', models.DateTimeField(blank=True, null=True)),
                ('ledger_account', models.ForeignKey(on_delete=django.db.models.deletion.PROTECT, related_name='escrow_holds', to='wallet.ledgeraccount')),
                ('quest', models.OneToOneField(on_delete=django.db.models.deletion.PROTECT, related_name='escrow_hold', to='quests.quest')),
            ],
            options={
                'ordering': ('-held_at', 'id'),
            },
        ),
    ]
