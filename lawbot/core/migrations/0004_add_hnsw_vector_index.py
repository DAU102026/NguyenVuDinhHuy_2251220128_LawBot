# Generated manually to create pgvector HNSW Index
from django.db import migrations


class Migration(migrations.Migration):

    dependencies = [
        ('core', '0003_migrate_status_to_english'),
    ]

    operations = [
        migrations.RunSQL(
            sql="""
            CREATE INDEX IF NOT EXISTS core_documentchunk_embedding_hnsw
            ON core_documentchunk
            USING hnsw (embedding vector_cosine_ops)
            WITH (m = 16, ef_construction = 64);
            """,
            reverse_sql="DROP INDEX IF EXISTS core_documentchunk_embedding_hnsw;"
        ),
    ]

