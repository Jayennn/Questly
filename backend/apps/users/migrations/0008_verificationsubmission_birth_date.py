from django.db import migrations, models


class Migration(migrations.Migration):

    dependencies = [
        ('users', '0007_verificationsubmission_object_key'),
    ]

    operations = [
        migrations.AddField(
            model_name='verificationsubmission',
            name='birth_date',
            field=models.DateField(blank=True, null=True),
        ),
    ]
