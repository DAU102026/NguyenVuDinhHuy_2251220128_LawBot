"""
Module Cross-Reference: Trích xuất và giải quyết tham chiếu chéo trong văn bản pháp luật.

Đặc thù văn bản pháp luật Việt Nam:
Các Điều luật thường xuyên dẫn chiếu đến Điều khác trong cùng văn bản (internal)
hoặc các Luật, Nghị định khác trong hệ thống pháp luật (external).
Ví dụ:
- "theo quy định tại khoản 3 Điều 10 của Nghị định này"
- "theo quy định tại Điều 16 của Luật Hộ tịch"
- "áp dụng quy định tại Điều 72"

Module này giúp:
1. Phát hiện và trích xuất các tham chiếu pháp lý từ nội dung chunk.
2. Ánh xạ tên văn bản được dẫn chiếu tới LegalDocument trong CSDL.
3. Tự động nạp (enrich) các chunk được dẫn chiếu vào ngữ cảnh RAG cho LLM.
"""

import re
import logging
from typing import Optional, List, Dict, Any, Tuple
from django.db.models import Q

logger = logging.getLogger(__name__)

# Trạng thái văn bản hết hiệu lực toàn bộ (giữ cả giá trị tiếng Việt của dữ liệu cũ) — khớp bộ lọc ở core/retriever.py
EXPIRED_STATUSES = ('expired', 'Hết hiệu lực')

# Regex nhận diện khối tham chiếu
# Bắt đầu bằng cụm từ dẫn chiếu: theo quy định tại / quy định tại / hướng dẫn tại / căn cứ / tại ...
# Tiếp nối là các Điều X, Điều Y và tên văn bản (nếu có)
CROSS_REF_BLOCK_PATTERN = re.compile(
    r'(?:theo\s+quy\s+định\s+tại|quy\s+định\s+tại|hướng\s+dẫn\s+tại|căn\s+cứ\s+vào|căn\s+cứ\s+tại|căn\s+cứ|tại|theo)\s+'
    r'([^;\.\n]*?'
    r'Điều\s+\d+[a-zđ]?'
    r'[^;\.\n]{0,150})',
    re.IGNORECASE
)

# Regex tìm văn bản ngoại vi được nhắc đến
DOC_REFERENCE_PATTERN = re.compile(
    r'(?:của|theo)\s+(Luật|Nghị\s+định|Bộ\s+luật|Thông\s+tư|Quyết\s+định)\s+([^,\.\n;]+)',
    re.IGNORECASE
)

DOC_DIRECT_PATTERN = re.compile(
    r'Điều\s+\d+[a-zđ]?\s+(Luật|Nghị\s+định|Bộ\s+luật|Thông\s+tư)\s+([^,\.\n;]+)',
    re.IGNORECASE
)

# Danh sách chủ đề cốt lõi để mapping văn bản trong CSDL
CORE_TOPIC_MAPPINGS = [
    ("hộ tịch", "hộ tịch"),
    ("đất đai", "đất đai"),
    ("lao động", "lao động"),
    ("cư trú", "cư trú"),
    ("nuôi con nuôi", "nuôi con nuôi"),
    ("hôn nhân", "hôn nhân"),
    ("bảo hiểm xã hội", "bảo hiểm xã hội"),
    ("nhà ở", "nhà ở"),
    ("việc làm", "việc làm"),
    ("kinh doanh bất động sản", "kinh doanh bất động sản"),
    ("an ninh mạng", "an ninh mạng"),
    ("xử lý vi phạm hành chính", "xử lý vi phạm hành chính"),
    ("lệ phí hộ tịch", "lệ phí"),
    ("tiền sử dụng đất", "tiền sử dụng đất"),
    ("bồi thường, hỗ trợ", "bồi thường"),
]


