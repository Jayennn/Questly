from django.db import migrations


class Migration(migrations.Migration):

    dependencies = [
        ('quests', '0006_quest_deleted_at_quest_deleted_by_and_more'),
    ]

    operations = [
        migrations.AlterModelOptions(
            name='quest',
            options={'default_manager_name': 'objects', 'ordering': ('-created_at', 'id')},
        ),
    ]
