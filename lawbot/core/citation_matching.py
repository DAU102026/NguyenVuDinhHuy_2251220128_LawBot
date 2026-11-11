"""
Xác định các đoạn trích thực sự được câu trả lời viện dẫn (Used Sources Extraction, mục 3.6 Đề cương).

1. Ưu tiên ký hiệu [n] trong câu trả lời -> match_type = 'marker'.
2. Nếu câu trả lời không có ký hiệu [n] hợp lệ nào: đối chiếu dự phòng theo số Điều/Khoản
   (Article-match Fallback) -> match_type = 'article_match'.
3. Không đối chiếu được đoạn nào -> trả về rỗng (không suy ra căn cứ từ điểm xếp hạng).
"""

import re
from typing import Dict, List, Optional, Set, Tuple

# [1], [2], [1, 3], [1; 2]
_MARKER_RE = re.compile(r'\[(\d+(?:\s*[,;]\s*\d+)*)\]')
# Nhãn chunk: "Điều 48", "Điều 48, Khoản 3", "Điều 10a, Khoản 2"
_REF_RE = re.compile(r'Điều\s+(\d+[a-zA-Z]?)(?:\s*,?\s*Khoản\s+(\d+))?', re.IGNORECASE)
_NUM_LIST = r'\d+(?:\s*(?:,|và|hoặc)\s*\d+)*'
# "khoản 3 Điều 48", "khoản 1 và 2 của Điều 16", "khoản 3, Điều 48"
_CLAUSE_THEN_ARTICLE = re.compile(
    rf'khoản\s+({_NUM_LIST})\s*,?\s*(?:của\s+)?Điều\s+(\d+[a-zA-Z]?)\b', re.IGNORECASE)
# "Điều 48, khoản 3", "Điều 48 khoản 3", "Điều 48 (khoản 3)"
_ARTICLE_THEN_CLAUSE = re.compile(
    rf'Điều\s+(\d+[a-zA-Z]?)\s*[,(]?\s*khoản\s+({_NUM_LIST})', re.IGNORECASE)
_ARTICLE = re.compile(r'Điều\s+(\d+[a-zA-Z]?)\b', re.IGNORECASE)


def _numbers(text: str) -> Set[str]:
    return set(re.findall(r'\d+', text))


def parse_reference(ref: str) -> Tuple[Optional[str], Optional[str]]:
    """Tách (số Điều, số Khoản) từ nhãn chunk. Không có số Điều -> (None, None)."""
    m = _REF_RE.search(ref or '')
    if not m:
        return None, None
    return m.group(1).lower(), m.group(2)


def mentioned_articles(answer: str) -> Dict[str, Set[str]]:
    """Trả về {số Điều: tập số Khoản được nêu kèm Điều đó} xuất hiện trong câu trả lời."""
    found: Dict[str, Set[str]] = {}
    for clauses, art in _CLAUSE_THEN_ARTICLE.findall(answer):
        found.setdefault(art.lower(), set()).update(_numbers(clauses))
    for art, clauses in _ARTICLE_THEN_CLAUSE.findall(answer):
        found.setdefault(art.lower(), set()).update(_numbers(clauses))
    for art in _ARTICLE.findall(answer):
        found.setdefault(art.lower(), set())
    return found


def extract_used_sources(answer: str, references: List[str]) -> Dict[int, str]:
    """
    references: nhãn (article_ref) của các nguồn theo đúng thứ tự đánh số [1..N] trong ngữ cảnh.
    Trả về {chỉ số nguồn (1-based): match_type}.
    """
    total = len(references)
    if not answer or total == 0:
        return {}

    markers = set()
    for group in _MARKER_RE.findall(answer):
        markers.update(int(n) for n in re.findall(r'\d+', group))
    valid = sorted(n for n in markers if 1 <= n <= total)
    if valid:
        return {n: 'marker' for n in valid}

    mentioned = mentioned_articles(answer)
    if not mentioned:
        return {}

    used: Dict[int, str] = {}
    for idx, ref in enumerate(references, 1):
        art, clause = parse_reference(ref)
        if art is None or art not in mentioned:
            continue
        clauses_in_answer = mentioned[art]
        # Khoản chỉ được so khi cả nhãn chunk và câu trả lời đều nêu Khoản cho Điều đó
        if clause and clauses_in_answer and clause not in clauses_in_answer:
            continue
        used[idx] = 'article_match'
    return used
