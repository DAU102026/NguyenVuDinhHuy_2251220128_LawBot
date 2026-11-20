"""
Gắn ghi chú thẩm quyền sau khi bỏ cấp huyện (chính quyền địa phương 02 cấp từ 01/7/2025), BR-03 / NFR-05.

Căn cứ là toàn văn chính thức trong CSDL (nạp bằng import_official_documents):
- Nghị định 151/2025/NĐ-CP (đất đai): Điều 4, 5, 6 liệt kê từng thẩm quyền của cấp huyện được chuyển giao,
  kèm khoản/Điều của Luật Đất đai hoặc Nghị định 102/2024/NĐ-CP.
- Nghị định 120/2025/NĐ-CP (Bộ Tư pháp): Điều 4 (đăng ký hộ tịch: khoản 2 Điều 7 và Chương III Luật Hộ tịch,
  các Điều 1, 29, 31, 32, 33, 35, 36, 38, 39, 41 Nghị định 123/2015/NĐ-CP), Điều 9 (nuôi con nuôi:
  điểm c khoản 2 Điều 49 Luật Nuôi con nuôi).

Chunk được nghị định nêu đích danh nhận ghi chú trích nguyên văn điểm tương ứng. Chunk khác có nhắc "cấp huyện"
nhận ghi chú chung, không suy ra cấp nhận thẩm quyền khi văn bản không quy định.
Ghi chú lưu ở metadata["district_note"] (riêng với "note" của các quy tắc sửa đổi khác) nên chạy lại không trùng.
"""

import re
from typing import Dict, List, Optional, Set, Tuple

from django.db import transaction

from core.models import DocumentChunk, LegalDocument

DISTRICT_AMENDED_BY = 'Chính quyền địa phương 02 cấp từ 01/7/2025'
HUYEN_RE = re.compile(r'(ủy ban nhân dân|ubnd|chủ tịch[^.;]{0,40}?|phòng [^.;]{0,40}?|cơ quan[^.;]{0,60}?)\s+cấp\s+huyện', re.IGNORECASE)
GENERIC_NOTE = (
    'Điều khoản này nhắc tới cấp huyện. Từ ngày 01/7/2025 chính quyền địa phương tổ chức 02 cấp (tỉnh, xã), '
    'không còn cấp huyện. Nghị định 151/2025/NĐ-CP (đất đai) và Nghị định 120/2025/NĐ-CP (hộ tịch, nuôi con nuôi, '
    'chứng thực) không nêu riêng điều khoản này, nên hệ thống chưa xác định được cơ quan tiếp nhận thẩm quyền; '
    'khi trả lời phải nói rõ điều này và hướng dẫn người dân liên hệ Ủy ban nhân dân cấp xã để được hướng dẫn.'
)

_DOC_ALIASES = {
    'Luật Đất đai': '31/2024/QH15',
    'Luật Hộ tịch': '60/2014/QH13',
    'Luật Nuôi con nuôi': '52/2010/QH12',
}
# "... Điều 87 Luật Đất đai", "... Điều 103 Nghị định số 102/2024/NĐ-CP"
_TARGET = re.compile(r'Điều (\d+[a-z]?)\s+(?:của\s+)?(Luật Đất đai|Nghị định số (\d+/\d{4}/NĐ-CP))')


def _article_text(content: str, number: int) -> str:
    start = content.find(f'Điều {number}.')
    if start < 0:
        return ''
    end = content.find(f'\nĐiều {number + 1}.', start)
    return content[start:end if end > 0 else None]


def _points(article: str) -> List[Tuple[str, str]]:
    """Tách Điều thành các điểm "a) ...". Điều không chia điểm trả về một phần tử (nhãn rỗng)."""
    body = article.split('\n', 1)[1] if '\n' in article else article
    body = re.split(r'\n\s*Mục \d+', body)[0]
    parts = re.split(r'\n\s*([a-zđ])\)\s+', '\n' + body)
    if len(parts) == 1:
        return [('', ' '.join(body.split()))]
    out = []
    khoan = ''
    lead = parts[0]
    m = re.search(r'(\d+)\.\s', lead)
    if m:
        khoan = m.group(1)
    for i in range(1, len(parts), 2):
        text = parts[i + 1]
        out.append((f'điểm {parts[i]}' + (f' khoản {khoan}' if khoan else ''), ' '.join(text.split())))
        nxt = re.search(r'\n\s*(\d+)\.\s', text)
        if nxt:
            khoan = nxt.group(1)
    return out


