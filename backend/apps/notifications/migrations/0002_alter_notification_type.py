from django.db import migrations, models


class Migration(migrations.Migration):

    dependencies = [
        ('notifications', '0001_initial'),
    ]

    operations = [
        migrations.AlterField(
            model_name='notification',
            name='type',
            field=models.CharField(choices=[('new_application', 'New Application'), ('application_approved', 'Application Approved'), ('application_rejected', 'Application Rejected'), ('assignment_timed_out', 'Assignment Timed Out'), ('quest_cancelled', 'Quest Cancelled'), ('quest_reopened', 'Quest Reopened'), ('quest_expired', 'Quest Expired'), ('evidence_uploaded', 'Evidence Uploaded'), ('funds_released', 'Funds Released'), ('tip_received', 'Tip Received'), ('new_rating', 'New Rating'), ('verification_approved', 'Verification Approved'), ('verification_rejected', 'Verification Rejected'), ('withdrawal_settled', 'Withdrawal Settled'), ('withdrawal_failed', 'Withdrawal Failed'), ('sanction_lifted', 'Sanction Lifted'), ('new_message', 'New Message'), ('message_removed', 'Message Removed')], max_length=32),
        ),
    ]
