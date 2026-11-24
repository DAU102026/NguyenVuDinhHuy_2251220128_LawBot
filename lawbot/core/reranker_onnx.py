"""
Chạy Cross-Encoder bge-reranker-v2-m3 bằng ONNX Runtime với trọng số lượng tử hóa int8.

Bước xếp hạng lại chiếm khoảng 75% thời gian trả lời (PyTorch, CPU). ONNX Runtime + int8 dynamic quantization
giảm thời gian này nhiều lần mà không cần GPU. File mô hình tạo một lần bằng lệnh:
    python manage.py export_reranker_onnx
và lưu trong thư mục cache Hugging Face (volume hf_cache trong Docker) nên không mất khi deploy lại.

core/reranker.py tự dùng ONNX nếu đã có file (RERANKER_BACKEND=auto, mặc định), chưa có thì dùng PyTorch như cũ.
"""
import json
import logging
import os
import shutil
import subprocess
import sys
import time
from pathlib import Path
from typing import Callable, List, Optional

import numpy as np

logger = logging.getLogger(__name__)

MODEL_NAME = os.getenv('RERANKER_MODEL', 'BAAI/bge-reranker-v2-m3')
ONNX_DIR = Path(os.getenv('RERANKER_ONNX_DIR') or Path(os.getenv('HF_HOME', Path.home() / '.cache' / 'huggingface')) / 'lawbot-onnx')
INT8_PATH = ONNX_DIR / 'bge-reranker-v2-m3-int8.onnx'
META_PATH = ONNX_DIR / 'bge-reranker-v2-m3-int8.json'


class OnnxReranker:
    """Phiên ONNX Runtime + tokenizer gốc. session.run an toàn khi gọi từ nhiều luồng."""

    def __init__(self, path: Path = INT8_PATH, threads: Optional[int] = None):
        import onnxruntime as ort
        from transformers import AutoTokenizer

        opts = ort.SessionOptions()
        opts.graph_optimization_level = ort.GraphOptimizationLevel.ORT_ENABLE_ALL
        # Giống bản PyTorch: tối đa 4 luồng để không tranh CPU với Gunicorn và Postgres
        opts.intra_op_num_threads = threads or min(4, os.cpu_count() or 4)
        self.session = ort.InferenceSession(str(path), sess_options=opts, providers=['CPUExecutionProvider'])
        self.input_names = {i.name for i in self.session.get_inputs()}
        self.tokenizer = AutoTokenizer.from_pretrained(MODEL_NAME)

    def score(self, pairs: List[List[str]], max_length: int, batch_size: int) -> List[float]:
        """Logit thô cho từng cặp [câu hỏi, đoạn trích] (cùng thang với bản PyTorch)."""
        out: List[float] = []
        for i in range(0, len(pairs), batch_size):
            enc = self.tokenizer(pairs[i:i + batch_size], padding=True, truncation=True, max_length=max_length, return_tensors='np')
            feed = {k: v.astype(np.int64) for k, v in enc.items() if k in self.input_names}
            logits = self.session.run(['logits'], feed)[0]
            out.extend(np.asarray(logits, dtype=np.float32).reshape(-1).tolist())
        return out


def quantize_fp32(fp32_path: str, per_channel: bool = False) -> None:
    """Lượng tử hóa int8 bản ONNX fp32 (trọng số QInt8), ghi file tạm rồi đổi tên thành INT8_PATH.
    per_channel: mỗi kênh đầu ra của ma trận trọng số có thang riêng thay vì một thang cho cả ma trận (sát bản gốc hơn)."""
    from onnxruntime.quantization import QuantType, quantize_dynamic

    tmp_int8 = ONNX_DIR / 'bge-reranker-v2-m3-int8.onnx.tmp'
    quantize_dynamic(fp32_path, str(tmp_int8), weight_type=QuantType.QInt8, per_channel=per_channel)
    os.replace(tmp_int8, INT8_PATH)


