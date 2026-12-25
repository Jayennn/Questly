from django.db import migrations, models


class Migration(migrations.Migration):

    dependencies = [
        ('audit', '0001_initial'),
    ]

    operations = [
        migrations.AlterField(
            model_name='auditlog',
            name='action',
            field=models.CharField(choices=[('quest_deleted', 'Quest Deleted'), ('quest_delete_refused', 'Quest Delete Refused'), ('report_forwarded', 'Report Forwarded'), ('report_rejected', 'Report Rejected'), ('user_suspended', 'User Suspended'), ('user_banned', 'User Banned'), ('sanction_lifted', 'Sanction Lifted'), ('verification_approved', 'Verification Approved'), ('verification_rejected', 'Verification Rejected'), ('escrow_held', 'Escrow Held'), ('escrow_released', 'Escrow Released'), ('escrow_refunded', 'Escrow Refunded'), ('withdrawal_reserved', 'Withdrawal Reserved'), ('withdrawal_settled', 'Withdrawal Settled'), ('withdrawal_failed', 'Withdrawal Failed'), ('assignment_cancelled', 'Assignment Cancelled')], max_length=40),
        ),
    ]
