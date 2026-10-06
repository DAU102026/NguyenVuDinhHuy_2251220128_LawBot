"""
Embedding module: Chuyển đổi text thành vector số sử dụng mô hình BGE-M3.

Sử dụng trực tiếp Hugging Face transformers + PyTorch:
- Không phụ thuộc vào scikit-learn / C-extensions (tránh lỗi Windows Smart App Control / WDAC).
- Hỗ trợ tiếng Việt đa ngữ (multilingual).
- Output: vector 1024 chiều (chuẩn hóa L2 norm từ [CLS] token).
"""

import os
import torch
import logging
from typing import List, Tuple

logger = logging.getLogger(__name__)

# ============================================================
# Lazy-load model (chỉ tải khi cần, tránh tốn RAM lúc khởi động Django)
# ============================================================

_model = None
_tokenizer = None


def _get_model():
    """Lazy-load mô hình BGE-M3 qua Hugging Face transformers. Chỉ tải 1 lần duy nhất."""
    global _model, _tokenizer
    if _model is None:
        from transformers import AutoTokenizer, AutoModel
        model_name = os.getenv('EMBEDDING_MODEL', 'BAAI/bge-m3')
        logger.info(f'Đang tải mô hình embedding: {model_name}...')
        _tokenizer = AutoTokenizer.from_pretrained(model_name)
        _model = AutoModel.from_pretrained(model_name)
        _model.eval()
        logger.info('Tải xong mô hình embedding BGE-M3 (dimensions=1024)!')
    return _model, _tokenizer


def get_embedding(text: str) -> List[float]:
    """
    Sinh embedding vector cho 1 đoạn text.

    Args:
        text: Chuỗi text tiếng Việt

    Returns:
        List[float] — vector 1024 chiều, đã chuẩn hóa (L2 normalize)
    """
    model, tokenizer = _get_model()
    inputs = tokenizer(
        text,
        padding=True,
        truncation=True,
        max_length=8192,
        return_tensors='pt'
    )
    with torch.no_grad():
        outputs = model(**inputs)
        # BGE-M3 dense embedding là vector [CLS] token (vị trí 0)
        dense = outputs.last_hidden_state[:, 0]
        normalized = torch.nn.functional.normalize(dense, p=2, dim=1)
    return normalized[0].cpu().tolist()


def get_embeddings_batch(texts: List[str], batch_size: int = 32) -> List[List[float]]:
    """
    Sinh embedding vector cho nhiều đoạn text cùng lúc (nhanh hơn gọi từng cái).

    Args:
        texts: Danh sách các chuỗi text
        batch_size: Số text xử lý mỗi batch (tùy RAM)

    Returns:
        List[List[float]] — danh sách vector 1024 chiều
    """
    model, tokenizer = _get_model()
    all_embeddings = []
    for i in range(0, len(texts), batch_size):
        batch = texts[i:i + batch_size]
        inputs = tokenizer(
            batch,
            padding=True,
            truncation=True,
            max_length=8192,
            return_tensors='pt'
        )
        with torch.no_grad():
            outputs = model(**inputs)
            dense = outputs.last_hidden_state[:, 0]
            normalized = torch.nn.functional.normalize(dense, p=2, dim=1)
            all_embeddings.extend(normalized.cpu().tolist())
    return all_embeddings


def get_embedding_dimension() -> int:
    """Trả về số chiều vector (mặc định BGE-M3 = 1024)."""
    return 1024
