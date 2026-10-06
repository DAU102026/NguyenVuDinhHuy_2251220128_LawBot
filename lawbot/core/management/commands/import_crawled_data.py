"""
Management command: nạp dữ liệu đã cào từ vbpl.vn và dichvucong.gov.vn vào database.

Cách dùng:
    python manage.py import_crawled_data
    python manage.py import_crawled_data --laws-only
    python manage.py import_crawled_data --procedures-only
"""

import os
import json
from datetime import datetime
from django.core.management.base import BaseCommand
from django.conf import settings
from core.models import LegalDocument, Procedure


class Command(BaseCommand):
    help = 'Nạp dữ liệu đã cào (JSON) từ data/raw/ vào database'

    def add_arguments(self, parser):
        parser.add_argument(
            '--laws-file', type=str,
            default=os.path.join(settings.BASE_DIR, 'data', 'raw', 'laws', 'crawled_laws.json'),
            help='Đường dẫn file JSON văn bản luật'
        )
        parser.add_argument(
            '--procedures-file', type=str,
            default=os.path.join(settings.BASE_DIR, 'data', 'raw', 'procedures', 'crawled_procedures.json'),
            help='Đường dẫn file JSON thủ tục hành chính'
        )
        parser.add_argument(
            '--laws-only', action='store_true',
            help='Chỉ nạp văn bản luật'
        )
        parser.add_argument(
            '--procedures-only', action='store_true',
            help='Chỉ nạp thủ tục hành chính'
        )

    def handle(self, *args, **options):
        laws_file = options['laws_file']
        procedures_file = options['procedures_file']
        laws_only = options['laws_only']
        procedures_only = options['procedures_only']

        self.stdout.write(self.style.MIGRATE_HEADING("=" * 60))
        self.stdout.write(self.style.MIGRATE_HEADING("📥 NẠP DỮ LIỆU ĐÃ CÀO VÀO CƠ SỞ DỮ LIỆU LAWBOT"))
        self.stdout.write(self.style.MIGRATE_HEADING("=" * 60))

        # 1. Nạp văn bản luật
        if not procedures_only:
            self._import_laws(laws_file)

        # 2. Nạp thủ tục hành chính
        if not laws_only:
            self._import_procedures(procedures_file)

        self.stdout.write(self.style.SUCCESS("\n🎉 HOÀN TẤT NẠP DỮ LIỆU!"))

    def _import_laws(self, filepath):
        self.stdout.write(f"\n--- Đang đọc văn bản luật từ: {filepath} ---")
        if not os.path.exists(filepath):
            self.stdout.write(self.style.WARNING(f"[!] Không tìm thấy file: {filepath}"))
            return

        with open(filepath, 'r', encoding='utf-8') as f:
            items = json.load(f)

        created_count = 0
        updated_count = 0

        for it in items:
            doc_num = it.get('document_number') or it.get('id')
            title = it.get('title') or doc_num
            doc_type = it.get('document_type') or 'Văn bản'
            status = it.get('status') or 'Còn hiệu lực'
            content = it.get('content') or ''
            source_url = it.get('source_url') or ''

            eff_date_str = it.get('effective_date') or it.get('issue_date')
            effective_date = None
            if eff_date_str:
                try:
                    effective_date = datetime.strptime(eff_date_str[:10], '%Y-%m-%d').date()
                except Exception:
                    pass

            doc, created = LegalDocument.objects.update_or_create(
                document_number=doc_num,
                defaults={
                    'title': title,
                    'document_type': doc_type,
                    'status': status,
                    'content': content,
                    'effective_date': effective_date,
                    'source_url': source_url,
                }
            )

            if created:
                created_count += 1
                self.stdout.write(self.style.SUCCESS(f"  [+] Tạo mới luật: [{doc_num}] {title[:60]}..."))
            else:
                updated_count += 1
                self.stdout.write(self.style.WARNING(f"  [*] Cập nhật luật: [{doc_num}] {title[:60]}..."))

        self.stdout.write(self.style.SUCCESS(f"✅ Luật: {created_count} tạo mới, {updated_count} cập nhật."))

    def _import_procedures(self, filepath):
        self.stdout.write(f"\n--- Đang đọc thủ tục hành chính từ: {filepath} ---")
        if not os.path.exists(filepath):
            self.stdout.write(self.style.WARNING(f"[!] Không tìm thấy file: {filepath}"))
            return

        with open(filepath, 'r', encoding='utf-8') as f:
            items = json.load(f)

        created_count = 0
        updated_count = 0

        for it in items:
            proc_code = it.get('procedure_code') or it.get('id')
            name = it.get('name') or proc_code
            category = it.get('category') or 'Khác'
            if category not in ['Hộ tịch', 'Đất đai', 'Lao động', 'Bảo hiểm', 'Khác']:
                # Chuẩn hóa về category gần nhất
                if 'hộ tịch' in category.lower():
                    category = 'Hộ tịch'
                elif 'đất' in category.lower():
                    category = 'Đất đai'
                elif 'lao động' in category.lower():
                    category = 'Lao động'
                elif 'bảo hiểm' in category.lower():
                    category = 'Bảo hiểm'
                else:
                    category = 'Khác'

            if category == 'Khác' and it.get('category_group'):
                cg = it.get('category_group')
                if cg == 'ho_tich':
                    category = 'Hộ tịch'
                elif cg == 'dat_dai':
                    category = 'Đất đai'
                elif cg == 'lao_dong':
                    category = 'Lao động'

            agency = (it.get('agency') or '')[:500]
            fee = (it.get('fee') or '')[:500]
            time_limit = (it.get('time_limit') or '')[:500]
            steps = it.get('steps') or ''
            req_docs = it.get('required_documents') or ''
            legal_basis = it.get('legal_basis') or ''
            source_url = it.get('public_url') or ''

            raw_text = f"TÊN THỦ TỤC: {name}\nLĨNH VỰC: {category}\nCƠ QUAN THỰC HIỆN: {agency}\nTHỜI HẠN GIẢI QUYẾT: {time_limit}\nLỆ PHÍ: {fee}\n\nTRÌNH TỰ THỰC HIỆN:\n{steps}\n\nTHÀNH PHẦN HỒ SƠ:\n{req_docs}\n\nCĂN CỨ PHÁP LÝ:\n{legal_basis}"

            proc, created = Procedure.objects.update_or_create(
                procedure_code=proc_code,
                defaults={
                    'name': name[:500],
                    'category': category,
                    'submission_place': agency,
                    'fee': fee,
                    'processing_time': time_limit,
                    'steps': steps,
                    'required_documents': req_docs,
                    'legal_basis': legal_basis,
                    'raw_text': raw_text,
                    'source_url': source_url,
                }
            )

            if created:
                created_count += 1
                self.stdout.write(self.style.SUCCESS(f"  [+] Tạo mới TTHC: [{proc_code}] {name[:60]}..."))
            else:
                updated_count += 1
                self.stdout.write(self.style.WARNING(f"  [*] Cập nhật TTHC: [{proc_code}] {name[:60]}..."))

        self.stdout.write(self.style.SUCCESS(f"✅ Thủ tục: {created_count} tạo mới, {updated_count} cập nhật."))
