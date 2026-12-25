import django.db.models.deletion
from django.db import migrations, models


class Migration(migrations.Migration):

    dependencies = [
        ('quests', '0005_questapplication_cancellation_reason'),
        ('users', '0005_user_sanction_expires_at_user_sanctioned_at_and_more'),
    ]

    operations = [
        migrations.AddField(
            model_name='quest',
            name='deleted_at',
            field=models.DateTimeField(blank=True, null=True),
        ),
        migrations.AddField(
            model_name='quest',
            name='deleted_by',
            field=models.ForeignKey(blank=True, null=True, on_delete=django.db.models.deletion.SET_NULL, related_name='quests_deleted', to='users.user'),
        ),
        migrations.AddField(
            model_name='quest',
            name='deletion_reason',
            field=models.CharField(blank=True, max_length=500),
        ),
    ]
