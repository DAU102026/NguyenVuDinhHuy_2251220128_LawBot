"""
Tách mã bí mật của phiên (session_token) khỏi session_id.

Thêm cột theo 3 bước để các phiên đã có nhận mỗi phiên một token riêng:
thêm cột cho phép null -> cấp token cho phiên cũ -> đặt unique + not null.
"""

import uuid

from django.db import migrations, models

import chatbot.models


def assign_tokens(apps, schema_editor):
    ChatSession = apps.get_model('chatbot', 'ChatSession')
    for session in ChatSession.objects.filter(session_token__isnull=True).iterator():
        session.session_token = str(uuid.uuid4())
        session.save(update_fields=['session_token'])


class Migration(migrations.Migration):

    dependencies = [
        ('chatbot', '0005_chatmessage_intent'),
    ]

    operations = [
        migrations.AddField(
            model_name='chatsession',
            name='session_token',
            field=models.CharField(editable=False, max_length=64, null=True, verbose_name='Mã bí mật của phiên'),
        ),
        migrations.RunPython(assign_tokens, migrations.RunPython.noop),
        migrations.AlterField(
            model_name='chatsession',
            name='session_token',
            field=models.CharField(
                default=chatbot.models.generate_session_token, editable=False, max_length=64,
                unique=True, verbose_name='Mã bí mật của phiên',
            ),
        ),
    ]
