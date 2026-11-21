"""
Đồng bộ thủ tục hành chính trong CSDL với Cổng Dịch vụ công quốc gia (FR-08, BR-03).

Hai bước, tách mạng khỏi CSDL (giống import_official_documents):
    python manage.py sync_dvc_procedures --fetch    # tải chi tiết từ dichvucong.gov.vn -> data/raw/procedures/dvc_sync.json
    python manage.py sync_dvc_procedures --dry-run  # xem trường nào sẽ đổi
    python manage.py sync_dvc_procedures            # ghi vào CSDL từ file JSON, cắt lại chunk + embedding

Xác định thủ tục trên Cổng (theo thứ tự):
1. MANUAL_MATCHES: 8 TTHC do seed_phase3 soạn sẵn với mã giả "TTHC-..." -> mã chính thức (đã đối chiếu tên tay).
2. source_url có ID thủ tục trên Cổng (TTHC cào trước đây).
3. Mã thủ tục dạng "1.000894" (TTHC nạp từ PDF) -> tìm theo mã, chỉ nhận kết quả trùng mã.
UNRESOLVED: thủ tục không có bản tương ứng trên Cổng, giữ nguyên và báo lại.

Thủ tục loại "riêng" (SPECIFIC) do UBND một tỉnh/thành công bố được giữ nguyên bản của tỉnh đó nhưng ghi
issuing_authority + is_local, để câu trả lời nói rõ phạm vi áp dụng. Lĩnh vực (category) giữ theo phân loại của hệ thống.
"""

import json
import os
import re
import sys
import time

from django.conf import settings
from django.core.management.base import BaseCommand, CommandError
from django.db import transaction

from core.models import LegalDocument, Procedure, ProcedureDocument, ProcedureStep
from core.procedure_content import parse_steps, steps_to_text

SNAPSHOT = os.path.join(settings.BASE_DIR, 'data', 'raw', 'procedures', 'dvc_sync.json')

# Mã giả do seed_phase3 tự đặt -> mã chính thức trên Cổng DVC (đối chiếu tên ngày 15/11/2026)
MANUAL_MATCHES = {
    'TTHC-LD-001': '1.014748',   # Hưởng trợ cấp thất nghiệp (Cấp tỉnh)
    'TTHC-LD-002': '1.014173',   # Hưởng bảo hiểm xã hội một lần
    'TTHC-LD-003': '1.014171',   # Hưởng lương hưu đối với người tham gia BHXH bắt buộc
    'TTHC-LD-004': '1.002759',   # Cấp lại, đổi, điều chỉnh thông tin trên sổ BHXH, thẻ BHYT
    'TTHC-LD-005': '1.014199',   # Cấp giấy phép lao động đối với người lao động nước ngoài
    'TTHC-HT-001': '1.004873',   # Thủ tục cấp Giấy xác nhận tình trạng hôn nhân
    'TTHC-HT-002': '1.000689',   # Thủ tục đăng ký khai sinh kết hợp đăng ký nhận cha, mẹ, con
    'TTHC-DD-001': '1.012789',   # Cung cấp thông tin, dữ liệu đất đai
    # "Gia hạn" đất nông nghiệp của cá nhân trực tiếp sản xuất không còn (điểm a khoản 1 Điều 172 Luật Đất đai 2024:
    # tiếp tục sử dụng mà không phải làm thủ tục gia hạn). Thủ tục thay thế là xác nhận tiếp tục sử dụng
    # (Điều 65 NĐ 102/2024); Cổng chỉ có bản của từng tỉnh -> dùng bản của Hà Nội, gắn nhãn địa phương.
    'TTHC-DD-002': '1.116436',   # (Hà Nội) Xác nhận tiếp tục sử dụng đất nông nghiệp
}
UNRESOLVED = {}
# Thủ tục soạn sẵn không phải TTHC trên Cổng DVC (cả cấp tỉnh) -> xóa khỏi CSDL, seed_phase3 không tạo lại
REMOVED = {
    'TTHC-LD-006': 'Hòa giải tranh chấp lao động cá nhân qua hòa giải viên không phải TTHC công bố trên Cổng DVC '
                   '(không có cả bản cấp tỉnh); nội dung soạn sẵn còn ghi cơ quan "cấp huyện" không còn tồn tại.',
}
_CODE = re.compile(r'^\d\.\d{6}$')
_DOC_NUMBER = re.compile(r'(\d+(?:\.\d+)?/\d{4}/[A-ZĐ][A-ZĐ0-9\-]*)')
FIELD_LIMITS = {'name': 500, 'level': 200, 'issuing_authority': 255}
_STEP_MARK = re.compile(r'(?m)^\s*-?\s*Bước\s+(\d+)\s*[:.)\-–]?\s*')


