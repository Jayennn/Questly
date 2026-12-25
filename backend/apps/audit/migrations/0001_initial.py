import django.db.models.deletion
import uuid
from django.db import migrations, models


class Migration(migrations.Migration):

    initial = True

    dependencies = [
        ('users', '0005_user_sanction_expires_at_user_sanctioned_at_and_more'),
    ]

    operations = [
        migrations.CreateModel(
            name='AuditLog',
            fields=[
                ('id', models.UUIDField(default=uuid.uuid4, editable=False, primary_key=True, serialize=False)),
                ('actor_label', models.CharField(blank=True, max_length=64)),
                ('action', models.CharField(choices=[('user_suspended', 'User Suspended'), ('user_banned', 'User Banned'), ('sanction_lifted', 'Sanction Lifted'), ('verification_approved', 'Verification Approved'), ('verification_rejected', 'Verification Rejected'), ('escrow_held', 'Escrow Held'), ('escrow_released', 'Escrow Released'), ('escrow_refunded', 'Escrow Refunded'), ('withdrawal_reserved', 'Withdrawal Reserved'), ('withdrawal_settled', 'Withdrawal Settled'), ('withdrawal_failed', 'Withdrawal Failed'), ('assignment_cancelled', 'Assignment Cancelled')], max_length=40)),
                ('object_type', models.CharField(max_length=32)),
                ('object_id', models.UUIDField(blank=True, null=True)),
                ('metadata', models.JSONField(default=dict)),
                ('created_at', models.DateTimeField(auto_now_add=True)),
                ('actor', models.ForeignKey(blank=True, null=True, on_delete=django.db.models.deletion.PROTECT, related_name='audit_entries', to='users.user')),
            ],
            options={
                'ordering': ('-created_at', 'id'),
                'indexes': [models.Index(fields=['object_type', 'object_id'], name='audit_audit_object__1f9df3_idx'), models.Index(fields=['action', 'created_at'], name='audit_audit_action_766c6d_idx')],
            },
        ),
    ]
