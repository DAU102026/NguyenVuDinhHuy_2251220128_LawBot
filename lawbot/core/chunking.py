"""
Chunking module: Cắt văn bản pháp luật và thủ tục hành chính thành các đoạn nhỏ.

Chiến lược:
- Văn bản luật: Cắt theo cấu trúc Điều → nếu Điều quá dài thì tách theo Khoản.
- Thủ tục hành chính: Cắt theo từng phần (Trình tự, Hồ sơ, Lệ phí, ...).
"""

import re
import unicodedata
from core.cross_reference import extract_cross_references


# ============================================================
# Hằng số cấu hình
# ============================================================

MAX_CHUNK_LENGTH = 1500   # Nếu Điều dài hơn 1500 ký tự → tách theo Khoản
MIN_CHUNK_LENGTH = 30     # Bỏ qua chunk quá ngắn (vô nghĩa)


def normalize_vietnamese(text: str) -> str:
    """Chuẩn hóa Unicode NFC cho tiếng Việt + dọn ký tự thừa."""
    text = unicodedata.normalize('NFC', text)
    text = text.replace('\ufeff', '').replace('\u200b', '')
    text = text.replace('\x00', '')  # Loại NUL
    # Lỗi gõ trong bản gốc trên vbpl.vn ("Điêu 38." ở Luật BHXH 41/2024): sửa ở đầu dòng để Điều được tách riêng
    text = re.sub(r'(?m)^(\s*)Điêu(\s+\d+[a-zđ]?\.)', r'\1Điều\2', text)
    # Gộp nhiều dòng trống liên tiếp
    text = re.sub(r'\n{3,}', '\n\n', text)
    return text.strip()


# ============================================================
# 1. CHUNKING VĂN BẢN LUẬT (theo Điều / Khoản)
# ============================================================

def chunk_legal_document(document_text: str, document_id: int) -> list[dict]:
    """
    Cắt văn bản luật theo cấu trúc Điều.
    Nếu một Điều > MAX_CHUNK_LENGTH ký tự thì tách tiếp theo Khoản.

    Returns:
        List[dict] với mỗi phần tử chứa:
        - document_id: ID văn bản gốc
        - content: Nội dung chunk
        - reference: "Điều 8" hoặc "Điều 8, Khoản 1"
        - metadata: dict chứa article, clause, type
    """
    text = normalize_vietnamese(document_text)
    chunks = []

    # Pattern tách theo "Điều X." hoặc "Điều X:" — bắt đầu dòng mới
    # Regex: tìm từng block "Điều N. ..." cho đến khi gặp "Điều N+1." hoặc cuối text
    article_pattern = r'(Điều\s+\d+[a-zđ]?\.\s+.*?)(?=\nĐiều\s+\d+[a-zđ]?\.\s+|\Z)'
    articles = re.findall(article_pattern, text, re.DOTALL)

    if not articles:
        # Fallback: nếu không tìm được Điều nào, chia theo paragraph
        chunks.extend(_fallback_paragraph_chunking(text, document_id))
        return chunks

    for article_text in articles:
        # Lấy số Điều
        match = re.match(r'Điều\s+(\d+[a-zđ]?)\.', article_text)
        if not match:
            continue

        article_num = match.group(1)
        article_text = article_text.strip()

        if len(article_text) < MIN_CHUNK_LENGTH:
            continue

        refs = extract_cross_references(article_text)
        related_articles = list(dict.fromkeys(r['article'] for r in refs if r.get('article')))

        # Nếu Điều ngắn → giữ nguyên 1 chunk
        if len(article_text) <= MAX_CHUNK_LENGTH:
            chunks.append({
                'document_id': document_id,
                'content': article_text,
                'reference': f'Điều {article_num}',
                'metadata': {
                    'type': 'article',
                    'article': article_num,
                    'cross_references': refs,
                    'related_articles': related_articles,
                }
            })
        else:
            # Điều dài → tách theo Khoản (pattern: "1. ...", "2. ...")
            clause_chunks = _split_article_by_clauses(
                article_text, article_num, document_id
            )
            if clause_chunks:
                chunks.extend(clause_chunks)
            else:
                # Không tách được theo Khoản → giữ nguyên
                chunks.append({
                    'document_id': document_id,
                    'content': article_text,
                    'reference': f'Điều {article_num}',
                    'metadata': {
                        'type': 'article',
                        'article': article_num,
                        'cross_references': refs,
                        'related_articles': related_articles,
                    }
                })

    return chunks