def extract_cross_references(text: str) -> List[Dict[str, Any]]:
    """
    Trích xuất toàn bộ các tham chiếu pháp lý trong đoạn văn bản.

    Returns:
        List[Dict]: Mỗi phần tử gồm:
            - article: số Điều (str, ví dụ "16", "11a")
            - clause: số Khoản nếu có (str hoặc None)
            - target_doc: tên văn bản được nhắc tới hoặc 'this' (cùng văn bản)
            - is_internal: True nếu cùng văn bản, False nếu văn bản khác
            - raw_text: đoạn văn trích xuất nguyên gốc
    """
    if not text:
        return []

    refs = []

    for match in CROSS_REF_BLOCK_PATTERN.finditer(text):
        snippet = match.group(0).strip()

        doc_target = 'this'
        is_internal = True

        # 1. Tìm tên văn bản nếu có
        other_doc_match = DOC_REFERENCE_PATTERN.search(snippet)
        if not other_doc_match:
            other_doc_match = DOC_DIRECT_PATTERN.search(snippet)

        if other_doc_match:
            doc_type_raw = other_doc_match.group(1).strip()
            doc_name_raw = other_doc_match.group(2).strip()
            full_doc_name = f"{doc_type_raw} {doc_name_raw}".strip()

            if re.search(r'\bnày\b', full_doc_name, re.IGNORECASE):
                doc_target = 'this'
                is_internal = True
            else:
                doc_target = full_doc_name
                is_internal = False
        elif re.search(r'\b(luật|nghị định|thông tư|quyết định)\s+này\b', snippet, re.IGNORECASE):
            doc_target = 'this'
            is_internal = True

        # 2. Tìm tất cả số Điều trong đoạn
        article_matches = list(re.finditer(r'Điều\s+(\d+[a-zđ]?)', snippet, re.IGNORECASE))
        if not article_matches:
            continue

        # Tìm Khoản xuất hiện trước Điều đầu tiên (nếu có)
        clause_match = re.search(r'khoản\s+(\d+)', snippet, re.IGNORECASE)
        clause_num = clause_match.group(1) if clause_match else None

        for am in article_matches:
            art_num = am.group(1)
            refs.append({
                'article': art_num,
                'clause': clause_num,
                'target_doc': doc_target,
                'is_internal': is_internal,
                'raw_text': snippet
            })

    # Loại bỏ trùng lặp
    unique_refs = []
    seen = set()
    for r in refs:
        key = (r['article'], r['target_doc'], r['clause'])
        if key not in seen:
            seen.add(key)
            unique_refs.append(r)

    return unique_refs


def resolve_target_document(target_name: str, include_expired: bool = False) -> Optional[Any]:
    """
    Tìm LegalDocument trong CSDL dựa vào chuỗi tên hoặc số hiệu văn bản được dẫn chiếu.

    Mặc định không trả về văn bản hết hiệu lực (BR-03): tham chiếu tới văn bản expired bị bỏ,
    không tự chuyển sang văn bản thay thế (replaced_by) vì số Điều giữa hai văn bản không tương ứng.
    """
    from core.models import LegalDocument

    if not target_name or target_name == 'this':
        return None

    clean = target_name.strip().lower()

    # 1. Tìm theo số hiệu chính xác (VD: 60/2014/QH13, 87/2020/NĐ-CP)
    doc_num_match = re.search(r'\d+/\d+/[A-ZĐ\-]+', target_name, re.IGNORECASE)
    if doc_num_match:
        num = doc_num_match.group(0).upper()
        doc = LegalDocument.objects.filter(document_number__icontains=num).first()
        if doc:
            if not include_expired and doc.status in EXPIRED_STATUSES:
                return None
            return doc

    # 2. Xác định document_type mong muốn
    expected_types = None
    if clean.startswith("luật") or clean.startswith("bộ luật"):
        expected_types = ['Luật', 'Bộ luật']
    elif clean.startswith("nghị định"):
        expected_types = ['Nghị định']
    elif clean.startswith("thông tư"):
        expected_types = ['Thông tư']
    elif clean.startswith("quyết định"):
        expected_types = ['Quyết định']

    qs = LegalDocument.objects.all()
    if not include_expired:
        qs = qs.exclude(status__in=EXPIRED_STATUSES)
    if expected_types:
        qs = qs.filter(document_type__in=expected_types)

    # 3. Tìm kiếm theo từ khóa chủ đạo trong title
    for topic_kw, doc_kw in CORE_TOPIC_MAPPINGS:
        if topic_kw in clean:
            match = qs.filter(title__icontains=doc_kw).first()
            if match:
                return match

    return None