def _fit(value: str, limit: int) -> str:
    value = (value or '').strip()
    if len(value) <= limit:
        return value
    return value[:limit - 1].rsplit(' ', 1)[0] + '…'


def split_steps(steps_list: list) -> list:
    """
    Cổng DVC hay để cả quy trình "Bước 1: ... Bước 2: ..." trong một ô. Tách thành từng bước và bỏ tiền tố
    "Bước N:" để không hiện "Bước 1: Bước 1:".
    """
    out = []
    for s in steps_list or []:
        text = s.get('description') or s.get('title') or ''
        marks = list(_STEP_MARK.finditer(text))
        if len(marks) >= 2:
            head = text[:marks[0].start()].strip()
            if head:
                out.append({'title': '', 'description': head})
            for i, m in enumerate(marks):
                body = text[m.end(): marks[i + 1].start() if i + 1 < len(marks) else len(text)].strip()
                if body:
                    out.append({'title': '', 'description': body})
        else:
            body = _STEP_MARK.sub('', text, count=1).strip() if marks and marks[0].start() == 0 else text.strip()
            title = (s.get('title') or '').strip().rstrip(':.')
            title = '' if _STEP_MARK.fullmatch(title + ':') or title == body else title
            out.append({'title': title, 'description': body})
    return [s for s in out if s['description']]


def clean_name(name: str) -> str:
    """"HƯỞNG BẢO HIỂM XÃ HỘI MỘT LẦN." -> "Hưởng bảo hiểm xã hội một lần"."""
    name = ' '.join((name or '').split()).rstrip('. ')
    letters = [c for c in name if c.isalpha()]
    if letters and all(c.isupper() for c in letters):
        name = name[:1] + name[1:].lower()
    return name[:1].upper() + name[1:]


def doc_numbers(codes) -> list:
    """Số hiệu văn bản trong căn cứ pháp lý ("Nghị định số 151/2025/NĐ-CP" -> "151/2025/NĐ-CP")."""
    out = []
    for code in codes:
        for m in _DOC_NUMBER.findall((code or '').replace(' ', '').replace('ND-CP', 'NĐ-CP')):
            if m not in out:
                out.append(m)
    return out


def resolve_level(d: dict) -> tuple[str, str]:
    """
    Cấp thực hiện thực tế và ghi chú khi khác Cổng DVC.
    Thủ tục do UBND tỉnh công bố có khi bị Cổng ghi "Cấp Tỉnh" (cấp ban hành quyết định công bố) dù hồ sơ
    nộp và giải quyết ở cấp xã (vd. 1.116609: thẩm quyền Chủ tịch UBND cấp xã, nộp tại Trung tâm PVHCC cấp xã).
    Khi cơ quan thực hiện và nơi tiếp nhận chỉ nhắc cấp xã thì lấy "Cấp Xã" để nhãn, bộ lọc và nơi nộp khớp nhau.
    """
    level = (d.get('level') or '').strip()
    agency = (d.get('agency') or '').lower()
    receiving = (d.get('receiving_address') or '').lower()
    at_commune = 'cấp xã' in agency and 'cấp xã' in receiving
    mentions_province = any(w in agency + ' ' + receiving for w in ('cấp tỉnh', 'sở ', 'văn phòng đăng ký đất đai'))
    if level == 'Cấp Tỉnh' and at_commune and not mentions_province:
        return 'Cấp Xã', ('Cấp thực hiện: Cổng DVC ghi "Cấp tỉnh" theo cấp ban hành quyết định công bố; '
                          'hồ sơ nộp và giải quyết tại cấp xã nên hệ thống ghi "Cấp xã".')
    return level, ''


