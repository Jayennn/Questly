import django.db.models.deletion
import uuid
from django.db import migrations, models


class Migration(migrations.Migration):

    initial = True

    dependencies = [
        ('users', '0002_revokedtoken'),
    ]

    operations = [
        migrations.CreateModel(
            name='Quest',
            fields=[
                ('id', models.UUIDField(default=uuid.uuid4, editable=False, primary_key=True, serialize=False)),
                ('title', models.CharField(max_length=100)),
                ('description', models.TextField()),
                ('category', models.CharField(choices=[('deliver_or_collect', 'Deliver Or Collect'), ('buy_on_behalf', 'Buy On Behalf'), ('light_physical_assistance', 'Light Physical Assistance'), ('queue_or_wait', 'Queue Or Wait'), ('tutoring', 'Tutoring'), ('cleaning', 'Cleaning'), ('light_technical_assistance', 'Light Technical Assistance')], max_length=32)),
                ('payment_amount', models.PositiveIntegerField(help_text='Whole rupiah, held in escrow once publishing exists.')),
                ('minimum_level', models.PositiveSmallIntegerField(default=1)),
                ('status', models.CharField(choices=[('open', 'Open'), ('applied', 'Applied'), ('accepted', 'Accepted'), ('in_progress', 'In Progress'), ('completed', 'Completed'), ('paid', 'Paid'), ('cancelled', 'Cancelled'), ('expired', 'Expired')], default='open', max_length=16)),
                ('latitude', models.DecimalField(decimal_places=6, max_digits=9)),
                ('longitude', models.DecimalField(decimal_places=6, max_digits=9)),
                ('start_by', models.DateTimeField()),
                ('expires_at', models.DateTimeField()),
                ('created_at', models.DateTimeField(auto_now_add=True)),
                ('updated_at', models.DateTimeField(auto_now=True)),
                ('quest_giver', models.ForeignKey(on_delete=django.db.models.deletion.PROTECT, related_name='quests', to='users.user')),
            ],
            options={
                'ordering': ('-created_at', 'id'),
                'constraints': [models.CheckConstraint(condition=models.Q(('expires_at__gt', models.F('start_by'))), name='quest_expires_after_start_by'), models.CheckConstraint(condition=models.Q(('payment_amount__gte', 10000), ('payment_amount__lte', 5000000)), name='quest_payment_amount_bounds'), models.CheckConstraint(condition=models.Q(('minimum_level__gte', 1), ('minimum_level__lte', 50)), name='quest_minimum_level_bounds'), models.CheckConstraint(condition=models.Q(('latitude__gte', -90), ('latitude__lte', 90)), name='quest_latitude_bounds'), models.CheckConstraint(condition=models.Q(('longitude__gte', -180), ('longitude__lte', 180)), name='quest_longitude_bounds')],
            },
        ),
    ]
