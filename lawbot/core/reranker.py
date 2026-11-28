"""
Reranker module: Tái xếp hạng (re-ranking) các chunks bằng mô hình Cross-Encoder.

Tối ưu hóa hiệu năng cao cho CPU / GPU:
1. Batch Inference (batch_size=8) với torch.inference_mode() thay vì nạp cả khối 35-40 items.
2. Dynamic Truncation (max_length=256) giúp giảm độ phức tạp Attention O(L^2) gấp 4 lần.
3. Hard Cap ngưỡng ứng viên (tối đa 15-20 chunks) tránh bùng nổ thời gian khi truy vấn phức tạp.
4. Chạy được dưới Windows Smart App Control (dùng pure transformers, không phụ thuộc sklearn).
"""

import os
import math
import torch
import logging
import threading
from typing import List, Tuple, Any

logger = logging.getLogger(__name__)

# Ngưỡng trần ứng viên an toàn: Mặc định 40 (giảm nguy cơ bỏ sót chunk sâu ở rank #24)
MAX_RERANK_CANDIDATES = 40
DEFAULT_RERANK_BATCH_SIZE = 8
DEFAULT_MAX_LENGTH = 256

# ============================================================
# Lazy-load model (chỉ tải khi cần)
# ============================================================

_reranker_model = None
_reranker_tokenizer = None

# Mỗi lúc chỉ một câu được nạp mô hình và chấm điểm: nhiều luồng Gunicorn chấm cùng lúc làm tăng đỉnh RAM và tranh CPU,
# mà tổng thời gian không ngắn hơn. Đo 26/11/2026, 4 câu cùng lúc: không khóa thì câu nào cũng chờ khoảng 70 giây, VmHWM 4,21 GB;
# có khóa thì lần lượt 17, 35, 52, 69 giây, VmHWM 4,03 GB (hỏi lần lượt từng câu: 3,76 GB)
_rerank_lock = threading.Lock()

# Hàng chờ cho luồng trả lời dạng stream (góp ý lần 23 mục 3): câu phải chờ lượt thì giao diện hiện "đang chờ lượt"
# thay vì đứng yên ở bước xếp hạng lại. _in_line đếm số câu đang chấm điểm hoặc đang chờ qua wait_for_turn().
# _turn.held: luồng này đã giữ _rerank_lock từ wait_for_turn(), rerank() gọi sau đó trong cùng luồng dùng luôn lượt này.
_in_line = 0
_in_line_guard = threading.Lock()
_turn = threading.local()


def wait_for_turn(poll_seconds: float = 1.0):
    """Generator: chờ tới lượt chấm điểm. Còn phải chờ thì yield số câu khác đang chấm hoặc đang chờ (mỗi khi số này
    đổi); vòng lặp của người gọi kết thúc là luồng này đã giữ lượt. Người gọi phải gọi release_turn() trong finally."""
    global _in_line
    with _in_line_guard:
        _in_line += 1
    _turn.counted = True
    if _rerank_lock.acquire(blocking=False):
        _turn.held = True
        return
    last = None
    while True:
        with _in_line_guard:
            others = _in_line - 1
        if others != last:
            last = others
            yield others
        if _rerank_lock.acquire(timeout=poll_seconds):
            _turn.held = True
            return


def release_turn() -> None:
    """Trả lượt đã lấy bằng wait_for_turn(). Gọi nhiều lần hoặc khi chưa lấy lượt cũng không sao."""
    global _in_line
    if getattr(_turn, 'held', False):
        _turn.held = False
        _rerank_lock.release()
    if getattr(_turn, 'counted', False):
        _turn.counted = False
        with _in_line_guard:
            _in_line -= 1


def _get_reranker():
    """Lazy-load mô hình Cross-Encoder qua transformers. Chỉ tải 1 lần duy nhất."""
    global _reranker_model, _reranker_tokenizer
    if _reranker_model is None:
        from transformers import AutoTokenizer, AutoModelForSequenceClassification
        model_name = os.getenv('RERANKER_MODEL', 'BAAI/bge-reranker-v2-m3')
        logger.info(f'Đang tải mô hình reranker: {model_name}...')
        _reranker_tokenizer = AutoTokenizer.from_pretrained(model_name)
        _reranker_model = AutoModelForSequenceClassification.from_pretrained(model_name)
        _reranker_model.eval()

        # Tối ưu hóa số luồng CPU để tránh nghẽn thread pool trên Windows
        cpu_cores = os.cpu_count() or 4
        optimal_threads = min(4, cpu_cores)
        torch.set_num_threads(optimal_threads)

        logger.info(f'Tải xong mô hình reranker BGE-Reranker-v2-m3 (threads={optimal_threads})!')
    return _reranker_model, _reranker_tokenizer


# ============================================================
# Bản ONNX Runtime int8 (core/reranker_onnx.py): nhanh hơn nhiều trên CPU
# ============================================================
# RERANKER_BACKEND: auto (mặc định: dùng ONNX int8 nếu đã có file, không thì PyTorch) | onnx | torch
RERANKER_BACKEND = os.getenv('RERANKER_BACKEND', 'auto').strip().lower()
_onnx_scorer = None
_onnx_checked = False


