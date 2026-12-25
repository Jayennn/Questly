from django.db import migrations, models


class Migration(migrations.Migration):

    dependencies = [
        ('users', '0010_user_is_email_verified'),
    ]

    operations = [
        migrations.AddField(
            model_name='verificationsubmission',
            name='ocr_confidence',
            field=models.FloatField(blank=True, null=True),
        ),
        migrations.AddField(
            model_name='verificationsubmission',
            name='ocr_flags',
            field=models.JSONField(blank=True, default=list),
        ),
        migrations.AddField(
            model_name='verificationsubmission',
            name='ocr_full_name',
            field=models.CharField(blank=True, default='', max_length=150),
        ),
        migrations.AddField(
            model_name='verificationsubmission',
            name='ocr_nik',
            field=models.CharField(blank=True, default='', max_length=32),
        ),
    ]
