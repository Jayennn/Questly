from django.db import migrations


def open_existing(apps, schema_editor):
    application = apps.get_model("quests", "QuestApplication")
    conversation = apps.get_model("chat", "Conversation")
    accepted = application.objects.filter(status="accepted").values_list("pk", flat=True)
    conversation.objects.bulk_create(
        (conversation(assignment_id=pk) for pk in accepted.iterator()),
        batch_size=500,
        ignore_conflicts=True,
    )


class Migration(migrations.Migration):
    dependencies = [("chat", "0001_initial")]
    operations = [migrations.RunPython(open_existing, migrations.RunPython.noop)]
