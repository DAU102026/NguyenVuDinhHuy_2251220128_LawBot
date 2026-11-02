"""
Management Command: Cập nhật metadata tham chiếu chéo cho tất cả DocumentChunk hiện có.

Không cần embedding lại:
Chỉ phân tích nội dung text của từng chunk để trích xuất danh sách các Điều luật
được dẫn chiếu (nội bộ văn bản hoặc liên văn bản) và lưu vào trường metadata (JSONField).

Sử dụng:
    python manage.py update_cross_references
    python manage.py update_cross_references --type law
    python manage.py update_cross_references --type proc
"""

import time
import sys
import io
if isinstance(sys.stdout, io.TextIOWrapper):
    sys.stdout.reconfigure(encoding='utf-8')
from collections import Counter
from django.core.management.base import BaseCommand
from core.models import DocumentChunk
from core.cross_reference import extract_cross_references


class Command(BaseCommand):
    help = 'Trích xuất và cập nhật metadata tham chiếu chéo cho các DocumentChunk trong CSDL'

    def add_arguments(self, parser):
        parser.add_argument(
            '--type', type=str, choices=['law', 'proc', 'all'],
            default='all',
            help='Loại chunk cần cập nhật: law, proc, hoặc all'
        )
        parser.add_argument(
            '--batch-size', type=int, default=500,
            help='Kích thước batch khi bulk_update (mặc định 500)'
        )

    def handle(self, *args, **options):
        chunk_type = options['type']
        batch_size = options['batch_size']

        self.stdout.write(self.style.HTTP_INFO(
            "\n=== BẮT ĐẦU CẬP NHẬT METADATA THAM CHIẾU CHÉO ==="
        ))

        qs = DocumentChunk.objects.all().defer('embedding')
        if chunk_type == 'law':
            qs = qs.filter(chunk_type='law')
        elif chunk_type == 'proc':
            qs = qs.filter(chunk_type='procedure')

        total_chunks = qs.count()
        self.stdout.write(f"Tổng số chunks cần quét: {total_chunks}")

        start_time = time.time()
        updated_count = 0
        chunks_with_refs = 0
        total_internal = 0
        total_external = 0
        top_targets = Counter()

        batch = []
        for i, chunk in enumerate(qs.iterator(chunk_size=1000), 1):
            refs = extract_cross_references(chunk.content)
            related = list(dict.fromkeys(r['article'] for r in refs if r.get('article')))

            meta = chunk.metadata or {}
            meta['cross_references'] = refs
            meta['related_articles'] = related
            chunk.metadata = meta

            if refs:
                chunks_with_refs += 1
                for r in refs:
                    if r.get('is_internal'):
                        total_internal += 1
                    else:
                        total_external += 1
                        top_targets[r.get('target_doc', 'Unknown')] += 1

            batch.append(chunk)

            if len(batch) >= batch_size:
                DocumentChunk.objects.bulk_update(batch, ['metadata'])
                updated_count += len(batch)
                self.stdout.write(f"  -> Đã cập nhật {updated_count}/{total_chunks} chunks...", ending='\r')
                batch = []

        if batch:
            DocumentChunk.objects.bulk_update(batch, ['metadata'])
            updated_count += len(batch)

        elapsed = round(time.time() - start_time, 2)
        self.stdout.write(self.style.SUCCESS(
            f"\n\nHOÀN THÀNH trong {elapsed}s!"
        ))
        self.stdout.write(f"- Tổng chunks đã xử lý: {updated_count}")
        self.stdout.write(f"- Chunks phát hiện có tham chiếu: {chunks_with_refs} ({chunks_with_refs/updated_count*100:.1f}%)" if updated_count else "0")
        self.stdout.write(f"- Tổng lượt tham chiếu nội bộ (cùng luật): {total_internal}")
        self.stdout.write(f"- Tổng lượt tham chiếu ngoại vi (liên luật): {total_external}")

        if top_targets:
            self.stdout.write(self.style.HTTP_INFO("\nTop 5 văn bản ngoại vi được dẫn chiếu nhiều nhất:"))
            for doc_name, cnt in top_targets.most_common(5):
                self.stdout.write(f"  * {doc_name}: {cnt} lần")