_ARTICLE = re.compile(r'Điều (\d+[a-z]?)\b')
_DOC_NAME = re.compile(r'Luật Đất đai|Luật Hộ tịch|Luật Nuôi con nuôi|Nghị định số (\d+/\d{4}/NĐ-CP)')


def _refs(point_text: str) -> List[Tuple[str, str, Set[str]]]:
    """
    [(số hiệu văn bản, số Điều, {khoản})] được nêu trong một điểm. Tên văn bản có thể chỉ ghi một lần cho cả
    dãy ("điểm b khoản 1 Điều 136 và điểm d khoản 2 Điều 142 Luật Đất đai"): mỗi "Điều N" lấy tên văn bản
    gần nhất phía sau nó trong cùng vế câu (đến dấu ";").
    """
    refs = []
    prev_end = 0
    for m in _ARTICLE.finditer(point_text):
        clause_end = point_text.find(';', m.end())
        tail = point_text[m.end():clause_end if clause_end >= 0 else None]
        d = _DOC_NAME.search(tail)
        if not d:
            prev_end = m.end()
            continue
        doc = _DOC_ALIASES.get(d.group(0)) or d.group(1)
        segment = point_text[prev_end:m.start()]
        segment = re.split(r'(?:tại|;)\s', segment)[-1]   # chỉ phần ngay trước "Điều N"
        khoan = set(re.findall(r'khoản (\d+[a-z]?)', segment))
        refs.append((doc, m.group(1), khoan))
        prev_end = m.end()
    return refs


def land_rules() -> List[Dict]:
    """Quy tắc từ Điều 4, 5, 6 Nghị định 151/2025/NĐ-CP."""
    doc = LegalDocument.objects.filter(document_number='151/2025/NĐ-CP').first()
    if not doc:
        return []
    rules = []
    for number in (4, 5, 6):
        art = _article_text(doc.content, number)
        title = art.split('\n', 1)[0]
        recipient = title.split('chuyển giao cho', 1)[-1].strip() if 'chuyển giao cho' in title else ''
        for label, text in _points(art):
            where = f'{label + " " if label else ""}Điều {number} Nghị định 151/2025/NĐ-CP'.strip()
            for target_doc, article, khoan in _refs(text):
                rules.append({
                    'doc': target_doc, 'article': article, 'khoan': khoan,
                    'note': f'Theo {where} (hiệu lực 01/7/2025), thẩm quyền chuyển giao cho {recipient}: {text}',
                })
    return rules


def civil_status_rules() -> List[Dict]:
    """Quy tắc từ Điều 4 và Điều 9 Nghị định 120/2025/NĐ-CP."""
    doc = LegalDocument.objects.filter(document_number='120/2025/NĐ-CP').first()
    if not doc:
        return []
    art4 = ' '.join(_article_text(doc.content, 4).split())
    art9 = ' '.join(_article_text(doc.content, 9).split())
    note4 = f'Theo Điều 4 Nghị định 120/2025/NĐ-CP (hiệu lực 01/7/2025): {art4.split(" ", 2)[-1]}'
    note9 = f'Theo Điều 9 Nghị định 120/2025/NĐ-CP (hiệu lực 01/7/2025): {art9.split(" ", 2)[-1]}'
    rules = [{'doc': '60/2014/QH13', 'article': '7', 'khoan': {'2'}, 'note': note4}]

    ho_tich = LegalDocument.objects.filter(document_number='60/2014/QH13').first()
    if ho_tich and 'Chương III' in art4:
        text = ho_tich.content
        start = re.search(r'(?im)^Chương III\b', text)
        end = re.search(r'(?im)^Chương IV\b', text)
        if start:
            chapter = text[start.start():end.start() if end else None]
            for a in re.findall(r'(?m)^Điều (\d+)\.', chapter):
                rules.append({'doc': '60/2014/QH13', 'article': a, 'khoan': set(), 'note': note4})
    m = re.search(r'các Điều ([\d,\s và]+) của Nghị định số 123/2015/NĐ-CP', art4)
    if m:
        for a in re.findall(r'\d+', m.group(1)):
            rules.append({'doc': '123/2015/NĐ-CP', 'article': a, 'khoan': set(), 'note': note4})
    if 'Điều 49' in art9:
        rules.append({'doc': '52/2010/QH12', 'article': '49', 'khoan': {'2'}, 'note': note9})
    return rules


