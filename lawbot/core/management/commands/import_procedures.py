"""
Import thủ tục hành chính từ PDF trong data/raw/procedures/ vào database.

Dùng: python manage.py import_procedures
      python manage.py import_procedures --file thu_tuc_dang_ky_ket_hon.pdf
"""

import os
import re
import unicodedata
from django.core.management.base import BaseCommand
from django.conf import settings
from core.models import Procedure

try:
    from pypdf import PdfReader
except ImportError:
    PdfReader = None


def normalize_text(text: str) -> str:
    """Chuẩn hóa Unicode NFC + dọn khoảng trắng thừa."""
    text = unicodedata.normalize('NFC', text)
    # Loại BOM, null bytes và ký tự lạ
    text = text.replace('\ufeff', '').replace('\u200b', '').replace('\x00', '')
    # Gộp nhiều dòng trống liên tiếp
    text = re.sub(r'\n{3,}', '\n\n', text)
    return text.strip()


def extract_pdf_text(filepath: str) -> str:
    """Đọc toàn bộ text từ PDF."""
    if PdfReader is None:
        raise ImportError("Cần cài pypdf: pip install pypdf")
    reader = PdfReader(filepath)
    pages = []
    for page in reader.pages:
        text = page.extract_text()
        if text:
            pages.append(text)
    return '\n'.join(pages)


def parse_procedure_fields(raw_text: str) -> dict:
    """
    Trích xuất các trường TTHC từ nội dung text PDF.
    Các trường thường gặp trên dichvucong.gov.vn:
    - Mã thủ tục
    - Tên thủ tục
    - Lĩnh vực / Cấp thực hiện
    - Trình tự thực hiện
    - Thành phần hồ sơ
    - Thời hạn giải quyết
    - Phí, Lệ phí
    - Cơ quan thực hiện
    - Căn cứ pháp lý
    """
    result = {
        'procedure_code': '',
        'name': '',
        'category': 'Khác',
        'level': '',
        'steps': '',
        'required_documents': '',
        'processing_time': '',
        'fee': '',
        'submission_place': '',
        'legal_basis': '',
    }

    # --- Mã thủ tục ---
    code_match = re.search(
        r'(?:Mã\s*thủ\s*tục|Mã\s*TTHC)[:\s]*([A-Z0-9._-]+)',
        raw_text, re.IGNORECASE
    )
    if code_match:
        result['procedure_code'] = code_match.group(1).strip()

    # --- Tên thủ tục ---
    name_match = re.search(
        r'(?:Tên\s*thủ\s*tục\s*(?:hành\s*chính)?)[:\s]*(.+?)(?:\n|Lĩnh\s*vực)',
        raw_text, re.IGNORECASE | re.DOTALL
    )
    if name_match:
        result['name'] = name_match.group(1).strip()

    # --- Lĩnh vực ---
    cat_match = re.search(
        r'Lĩnh\s*vực[:\s]*(.+?)(?:\n|Cấp)',
        raw_text, re.IGNORECASE
    )
    if cat_match:
        cat_raw = cat_match.group(1).strip().lower()
        if 'hộ tịch' in cat_raw or 'tư pháp' in cat_raw:
            result['category'] = 'Hộ tịch'
        elif 'đất đai' in cat_raw or 'đất' in cat_raw:
            result['category'] = 'Đất đai'
        elif 'lao động' in cat_raw or 'việc làm' in cat_raw:
            result['category'] = 'Lao động'
        elif 'bảo hiểm' in cat_raw:
            result['category'] = 'Bảo hiểm'

    # --- Cấp thực hiện ---
    level_match = re.search(
        r'Cấp\s*thực\s*hiện[:\s]*(.+?)(?:\n)',
        raw_text, re.IGNORECASE
    )
    if level_match:
        result['level'] = level_match.group(1).strip()

    # --- Helper: extract section between two headers ---
    def extract_section(start_header: str, end_headers: list[str]) -> str:
        end_pattern = '|'.join(re.escape(h) for h in end_headers)
        pattern = rf'{start_header}[:\s]*(.*?)(?:{end_pattern}|$)'
        match = re.search(pattern, raw_text, re.IGNORECASE | re.DOTALL)
        if match:
            return match.group(1).strip()
        return ''

    # --- Trình tự thực hiện ---
    result['steps'] = extract_section(
        'Trình tự thực hiện',
        ['Cách thức thực hiện', 'Thành phần', 'Hồ sơ', 'Số lượng hồ sơ']
    )

    # --- Thành phần hồ sơ ---
    result['required_documents'] = extract_section(
        'Thành phần,? hồ sơ',
        ['Số lượng hồ sơ', 'Thời hạn', 'Thời gian', 'Phí', 'Lệ phí']
    )

    # --- Thời hạn giải quyết ---
    time_match = re.search(
        r'Thời\s*(?:hạn|gian)\s*giải\s*quyết[:\s]*(.+?)(?:\n\n|Phí|Lệ phí|Đối tượng)',
        raw_text, re.IGNORECASE | re.DOTALL
    )
    if time_match:
        result['processing_time'] = time_match.group(1).strip()[:500]

    # --- Phí, Lệ phí ---
    fee_match = re.search(
        r'(?:Phí|Lệ phí)[:\s]*(.+?)(?:\n\n|Căn cứ|Cơ quan|Kết quả)',
        raw_text, re.IGNORECASE | re.DOTALL
    )
    if fee_match:
        result['fee'] = fee_match.group(1).strip()[:500]

    # --- Cơ quan thực hiện ---
    org_match = re.search(
        r'Cơ\s*quan\s*thực\s*hiện[:\s]*(.+?)(?:\n\n|Căn cứ|Kết quả|Yêu cầu)',
        raw_text, re.IGNORECASE | re.DOTALL
    )
    if org_match:
        result['submission_place'] = org_match.group(1).strip()

    # --- Căn cứ pháp lý ---
    legal_match = re.search(
        r'Căn\s*cứ\s*pháp\s*lý[:\s]*(.+?)$',
        raw_text, re.IGNORECASE | re.DOTALL
    )
    if legal_match:
        result['legal_basis'] = legal_match.group(1).strip()

    return result


