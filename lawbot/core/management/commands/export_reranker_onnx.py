from django.core.management.base import BaseCommand

from core.reranker_onnx import INT8_PATH, export_int8


class Command(BaseCommand):
    help = ('Xuất mô hình reranker bge-reranker-v2-m3 sang ONNX và lượng tử hóa int8 (chạy một lần; '
            'core/reranker.py tự dùng bản này khi đã có file). Cần khoảng 6-8 GB RAM lúc chạy.')

    def add_arguments(self, parser):
        parser.add_argument('--force', action='store_true', help='Xuất lại dù đã có file int8')
        parser.add_argument('--keep-fp32', action='store_true', help='Giữ lại bản ONNX fp32 trung gian (khoảng 2,3 GB)')
        parser.add_argument('--per-tensor', action='store_true',
                            help='Lượng tử hóa một thang cho cả ma trận (mặc định: theo từng kênh, sát bản gốc hơn)')

    def handle(self, *args, **opts):
        if INT8_PATH.exists() and not opts['force']:
            self.stdout.write(f'Đã có {INT8_PATH}. Dùng --force để xuất lại.')
            return
        export_int8(log=self.stdout.write, keep_fp32=opts['keep_fp32'], per_channel=not opts['per_tensor'])
