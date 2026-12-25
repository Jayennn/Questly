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
            name='Report',
            fields=[
                ('id', models.UUIDField(default=uuid.uuid4, editable=False, primary_key=True, serialize=False)),
                ('target_type', models.CharField(choices=[('quest', 'Quest'), ('user', 'User'), ('message', 'Message')], max_length=16)),
                ('target_id', models.UUIDField()),
                ('category', models.CharField(choices=[('fraud', 'Fraud'), ('harassment', 'Harassment'), ('prohibited_content', 'Prohibited Content'), ('spam', 'Spam'), ('false_information', 'False Information'), ('other', 'Other')], max_length=32)),
                ('reason', models.TextField()),
                ('status', models.CharField(choices=[('open', 'Open'), ('forwarded', 'Forwarded'), ('resolved', 'Resolved'), ('rejected', 'Rejected')], default='open', max_length=16)),
                ('forwarded_to', models.CharField(blank=True, max_length=32)),
                ('forwarded_at', models.DateTimeField(blank=True, null=True)),
                ('resolution', models.CharField(blank=True, choices=[('quest_deleted', 'Quest Deleted'), ('message_deleted', 'Message Deleted'), ('user_suspended', 'User Suspended'), ('user_banned', 'User Banned'), ('no_violation', 'No Violation')], max_length=32)),
                ('resolved_at', models.DateTimeField(blank=True, null=True)),
                ('created_at', models.DateTimeField(auto_now_add=True)),
                ('reporter', models.ForeignKey(on_delete=django.db.models.deletion.PROTECT, related_name='reports_submitted', to='users.user')),
                ('resolved_by', models.ForeignKey(blank=True, null=True, on_delete=django.db.models.deletion.SET_NULL, related_name='reports_resolved', to='users.user')),
            ],
            options={
                'ordering': ('-created_at', 'id'),
            },
        ),
        migrations.CreateModel(
            name='ModerationAction',
            fields=[
                ('id', models.UUIDField(default=uuid.uuid4, editable=False, primary_key=True, serialize=False)),
                ('action', models.CharField(choices=[('quest_deleted', 'Quest Deleted'), ('user_suspended', 'User Suspended'), ('user_banned', 'User Banned'), ('sanction_lifted', 'Sanction Lifted'), ('report_forwarded', 'Report Forwarded'), ('report_rejected', 'Report Rejected'), ('verification_approved', 'Verification Approved'), ('verification_rejected', 'Verification Rejected')], max_length=32)),
                ('target_type', models.CharField(blank=True, max_length=16)),
                ('target_id', models.UUIDField(blank=True, null=True)),
                ('reason', models.TextField(blank=True)),
                ('created_at', models.DateTimeField(auto_now_add=True)),
                ('admin', models.ForeignKey(on_delete=django.db.models.deletion.PROTECT, related_name='moderation_actions', to='users.user')),
                ('report', models.ForeignKey(blank=True, null=True, on_delete=django.db.models.deletion.SET_NULL, related_name='moderation_actions', to='moderation.report')),
            ],
            options={
                'ordering': ('-created_at', 'id'),
            },
        ),
        migrations.AddIndex(
            model_name='report',
            index=models.Index(fields=['target_type', 'target_id'], name='moderation__target__dc17d8_idx'),
        ),
        migrations.AddIndex(
            model_name='report',
            index=models.Index(fields=['status', 'created_at'], name='moderation__status_2a84ce_idx'),
        ),
        migrations.AddConstraint(
            model_name='report',
            constraint=models.UniqueConstraint(condition=models.Q(('status__in', ('open', 'forwarded'))), fields=('reporter', 'target_type', 'target_id'), name='one_live_report_per_reporter_and_target'),
        ),
        migrations.AddIndex(
            model_name='moderationaction',
            index=models.Index(fields=['target_type', 'target_id'], name='moderation__target__deb4a3_idx'),
        ),
        migrations.AddIndex(
            model_name='moderationaction',
            index=models.Index(fields=['action', 'created_at'], name='moderation__action_344c23_idx'),
        ),
    ]