def resolve_cross_reference_chunks(
    chunk: Any,
    seen_chunk_ids: Optional[set] = None,
    max_refs_per_chunk: int = 3
) -> List[Any]:
    """
    Tìm các chunks thực tế trong CSDL được dẫn chiếu bởi một chunk.

    Args:
        chunk: DocumentChunk đang xét
        seen_chunk_ids: Set các id chunk đã có trong context (tránh trùng)
        max_refs_per_chunk: Số lượng chunk tham chiếu tối đa nạp thêm cho mỗi chunk

    Returns:
        List[DocumentChunk]: Danh sách chunks liên quan được nạp thêm
    """
    from core.models import DocumentChunk

    if seen_chunk_ids is None:
        seen_chunk_ids = set()

    refs = chunk.metadata.get('cross_references', [])
    if not refs:
        # Nếu metadata chưa có, thử phân tích trực tiếp từ content
        refs = extract_cross_references(chunk.content)

    resolved_chunks = []
    current_doc = chunk.legal_document

    for r in refs:
        if len(resolved_chunks) >= max_refs_per_chunk:
            break

        art_num = r.get('article')
        if not art_num:
            continue

        target_doc_obj = None

        if r.get('is_internal', True):
            target_doc_obj = current_doc
        else:
            target_doc_obj = resolve_target_document(r.get('target_doc', ''))

        if not target_doc_obj:
            continue

        # Tìm chunk của Điều tương ứng
        # Ưu tiên tìm đúng "Điều X" (hoặc "Điều X, Khoản Y")
        ref_candidates = DocumentChunk.objects.filter(
            legal_document=target_doc_obj,
            reference__istartswith=f"Điều {art_num}"
        ).exclude(
            legal_document__status__in=EXPIRED_STATUSES
        ).filter(
            ~Q(metadata__contains={'validity_status': 'repealed'})
        ).exclude(id__in=seen_chunk_ids).order_by('id')

        # Nếu có chỉ định Khoản, ưu tiên Khoản đó
        clause = r.get('clause')
        if clause:
            specific_clause = ref_candidates.filter(
                reference__icontains=f"Khoản {clause}"
            ).first()
            if specific_clause and specific_clause.id not in seen_chunk_ids:
                seen_chunk_ids.add(specific_clause.id)
                resolved_chunks.append(specific_clause)
                continue

        # Lấy chunk đầu tiên của Điều này (thường là nguyên Điều hoặc Khoản 1)
        first_candidate = ref_candidates.first()
        if first_candidate and first_candidate.id not in seen_chunk_ids:
            seen_chunk_ids.add(first_candidate.id)
            resolved_chunks.append(first_candidate)

    return resolved_chunks


def filter_valid_references(refs: List[Dict[str, Any]], current_doc: Optional[Any]) -> List[Dict[str, Any]]:
    """
    Giữ lại các tham chiếu trỏ tới văn bản còn hiệu lực trong CSDL (BR-03), để hiển thị
    "Điều khoản dẫn chiếu liên quan" mà không đưa ra văn bản đã hết hiệu lực.

    - Tham chiếu nội bộ: hợp lệ khi văn bản hiện tại không hết hiệu lực.
    - Tham chiếu ra văn bản khác: hợp lệ khi tìm được văn bản đó trong CSDL và văn bản chưa hết hiệu lực.
      Văn bản không có trong CSDL bị bỏ, vì hệ thống không kiểm chứng được hiệu lực của nó.
    """
    valid = []
    cache: Dict[str, bool] = {}
    for ref in refs or []:
        if not isinstance(ref, dict):
            continue
        if ref.get('is_internal', True) or ref.get('target_doc') in (None, '', 'this'):
            if current_doc is None or current_doc.status not in EXPIRED_STATUSES:
                valid.append(ref)
            continue
        target = ref.get('target_doc')
        if target not in cache:
            cache[target] = resolve_target_document(target) is not None
        if cache[target]:
            valid.append(ref)
    return valid


def enrich_chunks_with_references(
    chunks: List[Any],
    max_total_extra: int = 5
) -> Tuple[List[Any], Dict[int, List[Dict[str, Any]]]]:
    """
    Làm giàu danh sách chunks kết quả bằng các Điều luật được tham chiếu chéo.

    Args:
        chunks: Danh sách chunks chính từ Retriever/Reranker (VD: top 3 - 5)
        max_total_extra: Tổng số chunk tham chiếu tối đa được bổ sung

    Returns:
        Tuple:
            - all_chunks: Danh sách gồm cả chunks chính + chunks tham chiếu bổ sung
            - reference_map: Dict ánh xạ {main_chunk_id: [danh sách metadata các tham chiếu]}
    """
    seen_ids = {c.id for c in chunks}
    extra_chunks = []
    reference_map = {}

    for chunk in chunks:
        # Chỉ áp dụng cho chunks văn bản luật
        if chunk.chunk_type != 'law' or not chunk.legal_document:
            continue

        refs = chunk.metadata.get('cross_references', [])
        if not refs:
            refs = extract_cross_references(chunk.content)

        if refs:
            reference_map[chunk.id] = refs

        if len(extra_chunks) < max_total_extra:
            needed = max_total_extra - len(extra_chunks)
            found = resolve_cross_reference_chunks(
                chunk,
                seen_chunk_ids=seen_ids,
                max_refs_per_chunk=min(2, needed)
            )
            extra_chunks.extend(found)

    # Đánh dấu thuộc tính is_cross_reference cho các chunk được bổ sung
    for ec in extra_chunks:
        setattr(ec, 'is_cross_reference', True)

    for mc in chunks:
        setattr(mc, 'is_cross_reference', False)

    return chunks + extra_chunks, reference_map
