"""
Chạy pipeline: Chunking → Embedding → Lưu vào DocumentChunk (pgvector).

Dùng:
    python manage.py run_embedding              # Xử lý tất cả
    python manage.py run_embedding --type law   # Chỉ văn bản luật
    python manage.py run_embedding --type proc  # Chỉ thủ tục
    python manage.py run_embedding --force      # Xóa chunks cũ, chạy lại
"""

from django.core.management.base import BaseCommand
from core.models import LegalDocument, Procedure, DocumentChunk
from core.chunking import chunk_legal_document, chunk_procedure
from core.embedding import get_embeddings_batch


class Command(BaseCommand):
    help = 'Chunking + Embedding toàn bộ văn bản luật và thủ tục hành chính'

    def add_arguments(self, parser):
        parser.add_argument(
            '--type', type=str, choices=['law', 'proc', 'all'],
            default='all',
            help='Loại dữ liệu: law (luật), proc (thủ tục), all (cả hai)'
        )
        parser.add_argument(
            '--force', action='store_true',
            help='Xóa chunks cũ và chạy lại từ đầu'
        )
        parser.add_argument(
            '--batch-size', type=int, default=32,
            help='Số chunks embedding cùng lúc (giảm nếu thiếu RAM)'
        )

    def handle(self, *args, **options):
        process_type = options['type']
        force = options['force']
        batch_size = options['batch_size']

        total_chunks_created = 0

        # ==============================
        # XỬ LÝ VĂN BẢN LUẬT
        # ==============================
        if process_type in ('law', 'all'):
            self.stdout.write(self.style.HTTP_INFO(
                '\n=== XU LY VAN BAN LUAT ==='
            ))
            total_chunks_created += self._process_laws(force, batch_size)

        # ==============================
        # XỬ LÝ THỦ TỤC HÀNH CHÍNH
        # ==============================
        if process_type in ('proc', 'all'):
            self.stdout.write(self.style.HTTP_INFO(
                '\n=== XU LY THU TUC HANH CHINH ==='
            ))
            total_chunks_created += self._process_procedures(force, batch_size)

        # Tổng kết
        total_in_db = DocumentChunk.objects.count()
        self.stdout.write('')
        self.stdout.write(self.style.SUCCESS(
            f'HOAN THANH! Tao moi {total_chunks_created} chunks.'
        ))
        self.stdout.write(self.style.SUCCESS(
            f'Tong chunks trong DB: {total_in_db}'
        ))

    def _process_laws(self, force: bool, batch_size: int) -> int:
        """Xử lý tất cả văn bản luật."""
        documents = LegalDocument.objects.all()
        total_created = 0

        for doc in documents:
            existing = DocumentChunk.objects.filter(legal_document=doc).count()

            if existing > 0 and not force:
                self.stdout.write(
                    f'  Bo qua: {doc.document_number} (da co {existing} chunks)'
                )
                continue

            if existing > 0 and force:
                DocumentChunk.objects.filter(legal_document=doc).delete()
                self.stdout.write(
                    f'  Xoa {existing} chunks cu cua {doc.document_number}'
                )

            self.stdout.write(
                f'  Dang xu ly: {doc.document_number} - {doc.title}'
            )

            # Bước 1: Chunking
            chunks_data = chunk_legal_document(doc.content, doc.id)
            self.stdout.write(f'    -> {len(chunks_data)} chunks')

            if not chunks_data:
                self.stdout.write(self.style.WARNING(
                    '    -> Khong tim thay Dieu nao!'
                ))
                continue

            # Bước 2: Embedding (batch)
            texts = [c['content'] for c in chunks_data]
            self.stdout.write(f'    -> Dang embedding {len(texts)} chunks...')
            embeddings = get_embeddings_batch(texts, batch_size=batch_size)

            # Bước 3: Lưu vào DB
            chunk_objects = []
            for chunk_data, embedding in zip(chunks_data, embeddings):
                chunk_objects.append(DocumentChunk(
                    legal_document=doc,
                    procedure=None,
                    chunk_type='law',
                    content=chunk_data['content'],
                    reference=chunk_data['reference'],
                    embedding=embedding,
                    metadata=chunk_data['metadata'],
                ))

            DocumentChunk.objects.bulk_create(chunk_objects)
            total_created += len(chunk_objects)
            self.stdout.write(self.style.SUCCESS(
                f'    -> Luu {len(chunk_objects)} chunks + embeddings OK'
            ))

        return total_created

    def _process_procedures(self, force: bool, batch_size: int) -> int:
        """Xử lý tất cả thủ tục hành chính."""
        procedures = Procedure.objects.all()
        total_created = 0

        for proc in procedures:
            existing = DocumentChunk.objects.filter(procedure=proc).count()

            if existing > 0 and not force:
                self.stdout.write(
                    f'  Bo qua: {proc.name[:60]} (da co {existing} chunks)'
                )
                continue

            if existing > 0 and force:
                DocumentChunk.objects.filter(procedure=proc).delete()
                self.stdout.write(
                    f'  Xoa {existing} chunks cu cua: {proc.name[:60]}'
                )

            self.stdout.write(
                f'  Dang xu ly: [{proc.category}] {proc.name[:60]}'
            )

            # Bước 1: Chunking
            chunks_data = chunk_procedure(proc)
            self.stdout.write(f'    -> {len(chunks_data)} chunks')

            if not chunks_data:
                self.stdout.write(self.style.WARNING(
                    '    -> Khong co du lieu de chunk!'
                ))
                continue

            # Bước 2: Embedding
            texts = [c['content'] for c in chunks_data]
            self.stdout.write(f'    -> Dang embedding {len(texts)} chunks...')
            embeddings = get_embeddings_batch(texts, batch_size=batch_size)

            # Bước 3: Lưu vào DB
            chunk_objects = []
            for chunk_data, embedding in zip(chunks_data, embeddings):
                chunk_objects.append(DocumentChunk(
                    legal_document=None,
                    procedure=proc,
                    chunk_type='procedure',
                    content=chunk_data['content'],
                    reference=chunk_data['reference'],
                    embedding=embedding,
                    metadata=chunk_data['metadata'],
                ))

            DocumentChunk.objects.bulk_create(chunk_objects)
            total_created += len(chunk_objects)
            self.stdout.write(self.style.SUCCESS(
                f'    -> Luu {len(chunk_objects)} chunks + embeddings OK'
            ))

        return total_created
