import django.db.models.deletion
import uuid
from django.db import migrations, models


class Migration(migrations.Migration):

    initial = True

    dependencies = [
        ('quests', '0011_tip'),
        ('users', '0011_verificationsubmission_ocr_confidence_and_more'),
    ]

    operations = [
        migrations.CreateModel(
            name='Conversation',
            fields=[
                ('id', models.UUIDField(default=uuid.uuid4, editable=False, primary_key=True, serialize=False)),
                ('created_at', models.DateTimeField(auto_now_add=True)),
                ('closed_at', models.DateTimeField(blank=True, null=True)),
                ('assignment_outcome', models.CharField(blank=True, max_length=32)),
                ('latest_seq', models.PositiveBigIntegerField(default=0)),
                ('assignment', models.OneToOneField(on_delete=django.db.models.deletion.PROTECT, to='quests.questapplication')),
            ],
        ),
        migrations.CreateModel(
            name='Message',
            fields=[
                ('id', models.UUIDField(default=uuid.uuid4, editable=False, primary_key=True, serialize=False)),
                ('body', models.CharField(blank=True, max_length=1000)),
                ('object_key', models.CharField(blank=True, max_length=255)),
                ('moderation_status', models.CharField(default='approved', max_length=16)),
                ('moderation_engine', models.CharField(max_length=48)),
                ('seq', models.PositiveBigIntegerField()),
                ('updated_seq', models.PositiveBigIntegerField()),
                ('created_at', models.DateTimeField(auto_now_add=True)),
                ('read_at', models.DateTimeField(blank=True, null=True)),
                ('deleted_at', models.DateTimeField(blank=True, null=True)),
                ('client_id', models.UUIDField(blank=True, null=True)),
                ('conversation', models.ForeignKey(on_delete=django.db.models.deletion.CASCADE, related_name='messages', to='chat.conversation')),
                ('deleted_by', models.ForeignKey(blank=True, null=True, on_delete=django.db.models.deletion.PROTECT, related_name='+', to='users.user')),
                ('sender', models.ForeignKey(on_delete=django.db.models.deletion.PROTECT, to='users.user')),
            ],
            options={
                'constraints': [models.UniqueConstraint(fields=('conversation', 'seq'), name='chat_position'), models.UniqueConstraint(fields=('conversation', 'updated_seq'), name='chat_change'), models.UniqueConstraint(fields=('conversation', 'sender', 'client_id'), name='chat_client_message'), models.CheckConstraint(condition=models.Q(('updated_seq__gte', models.F('seq'))), name='chat_change_after_send')],
            },
        ),
    ]
