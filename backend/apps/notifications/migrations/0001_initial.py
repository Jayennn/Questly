import uuid

import django.db.models.deletion
import django.db.models.expressions
from django.db import migrations, models

CREATE_SEQUENCE = """
CREATE SEQUENCE notifications_notification_seq
    AS bigint
    START WITH 1
    INCREMENT BY 1
    NO MINVALUE
    NO MAXVALUE
    CACHE 1
"""

DROP_SEQUENCE = "DROP SEQUENCE notifications_notification_seq"

class Migration(migrations.Migration):
    initial = True

    dependencies = [
        ("users", "0008_verificationsubmission_birth_date"),
    ]

    operations = [
        migrations.RunSQL(CREATE_SEQUENCE, DROP_SEQUENCE),
        migrations.CreateModel(
            name="Notification",
            fields=[
                (
                    "id",
                    models.UUIDField(
                        default=uuid.uuid4,
                        editable=False,
                        primary_key=True,
                        serialize=False,
                    ),
                ),
                (
                    "type",
                    models.CharField(
                        choices=[
                            ("new_application", "New Application"),
                            ("application_approved", "Application Approved"),
                            ("application_rejected", "Application Rejected"),
                            ("assignment_timed_out", "Assignment Timed Out"),
                            ("quest_cancelled", "Quest Cancelled"),
                            ("quest_reopened", "Quest Reopened"),
                            ("quest_expired", "Quest Expired"),
                            ("evidence_uploaded", "Evidence Uploaded"),
                            ("funds_released", "Funds Released"),
                            ("new_rating", "New Rating"),
                            ("verification_approved", "Verification Approved"),
                            ("verification_rejected", "Verification Rejected"),
                            ("withdrawal_settled", "Withdrawal Settled"),
                            ("withdrawal_failed", "Withdrawal Failed"),
                            ("sanction_lifted", "Sanction Lifted"),
                            ("new_message", "New Message"),
                            ("message_removed", "Message Removed"),
                        ],
                        max_length=32,
                    ),
                ),
                ("payload", models.JSONField(default=dict)),
                ("read_at", models.DateTimeField(blank=True, null=True)),
                ("created_at", models.DateTimeField(auto_now_add=True)),
                (
                    "seq",
                    models.BigIntegerField(
                        db_default=django.db.models.expressions.RawSQL(
                            "nextval('notifications_notification_seq')", ()
                        ),
                        editable=False,
                        help_text=(
                            "Monotonic per table; the polling watermark and "
                            "cursor key."
                        ),
                        unique=True,
                    ),
                ),
                (
                    "recipient",
                    models.ForeignKey(
                        on_delete=django.db.models.deletion.CASCADE,
                        related_name="notifications",
                        to="users.user",
                    ),
                ),
            ],
            options={
                "ordering": ("-seq",),
                "indexes": [
                    models.Index(
                        fields=["recipient", "-seq"],
                        name="notification_recipient_seq",
                    ),
                    models.Index(
                        condition=models.Q(("read_at__isnull", True)),
                        fields=["recipient"],
                        name="notification_unread",
                    ),
                ],
            },
        ),
        migrations.CreateModel(
            name="PushDevice",
            fields=[
                (
                    "id",
                    models.UUIDField(
                        default=uuid.uuid4,
                        editable=False,
                        primary_key=True,
                        serialize=False,
                    ),
                ),
                ("expo_push_token", models.CharField(max_length=128, unique=True)),
                (
                    "platform",
                    models.CharField(
                        choices=[("android", "Android"), ("ios", "Ios")],
                        max_length=8,
                    ),
                ),
                ("last_seen_at", models.DateTimeField()),
                ("created_at", models.DateTimeField(auto_now_add=True)),
                (
                    "user",
                    models.ForeignKey(
                        on_delete=django.db.models.deletion.CASCADE,
                        related_name="push_devices",
                        to="users.user",
                    ),
                ),
            ],
            options={
                "ordering": ("-last_seen_at", "id"),
                "indexes": [
                    models.Index(
                        fields=["user", "-last_seen_at"], name="device_user_seen"
                    )
                ],
            },
        ),
    ]
