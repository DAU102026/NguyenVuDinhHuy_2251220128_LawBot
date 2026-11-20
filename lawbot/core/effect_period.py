"""
Thời hạn thực hiện của văn bản có thời hạn, đọc từ chính điều "Hiệu lực thi hành" của văn bản.

Ví dụ khoản 2 Điều 21 Nghị định 151/2025/NĐ-CP: "Nghị định này được thực hiện đến trước ngày 01 tháng 3 năm 2027".
Không thêm cột vào bảng LEGAL_DOCUMENT (ERD giữ nguyên): thời hạn được đọc lại từ nội dung văn bản và lưu tạm theo
(id, updated_at). Hết thời hạn chỉ dùng để cảnh báo; KHÔNG gỡ nhãn bãi bỏ mà văn bản này đã gắn cho văn bản khác,
vì điều khoản đã bị bãi bỏ không tự có hiệu lực lại.
"""

import datetime
import re
from typing import Optional, Tuple

_ART_HEAD = re.compile(r'(?m)^Điều (\d+[a-zđ]?)\.\s*([^\n]*)')
_DOC = r'(?:Nghị định|Luật|Thông tư|Quyết định|Nghị quyết|văn bản) này'
_DATE = r'ngày\s+(\d{1,2})\s+tháng\s+(\d{1,2})\s+năm\s+(\d{4})'
# "được thực hiện đến trước ngày ..." / "có hiệu lực đến hết ngày ..."
_UNTIL = re.compile(_DOC + r'\s+(?:được thực hiện|có hiệu lực|được áp dụng|áp dụng)\s+đến\s+(hết|trước)\s+' + _DATE, re.IGNORECASE)
# "hết hiệu lực kể từ ngày ..." (khoản 2 Điều 23 Nghị định 120/2025/NĐ-CP): ngày đó không còn áp dụng
_EXPIRES = re.compile(_DOC + r'\s+hết hiệu lực (?:thi hành )?(?:kể )?từ\s+' + _DATE, re.IGNORECASE)
WARN_DAYS = 180


def _today() -> datetime.date:
    return datetime.date.today()


def end_of_period(content: str) -> Optional[Tuple[datetime.date, bool]]:
    """(ngày, inclusive) đọc từ điều "Hiệu lực thi hành"; inclusive=False với "đến trước ngày"."""
    content = content or ''
    heads = list(_ART_HEAD.finditer(content))
    for i, m in enumerate(heads):
        if not re.match(r'^(Hiệu lực|Điều khoản thi hành)', m.group(2), re.IGNORECASE):
            continue
        body = content[m.start(): heads[i + 1].start() if i + 1 < len(heads) else len(content)]
        flat = re.sub(r'\s+', ' ', body)
        u = _UNTIL.search(flat)
        e = _EXPIRES.search(flat)
        try:
            if u:
                return datetime.date(int(u.group(4)), int(u.group(3)), int(u.group(2))), u.group(1).lower() == 'hết'
            if e:
                return datetime.date(int(e.group(3)), int(e.group(2)), int(e.group(1))), False
        except ValueError:
            return None
    return None


_CACHE: dict = {}


def period_of(doc) -> Optional[Tuple[datetime.date, bool]]:
    if doc is None:
        return None
    key = (doc.id, str(getattr(doc, 'updated_at', '')))
    if doc.id is None or key not in _CACHE:
        value = end_of_period(doc.content or '')
        if doc.id is None:
            return value
        _CACHE[key] = value
    return _CACHE[key]


def period_notes(doc, today: Optional[datetime.date] = None) -> Tuple[str, str]:
    """
    (hậu tố nguồn, cảnh báo) cho format_context_for_llm. Hậu tố luôn có khi văn bản có thời hạn; cảnh báo khi còn
    dưới WARN_DAYS ngày hoặc đã hết thời hạn.
    """
    p = period_of(doc)
    if not p:
        return '', ''
    end, inclusive = p
    today = today or _today()
    word = 'đến hết ngày' if inclusive else 'đến trước ngày'
    suffix = f' — thực hiện {word} {end.strftime("%d/%m/%Y")}'
    last_day = end if inclusive else end - datetime.timedelta(days=1)
    left = (last_day - today).days
    if left < 0:
        warn = (f' [CẢNH BÁO THỜI HẠN: văn bản này chỉ được thực hiện {word} {end.strftime("%d/%m/%Y")}, nay đã hết thời '
                f'hạn; phải nói rõ với người dùng và khuyên kiểm tra văn bản thay thế]')
    elif left <= WARN_DAYS:
        warn = (f' [CẢNH BÁO THỜI HẠN: văn bản này chỉ được thực hiện {word} {end.strftime("%d/%m/%Y")} (còn {left + 1} '
                f'ngày); phải nhắc người dùng quy định có thể thay đổi sau thời điểm này]')
    else:
        warn = ''
    return suffix, warn
