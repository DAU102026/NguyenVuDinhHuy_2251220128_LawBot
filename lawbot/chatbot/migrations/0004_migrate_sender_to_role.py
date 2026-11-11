from django.db import migrations


def migrate_role_forward(apps, schema_editor):
    ChatMessage = apps.get_model('chatbot', 'ChatMessage')
    ChatMessage.objects.filter(sender='bot').update(role='assistant')
    ChatMessage.objects.filter(sender='user').update(role='user')


def migrate_role_backward(apps, schema_editor):
    ChatMessage = apps.get_model('chatbot', 'ChatMessage')
    ChatMessage.objects.filter(role='assistant').update(sender='bot')
    ChatMessage.objects.filter(role='user').update(sender='user')


class Migration(migrations.Migration):

    dependencies = [
        ('chatbot', '0003_chatmessage_confidence_score_chatmessage_is_resolved_and_more'),
    ]

    operations = [
        migrations.RunPython(migrate_role_forward, migrate_role_backward),
    ]

