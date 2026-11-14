from django.db import migrations, models


class Migration(migrations.Migration):

    dependencies = [
        ('chatbot', '0006_chatsession_session_token'),
    ]

    operations = [
        migrations.AddField(
            model_name='citation',
            name='match_type',
            field=models.CharField(
                choices=[('marker', 'Ký hiệu [n]'), ('article_match', 'Đối chiếu số Điều/Khoản')],
                default='marker', max_length=20, verbose_name='Cách xác định căn cứ',
            ),
        ),
    ]
