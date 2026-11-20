"""
Retriever module: Truy vấn ngữ nghĩa (semantic search) trên pgvector.

Quy trình:
1. Nhận câu hỏi từ người dùng
2. Chuyển câu hỏi thành vector (embedding)
3. Tìm Top-K chunks gần nhất trong DB (cosine distance)
4. (Tùy chọn) Rerank bằng cross-encoder để lọc chính xác hơn
5. Trả về danh sách chunks liên quan nhất
"""

import logging
from typing import Optional
from django.db.models import Q
from pgvector.django import CosineDistance
from core.models import DocumentChunk
from core.embedding import get_embedding

logger = logging.getLogger(__name__)


def retrieve_chunks(
    question: str,
    top_k: int = 10,
    chunk_type: Optional[str] = None,
    category: Optional[str] = None,
) -> list[DocumentChunk]:
    """
    Tìm Top-K chunks liên quan nhất với câu hỏi.

    Args:
        question: Câu hỏi của người dùng (tiếng Việt)
        top_k: Số lượng chunks trả về (mặc định 10)
        chunk_type: Lọc theo loại — 'law' hoặc 'procedure' (None = tất cả)
        category: Lọc theo lĩnh vực — 'Hộ tịch', 'Đất đai', 'Lao động' (None = tất cả)

    Returns:
        List[DocumentChunk] — danh sách chunks, sắp xếp theo độ liên quan giảm dần
    """
    # 1. Embedding câu hỏi
    q_embedding = get_embedding(question)

    # 2. Xây dựng queryset (BR-03: Loại bỏ văn bản expired và điều khoản repealed)
    queryset = DocumentChunk.objects.filter(
        embedding__isnull=False
    ).exclude(
        legal_document__status__in=['expired', 'Hết hiệu lực']
    ).filter(
        ~Q(metadata__contains={'validity_status': 'repealed'})
    )

    # Lọc theo loại chunk
    if chunk_type:
        queryset = queryset.filter(chunk_type=chunk_type)

    # Lọc theo lĩnh vực (category) — chỉ áp dụng cho procedure
    if category:
        queryset = queryset.filter(
            procedure__category=category
        )

    # 3. Tìm kiếm cosine distance — khoảng cách nhỏ = giống nhất
    results = queryset.select_related(
        'legal_document', 'procedure'
    ).order_by(
        CosineDistance('embedding', q_embedding)
    )[:top_k]

    return list(results)


def retrieve_with_scores(
    question: str,
    top_k: int = 10,
    chunk_type: Optional[str] = None,
) -> list[tuple[DocumentChunk, float]]:
    """
    Tìm Top-K chunks + kèm điểm tương đồng (similarity score).

    Returns:
        List[Tuple[DocumentChunk, float]] — (chunk, similarity_score)
        Score từ 0.0 (không giống) đến 1.0 (giống hoàn toàn)
    """
    q_embedding = get_embedding(question)

    queryset = DocumentChunk.objects.filter(
        embedding__isnull=False
    ).exclude(
        legal_document__status__in=['expired', 'Hết hiệu lực']
    ).filter(
        ~Q(metadata__contains={'validity_status': 'repealed'})
    )

    if chunk_type:
        queryset = queryset.filter(chunk_type=chunk_type)

    # Annotate cosine distance
    results = queryset.select_related(
        'legal_document', 'procedure'
    ).annotate(
        distance=CosineDistance('embedding', q_embedding)
    ).order_by('distance')[:top_k]

    # Chuyển distance → similarity score (1 - distance)
    return [(chunk, round(1 - chunk.distance, 4)) for chunk in results]


