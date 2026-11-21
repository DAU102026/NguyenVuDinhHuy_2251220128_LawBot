"""
Sinh nhãn hiệu lực từ TOÀN VĂN văn bản sửa đổi, bổ sung đã nạp vào CSDL (BR-03, NFR-05).

Văn bản sửa đổi có cấu trúc thống nhất:
    Điều 2. Sửa đổi, bổ sung một số điều của Nghị định số 123/2015/NĐ-CP ...
    1. Sửa đổi, bổ sung khoản 1, khoản 2 Điều 2 như sau:
    “1. <nội dung mới> ...”.
    3. Sửa đổi, bổ sung một số điểm, khoản của Điều 3 như sau:
    a) Sửa đổi, bổ sung khoản 1 như sau: ...
    10. Bãi bỏ khoản 1 Điều 10 ...

Mỗi mục sửa đổi -> quy tắc {doc_number, article, khoan, status, amended_by, note}. Nội dung mới (phần trích trong
ngoặc kép) được đưa vào note để LLM trả lời theo nội dung hiện hành (format_context_for_llm: [NỘI DUNG HIỆN HÀNH]).
Mục bổ sung Điều mới ("Bổ sung Điều 28a vào sau Điều 28") không gắn vào chunk cũ: nội dung Điều mới nằm trong
chunk của chính văn bản sửa đổi. Mục thay thế phụ lục/mẫu không gắn nhãn.
"""

import re
from typing import Dict, List, Optional, Set

from core.models import LegalDocument

# Văn bản sửa đổi đã nạp toàn văn (import_official_documents, khóa "amending": true)
AMENDING_DOCUMENTS = ['43/2024/QH15', '07/2025/NĐ-CP', '226/2025/NĐ-CP']

_DOC_NUM = re.compile(r'(\d+/\d{4}/[A-ZĐ][A-ZĐ0-9\-]*)')
_ART_HEAD = re.compile(r'(?m)^Điều (\d+[a-zđ]?)\.\s*([^\n]*)')
_TOP_TITLE = re.compile(r'^(Sửa đổi|Bổ sung|Bãi bỏ|Thay thế|Hiệu lực|Điều khoản|Trách nhiệm|Quy định chuyển tiếp|'
                        r'Tổ chức thực hiện)', re.IGNORECASE)
_ACT = r'(?:Sửa đổi|Bổ sung|Bãi bỏ|Thay thế|Thay cụm|Bỏ cụm|Bỏ|Đổi tên)'
_ITEM = re.compile(rf'(?m)^(\d+)\.\s+({_ACT}[^\n]*)')
_SUB = re.compile(rf'(?m)^([a-zđ])\)\s+({_ACT}[^\n]*)')
_LETTERS = 'abcdđeghiklmnopqrstuvxy'
NOTE_MAX = 1500


def _clean(text: str) -> str:
    return ' '.join((text or '').split())


def top_level_articles(content: str) -> List[Dict]:
    """
    Điều của chính văn bản sửa đổi (đánh số liên tục 1, 2, 3... và tiêu đề kiểu "Sửa đổi, bổ sung..."), bỏ qua Điều
    được trích nguyên văn của văn bản bị sửa ("Điều 28a. Thẩm quyền ...").
    """
    out, expected = [], 1
    heads = list(_ART_HEAD.finditer(content))
    for m in heads:
        num, title = m.group(1), m.group(2)
        if num == str(expected) and _TOP_TITLE.match(title):
            out.append({'number': num, 'start': m.start(), 'title_start': m.end()})
            expected += 1
    for i, a in enumerate(out):
        a['end'] = out[i + 1]['start'] if i + 1 < len(out) else len(content)
        a['text'] = content[a['start']:a['end']]
    return out


def quoted_heading_offsets(content: str) -> List[int]:
    """Vị trí các dòng "Điều N." được trích nguyên văn (không phải Điều của văn bản sửa đổi)."""
    tops = {a['start'] for a in top_level_articles(content)}
    return [m.start() for m in _ART_HEAD.finditer(content) if m.start() not in tops]