def generate_procedure_code(filename: str, index: int) -> str:
    """Tạo mã thủ tục tạm nếu không parse được từ PDF."""
    return f'TTHC-AUTO-{index:03d}'


class Command(BaseCommand):
    help = 'Import thủ tục hành chính từ PDF trong data/raw/procedures/'

    def add_arguments(self, parser):
        parser.add_argument(
            '--file', type=str, default=None,
            help='Chỉ import 1 file PDF cụ thể'
        )
        parser.add_argument(
            '--force', action='store_true',
            help='Ghi đè nếu thủ tục đã tồn tại'
        )

    def handle(self, *args, **options):
        if PdfReader is None:
            self.stderr.write(self.style.ERROR(
                'Cần cài pypdf: pip install pypdf'
            ))
            return

        proc_dir = os.path.join(settings.BASE_DIR, 'data', 'raw', 'procedures')
        if not os.path.exists(proc_dir):
            self.stderr.write(self.style.ERROR(f'Thư mục không tồn tại: {proc_dir}'))
            return

        # Lọc file
        if options['file']:
            pdf_files = [options['file']]
        else:
            pdf_files = sorted([
                f for f in os.listdir(proc_dir) if f.endswith('.pdf')
            ])

        created_count = 0
        updated_count = 0
        error_count = 0

        for idx, filename in enumerate(pdf_files, start=1):
            filepath = os.path.join(proc_dir, filename)
            if not os.path.exists(filepath):
                self.stderr.write(self.style.WARNING(f'Không tìm thấy: {filename}'))
                continue

            self.stdout.write(f'\n📄 Đang xử lý: {filename}')

            try:
                # 1. Đọc PDF
                raw_text = extract_pdf_text(filepath)
                raw_text = normalize_text(raw_text)

                if len(raw_text) < 50:
                    self.stderr.write(self.style.WARNING(
                        f'  ⚠️  PDF rỗng hoặc không đọc được text: {filename}'
                    ))
                    error_count += 1
                    continue

                # 2. Parse các trường
                fields = parse_procedure_fields(raw_text)

                # Tạo tên nếu parse không ra
                if not fields['name']:
                    # Dùng tên file làm tên thủ tục
                    clean_name = filename.replace('.pdf', '').replace('_', ' ')
                    clean_name = clean_name.replace('-', ' ').strip()
                    # Bỏ BOM prefix nếu có
                    clean_name = clean_name.lstrip('\ufeff').strip()
                    fields['name'] = f'Thủ tục {clean_name}'

                # Tạo mã nếu không có
                if not fields['procedure_code']:
                    fields['procedure_code'] = generate_procedure_code(filename, idx)

                # 3. Kiểm tra trùng
                existing = Procedure.objects.filter(
                    source_file=filename
                ).first()

                if existing and not options['force']:
                    self.stdout.write(f'  ⏭️  Đã có: {fields["name"]}')
                    continue

                # 4. Lưu DB
                proc, created = Procedure.objects.update_or_create(
                    source_file=filename,
                    defaults={
                        'name': fields['name'][:500],
                        'procedure_code': fields['procedure_code'],
                        'category': fields['category'],
                        'level': fields['level'],
                        'steps': fields['steps'],
                        'required_documents': fields['required_documents'],
                        'processing_time': fields['processing_time'],
                        'fee': fields['fee'],
                        'submission_place': fields['submission_place'],
                        'legal_basis': fields['legal_basis'],
                        'raw_text': raw_text,
                    }
                )

                if created:
                    created_count += 1
                    self.stdout.write(self.style.SUCCESS(
                        f'  ✅ Tạo mới: [{fields["category"]}] {fields["name"][:80]}'
                    ))
                else:
                    updated_count += 1
                    self.stdout.write(self.style.SUCCESS(
                        f'  🔄 Cập nhật: [{fields["category"]}] {fields["name"][:80]}'
                    ))

                # Hiển thị tóm tắt
                self.stdout.write(f'     Mã: {fields["procedure_code"]}')
                self.stdout.write(f'     Lĩnh vực: {fields["category"]}')
                if fields['processing_time']:
                    self.stdout.write(
                        f'     Thời hạn: {fields["processing_time"][:100]}'
                    )

            except Exception as e:
                self.stderr.write(self.style.ERROR(
                    f'  ❌ Lỗi xử lý {filename}: {e}'
                ))
                error_count += 1

        # Tổng kết
        self.stdout.write('')
        self.stdout.write(self.style.SUCCESS(
            f'📊 Kết quả: {created_count} tạo mới, '
            f'{updated_count} cập nhật, {error_count} lỗi'
        ))
        total = Procedure.objects.count()
        self.stdout.write(self.style.SUCCESS(
            f'📦 Tổng thủ tục trong DB: {total}'
        ))
