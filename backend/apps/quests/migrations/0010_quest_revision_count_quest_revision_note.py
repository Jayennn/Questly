from django.db import migrations, models


class Migration(migrations.Migration):

    dependencies = [
        ('quests', '0009_quest_reassign_count_alter_questapplication_status'),
    ]

    operations = [
        migrations.AddField(
            model_name='quest',
            name='revision_count',
            field=models.PositiveSmallIntegerField(default=0),
        ),
        migrations.AddField(
            model_name='quest',
            name='revision_note',
            field=models.CharField(blank=True, max_length=300),
        ),
    ]