def _split_article_by_clauses(
    article_text: str, article_num: str, document_id: int
) -> list[dict]:
    """Tách 1 Điều thành nhiều chunk theo Khoản."""
    chunks = []

    # Lấy phần tiêu đề Điều (dòng đầu tiên)
    lines = article_text.split('\n')
    title_line = lines[0].strip()

    # Tìm các Khoản: "1. ...", "2. ..." ở đầu dòng
    clause_pattern = r'(?:^|\n)(\d+)\.\s+'
    clause_positions = list(re.finditer(clause_pattern, article_text))

    if len(clause_positions) < 2:
        return []  # Không có nhiều Khoản → không tách

    for i, match in enumerate(clause_positions):
        clause_num = match.group(1)
        start = match.start()

        # End = vị trí Khoản tiếp theo hoặc cuối text
        if i + 1 < len(clause_positions):
            end = clause_positions[i + 1].start()
        else:
            end = len(article_text)

        clause_text = article_text[start:end].strip()

        if len(clause_text) < MIN_CHUNK_LENGTH:
            continue

        # Thêm tiêu đề Điều vào đầu chunk cho ngữ cảnh
        content = f"{title_line}\n\n{clause_text}"
        clause_refs = extract_cross_references(content)
        clause_related = list(dict.fromkeys(r['article'] for r in clause_refs if r.get('article')))

        chunks.append({
            'document_id': document_id,
            'content': content,
            'reference': f'Điều {article_num}, Khoản {clause_num}',
            'metadata': {
                'type': 'clause',
                'article': article_num,
                'clause': int(clause_num),
                'cross_references': clause_refs,
                'related_articles': clause_related,
            }
        })

    return chunks


def _fallback_paragraph_chunking(
    text: str, document_id: int, chunk_size: int = 1000
) -> list[dict]:
    """Fallback: nếu không tách được theo Điều, chia theo đoạn văn."""
    paragraphs = text.split('\n\n')
    chunks = []
    current_chunk = ''
    chunk_idx = 0

    for para in paragraphs:
        para = para.strip()
        if not para:
            continue

        if len(current_chunk) + len(para) + 2 > chunk_size and current_chunk:
            chunk_idx += 1
            chunks.append({
                'document_id': document_id,
                'content': current_chunk.strip(),
                'reference': f'Đoạn {chunk_idx}',
                'metadata': {'type': 'paragraph', 'index': chunk_idx}
            })
            current_chunk = para
        else:
            current_chunk += '\n\n' + para if current_chunk else para

    # Đoạn cuối
    if current_chunk.strip() and len(current_chunk.strip()) >= MIN_CHUNK_LENGTH:
        chunk_idx += 1
        chunks.append({
            'document_id': document_id,
            'content': current_chunk.strip(),
            'reference': f'Đoạn {chunk_idx}',
            'metadata': {'type': 'paragraph', 'index': chunk_idx}
        })

    return chunks


# ============================================================
# 2. CHUNKING THỦ TỤC HÀNH CHÍNH (theo phần/section)
# ============================================================

# Trường TTHC vốn ngắn: giá trị ngắn vẫn có nghĩa ("Miễn phí", "Bộ Tư pháp", "03 ngày làm việc")
SHORT_PROCEDURE_FIELDS = {'fee', 'processing_time', 'submission_place'}
# Giá trị giữ chỗ trong dữ liệu crawl, không mang thông tin
PROCEDURE_PLACEHOLDERS = {'không có thông tin', 'chưa có thông tin', 'đang cập nhật', 'theo quy định', 'không rõ'}


def _is_meaningful_procedure_section(field_name: str, value) -> bool:
    """
    Trường dài (trình tự, hồ sơ, căn cứ): giữ ngưỡng MIN_CHUNK_LENGTH, vì ngắn hơn thường là mẩu bị cắt cụt.
    Trường ngắn (lệ phí, thời hạn, cơ quan): nhận cả giá trị ngắn, trừ giá trị giữ chỗ và mẩu lệch cột
    khi crawl (ví dụ "Phí," nằm nhầm ở thời hạn giải quyết).
    """
    text = (value or '').strip()
    if not any(ch.isalnum() for ch in text):
        return False
    if field_name not in SHORT_PROCEDURE_FIELDS:
        return len(text) >= MIN_CHUNK_LENGTH
    if text.lower().rstrip('.').strip() in PROCEDURE_PLACEHOLDERS:
        return False
    if len(text) < 15 and text[-1] in ',:;':
        return False
    return True


