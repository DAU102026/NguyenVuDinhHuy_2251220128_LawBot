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

    Chunk cùng `reference` được cập nhật tại chỗ (giữ ID, giữ nhãn hiệu lực) — xem _sync_chunks.
    Embedding chạy trước transaction, nên nếu embedding lỗi thì chunk cũ vẫn còn nguyên.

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

    new_chunks = [
        DocumentChunk(
            legal_document=doc, procedure=None, chunk_type='law',
            content=data['content'], reference=data['reference'], embedding=emb, metadata=dict(data['metadata']),
        )
        for data, emb in zip(chunks_data, embeddings)
    ]
    return _sync_chunks(DocumentChunk.objects.filter(legal_document=doc), new_chunks)


def rebuild_procedure_chunks(proc: Procedure, batch_size: int = EMBED_BATCH_SIZE) -> int:
    """
    Cắt lại TTHC theo từng phần (trình tự, hồ sơ, thời hạn, lệ phí, cơ quan, căn cứ), sinh embedding
    và thay chunk cũ của thủ tục (cập nhật tại chỗ theo `reference`, giữ ID và nhãn hiệu lực).
    Embedding chạy trước transaction, nên nếu embedding lỗi thì chunk cũ vẫn còn nguyên.

    Returns:
        Số chunk đã tạo.
    """
    from core.embedding import get_embeddings_batch

    chunks_data = chunk_procedure(proc)
    texts = [c['content'] for c in chunks_data]
    embeddings = get_embeddings_batch(texts, batch_size=batch_size) if texts else []

    new_chunks = [
        DocumentChunk(
            legal_document=None, procedure=proc, chunk_type='procedure',
            content=data['content'], reference=data['reference'], embedding=emb,
            metadata=dict(data.get('metadata') or {'type': 'procedure'}),
        )
        for data, emb in zip(chunks_data, embeddings)
    ]
    return _sync_chunks(DocumentChunk.objects.filter(procedure=proc), new_chunks)


def _sync_chunks(existing_qs, new_chunks: list) -> int:
    """
    Thay tập chunk cũ (existing_qs) bằng new_chunks trong một transaction.

    Chunk mới có cùng `reference` với chunk cũ thì cập nhật tại chỗ (giữ nguyên ID), nên các dòng Citation,
    thẻ căn cứ trong tin nhắn cũ (ChatMessage.sources) và đường dẫn API 9 vẫn trỏ đúng đoạn trích.
    Nhãn hiệu lực cấp điều khoản do quản trị viên gắn (NFR-05) được giữ lại.
    Chunk cũ không còn trong bản cắt mới bị xóa (Citation của nó giữ lại với chunk = NULL).
    """
    with transaction.atomic():
        old_by_ref: dict = {}
        for c in existing_qs.select_for_update().order_by('id'):
            old_by_ref.setdefault(c.reference, []).append(c)

        to_update, to_create = [], []
        for chunk in new_chunks:
            candidates = old_by_ref.get(chunk.reference)
            if candidates:
                old = candidates.pop(0)
                old_meta = old.metadata or {}
                chunk.metadata.update({k: old_meta[k] for k in VALIDITY_KEYS if k in old_meta})
                chunk.pk = old.pk
                to_update.append(chunk)
            else:
                to_create.append(chunk)

        leftover_ids = [c.pk for group in old_by_ref.values() for c in group]
        if leftover_ids:
            DocumentChunk.objects.filter(pk__in=leftover_ids).delete()
        if to_update:
            DocumentChunk.objects.bulk_update(
                to_update, ['legal_document', 'procedure', 'chunk_type', 'content', 'reference', 'embedding', 'metadata'],
            )
        if to_create:
            DocumentChunk.objects.bulk_create(to_create)

    return len(new_chunks)