def mark_quoted_headings(content: str) -> str:
    """
    Thêm dấu “ trước dòng "Điều 28a. ..." được trích nguyên văn trong văn bản sửa đổi, để bộ cắt chunk không coi đó là
    Điều của chính văn bản sửa đổi (trích dẫn sai số Điều). Nội dung chữ không đổi.
    """
    for pos in sorted(quoted_heading_offsets(content), reverse=True):
        content = content[:pos] + '“' + content[pos:]
    return content


def _sequential(matches, keyfunc) -> list:
    """Chỉ giữ mục đánh số liên tục (1, 2, 3... hoặc a, b, c...) để bỏ các dòng đánh số trong nội dung trích dẫn."""
    out, expected = [], 0
    for m in matches:
        k = keyfunc(m)
        if k == expected:
            out.append(m)
            expected += 1
    return out


def _header(text: str) -> str:
    """Phần đầu mục đến "như sau:" (có thể xuống dòng vì định dạng vbpl), hoặc dòng đầu."""
    i = text.find('như sau')
    if 0 <= i < 600:
        return _clean(text[:i + len('như sau')])
    return _clean(text.split('\n', 1)[0])[:600]


def _refs(text: str) -> List[tuple]:
    """
    [(Điều, {khoản}, bãi_bỏ_được_cả_cấp)] trong câu dẫn hoặc phần sau "tại": "khoản 1, khoản 2 Điều 2",
    "các khoản 1, 3 Điều 7", "điểm a khoản 2 Điều 5", "khoản 4 Điều 13, khoản 3 Điều 38". Phần thứ ba False khi vị trí
    là điểm (bãi bỏ một điểm không loại cả khoản khỏi tìm kiếm).
    """
    refs, prev = [], 0
    for m in re.finditer(r'Điều (\d+[a-zđ]?)\b', text):
        seg = re.split(r'(?:tại|;|,\s*(?=Điều)|Điều \d+[a-zđ]?)\s', text[prev:m.start()])[-1]
        khoan = set()
        for k in re.finditer(r'khoản ((?:\d+[a-zđ]?(?:\s*,\s*(?:khoản\s+)?|\s+và\s+(?:khoản\s+)?|\s*))+)', seg):
            khoan |= set(re.findall(r'\d+[a-zđ]?', k.group(1)))
        refs.append((m.group(1), khoan, 'điểm' not in seg))
        prev = m.end()
    return refs


def _target_number(text: str) -> Optional[str]:
    m = _DOC_NUM.search(text.replace('\n', ' '))
    return m.group(1) if m else None


def _join_lines(text: str) -> str:
    """Nối các dòng bị vbpl ngắt giữa câu (số hiệu văn bản, dấu ngoặc đứng riêng một dòng)."""
    out = []
    for line in text.split('\n'):
        s = line.strip()
        if not s:
            continue
        if out and not re.match(r'^(?:[-+•]\s|[a-zđ]\)\s|\d+\.\s|Điều \d+[a-zđ]?\.|[“"])', s):
            out[-1] += ' ' + s
        else:
            out.append(s)
    return '\n'.join(out)


def _quoted_after(body: str) -> str:
    """Nội dung mới sau "như sau:" (phần trích dẫn)."""
    k = body.find('như sau')
    return _clean(body[k + len('như sau'):].lstrip(': ')) if 0 <= k < 600 else ''


_NEW_UNIT = re.compile(r'^(?:[a-zđ]\)\s*|\d+\.\s*)?(?:Bổ sung|Thay thế)\s+(?:các\s+)?(?:Điều|Mục|Chương|Phụ lục|Mẫu)')
_SKIP_TOP = re.compile(r'^(Hiệu lực|Điều khoản|Trách nhiệm|Quy định chuyển tiếp|Tổ chức thực hiện)', re.IGNORECASE)


