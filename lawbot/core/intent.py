import re
import unicodedata
from typing import Optional, Tuple

def _norm(text: str) -> str:
    t = unicodedata.normalize('NFC', (text or '').lower())
    t = re.sub(r'[^\w\s]', ' ', t)          # bỏ dấu câu và emoji
    return re.sub(r'\s+', ' ', t).strip()

_END = r'( ạ| nhé| nha| nhiều| bạn| bot| nè| nghen)*'
_PREFIX = r'^(cho (mình|tôi|em|cháu) hỏi )?'

_PATTERNS = [
    ('greeting', rf'^{_PREFIX}(xin chào|chào|chào bạn|chào bot|hello|hi|hey|alo|chào buổi (sáng|chiều|tối)|chúc (bạn |bot )?(một )?ngày tốt lành|chúc (bạn |bot )?(ngày mới|buổi (sáng|chiều|tối)) (vui vẻ|tốt lành)){_END}$'),
    ('thanks',   rf'^(cảm ơn|cám ơn|thanks|thank you){_END}$'),
    ('bye',      rf'^((mình |tôi |em )?đi ngủ( đây| nha| nhé)? )?(tạm biệt|bye|goodbye|hẹn gặp lại|ngủ ngon){_END}$'),
    ('ack',      rf'^(ok|okay|ừ|ờ|vâng|dạ|được rồi|đã hiểu|hiểu rồi){_END}$'),
    ('about',    rf'^{_PREFIX}(bạn|bot) (là ai|là gì|là chatbot( gì| của lĩnh vực gì| thuộc lĩnh vực gì)?|làm được (gì|những gì)|có thể làm (gì|những gì)|giúp được (gì|những gì)|hỗ trợ (gì|những gì)|cách sử dụng|hướng dẫn sử dụng)( vậy| thế| ạ| nhé| nha)*$'),
]

_REPLIES = {
    'greeting': "Chào bạn! Mình là LawBot AI, trợ lý tra cứu pháp luật và thủ tục hành chính về Hộ tịch, Đất đai và Lao động - BHXH. Bạn muốn tìm hiểu vấn đề gì?",
    'thanks':   "Rất vui được hỗ trợ bạn. Nếu cần tra cứu thêm, bạn cứ hỏi nhé.",
    'bye':      "Tạm biệt bạn. Chúc bạn giải quyết thủ tục thuận lợi và có thời gian nghỉ ngơi thoải mái.",
    'ack':      "Bạn cần tra cứu thêm vấn đề nào, cứ hỏi mình nhé.",
    'about':    "Mình là LawBot AI, trợ lý tra cứu quy định pháp luật và thủ tục hành chính về Hộ tịch, Đất đai và Lao động - BHXH, mọi câu trả lời đều kèm căn cứ Điều/Khoản chính xác.",
}

def _fold(text: str) -> str:
    """Bỏ dấu tiếng Việt (kể cả đ → d) để so câu gõ không dấu."""
    t = unicodedata.normalize('NFD', text).replace('đ', 'd').replace('Đ', 'D')
    return unicodedata.normalize('NFC', ''.join(ch for ch in t if unicodedata.category(ch) != 'Mn'))


# Bản không dấu của cùng các mẫu (vẫn neo ^…$): "xin chao", "cam on", "tam biet" khớp như câu có dấu
_FOLDED_PATTERNS = [(name, _fold(pat)) for name, pat in _PATTERNS]


def detect_smalltalk(text: str) -> Optional[Tuple[str, str]]:
    """
    Nhận diện tin nhắn xã giao (smalltalk/chitchat) để đi tắt với 0 lượt gọi LLM.
    Mẫu phải khớp TOÀN CÂU. Câu có nội dung pháp lý đi kèm sẽ trả về None để đi vào RAG.
    Câu gõ hoàn toàn không dấu được so với bản không dấu của mẫu.
    """
    t = _norm(text)
    if not t or len(t.split()) > 12:
        return None
    for name, pat in _PATTERNS:
        if re.match(pat, t):
            return name, _REPLIES[name]
    if _fold(t) == t:
        for name, pat in _FOLDED_PATTERNS:
            if re.match(pat, t):
                return name, _REPLIES[name]
    return None

