"""
Chuẩn hóa câu hỏi viết tắt / văn nói trước khi truy xuất (không gọi LLM, chạy vài mili giây).

Lý do: ở lượt hỏi đầu, câu hỏi đi thẳng vào Bi-Encoder + Cross-Encoder (Query Rewriter chỉ chạy từ lượt 2). Hai mô
hình này hiểu tốt tiếng Việt có dấu nhưng gần như không hiểu "vc", "lm j", "xh", "dk": đo ngày 21/11/2026, câu
"người lao động nghỉ vc thì cần lm j để chốt sổ bao hiểm xh" chỉ đạt điểm tin cậy 0,049 (bị từ chối), trong khi câu
viết đủ đạt 0,784.

Nguyên tắc:
- Chỉ chạy khi câu "bẩn": có viết tắt văn nói (vc, lm, j, ko, dk...), hoặc gần như không có dấu. Viết tắt
  chính thức như BHXH, UBND có trong câu viết chuẩn nên không tự kích hoạt. Câu viết chuẩn giữ nguyên,
  nên bộ kiểm thử 100 câu (viết chuẩn) không bị ảnh hưởng.
- Từ nhập nhằng ("vc", "dk") chỉ mở rộng khi ngữ cảnh rõ; không rõ thì giữ nguyên, không đoán.
- Không khôi phục dấu bằng thống kê từ kho: kho dùng từ ngữ pháp lý ("sơ đồ" có trong 23 đoạn, "sổ đỏ" không có
  đoạn nào), nên "so do" sẽ bị khôi phục sai thành "sơ đồ". Câu không dấu được đánh dấu needs_rewrite để Gemini
  thêm dấu ở bước sau (restore_vietnamese_query, không diễn đạt lại; có chốt chặn so với câu gốc).
- Câu gốc giữ nguyên để hiển thị; câu đã chuẩn hóa dùng để truy xuất và lưu vào rewritten_query.
"""

import re
import unicodedata
from typing import Dict, List

# Ký tự tiếng Việt mang dấu (thanh điệu hoặc ă â ê ô ơ ư đ)
_VI_MARKED = set('àáảãạăằắẳẵặâầấẩẫậèéẻẽẹêềếểễệìíỉĩịòóỏõọôồốổỗộơờớởỡợùúủũụưừứửữựỳýỷỹỵđ')

# Viết tắt chính thức (có trong văn bản và trong câu hỏi viết chuẩn, mô hình vẫn tìm đúng): KHÔNG tự mở lớp chuẩn
# hóa, chỉ được mở rộng khi câu đã bị xác định là văn nói (có viết tắt văn nói hoặc không dấu).
FORMAL_ABBREVIATIONS: Dict[str, str] = {
    'bhxh': 'bảo hiểm xã hội', 'bhyt': 'bảo hiểm y tế', 'bhtn': 'bảo hiểm thất nghiệp',
    'hđlđ': 'hợp đồng lao động', 'hdld': 'hợp đồng lao động', 'hđld': 'hợp đồng lao động',
    'nlđ': 'người lao động', 'nld': 'người lao động', 'nsdlđ': 'người sử dụng lao động', 'nsdld': 'người sử dụng lao động',
    'cccd': 'căn cước công dân', 'cmnd': 'chứng minh nhân dân', 'gks': 'giấy khai sinh',
    'gcn': 'giấy chứng nhận', 'gcnqsdđ': 'giấy chứng nhận quyền sử dụng đất', 'qsdđ': 'quyền sử dụng đất',
    'qsdd': 'quyền sử dụng đất', 'ubnd': 'ủy ban nhân dân', 'tthc': 'thủ tục hành chính', 'vpđkđđ': 'văn phòng đăng ký đất đai',
}

# Viết tắt văn nói (không nhập nhằng): có một token loại này là câu cần chuẩn hóa
INFORMAL_ABBREVIATIONS: Dict[str, str] = {
    'k': 'không', 'ko': 'không', 'kh': 'không', 'hk': 'không', 'hok': 'không', 'khg': 'không',
    'j': 'gì', 'gj': 'gì', 'lm': 'làm', 'dc': 'được', 'đc': 'được', 'vs': 'với', 'ntn': 'như thế nào',
    'bn': 'bao nhiêu', 'bnh': 'bao nhiêu', 'mk': 'mình', 'mn': 'mọi người', 'cty': 'công ty', 'tg': 'thời gian',
    'sđt': 'số điện thoại', 'bh': 'bảo hiểm',
}
ABBREVIATIONS: Dict[str, str] = {**FORMAL_ABBREVIATIONS, **INFORMAL_ABBREVIATIONS}
_AMBIGUOUS = ('vc', 'dk', 'đk', 'xh')

