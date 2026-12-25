from django.db import migrations, models


class Migration(migrations.Migration):

    dependencies = [
        ('quests', '0008_questevidence'),
    ]

    operations = [
        migrations.AddField(
            model_name='quest',
            name='reassign_count',
            field=models.PositiveSmallIntegerField(default=0),
        ),
        migrations.AlterField(
            model_name='questapplication',
            name='status',
            field=models.CharField(choices=[('applied', 'Applied'), ('accepted', 'Accepted'), ('rejected', 'Rejected'), ('withdrawn', 'Withdrawn'), ('withdrawn_pending', 'Withdrawn Pending'), ('withdrawn_by_giver', 'Withdrawn By Giver'), ('timed_out', 'Timed Out'), ('expired', 'Expired'), ('cancelled_by_giver', 'Cancelled By Giver'), ('cancelled_by_admin', 'Cancelled By Admin')], default='applied', max_length=20),
        ),
    ]
