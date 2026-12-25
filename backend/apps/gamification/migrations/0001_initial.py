import django.db.models.deletion
import uuid
from django.db import migrations, models


class Migration(migrations.Migration):

    initial = True

    dependencies = [
        ('quests', '0004_quest_confirmation_deadline_at'),
        ('users', '0004_verification_status_pending_review'),
    ]

    operations = [
        migrations.CreateModel(
            name='XpTransaction',
            fields=[
                ('id', models.UUIDField(default=uuid.uuid4, editable=False, primary_key=True, serialize=False)),
                ('amount', models.PositiveSmallIntegerField()),
                ('reason', models.CharField(choices=[('quest_paid', 'Quest Paid')], max_length=32)),
                ('created_at', models.DateTimeField(auto_now_add=True)),
                ('quest', models.ForeignKey(blank=True, null=True, on_delete=django.db.models.deletion.PROTECT, related_name='xp_transactions', to='quests.quest')),
                ('user', models.ForeignKey(on_delete=django.db.models.deletion.PROTECT, related_name='xp_transactions', to='users.user')),
            ],
            options={
                'ordering': ('-created_at', 'id'),
                'constraints': [models.UniqueConstraint(condition=models.Q(('quest__isnull', False)), fields=('user', 'quest', 'reason'), name='one_xp_award_per_quest_and_reason'), models.CheckConstraint(condition=models.Q(('amount__gt', 0)), name='xp_transaction_amount_positive')],
            },
        ),
    ]
