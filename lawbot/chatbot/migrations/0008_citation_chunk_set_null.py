import django.db.models.deletion
from django.db import migrations, models


class Migration(migrations.Migration):

    dependencies = [
        ('chatbot', '0007_citation_match_type'),
        ('core', '0004_add_hnsw_vector_index'),
    ]

    operations = [
        migrations.AlterField(
            model_name='citation',
            name='chunk',
            field=models.ForeignKey(
                blank=True, null=True, on_delete=django.db.models.deletion.SET_NULL,
                related_name='citations', to='core.documentchunk', verbose_name='Đoạn trích dẫn',
            ),
        ),
    ]
