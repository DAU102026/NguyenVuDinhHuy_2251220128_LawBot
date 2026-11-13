"""
OCR cho văn bản PDF dạng ảnh scan (mục 4.1.2 Đề cương), dùng trong API 15 khi PDF không có lớp chữ.

Pipeline 3 bước:
1. Tiền xử lý ảnh: tách trang PDF thành ảnh 300 DPI (pypdfium2), khử nghiêng (deskew) bằng
   projection profile và nhị phân hóa (binarization) bằng ngưỡng Otsu.
2. Nhận dạng ký tự: Tesseract OCR, gói ngôn ngữ tiếng Việt (vie.traineddata), LSTM engine (--oem 1).
3. Hậu kiểm cấu trúc (Post-OCR Rule-based Correction): chuẩn hóa tiêu đề "Điều N." (sửa nhầm O→0,
   l/I→1, thiếu dấu chấm, chữ "Điều" nhận sai), kiểm tra tính liên tục của dãy số Điều và trả cảnh báo
   khi thiếu/nhảy số để quản trị viên đối soát thủ công.

Tesseract và gói tiếng Việt được cài trong Dockerfile (tesseract-ocr, tesseract-ocr-vie).
"""

import io
import logging
import os
import re
from typing import Any, Dict, List, Tuple

logger = logging.getLogger(__name__)

OCR_DPI = 300
OCR_LANG = 'vie'
OCR_CONFIG = '--oem 1 --psm 3'          # LSTM engine, tự phân tích bố cục trang
OCR_MAX_PAGES = int(os.getenv('OCR_MAX_PAGES', '60'))
# PDF có ít hơn chừng này ký tự chữ trên mỗi trang được coi là PDF scan (không có lớp chữ)
MIN_TEXT_CHARS_PER_PAGE = 40
DESKEW_MAX_ANGLE = 5.0
DESKEW_STEP = 0.5


class OcrError(Exception):
    """OCR không chạy được (thiếu Tesseract, PDF quá nhiều trang...)."""


# ------------------------------------------------------------------ nhận biết PDF scan
def needs_ocr(extracted_text: str, page_count: int) -> bool:
    letters = sum(ch.isalpha() for ch in extracted_text or '')
    return letters < MIN_TEXT_CHARS_PER_PAGE * max(page_count, 1)


# ------------------------------------------------------------------ bước 1: tiền xử lý ảnh
def render_pdf_pages(pdf_bytes: bytes, dpi: int = OCR_DPI) -> List[Any]:
    import pypdfium2 as pdfium

    pdf = pdfium.PdfDocument(pdf_bytes)
    try:
        if len(pdf) > OCR_MAX_PAGES:
            raise OcrError(f'Tệp scan có {len(pdf)} trang, vượt giới hạn OCR {OCR_MAX_PAGES} trang mỗi lần tải lên.')
        return [pdf[i].render(scale=dpi / 72).to_pil() for i in range(len(pdf))]
    finally:
        pdf.close()


def otsu_threshold(gray) -> int:
    """Ngưỡng Otsu trên ảnh xám (numpy array uint8)."""
    import numpy as np

    hist = np.bincount(gray.ravel(), minlength=256).astype(float)
    total = gray.size
    sum_all = float(np.dot(np.arange(256), hist))
    sum_b = w_b = 0.0
    best_t, best_var = 127, -1.0
    for t in range(256):
        w_b += hist[t]
        if w_b == 0:
            continue
        w_f = total - w_b
        if w_f == 0:
            break
        sum_b += t * hist[t]
        m_b, m_f = sum_b / w_b, (sum_all - sum_b) / w_f
        var = w_b * w_f * (m_b - m_f) ** 2
        if var > best_var:
            best_var, best_t = var, t
    return best_t


def estimate_skew(binary_img) -> float:
    """Góc nghiêng (độ) làm cho các dòng chữ nằm ngang nhất: phương sai tổng điểm đen theo hàng lớn nhất."""
    import numpy as np

    small = binary_img.copy()
    small.thumbnail((800, 800))
    best_angle, best_score = 0.0, -1.0
    steps = int(DESKEW_MAX_ANGLE / DESKEW_STEP)
    for i in range(-steps, steps + 1):
        angle = i * DESKEW_STEP
        rotated = small.rotate(angle, expand=True, fillcolor=255)
        ink = (np.asarray(rotated) < 128).sum(axis=1).astype(float)
        score = float(ink.var())
        if score > best_score:
            best_score, best_angle = score, angle
    return best_angle


def preprocess_page(img):
    """Ảnh trang -> ảnh nhị phân đã khử nghiêng."""
    import numpy as np
    from PIL import Image

    gray = img.convert('L')
    arr = np.asarray(gray)
    t = otsu_threshold(arr)
    binary = Image.fromarray(np.where(arr > t, 255, 0).astype('uint8'))
    angle = estimate_skew(binary)
    if angle:
        binary = binary.rotate(angle, expand=True, fillcolor=255)
    return binary


