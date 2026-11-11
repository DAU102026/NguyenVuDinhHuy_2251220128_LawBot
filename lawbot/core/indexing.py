"""
Dựng lại chunk + embedding cho một văn bản pháp luật (FR-07, UC-07).

Dùng chung cho API 15 (tải lên văn bản) và action "Cắt đoạn & Sinh Vector" trong Django Admin.
"""

import logging
from typing import Callable, Optional

from django.db import transaction

from core.chunking import chunk_legal_document
from core.models import DocumentChunk, LegalDocument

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
