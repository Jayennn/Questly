from django.db import migrations, models


class Migration(migrations.Migration):

    dependencies = [
        ('users', '0006_verificationsubmission_document_state_and_more'),
    ]

    operations = [
        migrations.AddField(
            model_name='verificationsubmission',
            name='object_key',
            field=models.CharField(blank=True, max_length=255),
        ),
    ]