# ------------------------------------------------------------------ bước 2: Tesseract
def ocr_image(img) -> str:
    import pytesseract

    try:
        return pytesseract.image_to_string(img, lang=OCR_LANG, config=OCR_CONFIG)
    except pytesseract.TesseractNotFoundError as e:
        raise OcrError('Máy chủ chưa cài Tesseract OCR.') from e
    except pytesseract.TesseractError as e:
        raise OcrError(f'Tesseract lỗi (kiểm tra gói ngôn ngữ {OCR_LANG}): {e}') from e


# ------------------------------------------------------------------ bước 3: hậu kiểm Regex
# Chữ "Điều" bị nhận sai: Đ viết bằng ký tự Ð (U+00D0), mất dấu, sai dấu thanh
_DIEU_WORD = r'(?:[ĐÐD]i[ềểêeé]u)'
_NUM_LIKE = r'[0-9OoIl|]{1,4}'
# Số Điều phải đứng riêng (không dính chữ phía sau, tránh "Điều lệ"); nhóm 3 là dấu sau số nếu có
_HEADING = re.compile(rf'(?m)^[ \t]*{_DIEU_WORD}[ \t]+({_NUM_LIKE})([a-zđ]?)(?![^\W\d_])[ \t]*([.:,]?)[ \t]*')
_DIGIT_FIX = str.maketrans({'O': '0', 'o': '0', 'I': '1', 'l': '1', '|': '1'})
ARTICLE_RE = re.compile(r'(?m)^Điều\s+(\d+[a-zđ]?)\.')   # mẫu kiểm tra trong Đề cương


def post_ocr_correct(text: str) -> Tuple[str, List[str]]:
    """
    Chuẩn hóa tiêu đề Điều về dạng "Điều N. " ở đầu dòng (dạng mà bộ cắt chunk nhận diện) và
    kiểm tra dãy số Điều. Trả về (văn bản đã sửa, danh sách cảnh báo cho quản trị viên).
    """
    def fix_heading(m):
        raw, suffix, punct = m.group(1), m.group(2), m.group(3)
        next_char = m.string[m.end():m.end() + 1]
        # Chỉ là tiêu đề khi có dấu sau số hoặc tên Điều viết hoa ngay sau; dòng bắt đầu bằng câu dẫn
        # chiếu ("Điều 5 của Luật này ...") giữ nguyên để bộ cắt chunk không tách sai
        if not punct and not next_char.isupper():
            return m.group(0)
        return f"Điều {raw.translate(_DIGIT_FIX)}{suffix}. "

    fixed = _HEADING.sub(fix_heading, text or '')
    return fixed, check_article_sequence(fixed)


def check_article_sequence(text: str) -> List[str]:
    warnings: List[str] = []
    numbers = []
    for label in ARTICLE_RE.findall(text):
        m = re.match(r'(\d+)([a-zđ]?)', label)
        if not m[2]:            # Điều 5a, 5b là điều bổ sung, không tính vào dãy chính
            numbers.append(int(m[1]))
    if not numbers:
        return ['Không nhận diện được tiêu đề "Điều N." nào sau OCR; cần đối soát thủ công.']
    if numbers[0] != 1:
        warnings.append(f'Dãy Điều bắt đầu từ Điều {numbers[0]} (không phải Điều 1).')
    for prev, cur in zip(numbers, numbers[1:]):
        if cur == prev:
            warnings.append(f'Điều {cur} xuất hiện lặp lại.')
        elif cur < prev:
            warnings.append(f'Thứ tự Điều bị đảo: Điều {prev} đứng trước Điều {cur}.')
        elif cur > prev + 1:
            missing = f'{prev + 1}' if cur == prev + 2 else f'{prev + 1}–{cur - 1}'
            warnings.append(f'Thiếu Điều {missing} (nhảy từ Điều {prev} sang Điều {cur}).')
    return warnings


# ------------------------------------------------------------------ toàn bộ pipeline
def ocr_pdf(pdf_bytes: bytes) -> Dict[str, Any]:
    """Chạy 3 bước trên PDF scan. Returns {"text", "pages", "warnings"}."""
    pages = render_pdf_pages(pdf_bytes)
    parts = []
    for i, page in enumerate(pages, 1):
        parts.append(ocr_image(preprocess_page(page)))
        logger.info("OCR trang %d/%d xong", i, len(pages))
    text, warnings = post_ocr_correct('\n\n'.join(p.strip() for p in parts if p.strip()))
    return {'text': text.strip(), 'pages': len(pages), 'warnings': warnings}


def extract_pdf_text(pdf_bytes: bytes) -> Dict[str, Any]:
    """
    Trích chữ từ PDF: dùng lớp chữ có sẵn (pypdf); nếu PDF là ảnh scan thì chạy OCR.
    Returns {"text", "pages", "method": "text_layer" | "ocr", "warnings"}.
    """
    from pypdf import PdfReader

    reader = PdfReader(io.BytesIO(pdf_bytes))
    page_count = len(reader.pages)
    text = '\n\n'.join(t for t in (p.extract_text() for p in reader.pages) if t).strip()
    if not needs_ocr(text, page_count):
        return {'text': text, 'pages': page_count, 'method': 'text_layer', 'warnings': []}
    result = ocr_pdf(pdf_bytes)
    return {**result, 'method': 'ocr'}
