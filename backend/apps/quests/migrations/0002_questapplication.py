import django.db.models.deletion
import uuid
from django.db import migrations, models


class Migration(migrations.Migration):

    dependencies = [
        ('quests', '0001_initial'),
        ('users', '0002_revokedtoken'),
    ]

    operations = [
        migrations.CreateModel(
            name='QuestApplication',
            fields=[
                ('id', models.UUIDField(default=uuid.uuid4, editable=False, primary_key=True, serialize=False)),
                ('status', models.CharField(choices=[('applied', 'Applied'), ('accepted', 'Accepted'), ('rejected', 'Rejected'), ('withdrawn', 'Withdrawn'), ('timed_out', 'Timed Out'), ('expired', 'Expired'), ('cancelled_by_giver', 'Cancelled By Giver'), ('cancelled_by_admin', 'Cancelled By Admin')], default='applied', max_length=20)),
                ('message', models.CharField(blank=True, max_length=300)),
                ('applied_at', models.DateTimeField(auto_now_add=True)),
                ('decided_at', models.DateTimeField(blank=True, null=True)),
                ('adventurer', models.ForeignKey(on_delete=django.db.models.deletion.PROTECT, related_name='quest_applications', to='users.user')),
                ('quest', models.ForeignKey(on_delete=django.db.models.deletion.CASCADE, related_name='applications', to='quests.quest')),
            ],
            options={
                'ordering': ('-applied_at', 'id'),
                'constraints': [models.UniqueConstraint(condition=models.Q(('status__in', ('applied', 'accepted'))), fields=('quest', 'adventurer'), name='one_live_application_per_adventurer'), models.UniqueConstraint(condition=models.Q(('status', 'accepted')), fields=('quest',), name='one_accepted_application_per_quest')],
            },
        ),
    ]
