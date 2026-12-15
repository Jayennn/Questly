from django.db import migrations, models


def mark_existing_accounts_verified(apps, schema_editor):
    """Accounts created before email OTP existed have already been in use.

    Locking them out on deploy would strand every existing session's next login
    behind a code that was never sent. New rows still default to unverified.
    """
    User = apps.get_model("users", "User")
    User.objects.all().update(is_email_verified=True)


class Migration(migrations.Migration):
    dependencies = [
        ("users", "0009_user_avatar_key_user_bio_user_social_media_and_more"),
    ]

    operations = [
        migrations.AddField(
            model_name="user",
            name="is_email_verified",
            field=models.BooleanField(default=False),
        ),
        migrations.RunPython(
            mark_existing_accounts_verified,
            migrations.RunPython.noop,
        ),
    ]
