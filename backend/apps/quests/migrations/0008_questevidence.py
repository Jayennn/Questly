import django.db.models.deletion
import uuid
from django.db import migrations, models


class Migration(migrations.Migration):

    dependencies = [
        ('quests', '0007_alter_quest_options'),
        ('users', '0008_verificationsubmission_birth_date'),
    ]

    operations = [
        migrations.CreateModel(
            name='QuestEvidence',
            fields=[
                ('id', models.UUIDField(default=uuid.uuid4, editable=False, primary_key=True, serialize=False)),
                ('object_key', models.CharField(max_length=255, unique=True)),
                ('content_type', models.CharField(max_length=64)),
                ('byte_size', models.PositiveIntegerField()),
                ('width', models.PositiveIntegerField()),
                ('height', models.PositiveIntegerField()),
                ('moderation_status', models.CharField(choices=[('approved', 'Approved'), ('flagged', 'Flagged'), ('removed', 'Removed')], default='approved', max_length=16)),
                ('moderation_reason', models.CharField(blank=True, max_length=300)),
                ('removed_at', models.DateTimeField(blank=True, null=True)),
                ('created_at', models.DateTimeField(auto_now_add=True)),
                ('updated_at', models.DateTimeField(auto_now=True)),
                ('quest', models.ForeignKey(on_delete=django.db.models.deletion.CASCADE, related_name='evidence', to='quests.quest')),
                ('removed_by', models.ForeignKey(blank=True, null=True, on_delete=django.db.models.deletion.PROTECT, related_name='quest_evidence_removed', to='users.user')),
                ('uploaded_by', models.ForeignKey(on_delete=django.db.models.deletion.PROTECT, related_name='quest_evidence', to='users.user')),
            ],
            options={
                'verbose_name_plural': 'quest evidence',
                'ordering': ('created_at', 'id'),
                'indexes': [models.Index(fields=['quest', 'created_at'], name='quests_ques_quest_i_f19f3b_idx'), models.Index(fields=['moderation_status'], name='quests_ques_moderat_985873_idx')],
            },
        ),
    ]
