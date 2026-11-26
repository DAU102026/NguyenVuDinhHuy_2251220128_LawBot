# =====================================================================
# Dockerfile cho LawBot AI Backend (Django 5.2 + PyTorch CPU + Gunicorn)
# Đáp ứng Mục 4.5 Đề cương đồ án tốt nghiệp
# =====================================================================
FROM python:3.11-slim

ENV PYTHONDONTWRITEBYTECODE=1 \
    PYTHONUNBUFFERED=1 \
    PYTHONIOENCODING=utf-8 \
    PYTHONUTF8=1 \
    HF_HOME=/root/.cache/huggingface

# Cài đặt các gói hệ thống tối thiểu
# tesseract-ocr + tesseract-ocr-vie: OCR văn bản PDF scan ảnh (mục 4.1.2, core/ocr.py)
RUN apt-get update && apt-get install -y --no-install-recommends \
    curl \
    build-essential \
    libpq-dev \
    tesseract-ocr \
    tesseract-ocr-vie \
    && rm -rf /var/lib/apt/lists/*

WORKDIR /app

# Cài đặt PyTorch CPU để tối ưu bộ nhớ RAM và kích thước container
RUN pip install --no-cache-dir --upgrade pip && \
    pip install --no-cache-dir torch --index-url https://download.pytorch.org/whl/cpu

# Cài đặt các dependencies
COPY requirements.txt /app/
RUN pip install --no-cache-dir -r requirements.txt

# Copy mã nguồn backend
COPY . /app/

# Gom CSS/JS của trang /admin vào staticfiles để WhiteNoise phục vụ khi DEBUG=False (máy chủ).
# Thiếu bước này trang Django Admin trên máy chủ mất hết giao diện (/static/... trả 404).
# Khóa chỉ dùng lúc build, không phải khóa thật; collectstatic không kết nối cơ sở dữ liệu.
RUN DJANGO_SECRET_KEY=collectstatic-build-only DEBUG=False python manage.py collectstatic --noinput

EXPOSE 8000

# Khởi chạy Gunicorn (1 worker, 4 threads, cờ --preload chia sẻ bộ nhớ BGE-M3 & Reranker)
CMD ["gunicorn", "config.wsgi:application", "--bind", "0.0.0.0:8000", "--workers=1", "--threads=4", "--preload", "--timeout=300"]