def parse_amendments(doc: LegalDocument) -> List[Dict]:
    content = doc.content or ''
    eff = doc.effective_date.strftime('%d/%m/%Y') if doc.effective_date else ''
    suffix = f' {doc.document_type} {doc.document_number}' + (f' (hiệu lực {eff})' if eff else '')
    rules: List[Dict] = []

    def add(number, refs, where, action, note, header):
        if not number or number == doc.document_number:
            return
        if len(note) > NOTE_MAX:
            note = note[:NOTE_MAX].rsplit(' ', 1)[0] + f' … (xem toàn văn {doc.document_number})'
        for article, khoan, whole in refs:
            status = 'repealed' if action == 'Bãi bỏ' and whole else 'amended'
            rules.append({'doc_number': number, 'article': article, 'khoan': khoan, 'status': status,
                          'amended_by': where + suffix, 'note': '' if status == 'repealed' else note,
                          'description': header[:160]})

    def action_of(header):
        m = re.match(rf'^(?:[a-zđ]\)\s*|\d+\.\s*)?({_ACT})', header)
        a = m.group(1) if m else ''
        # Chỉ "bãi bỏ cụm từ" mới giữ nguyên điều khoản; câu bãi bỏ khoản có kèm phụ lục/mẫu vẫn là bãi bỏ khoản
        if a == 'Bãi bỏ' and re.search(r'cụm từ|(?<!\w)từ “', header, re.I):
            return 'Bãi bỏ cụm từ'          # bỏ một cụm từ: điều khoản vẫn còn hiệu lực
        return a

    for art in top_level_articles(content):
        title = _clean(content[art['title_start']:art['title_start'] + 200].split('\n', 1)[0])
        if _SKIP_TOP.match(title):
            continue
        text = _join_lines(art['text'])
        items = _sequential(_ITEM.finditer(text), lambda m: int(m.group(1)) - 1)
        head_block = text[:items[0].start()] if items else text
        target = _target_number(head_block)
        where_art = f'Điều {art["number"]}'

        if not items:   # Điều chỉ sửa một chỗ: "Điều 2. Sửa đổi, bổ sung khoản 1 Điều 197 của Luật Nhà ở số 27/2023/QH15"
            header = re.sub(r'^Điều \d+[a-zđ]?\.\s*', '', _header(head_block))
            refs = [r for r in _refs(header.split(' của ')[0])]
            add(target, refs, where_art, action_of(header), f'{header}: {_quoted_after(head_block)}', header)
            continue

        for i, it in enumerate(items):
            body = text[it.start(): items[i + 1].start() if i + 1 < len(items) else len(text)]
            header = _header(body)
            first_line = body.split('\n', 1)[0]
            number = _target_number(first_line) if re.search(r'tại (?:Nghị định|Luật|Thông tư) số', first_line) else target
            if re.search(r'Bãi bỏ [^\n]*(?:Nghị định|Luật|Thông tư) số', first_line):
                number = _target_number(first_line)
            where = f'khoản {it.group(1)} {where_art}'
            if _NEW_UNIT.match(header):
                continue
            subs = _sequential(_SUB.finditer(body), lambda m: _LETTERS.index(m.group(1)) if m.group(1) in _LETTERS else -1)
            parent = _refs(header.split(' tại ')[0])
            if not subs or (parent and any(k for _, k, _ in parent)):
                refs = parent
                if not refs and ' tại ' in header:
                    # "2. Bãi bỏ cụm từ “…” tại khoản 1 Điều 2 …": vị trí nằm sau chữ "tại"; bỏ cụm từ không bãi bỏ khoản
                    refs = [(a, k, False) for a, k, _ in _refs(header.rsplit(' tại ', 1)[1])]
                if action_of(header) == 'Bổ sung' and ' vào ' in header:
                    m = re.search(r'vào (?:sau |trước )?khoản (\d+[a-zđ]?)', header)
                    refs = [(a, {m.group(1)} if m else set(), False) for a, _, _ in refs]
                add(number, refs, where, action_of(header), f'{header}: {_quoted_after(body)}', header)
                continue
            parent_article = parent[0][0] if parent else None
            for j, sm in enumerate(subs):
                sbody = body[sm.start(): subs[j + 1].start() if j + 1 < len(subs) else len(body)]
                sheader = _header(sbody)
                swhere = f'điểm {sm.group(1)} {where}'
                if _NEW_UNIT.match(sheader):
                    continue
                srefs = _refs(sheader)
                if srefs:          # "c) Bãi bỏ khoản 3 Điều 5, khoản 2 Điều 8 ..."
                    add(number, srefs, swhere, action_of(sheader), f'{sheader}: {_quoted_after(sbody)}', sheader)
                    continue
                if parent_article:  # "a) Sửa đổi, bổ sung khoản 1 như sau:" thuộc "một số khoản của Điều 3"
                    k = set(re.findall(r'khoản (\d+[a-zđ]?)', sheader))
                    add(number, [(parent_article, k, 'điểm' not in sheader)], swhere, action_of(sheader),
                        f'{sheader}: {_quoted_after(sbody)}', sheader)
                    continue
                # Danh sách thay thế / bổ sung / bãi bỏ cụm từ: mỗi dòng "- Cụm từ “A” bằng cụm từ “B” tại khoản 4 Điều 13;"
                for line in sbody.split('\n')[1:]:
                    if not line.startswith(('-', '+')) or ' tại ' not in line:
                        continue
                    lrefs = _refs(line.rsplit(' tại ', 1)[1])
                    act = 'Bãi bỏ' if action_of(sheader) == 'Bãi bỏ' else 'Thay thế'
                    add(number, [(a, k, False) for a, k, _ in lrefs], swhere, act, _clean(line.lstrip('-+ ')), sheader)
    return rules


