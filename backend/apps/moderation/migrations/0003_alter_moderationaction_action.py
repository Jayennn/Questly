from django.db import migrations, models


class Migration(migrations.Migration):

    dependencies = [
        ('moderation', '0002_alter_moderationaction_target_type'),
    ]

    operations = [
        migrations.AlterField(
            model_name='moderationaction',
            name='action',
            field=models.CharField(choices=[('message_deleted', 'Message Deleted'), ('quest_deleted', 'Quest Deleted'), ('user_suspended', 'User Suspended'), ('user_banned', 'User Banned'), ('sanction_lifted', 'Sanction Lifted'), ('report_forwarded', 'Report Forwarded'), ('report_rejected', 'Report Rejected'), ('verification_approved', 'Verification Approved'), ('verification_rejected', 'Verification Rejected')], max_length=32),
        ),
    ]