def _get_onnx_scorer():
    """Nạp phiên ONNX một lần. Không có file / thiếu onnxruntime / lỗi nạp: trả None để dùng PyTorch."""
    global _onnx_scorer, _onnx_checked
    if _onnx_checked:
        return _onnx_scorer
    _onnx_checked = True
    if RERANKER_BACKEND == 'torch':
        return None
    try:
        from core.reranker_onnx import INT8_PATH, OnnxReranker
        if not INT8_PATH.exists():
            logger.info('Chưa có reranker ONNX int8 (%s), dùng PyTorch. Tạo bằng: python manage.py export_reranker_onnx', INT8_PATH)
            return None
        _onnx_scorer = OnnxReranker(INT8_PATH)
        logger.info('Dùng reranker ONNX Runtime int8: %s', INT8_PATH)
    except Exception as e:
        logger.warning('Không nạp được reranker ONNX, dùng PyTorch: %s', e)
        _onnx_scorer = None
    return _onnx_scorer


def reranker_backend() -> str:
    """'onnx-int8' hoặc 'torch': bản đang được dùng (cho log, health, benchmark)."""
    return 'onnx-int8' if _get_onnx_scorer() is not None else 'torch'


def _sigmoid(x: float) -> float:
    """Chuyển đổi logit điểm số thành xác suất từ 0.0 đến 1.0."""
    try:
        return 1.0 / (1.0 + math.exp(-float(x)))
    except OverflowError:
        return 0.0 if x < 0 else 1.0


def _score_pairs(pairs: list, batch_size: int, max_length: int) -> List[float]:
    """Nạp mô hình nếu chưa có rồi chấm điểm. Chỉ gọi khi đang giữ _rerank_lock."""
    # a. ONNX Runtime int8 nếu đã có file (cùng thang logit, cùng sigmoid và ngưỡng phía sau)
    onnx_scorer = _get_onnx_scorer()
    if onnx_scorer is not None:
        return onnx_scorer.score(pairs, max_length=max_length, batch_size=batch_size)

    model, tokenizer = _get_reranker()

    # b. Batch Inference với torch.inference_mode()
    all_raw_scores = []
    with torch.inference_mode():
        for i in range(0, len(pairs), batch_size):
            batch_pairs = pairs[i:i + batch_size]
            inputs = tokenizer(
                batch_pairs,
                padding=True,
                truncation=True,
                max_length=max_length,
                return_tensors='pt'
            )
            outputs = model(**inputs)
            batch_scores = outputs.logits.view(-1).float().cpu().numpy()
            if batch_scores.ndim == 0:
                all_raw_scores.append(float(batch_scores))
            else:
                all_raw_scores.extend(batch_scores.tolist())

    return all_raw_scores


def rerank(
    question: str,
    chunks: list,
    top_n: int = 5,
    use_sigmoid: bool = True,
    max_candidates: int = MAX_RERANK_CANDIDATES,
    batch_size: int = DEFAULT_RERANK_BATCH_SIZE,
    max_length: int = DEFAULT_MAX_LENGTH,
) -> List[Tuple[Any, float]]:
    """
    Chấm điểm lại và xếp hạng danh sách chunks ứng viên bằng Cross-Encoder theo cơ chế Batching tối ưu.

    Args:
        question: Câu hỏi từ người dùng
        chunks: Danh sách DocumentChunk (hoặc danh sách tuple (chunk, score))
        top_n: Số lượng chunks lấy sau khi xếp hạng lại (mặc định: 5)
        use_sigmoid: Chuyển điểm raw logit về thang [0, 1]
        max_candidates: Giới hạn trần ứng viên tối đa đưa vào Reranker (chống bottleneck CPU)
        batch_size: Kích thước mini-batch inference (mặc định: 8)
        max_length: Chiều dài tối đa của cặp (Câu hỏi, Đoạn trích) (mặc định: 256)

    Returns:
        List[Tuple[DocumentChunk, float]] — danh sách (chunk, rerank_score)
        đã sắp xếp giảm dần theo độ liên quan.
    """
    if not chunks:
        return []

    # 1. Chuẩn hóa đầu vào (hỗ trợ cả list DocumentChunk lẫn list tuple (chunk, old_score))
    chunk_objs = []
    for item in chunks:
        if isinstance(item, (tuple, list)):
            chunk_objs.append(item[0])
        else:
            chunk_objs.append(item)

    # 2. Giới hạn trần ứng viên (chỉ cắt nếu vượt quá max_candidates, mặc định 40)
    if max_candidates is not None and len(chunk_objs) > max_candidates:
        logger.info(f"Giới hạn ứng viên Reranker: cắt từ {len(chunk_objs)} xuống {max_candidates} chunks")
        chunk_objs = chunk_objs[:max_candidates]

    # 3. Tạo các cặp [câu hỏi, nội dung đoạn trích]
    pairs = [[question, chunk.content] for chunk in chunk_objs]

    # 4. Chấm điểm (ONNX hoặc PyTorch), lần lượt từng câu. Đã giữ lượt từ wait_for_turn() thì không khóa lại
    if getattr(_turn, 'held', False):
        all_raw_scores = _score_pairs(pairs, batch_size, max_length)
    else:
        with _rerank_lock:
            all_raw_scores = _score_pairs(pairs, batch_size, max_length)

    return _finish(chunk_objs, all_raw_scores, use_sigmoid, top_n)


def _finish(chunk_objs: list, all_raw_scores: List[float], use_sigmoid: bool, top_n: int) -> List[Tuple[Any, float]]:
    # 5. Gán điểm và chuyển đổi Sigmoid
    results = []
    for chunk, raw_score in zip(chunk_objs, all_raw_scores):
        score = round(_sigmoid(raw_score), 4) if use_sigmoid else round(float(raw_score), 4)
        results.append((chunk, score))

    # 6. Sắp xếp giảm dần theo điểm reranker
    results.sort(key=lambda x: x[1], reverse=True)

    return results[:top_n]
