from django.db import migrations, models


class Migration(migrations.Migration):

    dependencies = [
        ('audit', '0008_alter_auditlog_action'),
    ]

    operations = [
        migrations.AlterField(
            model_name='auditlog',
            name='action',
            field=models.CharField(choices=[('message_deleted', 'Message Deleted'), ('quest_deleted', 'Quest Deleted'), ('quest_delete_refused', 'Quest Delete Refused'), ('report_forwarded', 'Report Forwarded'), ('report_rejected', 'Report Rejected'), ('user_suspended', 'User Suspended'), ('user_banned', 'User Banned'), ('sanction_lifted', 'Sanction Lifted'), ('verification_approved', 'Verification Approved'), ('verification_rejected', 'Verification Rejected'), ('verification_review_claimed', 'Verification Review Claimed'), ('verification_expired', 'Verification Expired'), ('ktp_document_viewed', 'Ktp Document Viewed'), ('ktp_document_purged', 'Ktp Document Purged'), ('escrow_held', 'Escrow Held'), ('escrow_released', 'Escrow Released'), ('tip_sent', 'Tip Sent'), ('escrow_refunded', 'Escrow Refunded'), ('withdrawal_reserved', 'Withdrawal Reserved'), ('withdrawal_settled', 'Withdrawal Settled'), ('withdrawal_failed', 'Withdrawal Failed'), ('withdrawal_reconciled', 'Withdrawal Reconciled'), ('assignment_cancelled', 'Assignment Cancelled'), ('quest_evidence_added', 'Quest Evidence Added'), ('quest_evidence_removed', 'Quest Evidence Removed')], max_length=40),
        ),
    ]