_EFFECT_TITLE = re.compile(r'^(Hiệu lực|Điều khoản thi hành)', re.IGNORECASE)
_REPEAL_LIST_HEAD = re.compile(r'(?:quy định sau đây hết hiệu lực|bãi bỏ các quy định sau)', re.IGNORECASE)
_REPEAL_ONE = re.compile(r'^(\d+)\.\s+Bãi bỏ (?:quy định tại )?(.+)$', re.IGNORECASE)


def _repeal_segments(text: str, where: str, suffix: str, own_number: str) -> List[Dict]:
    """
    "Khoản 5 và khoản 11 Điều 9; khoản 1 Điều 19; các Điều 21, 22, 28; các Mẫu số 01/ĐK Nghị định số 101/2024/NĐ-CP"
    -> quy tắc cho từng Điều / khoản. Bãi bỏ một điểm chỉ ghi chú (khoản vẫn còn); mẫu, phụ lục bỏ qua.
    """
    number = _target_number(text)
    if not number or number == own_number:
        return []
    body = re.split(r'\s(?:của\s+)?(?:Nghị định|Luật|Bộ luật|Thông tư|Nghị quyết) số', text)[0]
    rules = []
    for part in body.split(';'):
        part = _clean(part)
        if not re.search(r'Điều \d', part):
            continue                                   # "các Mẫu số 01/ĐK ...", "Phụ lục ..."
        whole = re.match(r'^(?:các\s+)?Điều\s+(.+)$', part, re.IGNORECASE)
        if whole:                                      # "các Điều 21, 22, 28, ..., 60" -> cả Điều
            for a in re.findall(r'\d+[a-zđ]?', whole.group(1)):
                rules.append({'doc_number': number, 'article': a, 'khoan': set(), 'status': 'repealed',
                              'amended_by': where + suffix, 'note': '', 'description': f'Bãi bỏ Điều {a}'})
            continue
        art = re.findall(r'Điều (\d+[a-zđ]?)', part)[-1]
        khoan = set(re.findall(r'khoản (\d+[a-zđ]?)', part, re.IGNORECASE))
        if 'điểm' in part.lower():                     # "điểm c khoản 2 và điểm a khoản 3 Điều 94"
            note = f'{part[0].upper() + part[1:]} đã hết hiệu lực ({where}{suffix}); phần còn lại vẫn áp dụng.'
            rules.append({'doc_number': number, 'article': art, 'khoan': khoan, 'status': 'amended',
                          'amended_by': where + suffix, 'note': note, 'description': f'Bãi bỏ {part}'})
        else:
            rules.append({'doc_number': number, 'article': art, 'khoan': khoan, 'status': 'repealed',
                          'amended_by': where + suffix,
                          'note': f'{part[0].upper() + part[1:]} đã hết hiệu lực ({where}{suffix}).',
                          'description': f'Bãi bỏ {part}'})
    return rules


