from django.db import migrations, models


class Migration(migrations.Migration):

    dependencies = [
        ('quests', '0004_quest_confirmation_deadline_at'),
    ]

    operations = [
        migrations.AddField(
            model_name='questapplication',
            name='cancellation_reason',
            field=models.CharField(blank=True, max_length=300),
        ),
    ]