def export_fp32(fp32_path: str) -> None:
    """Xuất mô hình PyTorch sang ONNX fp32. Mô hình khoảng 2,3 GB, vượt giới hạn 2 GB của một file protobuf,
    nên trọng số được lưu thành các file riêng (external data) cạnh model.onnx."""
    import torch
    from transformers import AutoModelForSequenceClassification, AutoTokenizer

    tokenizer = AutoTokenizer.from_pretrained(MODEL_NAME)
    model = AutoModelForSequenceClassification.from_pretrained(MODEL_NAME)
    model.eval()
    dummy = tokenizer([['câu hỏi mẫu', 'đoạn trích văn bản mẫu dài hơn một chút']] * 2, padding=True, return_tensors='pt')
    with torch.inference_mode():
        torch.onnx.export(
            model,
            (dummy['input_ids'], dummy['attention_mask']),
            fp32_path,
            input_names=['input_ids', 'attention_mask'],
            output_names=['logits'],
            dynamic_axes={'input_ids': {0: 'batch', 1: 'seq'}, 'attention_mask': {0: 'batch', 1: 'seq'}, 'logits': {0: 'batch'}},
            opset_version=17,
            dynamo=False,
        )


def _run_step(call: str, fp32_path: Path) -> None:
    """Chạy một bước trong tiến trình con: tiến trình xuất giữ 2-3 GB của PyTorch kể cả sau khi xóa model,
    còn bước lượng tử hóa cần khoảng 7 GB, nên chạy chung một tiến trình thì vượt 8 GB RAM (đã gặp OOM).
    Tiến trình con kết thúc là trả lại toàn bộ bộ nhớ trước khi sang bước sau.
    call: biểu thức gọi hàm trong module này, đường dẫn fp32 là sys.argv[1] (vd. 'export_fp32(sys.argv[1])')."""
    subprocess.run(
        [sys.executable, '-c', f'import sys; from core.reranker_onnx import *; {call}', str(fp32_path)],
        check=True,
        cwd=str(Path(__file__).resolve().parent.parent),
    )


def export_int8(log: Callable[[str], None] = logger.info, keep_fp32: bool = False, per_channel: bool = True) -> Path:
    """Xuất mô hình PyTorch sang ONNX rồi lượng tử hóa int8 (dynamic, trọng số QInt8), mỗi bước một tiến trình con.
    Bước lượng tử hóa cần khoảng 7 GB RAM: trên máy 8 GB phải dừng container web (đang giữ 2 mô hình) trong lúc chạy.
    Máy chủ nhỏ hơn thì tạo file ở máy khác rồi chép vào thư mục ONNX_DIR (file int8 khoảng 570 MB).

    Mặc định lượng tử hóa theo từng kênh: đo trên bộ 100 câu (24/11/2026), Recall@1/3/5 = 78,82/89,41/90,59%
    so với bản PyTorch 80,00/89,41/90,59%; theo cả ma trận (per-tensor) chỉ còn Recall@1 = 74,12%.

    Bản int8 nằm gọn trong một file; ghi vào file tạm rồi đổi tên, để tiến trình đang chạy không đọc phải file dở dang.
    """
    ONNX_DIR.mkdir(parents=True, exist_ok=True)
    tmp_dir = ONNX_DIR / 'fp32_tmp'
    shutil.rmtree(tmp_dir, ignore_errors=True)
    tmp_dir.mkdir()
    fp32_path = tmp_dir / 'model.onnx'

    t0 = time.time()
    log(f'Xuất {MODEL_NAME} sang ONNX fp32 (tiến trình riêng)...')
    _run_step('export_fp32(sys.argv[1])', fp32_path)
    log(f'Lượng tử hóa int8{" theo từng kênh" if per_channel else ""} (tiến trình riêng)...')
    _run_step(f'quantize_fp32(sys.argv[1], per_channel={per_channel})', fp32_path)
    if not keep_fp32:
        shutil.rmtree(tmp_dir, ignore_errors=True)

    META_PATH.write_text(json.dumps({
        'model': MODEL_NAME,
        'quantization': f'dynamic int8 (QInt8 weights{", per-channel" if per_channel else ""})',
        'size_mb': round(INT8_PATH.stat().st_size / 1e6, 1),
        'export_seconds': round(time.time() - t0, 1),
        'created_at': time.strftime('%Y-%m-%d %H:%M:%S'),
    }, ensure_ascii=False, indent=2), encoding='utf-8')
    log(f'Xong: {INT8_PATH} ({INT8_PATH.stat().st_size / 1e6:.0f} MB, {time.time() - t0:.0f} giây)')
    return INT8_PATH
