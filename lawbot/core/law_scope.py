"""
Phạm vi 5 luật liên quan (ý kiến của giảng viên hướng dẫn, 25/11/2026).

Chatbot chỉ trả lời phần của 5 luật gắn với thủ tục hành chính có trong kho; nội dung khác của 5 luật xử lý như câu
ngoài phạm vi. Thủ tục trong kho chỉ ghi căn cứ ở mức cả văn bản, nên danh sách Điều dưới đây do người soạn, mỗi Điều
ghi thủ tục mà nó làm căn cứ (lý do đầy đủ: benchmark/pham_vi_5_luat_20261126/DANH_SACH.md).

Không lọc trong truy vấn của retriever: lọc ở đó thì pgvector kéo đoạn khác lên thế chỗ và chatbot trả lời lệch.
Đoạn vẫn được truy xuất và xếp hạng như cũ; sau đó apply_law_scope() xét ngữ cảnh sẽ gửi Gemini.
"""
import re

# Số hiệu văn bản -> Điều trong phạm vi. Văn bản không có ở đây: không bị giới hạn.
IN_SCOPE_ARTICLES = {
    # Hôn nhân và gia đình: kết hôn (1.000894, 2.000806, 2.000682), xác nhận tình trạng hôn nhân (1.004873),
    # nhận cha, mẹ, con (1.000689, 2.000779)
    '52/2014/QH13': {8, 9, 88, 89, 90, 91, 101, 126, 128},
    # Cư trú: đăng ký thường trú (1.116788), tạm trú (1.116789); Đ38 chuyển tiếp sổ hộ khẩu, sổ tạm trú giấy
    '68/2020/QH14': {11, 20, 21, 22, 23, 24, 27, 28, 29, 38},
    # Nhà ở: điều kiện sở hữu và cấp Giấy chứng nhận (thủ tục cấp GCN, đăng ký biến động); Đ197 hiệu lực thi hành
    '27/2023/QH15': {8, 9, 197},
    # Kinh doanh bất động sản: không thủ tục nào trong kho dẫn chiếu
    '29/2023/QH15': set(),
    # Nuôi con nuôi: kho không có thủ tục nuôi con nuôi
    '52/2010/QH12': set(),
}

LAW_NAMES = {
    '52/2014/QH13': 'Luật Hôn nhân và gia đình',
    '68/2020/QH14': 'Luật Cư trú',
    '27/2023/QH15': 'Luật Nhà ở',
    '29/2023/QH15': 'Luật Kinh doanh bất động sản',
    '52/2010/QH12': 'Luật Nuôi con nuôi',
}

_ARTICLE = re.compile(r'Điều\s+(\d+)', re.IGNORECASE)


def _article(chunk):
    meta = getattr(chunk, 'metadata', None) or {}
    value = str(meta.get('article') or '')
    if value.isdigit():
        return int(value)
    m = _ARTICLE.search(getattr(chunk, 'reference', '') or '')
    return int(m.group(1)) if m else None


def out_of_scope_law(chunk):
    """Số hiệu luật nếu đoạn thuộc phần ngoài phạm vi của 5 luật, ngược lại None."""
    doc = getattr(chunk, 'legal_document', None)
    number = (getattr(doc, 'document_number', '') or '').strip() if doc else ''
    if number not in IN_SCOPE_ARTICLES:
        return None
    return None if _article(chunk) in IN_SCOPE_ARTICLES[number] else number


def apply_law_scope(window):
    """
    window: [(chunk, điểm)] là ngữ cảnh sẽ gửi Gemini (Top-5, >= ngưỡng, >= 50% điểm cao nhất).
    Trả (giữ lại, các luật bị loại). Giữ lại rỗng mà có luật bị loại: cả ngữ cảnh nằm ngoài phạm vi, phải từ chối,
    không lấy đoạn khác thế chỗ. Còn lại: chỉ bỏ các đoạn ngoài phạm vi.
    """
    kept, laws = [], []
    for item in window:
        law = out_of_scope_law(item[0])
        if law is None:
            kept.append(item)
        elif law not in laws:
            laws.append(law)
    return kept, laws


def scope_refusal_text(laws):
    names = ', '.join(LAW_NAMES.get(n, n) for n in laws)
    return (
        f"Nội dung bạn hỏi thuộc phần của {names} không gắn với thủ tục hành chính có trong hệ thống, "
        "nên nằm ngoài phạm vi tra cứu của LawBot (Hộ tịch, Đất đai, Lao động). "
        "Bạn có thể hỏi về thủ tục liên quan (ví dụ đăng ký kết hôn, đăng ký thường trú, cấp Giấy chứng nhận) "
        "hoặc liên hệ cơ quan có thẩm quyền, luật sư để được tư vấn."
    )