def format_context_for_llm(chunks: list[DocumentChunk]) -> str:
    """
    Format danh sách chunks thành context string để gửi cho LLM (Gemini).
    Hỗ trợ phân biệt rõ chunk chính và chunk được nạp thêm qua tham chiếu chéo.

    Returns:
        Chuỗi text chứa nội dung các chunks, có đánh số và ghi nguồn.
    """
    if not chunks:
        return "Không tìm thấy thông tin liên quan trong cơ sở dữ liệu."

    context_parts = []

    for idx, chunk in enumerate(chunks, 1):
        is_ref = getattr(chunk, 'is_cross_reference', False)
        meta = chunk.metadata or {}
        validity_status = meta.get('validity_status')
        amended_note = ""
        if validity_status == 'amended':
            amended_by = meta.get('amended_by', '')
            amended_note = f" [LƯU Ý: Điều khoản này đã được sửa đổi, bổ sung bởi {amended_by}]" if amended_by else " [LƯU Ý: Điều khoản này đã có văn bản sửa đổi, bổ sung]"
            # Nội dung hiện hành do quản trị viên ghi: LLM phải dùng nội dung này thay cho phần tương ứng của bản gốc
            current_text = (meta.get('note') or '').strip()
            if current_text:
                amended_note += f" [NỘI DUNG HIỆN HÀNH: {current_text}]"
        # Thẩm quyền sau khi bỏ cấp huyện (core/district_authority.py)
        district_text = (meta.get('district_note') or '').strip()
        if district_text:
            amended_note += f" [THẨM QUYỀN TỪ 01/7/2025: {district_text}]"

        # Xác định nguồn kèm trạng thái hiệu lực văn bản (nếu không phải Còn hiệu lực)
        if chunk.legal_document:
            doc_status = chunk.legal_document.status
            is_active = doc_status in ('active', 'Còn hiệu lực')
            status_map = {
                'partially_expired': 'Hết hiệu lực một phần',
                'expired': 'Hết hiệu lực',
                'Sắp hết hiệu lực': 'Hết hiệu lực một phần',
            }
            status_label = status_map.get(doc_status, doc_status)
            status_suffix = f" — Hiệu lực: {status_label}" if not is_active and doc_status else ""
            # Ngày có hiệu lực: khi văn bản cũ và mới cùng được truy xuất, LLM áp dụng văn bản có hiệu lực sau (llm.py mục 4)
            eff = chunk.legal_document.effective_date
            date_suffix = f" — có hiệu lực từ {eff.strftime('%d/%m/%Y')}" if eff else ""
            # Văn bản có thời hạn thực hiện (ví dụ NĐ 151/2025 "đến trước ngày 01/3/2027"): ghi thời hạn và cảnh báo khi sắp hết
            from core.effect_period import period_notes
            period_suffix, period_warn = period_notes(chunk.legal_document)
            amended_note += period_warn
            source = (f"{chunk.legal_document.document_number} — {chunk.legal_document.title}"
                      f"{date_suffix}{period_suffix}{status_suffix}")
        elif chunk.procedure:
            source = f"Thủ tục: {chunk.procedure.name}"
            if chunk.procedure.is_local and chunk.procedure.issuing_authority:
                source += f" [PHẠM VI ĐỊA PHƯƠNG: do {chunk.procedure.issuing_authority} công bố]"
        else:
            source = "Nguồn không xác định"

        ref_prefix = "[Tham chiếu dẫn chiếu liên quan] " if is_ref else ""
        tag = f"[{idx}] {ref_prefix}"

        context_parts.append(
            f"{tag}{chunk.reference}{amended_note} ({source}):\n"
            f"{chunk.content}\n"
        )

    return "\n---\n".join(context_parts)


def retrieve_and_rerank(
    question: str,
    initial_top_k: int = 20,
    final_top_n: int = 5,
    chunk_type: Optional[str] = None,
    category: Optional[str] = None,
    enrich_references: bool = True,
    max_extra_refs: int = 4,
) -> list[tuple[DocumentChunk, float]]:
    """
    Pipeline tìm kiếm 2 tầng hoàn chỉnh + Tự động giải quyết tham chiếu chéo:
    1. Tầng 1: Bi-Encoder (BGE-M3 + pgvector) quét nhanh lấy initial_top_k chunks ứng viên
    2. Tầng 2: Cross-Encoder (bge-reranker-v2-m3) đọc kỹ lại và xếp hạng lại lấy final_top_n chunks chuẩn nhất
    3. Tầng 3 (Cross-ref): Tự động nạp thêm các Điều luật được dẫn chiếu trong các chunk được chọn

    Args:
        question: Câu hỏi người dùng
        initial_top_k: Số chunks lấy ở bước 1 (mặc định: 20)
        final_top_n: Số chunks giữ lại sau khi rerank (mặc định: 5)
        chunk_type: Lọc 'law' hoặc 'procedure' (tùy chọn)
        category: Lọc theo lĩnh vực (tùy chọn)
        enrich_references: Có tự động nạp thêm các Điều được tham chiếu chéo không (mặc định: True)
        max_extra_refs: Số lượng chunk tham chiếu bổ sung tối đa (mặc định: 4)

    Returns:
        List[Tuple[DocumentChunk, float]] — danh sách (chunk, rerank_score).
        Các chunk được nạp thêm qua tham chiếu có thuộc tính is_cross_reference = True.
    """
    from core.reranker import rerank

    # Tầng 1: Lấy các ứng viên tiềm năng bằng cosine similarity
    candidates = retrieve_chunks(
        question=question,
        top_k=initial_top_k,
        chunk_type=chunk_type,
        category=category,
    )

    if not candidates:
        return []

    # Tầng 2: Đọc sâu và chấm điểm lại bằng Cross-Encoder
    reranked = rerank(
        question=question,
        chunks=candidates,
        top_n=final_top_n,
    )

    if not enrich_references or not reranked:
        for c, _ in reranked:
            setattr(c, 'is_cross_reference', False)
        return reranked

    # Tầng 3: Tự động nạp thêm các Điều được dẫn chiếu
    from core.cross_reference import enrich_chunks_with_references
    primary_chunks = [c for c, _ in reranked]
    all_chunks, _ = enrich_chunks_with_references(primary_chunks, max_total_extra=max_extra_refs)

    results = []
    for c in all_chunks:
        if getattr(c, 'is_cross_reference', False):
            # Chunk tham chiếu bổ sung
            results.append((c, 0.0))
        else:
            # Chunk chính
            score = next(s for mc, s in reranked if mc.id == c.id)
            results.append((c, score))

    return results

