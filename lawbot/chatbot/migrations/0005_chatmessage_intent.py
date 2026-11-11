from django.db import migrations, models


class Migration(migrations.Migration):

    dependencies = [
        ('chatbot', '0004_migrate_sender_to_role'),
    ]

    operations = [
        migrations.AddField(
            model_name='chatmessage',
            name='intent',
            field=models.CharField(
                blank=True,
                choices=[
                    ('legal', 'Tư vấn pháp lý'),
                    ('greeting', 'Chào hỏi'),
                    ('thanks', 'Cảm ơn'),
                    ('bye', 'Tạm biệt'),
                    ('about', 'Giới thiệu / Về bot'),
                    ('ack', 'Xác nhận / Tiếp tục'),
                ],
                default='legal',
                max_length=20,
                verbose_name='Ý định (Intent)',
            ),
        ),
    ]