def build_fields(d: dict) -> dict:
    """Chi tiết từ crawler -> giá trị các trường của Procedure."""
    level, level_note = resolve_level(d)
    description = []
    if d.get('subjects'):
        description.append('Đối tượng thực hiện: ' + '; '.join(d['subjects']))
    if d.get('results'):
        description.append('Kết quả thực hiện: ' + '; '.join(d['results']))
    if d.get('requirements'):
        description.append('Yêu cầu, điều kiện:\n' + d['requirements'])
    if d.get('is_local') and d.get('promulgated_by'):
        description.append(f"Phạm vi: thủ tục do {d['promulgated_by']} công bố, áp dụng tại địa phương này; "
                           'tỉnh/thành khác có thể quy định thời hạn, lệ phí, nơi nộp khác.')
    if level_note:
        description.append(level_note)
    place = d.get('agency') or ''
    if d.get('receiving_address'):
        place = (place + '\n' if place else '') + 'Nơi tiếp nhận hồ sơ: ' + d['receiving_address']
    steps = parse_steps(split_steps(d.get('steps_list'))) if d.get('steps_list') else []
    fields = {
        'name': _fit(clean_name(d['name']), FIELD_LIMITS['name']),
        'procedure_code': d['procedure_code'],
        'level': _fit(level, FIELD_LIMITS['level']),
        'description': '\n'.join(description),
        'required_docs': d.get('required_docs') or [],
        'required_documents': d.get('required_documents') or '',
        'submission_place': place,
        'fee': (d.get('fee') or '').strip(),
        'processing_time': (d.get('time_limit') or '').strip(),
        'steps': steps_to_text(steps) if steps else (d.get('steps') or ''),
        'legal_basis': d.get('legal_basis') or '',
        'source_url': d.get('public_url') or '',
        'issuing_authority': _fit(d.get('promulgated_by') or '', FIELD_LIMITS['issuing_authority']),
        'is_local': bool(d.get('is_local')),
    }
    fields['raw_text'] = '\n\n'.join(x for x in (
        fields['name'], fields['description'],
        'Trình tự thực hiện:\n' + fields['steps'] if fields['steps'] else '',
        'Thành phần hồ sơ:\n' + fields['required_documents'] if fields['required_documents'] else '',
        'Thời hạn giải quyết: ' + (d.get('time_limit') or '') if d.get('time_limit') else '',
        'Phí, lệ phí: ' + (d.get('fee') or '') if d.get('fee') else '',
        'Cơ quan thực hiện: ' + place if place else '',
        'Căn cứ pháp lý:\n' + fields['legal_basis'] if fields['legal_basis'] else '',
    ) if x)
    return fields, steps