# Lỗi gõ thiếu dấu thường gặp (chỉ sửa chính tả). KHÔNG thêm tên pháp lý cho từ đời thường như "sổ đỏ": làm vậy
# là diễn đạt lại câu, khiến câu nhiễu khác câu chuẩn (đo 21/11/2026: câu tranh chấp "hủy sổ đỏ" từ 0,01 lên 0,228,
# vượt ngưỡng từ chối). Câu nhiễu sau chuẩn hóa phải giống câu viết chuẩn của chính nó.
COLLOQUIAL = [
    (r'\bbao hiểm\b', 'bảo hiểm'),
]

_VC_JOB = {'nghỉ', 'nghi', 'thôi', 'thoi', 'mất', 'mat', 'bỏ', 'bo', 'xin', 'tìm', 'tim', 'làm', 'lam', 'có', 'co'}
_VC_SPOUSE_CTX = re.compile(r'(ly hôn|ly hon|kết hôn|ket hon|giữa|giua|tài sản chung|tai san chung|của|cua)\s*$')
_DK_REGISTER = re.compile(r'^(kết hôn|ket hon|khai sinh|khai tu|khai tử|tạm trú|tam tru|thường trú|thuong tru|'
                          r'biến động|bien dong|đất|dat|hộ tịch|ho tich|giám hộ|giam ho|nhận cha|nhan cha|lại|lai)\b')
_DK_CONDITION = re.compile(r'^(hưởng|huong|để|de|gì|gi|j|nghỉ hưu|nghi huu|là|la)\b')


def marked_ratio(text: str) -> float:
    """Tỷ lệ âm tiết có dấu tiếng Việt trong câu (0 = không dấu)."""
    words = re.findall(r'[^\W\d_]+', unicodedata.normalize('NFC', (text or '').lower()))
    if not words:
        return 1.0
    return sum(any(ch in _VI_MARKED for ch in w) for w in words) / len(words)


def is_unaccented(text: str) -> bool:
    """Câu từ 4 âm tiết trở lên mà gần như không có dấu (dưới 15% âm tiết có dấu)."""
    words = re.findall(r'[^\W\d_]+', text or '')
    return len(words) >= 4 and marked_ratio(text) < 0.15


def normalize_query(text: str) -> Dict:
    """
    Trả về {'text', 'changed', 'steps', 'unaccented', 'ambiguous'}. Chỉ sửa khi câu có viết tắt trong từ điển hoặc
    gần như không dấu; câu viết chuẩn trả về nguyên văn.
    """
    original = unicodedata.normalize('NFC', (text or '').strip())
    tokens = re.findall(r'\w+|[^\w\s]+|\s+', original)
    lower = [t.lower() for t in tokens]
    has_abbr = any(t in INFORMAL_ABBREVIATIONS or t in _AMBIGUOUS for t in lower)
    unaccented = is_unaccented(original)
    if not has_abbr and not unaccented:
        return {'text': original, 'changed': False, 'steps': [], 'unaccented': False, 'ambiguous': []}

    steps: List[str] = []
    ambiguous: List[str] = []
    words_idx = [i for i, t in enumerate(tokens) if re.match(r'\w', t)]

    def prev_word(i):
        k = words_idx.index(i)
        return lower[words_idx[k - 1]] if k > 0 else ''

    def rest_after(i):
        return ''.join(lower[i + 1:]).strip()

    def before(i):
        return ''.join(lower[:i]).strip()

    out = list(tokens)
    for i in words_idx:
        t = lower[i]
        if t == 'vc':
            if prev_word(i) in _VC_JOB:
                out[i] = 'việc'
            elif _VC_SPOUSE_CTX.search(before(i)):
                out[i] = 'vợ chồng'
            else:
                ambiguous.append('vc')
                continue
            steps.append(f'vc → {out[i]}')
        elif t in ('dk', 'đk'):
            nxt = rest_after(i)
            if _DK_REGISTER.match(nxt):
                out[i] = 'đăng ký'
            elif _DK_CONDITION.match(nxt):
                out[i] = 'điều kiện'
            else:
                ambiguous.append(t)
                continue
            steps.append(f'{t} → {out[i]}')
        elif t == 'xh':
            if re.search(r'(bảo hiểm|bao hiem|bao hiểm|bh)\s*$', before(i)):
                out[i] = 'xã hội'
                steps.append('xh → xã hội')
            else:
                ambiguous.append('xh')
        elif t in ABBREVIATIONS:
            out[i] = ABBREVIATIONS[t]
            steps.append(f'{t} → {out[i]}')
    result = ''.join(out)
    for pat, repl in COLLOQUIAL:
        new = re.sub(pat, repl, result, flags=re.IGNORECASE)
        if new != result:
            steps.append(f'{pat} → {repl}')
            result = new
    result = re.sub(r'\s+', ' ', result).strip()
    return {'text': result, 'changed': result != original, 'steps': steps, 'unaccented': unaccented,
            'ambiguous': ambiguous}


