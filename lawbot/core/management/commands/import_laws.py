"""
Import toàn bộ văn bản luật từ thư mục data/raw/laws/ vào database.

Dùng: python manage.py import_laws
      python manage.py import_laws --file luat_ho_tich_2014.txt
"""

import os
from django.core.management.base import BaseCommand
from django.conf import settings
from core.models import LegalDocument


# Mapping: tên file → (số hiệu, tên văn bản, loại văn bản)
LAWS_METADATA = {
    'luat_ho_tich_2014.txt': {
        'number': '60/2014/QH13',
        'title': 'Luật Hộ tịch 2014',
        'type': 'Luật',
    },
    'luat_hon_nhan_va_gia_dinh_2014.txt': {
        'number': '52/2014/QH13',
        'title': 'Luật Hôn nhân và Gia đình 2014',
        'type': 'Luật',
    },
    'luat_dat_dai_2024.txt': {
        'number': '31/2024/QH15',
        'title': 'Luật Đất đai 2024',
        'type': 'Luật',
    },
    'luat_lao_dong_2019.txt': {
        'number': '45/2019/QH14',
        'title': 'Bộ luật Lao động 2019',
        'type': 'Luật',
    },
    'luat_bao_hiem_xa_hoi_2024.txt': {
        'number': '41/2024/QH15',
        'title': 'Luật Bảo hiểm xã hội 2024',
        'type': 'Luật',
    },
    'huong_dan_luat_ho_tich.txt': {
        'number': '123/2015/NĐ-CP',
        'title': 'Nghị định hướng dẫn Luật Hộ tịch',
        'type': 'Nghị định',
    },
    'nghi_dinh_87_2020_nd_cp.txt': {
        'number': '87/2020/NĐ-CP',
        'title': 'Nghị định về Cơ sở dữ liệu hộ tịch điện tử, đăng ký hộ tịch trực tuyến',
        'type': 'Nghị định',
    },
    'nghi_dinh_147_2024_nd-cp.txt': {
        'number': '147/2024/NĐ-CP',
        'title': 'Nghị định về quản lý, cung cấp, sử dụng dịch vụ Internet và thông tin trên mạng',
        'type': 'Nghị định',
    },
    # nghi_dinh_174_2026_nd-cp.txt KHÔNG nạp: nội dung file là Nghị định xử phạt vi phạm hành chính về bưu chính,
    # viễn thông (ngoài phạm vi), trước đây bị gán nhầm tiêu đề "hướng dẫn Luật Bảo hiểm xã hội".
    # Nghị định hướng dẫn Luật BHXH thật là 158/2025/NĐ-CP, nạp bằng import_official_documents.
    'le_phi_ho_tich.txt': {
        'number': '281/2016/TT-BTC',
        'title': 'Thông tư quy định lệ phí hộ tịch',
        'type': 'Thông tư',
    },
}


class Command(BaseCommand):
    help = 'Import văn bản luật từ data/raw/laws/ vào database'

    def add_arguments(self, parser):
        parser.add_argument(
            '--file', type=str, default=None,
            help='Chỉ import 1 file cụ thể (tên file, VD: luat_ho_tich_2014.txt)'
        )
        parser.add_argument(
            '--force', action='store_true',
            help='Ghi đè nếu văn bản đã tồn tại'
        )

    def handle(self, *args, **options):
        laws_dir = os.path.join(settings.BASE_DIR, 'data', 'raw', 'laws')

        if not os.path.exists(laws_dir):
            self.stderr.write(self.style.ERROR(f'Thư mục không tồn tại: {laws_dir}'))
            return

        # Lọc file cần import
        if options['file']:
            files_to_import = [options['file']]
        else:
            files_to_import = [f for f in os.listdir(laws_dir) if f.endswith('.txt')]

        created_count = 0
        updated_count = 0
        skipped_count = 0

        for filename in files_to_import:
            filepath = os.path.join(laws_dir, filename)
            if not os.path.exists(filepath):
                self.stderr.write(self.style.WARNING(f'Không tìm thấy: {filename}'))
                continue

            # Lấy metadata
            meta = LAWS_METADATA.get(filename)
            if not meta:
                self.stderr.write(self.style.WARNING(
                    f'Chưa có metadata cho: {filename} — bỏ qua. '
                    f'Hãy thêm vào LAWS_METADATA trong import_laws.py'
                ))
                skipped_count += 1
                continue

            # Kiểm tra đã tồn tại chưa
            existing = LegalDocument.objects.filter(
                document_number=meta['number']
            ).first()

            if existing and not options['force']:
                self.stdout.write(f'  ⏭️  Đã có: {meta["number"]} — {meta["title"]}')
                skipped_count += 1
                continue

            # Đọc nội dung file
            with open(filepath, 'r', encoding='utf-8') as f:
                content = f.read()

            # Lưu vào DB
            doc, created = LegalDocument.objects.update_or_create(
                document_number=meta['number'],
                defaults={
                    'title': meta['title'],
                    'document_type': meta['type'],
                    'content': content,
                    'status': 'Còn hiệu lực',
                }
            )

            if created:
                created_count += 1
                self.stdout.write(self.style.SUCCESS(
                    f'  ✅ Tạo mới: {doc.document_number} — {doc.title} '
                    f'({len(content):,} ký tự)'
                ))
            else:
                updated_count += 1
                self.stdout.write(self.style.SUCCESS(
                    f'  🔄 Cập nhật: {doc.document_number} — {doc.title} '
                    f'({len(content):,} ký tự)'
                ))

        # Tổng kết
        self.stdout.write('')
        self.stdout.write(self.style.SUCCESS(
            f'📊 Kết quả: {created_count} tạo mới, '
            f'{updated_count} cập nhật, {skipped_count} bỏ qua'
        ))
        total = LegalDocument.objects.count()
        self.stdout.write(self.style.SUCCESS(
            f'📦 Tổng văn bản trong DB: {total}'
        ))