def _matches(chunk_ref: str, article: str, khoan: Set[str]) -> bool:
    m = re.match(r'Điều (\d+[a-z]?)(?:, Khoản (\d+[a-z]?))?', chunk_ref or '')
    if not m or m.group(1) != article:
        return False
    return not khoan or m.group(2) is None or m.group(2) in khoan


def clear_district_labels() -> int:
    n = 0
    for c in DocumentChunk.objects.filter(metadata__has_key='district_note'):
        meta = c.metadata
        meta.pop('district_note', None)
        if meta.get('amended_by') == DISTRICT_AMENDED_BY:
            meta.pop('amended_by', None)
            meta.pop('validity_status', None)
        c.metadata = meta
        c.save(update_fields=['metadata'])
        n += 1
    # Nhãn cũ do seed_phase3 gắn dựa trên bản Nghị định 151 tự soạn
    for c in DocumentChunk.objects.filter(metadata__amended_by__startswith='Mô hình chính quyền địa phương 2 cấp'):
        meta = c.metadata
        meta.pop('amended_by', None)
        meta.pop('validity_status', None)
        meta.pop('last_updated', None)
        c.metadata = meta
        c.save(update_fields=['metadata'])
        n += 1
    return n


def apply_district_labels(verbose: bool = True) -> Dict[str, int]:
    rules = land_rules() + civil_status_rules()
    stats = {'rules': len(rules), 'cleared': 0, 'specific': 0, 'generic': 0}
    with transaction.atomic():
        stats['cleared'] = clear_district_labels()
        notes: Dict[int, List[str]] = {}
        by_doc: Dict[str, List[Dict]] = {}
        for r in rules:
            by_doc.setdefault(r['doc'], []).append(r)
        for doc_number, doc_rules in by_doc.items():
            for c in DocumentChunk.objects.filter(legal_document__document_number=doc_number):
                for r in doc_rules:
                    if _matches(c.reference, r['article'], r['khoan']) and r['note'] not in notes.get(c.id, []):
                        notes.setdefault(c.id, []).append(r['note'])

        candidates = DocumentChunk.objects.filter(chunk_type='law', content__icontains='cấp huyện').exclude(
            legal_document__document_number__in=['151/2025/NĐ-CP', '120/2025/NĐ-CP'])
        targets = set(notes) | {c.id for c in candidates if HUYEN_RE.search(c.content)}
        for c in DocumentChunk.objects.filter(id__in=targets):
            meta = c.metadata or {}
            if meta.get('validity_status') == 'repealed':   # điều khoản đã hết hiệu lực: không còn được truy xuất
                continue
            specific = notes.get(c.id)
            meta['district_note'] = ' | '.join(specific) if specific else GENERIC_NOTE
            if meta.get('validity_status') != 'amended':   # không đè nhãn sửa đổi khác
                meta['validity_status'] = 'amended'
                meta['amended_by'] = DISTRICT_AMENDED_BY
            c.metadata = meta
            c.save(update_fields=['metadata'])
            stats['specific' if specific else 'generic'] += 1
    if verbose:
        print(f"Quy tắc: {stats['rules']} | gỡ nhãn cũ: {stats['cleared']} | ghi chú theo điểm cụ thể: "
              f"{stats['specific']} chunk | ghi chú chung: {stats['generic']} chunk")
    return stats