def needs_rewrite(norm: Dict) -> bool:
    """Câu không dấu hoặc còn viết tắt nhập nhằng chưa mở rộng được: lớp chuẩn hóa chưa chắc sửa hết."""
    return bool(norm.get('unaccented') or norm.get('ambiguous'))


def prepare_first_turn_query(user_query: str, use_rewrite: bool = False) -> Dict:
    """
    Câu dùng để truy xuất ở lượt hỏi đầu (chưa có lịch sử hội thoại).

    1. Chuẩn hóa không dùng LLM (normalize_query).
    2. Nếu use_rewrite và câu vẫn "bẩn" (needs_rewrite), gọi Query Rewriter một lần ngay ở lượt đầu. Câu viết chuẩn
       không gọi Gemini, nên không tốn thêm lượt và không thêm độ trễ.
    Trả về {'search_query', 'rewritten' (None nếu giữ nguyên), 'steps', 'needs_rewrite', 'intent', 'rewrite_called'}.
    """
    norm = normalize_query(user_query)
    out = {
        'search_query': norm['text'],
        'rewritten': norm['text'] if norm['changed'] else None,
        'steps': list(norm['steps']),
        'needs_rewrite': needs_rewrite(norm),
        'intent': 'legal',
        'rewrite_called': False,
    }
    if use_rewrite and out['needs_rewrite']:
        from core.llm import restore_vietnamese_query
        out['rewrite_called'] = True
        try:
            q = restore_vietnamese_query(norm['text'])
            # Chốt chặn: kết quả phải là câu cũ được thêm dấu / viết đủ, không được là câu diễn đạt lại
            if len(q) > 3 and _same_sentence(norm['text'], q):
                out['search_query'] = q
                out['rewritten'] = q
                out['steps'].append('thêm dấu, viết đủ viết tắt (Gemini)')
            else:
                out['steps'].append('bỏ kết quả Gemini (khác câu gốc)')
        except Exception:                      # Gemini lỗi: dùng câu đã chuẩn hóa, không chặn luồng chat
            pass
    return out


def _fold(text: str) -> str:
    t = unicodedata.normalize('NFD', (text or '').lower()).replace('đ', 'd')
    return re.sub(r'\s+', ' ', ''.join(ch for ch in t if unicodedata.category(ch) != 'Mn')).strip()


def _same_sentence(before: str, after: str, min_ratio: float = 0.75) -> bool:
    """
    So hai câu sau khi bỏ dấu: câu thêm dấu đúng nghĩa giống hệt câu gốc; mở rộng vài viết tắt làm giảm nhẹ tỷ lệ.
    Câu bị diễn đạt lại (thêm thuật ngữ, đổi thứ tự) có tỷ lệ thấp và bị loại.
    """
    from difflib import SequenceMatcher
    a, b = _fold(before), _fold(after)
    for abbr, full in ABBREVIATIONS.items():          # mở rộng viết tắt cả hai phía trước khi so
        a = re.sub(rf'\b{re.escape(_fold(abbr))}\b', _fold(full), a)
    for tok, full in (('vc', 'viec'), ('dk', 'dang ky'), ('xh', 'xa hoi')):
        a = re.sub(rf'\b{tok}\b', full, a)
    return SequenceMatcher(None, a, b).ratio() >= min_ratio