PROCEDURE_SECTION_MAX = 3000   # bảng phí / hồ sơ của TTHC cấp tỉnh dài tới ~15.000 ký tự → tách thành nhiều phần


def _split_section(text: str, limit: int) -> list[str]:
    """Tách theo dòng thành các phần ≤ limit ký tự; dòng quá dài tách theo khoảng trắng."""
    if len(text) <= limit:
        return [text]
    parts, current = [], ''
    for line in text.splitlines():
        while len(line) > limit:
            cut = line[:limit].rsplit(' ', 1)[0] or line[:limit]
            if current:
                parts.append(current)
                current = ''
            parts.append(cut)
            line = line[len(cut):].lstrip()
        if current and len(current) + 1 + len(line) > limit:
            parts.append(current)
            current = line
        else:
            current = f'{current}\n{line}' if current else line
    if current:
        parts.append(current)
    return [p.strip() for p in parts if p.strip()]


def chunk_procedure(procedure) -> list[dict]:
    """
    Cắt thủ tục hành chính thành các chunk theo từng phần nội dung.

    Args:
        procedure: Instance của model Procedure

    Returns:
        List[dict] — mỗi chunk là 1 phần của thủ tục
    """
    chunks = []
    proc_id = procedure.id
    proc_name = procedure.name

    # Prefix chung để giữ ngữ cảnh; thủ tục riêng của địa phương ghi rõ phạm vi để không bị hiểu là áp dụng toàn quốc
    scope = ''
    if getattr(procedure, 'is_local', False) and getattr(procedure, 'issuing_authority', ''):
        scope = f"Phạm vi: thủ tục do {procedure.issuing_authority} công bố, áp dụng tại địa phương này\n"
    prefix = f"Thủ tục: {proc_name}\nLĩnh vực: {procedure.category}\n{scope}\n"

    # Các phần cần chunk riêng
    sections = [
        ('description', 'Đối tượng, kết quả và điều kiện', procedure.description),
        ('steps', 'Trình tự thực hiện', procedure.steps),
        ('required_documents', 'Thành phần hồ sơ', procedure.required_documents),
        ('processing_time', 'Thời hạn giải quyết', procedure.processing_time),
        ('fee', 'Lệ phí', procedure.fee),
        ('submission_place', 'Cơ quan thực hiện', procedure.submission_place),
        ('legal_basis', 'Căn cứ pháp lý', procedure.legal_basis),
    ]

    for field_name, section_title, section_content in sections:
        if not _is_meaningful_procedure_section(field_name, section_content):
            continue

        parts = _split_section(section_content.strip(), PROCEDURE_SECTION_MAX)
        for part_no, part in enumerate(parts, 1):
            title = section_title if len(parts) == 1 else f'{section_title} (phần {part_no}/{len(parts)})'
            content = f"{prefix}{title}:\n{part}"
            proc_refs = extract_cross_references(content)
            proc_related = list(dict.fromkeys(r['article'] for r in proc_refs if r.get('article')))

            chunks.append({
                'procedure_id': proc_id,
                'content': content,
                'reference': title,
                'metadata': {
                    'type': 'procedure_section',
                    'section': field_name,
                    'procedure_name': proc_name,
                    'category': procedure.category,
                    'cross_references': proc_refs,
                    'related_articles': proc_related,
                }
            })

    # Nếu không chunk được phần nào, dùng raw_text
    if not chunks and procedure.raw_text:
        raw = normalize_vietnamese(procedure.raw_text)
        # Chia raw_text thành chunks ~1000 ký tự
        para_chunks = _fallback_paragraph_chunking(raw, proc_id, chunk_size=1000)
        for chunk in para_chunks:
            chunk['procedure_id'] = chunk.pop('document_id')
            chunk['content'] = f"{prefix}{chunk['content']}"
            chunk['metadata']['procedure_name'] = proc_name
            chunk['metadata']['category'] = procedure.category
        chunks = para_chunks

    return chunks
