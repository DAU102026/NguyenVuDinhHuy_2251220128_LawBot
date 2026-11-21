"""
Nạp hoặc thay thế văn bản pháp luật bằng toàn văn chính thức tải từ vbpl.vn (FR-07, BR-03).

Dữ liệu: data/raw/laws/vbpl_bo_sung_2025.json (tải bằng data/crawler_vbpl.py), mỗi phần tử có dạng của
crawler: document_number, title, document_type, issue_date, effective_date, status, source_url, content;
có thể kèm "replaces": [số hiệu văn bản bị thay thế], "renames": [số hiệu bản ghi nạp nhầm cần thay bằng văn bản này]
và "amending": true (văn bản sửa đổi, bổ sung: nhãn hiệu lực sinh từ toàn văn, xem core/amendments.py).

- Chỉ nạp phần thân văn bản: bỏ từ dòng "PHỤ LỤC" đầu tiên trở đi (biểu mẫu chứa "Điều 1., Điều 2." của
  mẫu quyết định sẽ làm bộ cắt chunk tạo Điều giả).
- Văn bản đã có (cùng số hiệu) được thay nội dung; chunk cùng Điều/Khoản cập nhật tại chỗ (giữ ID, giữ trích dẫn).
- Văn bản trong "replaces" được đặt status = expired và replaced_by = văn bản mới.

Cách dùng:
    python manage.py import_official_documents            # nạp file mặc định
    python manage.py import_official_documents --dry-run  # chỉ xem sẽ làm gì
"""

import json
import os
import re
from datetime import date

from django.conf import settings
from django.core.management.base import BaseCommand, CommandError
from django.db import transaction
from django.utils import timezone

from core.indexing import rebuild_document_chunks
from core.models import LegalDocument

DEFAULT_FILE = os.path.join(settings.BASE_DIR, 'data', 'raw', 'laws', 'vbpl_bo_sung_2025.json')
STATUS_MAP = {
    'Còn hiệu lực': 'active',
    'Hết hiệu lực một phần': 'partially_expired',
    'Hết hiệu lực toàn bộ': 'expired',
}
_APPENDIX = re.compile(r'(?m)^\s*PHỤ LỤC\b')
_APPENDIX_ANY_CASE = re.compile(r'(?im)^\s*phụ lục\b[^\n]*')


def body_only(content: str, number: str = '') -> str:
    """
    Bỏ phần phụ lục. Dòng "PHỤ LỤC" viết hoa luôn là phụ lục; dòng "Phụ lục I" viết thường chỉ tính là phụ lục của
    chính văn bản khi ngay sau có "(Kèm theo Nghị định số <số hiệu văn bản này>" — tránh cắt nhầm câu trong thân
    văn bản như "Phụ lục III ban hành kèm theo Nghị định số 135/2020/NĐ-CP ...".
    """
    content = content or ''
    cuts = []
    m = _APPENDIX.search(content)
    if m:
        cuts.append(m.start())
    own = number.split('/')[0] + '/' + number.split('/')[1] if number.count('/') >= 2 else ''
    for m in _APPENDIX_ANY_CASE.finditer(content):
        if not own:
            break
        # Dòng tiêu đề phụ lục + 3 dòng sau; cụm "kèm theo" ĐẦU TIÊN phải dẫn tới chính số hiệu văn bản này
        window = ' '.join(content[m.start():].split('\n', 4)[:4]).lower()
        k = window.find('kèm theo')
        if k >= 0 and own in window[k:k + 60]:
            cuts.append(m.start())
            break
    return (content[:min(cuts)] if cuts else content).strip()


def parse_date(value):
    try:
        return date.fromisoformat(str(value)[:10]) if value else None
    except ValueError:
        return None


class Command(BaseCommand):
    help = 'Nạp/thay thế văn bản pháp luật bằng toàn văn chính thức từ vbpl.vn và cắt chunk + embedding.'

    def add_arguments(self, parser):
        parser.add_argument('--file', default=DEFAULT_FILE)
        parser.add_argument('--dry-run', action='store_true')

    def handle(self, *args, **opts):
        if not os.path.exists(opts['file']):
            raise CommandError(f"Không thấy file {opts['file']}")
        records = json.load(open(opts['file'], encoding='utf-8'))
        doc_types = {v for v, _ in LegalDocument.DOCUMENT_TYPE_CHOICES}

        for rec in records:
            number = rec['document_number'].strip()
            content = body_only(rec.get('content', ''), number)
            if rec.get('amending'):
                # Văn bản sửa đổi: Điều trích nguyên văn của văn bản bị sửa không được cắt thành Điều riêng
                from core.amendments import mark_quoted_headings
                content = mark_quoted_headings(content)
            status = STATUS_MAP.get(rec.get('status'), 'active')
            doc_type = rec.get('document_type') if rec.get('document_type') in doc_types else 'Nghị định'
            existing = LegalDocument.objects.filter(document_number=number).first()
            renamed_from = None
            if not existing:
                # "renames": bản ghi cũ nạp nhầm (sai văn bản / bản tiếng Anh) được dùng lại, giữ ID và liên kết
                for old_number in rec.get('renames', []):
                    existing = LegalDocument.objects.filter(document_number=old_number).first()
                    if existing:
                        renamed_from = old_number
                        break
            articles = len(re.findall(r'(?m)^Điều \d+[a-zđ]?\.', content))
            action = f'THAY BẢN GHI {renamed_from}' if renamed_from else ('THAY NỘI DUNG' if existing else 'THÊM MỚI')
            self.stdout.write(f"[{action}] {number} | {status} | {articles} Điều | {len(content)} ký tự | {rec.get('source_url')}")
            if opts['dry_run']:
                continue

            with transaction.atomic():
                doc = existing or LegalDocument(document_number=number)
                doc.document_number = number
                doc.title = rec.get('title') or doc.title
                doc.document_type = doc_type
                doc.content = content
                doc.status = status
                doc.issued_date = parse_date(rec.get('issue_date')) or doc.issued_date
                doc.effective_date = parse_date(rec.get('effective_date')) or doc.effective_date
                doc.source_url = rec.get('source_url') or doc.source_url
                doc.last_checked_at = timezone.now()
                doc.save()
                total = rebuild_document_chunks(doc)

                for old_number in rec.get('replaces', []):
                    n = LegalDocument.objects.filter(document_number=old_number).update(
                        status='expired', replaced_by=doc, last_checked_at=timezone.now(), updated_at=timezone.now())
                    self.stdout.write(f"    -> {old_number}: expired, replaced_by = {number} ({n} văn bản)")
            self.stdout.write(self.style.SUCCESS(f"    -> {total} chunk"))
