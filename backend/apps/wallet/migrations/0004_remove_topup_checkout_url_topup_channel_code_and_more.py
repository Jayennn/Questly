from django.db import migrations, models


class Migration(migrations.Migration):

    dependencies = [
        ('wallet', '0003_topup'),
    ]

    operations = [
        migrations.RemoveField(
            model_name='topup',
            name='checkout_url',
        ),
        migrations.AddField(
            model_name='topup',
            name='channel_code',
            field=models.CharField(blank=True, max_length=32),
        ),
        migrations.AddField(
            model_name='topup',
            name='qr_string',
            field=models.TextField(blank=True),
        ),
    ]