class Command(BaseCommand):
    help = 'Đồng bộ TTHC với Cổng Dịch vụ công quốc gia (--fetch để tải mới, mặc định ghi từ file JSON).'

    def add_arguments(self, parser):
        parser.add_argument('--fetch', action='store_true', help='Tải chi tiết từ dichvucong.gov.vn và lưu file JSON')
        parser.add_argument('--file', default=SNAPSHOT)
        parser.add_argument('--dry-run', action='store_true')
        parser.add_argument('--no-embed', action='store_true', help='Không cắt lại chunk (dùng khi kiểm thử)')

    def handle(self, *args, **opts):
        if opts['fetch']:
            self.fetch(opts['file'])
            return
        self.apply(opts['file'], dry_run=opts['dry_run'], embed=not opts['no_embed'])

    # ------------------------------------------------------------------ tải từ Cổng
    def fetch(self, path):
        sys.path.insert(0, os.path.join(settings.BASE_DIR, 'data'))
        from crawler_dvc import DichVuCongCrawler
        crawler = DichVuCongCrawler()
        records, problems = [], []
        for proc in Procedure.objects.order_by('id'):
            code = proc.procedure_code
            if code in REMOVED:
                continue
            if code in UNRESOLVED:
                problems.append(f'{code}: bỏ qua — {UNRESOLVED[code]}')
                continue
            target = MANUAL_MATCHES.get(code) or (code if _CODE.match(code) else '')
            fid, method = '', ''
            m = re.search(r'dichvucong\.gov\.vn/thu-tuc-hanh-chinh/([0-9a-f\-]{36})', proc.source_url or '')
            if m and code not in MANUAL_MATCHES:
                fid, method = m.group(1), 'source_url'
            elif target:
                hits = [i for i in crawler.search_procedures(target, limit=10) if i.get('code') == target]
                time.sleep(1)
                if hits:
                    fid, method = hits[0]['id'], 'manual' if code in MANUAL_MATCHES else 'code'
            if not fid:
                problems.append(f'{code}: không tìm thấy trên Cổng DVC ({proc.name[:60]})')
                continue
            detail = crawler.get_procedure_detail(fid)
            time.sleep(1)
            if not detail or not detail.get('name'):
                problems.append(f'{code}: không tải được chi tiết {fid}')
                continue
            if target and detail['procedure_code'] != target:
                problems.append(f"{code}: Cổng trả mã {detail['procedure_code']} khác mã mong đợi {target}, bỏ qua")
                continue
            records.append({'match_key': code, 'match': method, 'detail': detail})
            self.stdout.write(f"[{method:<10}] {code:<12} -> {detail['procedure_code']:<10} {detail['name'][:70]}")
        with open(path, 'w', encoding='utf-8', newline='\n') as f:
            json.dump(records, f, ensure_ascii=False, indent=1)
        self.stdout.write(self.style.SUCCESS(f'Đã lưu {len(records)} thủ tục vào {path}'))
        for p in problems:
            self.stdout.write(self.style.WARNING('  ! ' + p))

    # ------------------------------------------------------------------ ghi vào CSDL
    def apply(self, path, dry_run=False, embed=True):
        if not os.path.exists(path):
            raise CommandError(f'Không thấy {path}. Chạy với --fetch trước.')
        from core.indexing import rebuild_procedure_chunks
        records = json.load(open(path, encoding='utf-8'))
        docs_by_number = {d.document_number: d for d in LegalDocument.objects.all()}
        stats = {'updated': 0, 'skipped': 0, 'chunks': 0}
        for rec in records:
            d = rec['detail']
            new_code = d['procedure_code']
            proc = Procedure.objects.filter(procedure_code__in=[rec['match_key'], new_code]).order_by('id').first()
            if not proc:
                self.stdout.write(self.style.WARNING(f"  ! {rec['match_key']}: không còn trong CSDL, bỏ qua"))
                stats['skipped'] += 1
                continue
            if Procedure.objects.filter(procedure_code=new_code).exclude(pk=proc.pk).exists():
                self.stdout.write(self.style.WARNING(f"  ! {rec['match_key']}: mã {new_code} đã thuộc thủ tục khác, bỏ qua"))
                stats['skipped'] += 1
                continue
            fields, steps = build_fields(d)
            changed = [k for k, v in fields.items() if getattr(proc, k) != v]
            links = [docs_by_number[n] for n in doc_numbers(d.get('legal_basis_codes') or []) if n in docs_by_number]
            self.stdout.write(f"[{rec['match_key']:<12}->{new_code:<10}] {fields['name'][:55]:<55} | đổi: {', '.join(changed) or '-'}"
                              f" | căn cứ có trong CSDL: {len(links)}")
            if dry_run:
                continue
            with transaction.atomic():
                for k, v in fields.items():
                    setattr(proc, k, v)
                proc.save()
                if steps:
                    ProcedureStep.objects.filter(procedure=proc).delete()
                    ProcedureStep.objects.bulk_create([
                        ProcedureStep(procedure=proc, step_order=i, title=s['title'], description=s['description'],
                                      note=s['note']) for i, s in enumerate(steps, 1)])
                ProcedureDocument.objects.filter(procedure=proc, note__startswith='Căn cứ pháp lý theo Cổng DVC').delete()
                existing = set(ProcedureDocument.objects.filter(procedure=proc).values_list('document_id', flat=True))
                ProcedureDocument.objects.bulk_create([
                    ProcedureDocument(procedure=proc, document=doc, note='Căn cứ pháp lý theo Cổng DVC')
                    for doc in links if doc.id not in existing])
            if embed:
                stats['chunks'] += rebuild_procedure_chunks(proc)
            stats['updated'] += 1
        for code, why in REMOVED.items():
            proc = Procedure.objects.filter(procedure_code=code).first()
            if proc:
                self.stdout.write(self.style.WARNING(f'  - {"Sẽ xóa" if dry_run else "Đã xóa"} {code} {proc.name[:60]}: {why}'))
                if not dry_run:
                    proc.delete()          # bước, liên kết căn cứ, chunk xóa theo (CASCADE); Citation giữ lại (SET_NULL)
        self.stdout.write(self.style.SUCCESS(
            f"Cập nhật {stats['updated']} thủ tục, bỏ qua {stats['skipped']}, {stats['chunks']} chunk."))
        for code, why in UNRESOLVED.items():
            if Procedure.objects.filter(procedure_code=code).exists():
                self.stdout.write(self.style.WARNING(f'  ! {code} giữ nguyên: {why}'))
