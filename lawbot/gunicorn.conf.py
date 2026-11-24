"""
Gunicorn configuration for LawBot AI backend.
Tối ưu hóa tài nguyên và hỗ trợ Model Warmup giảm độ trễ khởi động lạnh (cold start).
"""

import os
import sys
import time
import logging

bind = os.getenv("GUNICORN_BIND", "0.0.0.0:8000")
workers = int(os.getenv("GUNICORN_WORKERS", "1"))
threads = int(os.getenv("GUNICORN_THREADS", "4"))
timeout = int(os.getenv("GUNICORN_TIMEOUT", "300"))
preload_app = True

logger = logging.getLogger("gunicorn.error")


def post_worker_init(worker):
    """
    Hook chạy ngay sau khi Gunicorn worker process được khởi tạo.
    Thực hiện warm-up BGE-M3 (Embedding) và bge-reranker-v2-m3 (Reranker) bằng các chuỗi mẫu ngắn.
    Không gọi Google Gemini API trong warmup để không tiêu tốn quota.
    """
    logger.info("Bắt đầu khởi động nóng (warmup) mô hình AI trong Gunicorn Worker [pid=%s, age=%s]...", worker.pid, worker.age)
    total_start = time.time()

    # 1. Warm-up Embedding Model (BGE-M3)
    try:
        embed_start = time.time()
        from core.embedding import get_embedding
        _ = get_embedding("Khởi động mô hình LawBot AI")
        embed_duration = round((time.time() - embed_start) * 1000, 1)
        logger.info("[Warmup] Embedding BGE-M3 hoàn tất trong %s ms", embed_duration)
    except Exception as e:
        logger.warning("[Warmup] Cảnh báo: Không thể khởi động nóng mô hình Embedding: %s", e)

    # 2. Warm-up Cross-Encoder Reranker (bge-reranker-v2-m3)
    try:
        rerank_start = time.time()
        from core.reranker import rerank

        class DummyChunk:
            content = "Thủ tục hành chính và căn cứ pháp luật quy định tại Luật Đất đai."

        _ = rerank(
            question="Thủ tục đất đai",
            chunks=[DummyChunk()],
            top_n=1,
            max_candidates=1,
        )
        rerank_duration = round((time.time() - rerank_start) * 1000, 1)
        # Ghi rõ bản đang dùng: onnx-int8 (ONNX Runtime, khi đã có file) hoặc torch (PyTorch)
        from core.reranker import reranker_backend
        logger.info("[Warmup] Cross-Encoder Reranker (%s) hoàn tất trong %s ms", reranker_backend(), rerank_duration)
    except Exception as e:
        logger.warning("[Warmup] Cảnh báo: Không thể khởi động nóng mô hình Reranker: %s", e)

    total_duration = round((time.time() - total_start) * 1000, 1)
    logger.info("Worker [pid=%s] sẵn sàng phục vụ yêu cầu. Tổng thời gian warmup: %s ms", worker.pid, total_duration)

