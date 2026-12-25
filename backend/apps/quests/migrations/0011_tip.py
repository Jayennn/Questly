import django.db.models.deletion
from django.db import migrations, models


class Migration(migrations.Migration):

    dependencies = [
        ('quests', '0010_quest_revision_count_quest_revision_note'),
        ('users', '0011_verificationsubmission_ocr_confidence_and_more'),
    ]

    operations = [
        migrations.CreateModel(
            name='Tip',
            fields=[
                ('quest', models.OneToOneField(on_delete=django.db.models.deletion.PROTECT, primary_key=True, serialize=False, to='quests.quest')),
                ('idempotency_key', models.CharField(max_length=128)),
                ('amount', models.PositiveBigIntegerField()),
                ('note', models.CharField(blank=True, max_length=200)),
                ('created_at', models.DateTimeField(auto_now_add=True)),
                ('giver', models.ForeignKey(on_delete=django.db.models.deletion.PROTECT, related_name='tips_sent', to='users.user')),
                ('runner', models.ForeignKey(on_delete=django.db.models.deletion.PROTECT, related_name='tips_received', to='users.user')),
            ],
            options={
                'constraints': [models.UniqueConstraint(fields=('giver', 'idempotency_key'), name='unique_giver_tip_key'), models.CheckConstraint(condition=models.Q(('amount__gt', 0)), name='positive_tip'), models.CheckConstraint(condition=models.Q(('giver', models.F('runner')), _negated=True), name='distinct_tip_users')],
            },
        ),
    ]