def parse_repeals(doc: LegalDocument) -> List[Dict]:
    """
    Điều khoản của văn bản KHÁC bị bãi bỏ / hết hiệu lực theo điều "Hiệu lực thi hành" (hoặc "Điều khoản thi hành") của
    văn bản này, ví dụ khoản 4 Điều 21 Nghị định 151/2025/NĐ-CP liệt kê các Điều 21, 22, 28–49, 60 Nghị định 101/2024
    hết hiệu lực; khoản 2 Điều 25 Nghị định 87/2020/NĐ-CP bãi bỏ khoản 1, khoản 2 Điều 12 Nghị định 123/2015/NĐ-CP.
    Điều cha của khoản bị bãi bỏ (chưa tách khoản) không bị loại khỏi tìm kiếm: apply_validity_tags chỉ loại chunk
    khớp đúng cấp ('exact') và ghi chú cho chunk 'part'.
    """
    content = _join_lines(doc.content or '')
    eff = doc.effective_date.strftime('%d/%m/%Y') if doc.effective_date else ''
    suffix = f' {doc.document_type} {doc.document_number}' + (f' (hiệu lực {eff})' if eff else '')
    rules: List[Dict] = []
    heads = list(_ART_HEAD.finditer(content))
    for i, m in enumerate(heads):
        if not _EFFECT_TITLE.match(m.group(2)):
            continue
        body = content[m.start(): heads[i + 1].start() if i + 1 < len(heads) else len(content)]
        lines = body.split('\n')[1:]
        list_item = None                                 # số khoản đang liệt kê "Các quy định sau đây hết hiệu lực"
        for line in lines:
            s = line.strip()
            item = re.match(r'^(\d+)\.\s', s)
            if item:
                list_item = item.group(1) if _REPEAL_LIST_HEAD.search(s) else None
                one = _REPEAL_ONE.match(s)
                if one and list_item is None:
                    rules += _repeal_segments(one.group(2), f'khoản {one.group(1)} Điều {m.group(1)}', suffix,
                                              doc.document_number)
                continue
            sub = re.match(r'^([a-zđ])\)\s+(.+)$', s)
            if sub and list_item:
                rules += _repeal_segments(sub.group(2), f'điểm {sub.group(1)} khoản {list_item} Điều {m.group(1)}',
                                          suffix, doc.document_number)
    return rules


def amendment_rules() -> List[Dict]:
    rules = []
    for doc in LegalDocument.objects.filter(document_number__in=AMENDING_DOCUMENTS):
        rules.extend(parse_amendments(doc))
    for doc in LegalDocument.objects.all():          # điều khoản văn bản khác hết hiệu lực theo điều "Hiệu lực thi hành"
        rules.extend(parse_repeals(doc))
    return rules


def chunk_matches(reference: str, article: str, khoan: Set[str]) -> Optional[str]:
    """
    'exact' khi chunk đúng cấp bị sửa (Điều nguyên vẹn khi sửa cả Điều; Khoản khi sửa khoản), 'part' khi chunk chứa
    phần bị sửa (Điều chưa tách khoản), None khi không liên quan.
    """
    m = re.match(r'Điều (\d+[a-zđ]?)(?:, Khoản (\d+[a-zđ]?))?', reference or '')
    if not m or m.group(1) != article:
        return None
    chunk_khoan = m.group(2)
    if not khoan:                       # sửa / bãi bỏ cả Điều: mọi chunk của Điều đều thuộc phần bị sửa
        return 'exact'
    if chunk_khoan is None:
        return 'part'
    return 'exact' if chunk_khoan in khoan else None
