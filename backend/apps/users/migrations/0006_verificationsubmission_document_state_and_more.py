import django.db.models.deletion
import uuid
from django.db import migrations, models


class Migration(migrations.Migration):

    dependencies = [
        ('users', '0005_user_sanction_expires_at_user_sanctioned_at_and_more'),
    ]

    operations = [
        migrations.AddField(
            model_name='verificationsubmission',
            name='document_state',
            field=models.CharField(default='retained', max_length=16),
        ),
        migrations.AddField(
            model_name='verificationsubmission',
            name='document_type',
            field=models.CharField(default='ktp', max_length=16),
        ),
        migrations.AddField(
            model_name='verificationsubmission',
            name='name_matches_document',
            field=models.BooleanField(blank=True, null=True),
        ),
        migrations.AddField(
            model_name='verificationsubmission',
            name='retention_until',
            field=models.DateTimeField(blank=True, null=True),
        ),
        migrations.AlterField(
            model_name='verificationsubmission',
            name='status',
            field=models.CharField(choices=[('pending', 'Pending'), ('approved', 'Approved'), ('rejected', 'Rejected'), ('expired', 'Expired')], default='pending', max_length=16),
        ),
        migrations.CreateModel(
            name='ReviewClaim',
            fields=[
                ('id', models.UUIDField(default=uuid.uuid4, editable=False, primary_key=True, serialize=False)),
                ('claimed_at', models.DateTimeField(auto_now_add=True)),
                ('expires_at', models.DateTimeField()),
                ('admin', models.ForeignKey(on_delete=django.db.models.deletion.CASCADE, related_name='review_claims', to='users.user')),
                ('submission', models.OneToOneField(on_delete=django.db.models.deletion.CASCADE, related_name='claim', to='users.verificationsubmission')),
            ],
            options={
                'ordering': ('-claimed_at',),
            },
        ),
    ]
