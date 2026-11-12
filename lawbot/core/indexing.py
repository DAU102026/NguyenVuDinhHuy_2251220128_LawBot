"""
Dựng lại chunk + embedding cho văn bản pháp luật (FR-07, UC-07) và thủ tục hành chính (FR-10, UC-10).

- rebuild_document_chunks: API 15 (tải lên văn bản) và action "Cắt đoạn & Sinh Vector" trong Django Admin.
- rebuild_procedure_chunks: API 18 (thêm TTHC) và API 19 (sửa TTHC), để chatbot dùng ngay nội dung mới.
"""

import logging
from typing import Callable, Optional

from django.db import transaction

from core.chunking import chunk_legal_document, chunk_procedure
from core.models import DocumentChunk, LegalDocument, Procedure

logger = logging.getLogger(__name__)

EMBED_BATCH_SIZE = 32

# Trường hiệu lực cấp điều khoản do quản trị viên gắn (NFR-05) — giữ lại khi cắt lại văn bản.
VALIDITY_KEYS = ('validity_status', 'amended_by', 'amended_clause', 'note', 'last_updated')


def rebuild_document_chunks(
    doc: LegalDocument,
    batch_size: int = EMBED_BATCH_SIZE,
    progress: Optional[Callable[[int, int, int], None]] = None,
) -> int:
    """
    Cắt văn bản theo Điều/Khoản, sinh embedding theo lô và thay toàn bộ chunk cũ của văn bản.

    Trạng thái hiệu lực cấp điều khoản của chunk cũ được chép sang chunk mới có cùng `reference`.
    Embedding chạy trước, việc xóa/ghi chunk chạy trong một transaction, nên nếu embedding lỗi
    thì chunk cũ vẫn còn nguyên.

    Args:
        progress: hàm nhận (lô_hiện_tại, tổng_số_lô, số_chunk_đã_nhúng) để ghi log tiến độ.

    Returns:
        Số chunk đã tạo.
    """
    from core.embedding import get_embeddings_batch

    chunks_data = chunk_legal_document(doc.content, doc.id)
    if not chunks_data:
        logger.warning("Không tách được Điều nào cho văn bản %s", doc.document_number)

    texts = [c['content'] for c in chunks_data]
    embeddings: list = []
    total_batches = (len(texts) + batch_size - 1) // batch_size
    for batch_idx, start in enumerate(range(0, len(texts), batch_size), 1):
        embeddings.extend(get_embeddings_batch(texts[start:start + batch_size], batch_size=batch_size))
        if progress:
            progress(batch_idx, total_batches, len(embeddings))

    with transaction.atomic():
        old_validity = {
            c.reference: {k: c.metadata[k] for k in VALIDITY_KEYS if k in (c.metadata or {})}
            for c in DocumentChunk.objects.filter(legal_document=doc)
        }
        new_chunks = []
        for data, emb in zip(chunks_data, embeddings):
            metadata = dict(data['metadata'])
            metadata.update(old_validity.get(data['reference'], {}))
            new_chunks.append(DocumentChunk(
                legal_document=doc,
                procedure=None,
                chunk_type='law',
                content=data['content'],
                reference=data['reference'],
                embedding=emb,
                metadata=metadata,
            ))
        DocumentChunk.objects.filter(legal_document=doc).delete()
        DocumentChunk.objects.bulk_create(new_chunks)

    return len(new_chunks)


def rebuild_procedure_chunks(proc: Procedure, batch_size: int = EMBED_BATCH_SIZE) -> int:
    """
    Cắt lại TTHC theo từng phần (trình tự, hồ sơ, thời hạn, lệ phí, cơ quan, căn cứ), sinh embedding
    và thay toàn bộ chunk cũ của thủ tục. Nhãn hiệu lực do quản trị viên gắn được giữ theo `reference`.
    Embedding chạy trước transaction, nên nếu embedding lỗi thì chunk cũ vẫn còn nguyên.

    Returns:
        Số chunk đã tạo.
    """
    from core.embedding import get_embeddings_batch

    chunks_data = chunk_procedure(proc)
    texts = [c['content'] for c in chunks_data]
    embeddings = get_embeddings_batch(texts, batch_size=batch_size) if texts else []

    with transaction.atomic():
        old_validity = {
            c.reference: {k: c.metadata[k] for k in VALIDITY_KEYS if k in (c.metadata or {})}
            for c in DocumentChunk.objects.filter(procedure=proc)
        }
        new_chunks = []
        for data, emb in zip(chunks_data, embeddings):
            metadata = dict(data.get('metadata') or {'type': 'procedure'})
            metadata.update(old_validity.get(data['reference'], {}))
            new_chunks.append(DocumentChunk(
                legal_document=None,
                procedure=proc,
                chunk_type='procedure',
                content=data['content'],
                reference=data['reference'],
                embedding=emb,
                metadata=metadata,
            ))
        DocumentChunk.objects.filter(procedure=proc).delete()
        DocumentChunk.objects.bulk_create(new_chunks)

    return len(new_chunks)
