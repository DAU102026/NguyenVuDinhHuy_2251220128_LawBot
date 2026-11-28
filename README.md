# ⚖️ LawBot AI — Trợ Lý Tra Cứu Pháp Luật & Thủ Tục Hành Chính Công

> **Hệ thống Chatbot hỏi đáp văn bản quy phạm pháp luật và hướng dẫn thủ tục hành chính cho người dân, xây dựng trên kiến trúc RAG Hai Giai Đoạn (*Two-Stage RAG*) kết hợp `pgvector` HNSW, `BGE-M3` / `BGE-Reranker-v2-m3` và Google Gemini.**

---

## 1. Giới thiệu & Phạm vi Hệ thống

**LawBot AI** hỗ trợ người dân tra cứu quy định pháp luật Việt Nam và thủ tục hành chính công theo ngôn ngữ tự nhiên, kèm **trích dẫn Điều/Khoản cụ thể**, **cảnh báo hiệu lực** và **khung đọc toàn văn điều luật**.

- **3 lĩnh vực trọng điểm:** **Hộ tịch** (kèm một số điều khoản gắn thủ tục của Luật Hôn nhân & Gia đình, Luật Cư trú), **Đất đai** (kèm điều kiện sở hữu & cấp Giấy chứng nhận nhà ở), và **Lao động – BHXH**.
- **Quy mô kho dữ liệu:** **29** văn bản quy phạm pháp luật (gồm văn bản hợp nhất, văn bản mới và 3 văn bản sửa đổi, bổ sung `43/2024/QH15`, `07/2025/NĐ-CP`, `226/2025/NĐ-CP`), **50** thủ tục hành chính chuẩn hóa theo mô hình **chính quyền địa phương 2 cấp** (cấp tỉnh và cấp xã, bỏ cấp huyện từ 01/07/2025 theo NĐ `151/2025/NĐ-CP` và NĐ `120/2025/NĐ-CP`; 23 TTHC bản địa phương có gắn nhãn cơ quan ban hành) và **5.585 đoạn (*chunks*)** lập chỉ mục vector 1024 chiều.
- **Lưu ý phạm vi:** Hệ thống chỉ cung cấp thông tin tra cứu mang tính tham khảo, tự động từ chối các câu hỏi ngoài phạm vi hoặc tình huống tranh chấp phức tạp để tránh suy diễn sai lệch.

---

## 2. Điểm Nổi Bật & Kiến Trúc Kỹ Thuật

### Pipeline Hỏi Đáp Thông Minh
1. **Lớp tiền xử lý nhanh (`core/intent.py`, `core/query_prep.py`):**
   - **Nhận diện xã giao (`detect_smalltalk`):** Xử lý tức thì lời chào/cảm ơn (cả có dấu và không dấu) với **0 lượt gọi LLM**.
   - **Chuẩn hóa văn nói & viết tắt (`normalize_query`):** Mở rộng từ viết tắt phổ biến khi phát hiện văn nói; câu gõ không dấu được đánh dấu để Gemini khôi phục dấu tiếng Việt trước khi truy xuất; tự động viết lại câu hỏi theo ngữ cảnh **đa lượt (*multi-turn*)** từ lượt thứ 2 trở đi.
2. **Kiến trúc RAG Hai Giai Đoạn (*Two-Stage RAG*):**
   - **Tầng 1 — Truy xuất ngữ nghĩa (`core/embedding.py`, `core/retriever.py`):** Sinh vector `1024` chiều bằng `BAAI/bge-m3` và tìm Top-20 ứng viên qua chỉ mục HNSW của `pgvector` (`PostgreSQL 16`, dùng `hnsw.iterative_scan = strict_order` khi lọc theo lĩnh vực để không thiếu ứng viên), tự động loại bỏ văn bản hết hiệu lực và điều khoản đã bãi bỏ.
   - **Tầng 2 — Tái xếp hạng & Chốt chặn tin cậy (`core/reranker.py`, `core/reranker_onnx.py`):** Chấm điểm sâu bằng Cross-Encoder `BAAI/bge-reranker-v2-m3` qua khóa tuần tự (`_rerank_lock`) để kiểm soát RAM đa luồng; mặc định dùng **PyTorch FP32 batch 8** trong Docker Compose (có sẵn tùy chọn **ONNX Runtime INT8** qua `RERANKER_BACKEND=auto`). Áp dụng ngưỡng tin cậy `RAG_CONFIDENCE_THRESHOLD = 0.20` (`BR-02`), dưới ngưỡng hệ thống từ chối trả lời an toàn và lưu vào hàng đợi câu hỏi chưa trả lời.
3. **Phạm vi 5 luật liên quan & Kiểm soát hiệu lực 2 tầng (`core/law_scope.py`, `core/amendments.py`):**
   - Chỉ giữ các Điều gắn trực tiếp với thủ tục trong kho đối với 5 luật mở rộng (Luật Hôn nhân & Gia đình `52/2014/QH13`, Luật Cư trú `68/2020/QH14`, Luật Nhà ở `27/2023/QH15`; khóa Luật Kinh doanh BĐS `29/2023/QH15` và Luật Nuôi con nuôi `52/2010/QH12`).
   - Gắn trạng thái tách biệt ở cả hai cấp kèm nhắc nhở rà soát văn bản quá `90` ngày (`BR-05`):
     - **Cấp văn bản** (`LegalDocument.status`): `active` (còn hiệu lực), `partially_expired` (hết hiệu lực một phần), `expired` (hết hiệu lực — loại khỏi tìm kiếm).
     - **Cấp điều khoản** (`DocumentChunk.metadata['validity_status']`): `active` (còn hiệu lực), `amended` (đã sửa đổi, bổ sung — giữ lại kèm ghi chú nội dung hiện hành), `repealed` (đã bãi bỏ — tự động lọc bỏ khi truy xuất).
4. **Tham chiếu chéo & Đối chiếu trích dẫn (`core/cross_reference.py`, `core/citation_matching.py`):**
   - Kéo tối đa 2 điều khoản dẫn chiếu hợp lệ kèm theo mỗi đoạn chính.
   - Lọc chỉ lưu các nguồn thực sự được dùng trong câu trả lời (khớp ký hiệu `[n]` hoặc đối chiếu Điều/Khoản `article_match`), gắn số `[n]` đồng bộ giữa văn bản trả lời và thẻ căn cứ bên dưới, bấm để mở **Citation Drawer** đọc toàn văn.
5. **Streaming SSE & Chuỗi dự phòng Gemini (`core/llm.py`):**
   - Truyền phản hồi thời gian thực qua `POST /api/chat/stream/` với chuỗi sự kiện: `session` → `rewrite` → `progress` (`stage: 'queue'` báo chờ lượt khi nhiều người hỏi cùng lúc để giao diện hiện *"Đang chờ lượt xếp hạng lại"*, rồi chuyển sang `stage: 'rerank'`) → `sources` → `token`/`reset` → `done`.
   - Sử dụng `google-genai` SDK với timeout `30s`/mô hình và chuỗi dự phòng mặc định `gemini-3.5-flash-lite` → `gemini-3.8-flash` → `gemini-3.1-flash-lite`.
6. **Ứng dụng Web công dân & Cổng Quản trị chuyên sâu (`frontend/`):**
   - **Công dân:** Hỏi đáp AI (`/`), chọn phạm vi lĩnh vực, cảnh báo thông tin nhạy cảm (CCCD/SĐT), giới hạn `20` câu/phiên (`BR-04`), tự động dọn phiên ẩn danh quá `30` ngày (`BR-06`), cùng trang **Danh mục & Chi tiết Thủ tục hành chính** (`/thu-tuc`, `/thu-tuc/:procedureId`) có checklist hồ sơ và gợi ý hỏi nhanh.
   - **Quản trị (`/quan-tri/*` + `/admin/`):** Xác thực JWT kèm khóa IP sau 5 lần đăng nhập sai (`admin_guard.py`), gồm 6 phân hệ: **Thống kê** (`thong-ke`), **Quản lý văn bản & tải PDF OCR Tiếng Việt** (`van-ban`, dùng `pypdfium2` + `tesseract-ocr-vie` tại `core/ocr.py`), **Kiểm soát hiệu lực** (`hieu-luc`), **Thủ tục** (`thu-tuc`), **Câu hỏi chưa trả lời** (`cau-hoi`), và **Soi luồng RAG** (`soi-luong` / `POST /api/query/`).

---

## 3. Kiến trúc Tổng thể

```
                   Người dùng / Quản trị viên (Browser)
                                   │
                                   ▼
                 [ Caddy 2.10 (Production HTTPS + Gzip) ]
                                   │
                                   ▼
      [ Nginx (`frontend/nginx.conf`) — React 19 + TS + Vite SPA ]
          │                                            │
          │ / (tệp tĩnh build)                         │ /api/, /admin/, /static/
          ▼                                            ▼
     React Router                           [ Gunicorn + Django 5.2 + DRF ]
   (/, /thu-tuc, /quan-tri)                    (1 worker, 4 threads, --preload)
                                                       │
           ┌───────────────────────┬───────────────────┴───────────────────┐
           ▼                       ▼                                       ▼
[ PostgreSQL 16 + pgvector ]  [ Local AI Inference ]              [ Google Gemini API ]
- Chỉ mục HNSW (1024 chiều)   - BGE-M3 Embedding                  - google-genai SDK (SSE)
- Văn bản, TTHC, Phiên chat   - BGE-Reranker-v2-m3                - Rewrite + Answer
- Dịch vụ cleanup (BR-06)       (PyTorch FP32 / ONNX INT8)          (Fallback chain)
```

Thư mục [`ImageDiagram/`](./ImageDiagram) gồm **10 tệp** (5 bản vẽ `.drawio` và 5 ảnh `.drawio.png` tương ứng):
- `SystemArchitecture.drawio.png` — Kiến trúc tổng thể hệ thống
- `FlowchartPipeline.drawio.png` — Lưu đồ xử lý RAG Pipeline
- `ERD.drawio.png` — Sơ đồ thực thể quan hệ (CSDL & Vector Store)
- `BDTT.drawio.png` — Biểu đồ trạng thái hội thoại
- `UCTongquat.drawio.png` — Biểu đồ Use Case tổng quát

---

## 4. Cấu trúc Dự án

```
.
├── .github/workflows/
│   └── deploy.yml                  # CI/CD: chạy test Django, build/push Docker Hub, deploy SSH
├── deploy/
│   ├── Caddyfile                   # Reverse proxy HTTPS tự động Let's Encrypt & nén gzip
│   ├── deploy.sh                   # Script cập nhật container trên máy chủ
│   └── nginx-real-ip.conf          # Khôi phục IP thật của client sau Caddy
├── frontend/                       # React 19 + TypeScript + Vite + Tailwind CSS
│   ├── src/
│   │   ├── components/             # ChatPanel, ChatMessage, CitationCard/Drawer, ScopePicker...
│   │   ├── pages/                  # Trang tra cứu TTHC & 6 phân hệ /quan-tri/*
│   │   ├── services/               # Client API công dân & quản trị
│   │   ├── state/ & utils/         # Store phiên chat, trích dẫn [n], phạm vi tra cứu
│   │   └── router.tsx              # Cấu hình route công dân & quản trị
│   ├── nginx.conf                  # Phục vụ SPA, proxy /api (tắt buffer SSE) & giới hạn upload 50 MB
│   └── Dockerfile
├── lawbot/                         # Django 5.2 Backend & RAG Core
│   ├── chatbot/
│   │   ├── management/commands/    # cleanup_expired_sessions (BR-06)
│   │   ├── views.py & urls.py      # 24 REST & SSE API (công dân + quản trị + RAG Inspector)
│   │   ├── models.py               # ChatSession, ChatMessage, Citation, Feedback
│   │   ├── admin.py & admin_guard.py
│   │   └── tests.py
│   ├── core/
│   │   ├── management/commands/    # Nạp VBPL/TTHC, đồng bộ DVC, run_embedding, export_reranker_onnx...
│   │   ├── chunking.py & indexing.py
│   │   ├── embedding.py & retriever.py
│   │   ├── reranker.py & reranker_onnx.py
│   │   ├── intent.py & query_prep.py
│   │   ├── law_scope.py & amendments.py & effect_period.py & district_authority.py
│   │   ├── cross_reference.py & citation_matching.py
│   │   ├── llm.py & ocr.py
│   │   ├── models.py               # LegalDocument, Procedure, ProcedureStep, ProcedureDocument, DocumentChunk
│   │   └── tests.py
│   ├── config/                     # Django settings, urls, asgi, wsgi
│   ├── data/                       # Crawler VBPL/DVC & dữ liệu thô (laws/, procedures/)
│   ├── .env.example
│   ├── Dockerfile
│   └── requirements.txt
├── ImageDiagram/                   # 10 tệp sơ đồ thiết kế (.drawio / .drawio.png)
├── docker-compose.yml              # Cụm chạy Docker đầy đủ (db, web, nginx, cleanup)
└── docker-compose.prod.yml         # Mở rộng Caddy HTTPS cho máy chủ Production
```

> *Ghi chú:* Các thư mục tài liệu đề cương (`doc/`), bộ công cụ & dữ liệu benchmark (`benchmark/`) và bản sao lưu CSDL (`backups/`) được loại khỏi kho Git theo [`.gitignore`](./.gitignore) để nộp riêng.

---

## 5. Hướng dẫn Cài đặt, Chạy & Kiểm thử

### Yêu cầu tiên quyết
- **Chạy bằng Docker (khuyến nghị):** Docker & Docker Compose v2, Google Gemini API Key.
- **Chạy Local Dev:** Python `3.11+`, Node.js `20+`, PostgreSQL `16+` có extension `pgvector`, Tesseract OCR (`tesseract-ocr` và gói `vie` nếu thử upload PDF scan).

### Chuẩn bị: Clone mã nguồn & cấu hình môi trường

```bash
git clone https://github.com/DAU102026/NguyenVuDinhHuy_2251220128_LawBot.git
cd NguyenVuDinhHuy_2251220128_LawBot
```

1. **Tạo tệp `.env` ở thư mục gốc** (cạnh `docker-compose.yml`, không commit):
   ```env
   POSTGRES_PASSWORD=<mật-khẩu-mạnh-tự-đặt>
   # Chỉ cần khi triển khai HTTPS với docker-compose.prod.yml:
   # DOMAIN=ten-mien-cua-ban
   # Tùy chọn chuyển reranker sang ONNX INT8 (mặc định Docker Compose dùng torch):
   # RERANKER_BACKEND=auto
   ```

2. **Tạo tệp `lawbot/.env`** từ [`lawbot/.env.example`](./lawbot/.env.example):
   ```env
   DEBUG=False
   DJANGO_SECRET_KEY=<chuỗi-bí-mật-django>
   DATABASE_URL=postgresql://postgres:<mật-khẩu>@127.0.0.1:5432/lawbot_db
   DB_SSL_REQUIRE=false
   GEMINI_API_KEY=<google-gemini-api-key>
   GEMINI_PRIMARY_MODEL=gemini-3.5-flash-lite
   GEMINI_FALLBACK_MODELS=gemini-3.8-flash,gemini-3.1-flash-lite
   RAG_CONFIDENCE_THRESHOLD=0.20
   CHAT_RETENTION_DAYS=30
   ```

> Mật khẩu PostgreSQL trong `POSTGRES_PASSWORD` chỉ áp dụng khi khởi tạo volume `lawbot_postgres_data` lần đầu. Khi chạy bằng Docker Compose, `docker-compose.yml` tự động ghi đè `DATABASE_URL` trỏ tới container `@db:5432`; còn `@127.0.0.1:5432` dùng khi chạy Django trực tiếp trên máy local.

---

### Cách A: Chạy toàn bộ bằng Docker Compose (Khuyến nghị)

1. **Khởi động CSDL và nạp bản sao dữ liệu nộp kèm** (tệp `lawbot_nop_20261128.dump` đặt ở thư mục gốc):
   ```bash
   docker compose up -d db
   docker compose cp lawbot_nop_20261128.dump db:/tmp/lawbot.dump
   docker compose exec db pg_restore -U postgres -d lawbot_db --clean --if-exists --no-owner /tmp/lawbot.dump
   ```
   Bản sao chứa đúng kho dữ liệu đã dùng khi đánh giá (`29` VBPL, `50` TTHC, `5.585` chunks có vector); các bảng tài khoản, phiên chat, tin nhắn, góp ý chỉ có cấu trúc, không có dữ liệu.

2. **Khởi động toàn bộ** (HTTP cổng 80, gồm 4 container: db, web, nginx, cleanup) **rồi tạo tài khoản quản trị:**
   ```bash
   docker compose up -d --build
   docker compose exec web python manage.py migrate
   docker compose exec web python manage.py createsuperuser
   ```
   Lần đầu container `web` tải 2 mô hình BGE-M3 và bge-reranker-v2-m3 (khoảng 4–5 GB). `createsuperuser` phải chạy **sau** bước nạp dữ liệu, vì `pg_restore --clean` tạo lại bảng tài khoản rỗng.

- **Giao diện người dùng:** `http://localhost/`
- **Quản trị React:** `http://localhost/quan-tri`
- **Django Admin:** `http://localhost/admin/`
- Cổng `5432` (PostgreSQL) và `8000` (Django) chỉ mở nội bộ `127.0.0.1`.

> **Không có bản sao dữ liệu:** bỏ qua bước 1 thì CSDL sẽ **trống** sau `migrate`. Có thể nạp dữ liệu thô từ `lawbot/data/raw/` bằng các lệnh `manage.py` ở mục dưới, nhưng các lệnh này không tái tạo đủ nhãn bãi bỏ/hiệu lực từng Điều và các chỉnh sửa thủ công đã dùng khi đánh giá.

Khi triển khai trên máy chủ có tên miền (`DOMAIN` trong `.env` gốc, mở cổng `80` & `443`), chạy kèm Caddy HTTPS:

```bash
docker compose -f docker-compose.yml -f docker-compose.prod.yml up -d --no-build
```

---

### Cách B: Chạy Local Dev (Backend Django + Frontend Vite)

1. **Khởi chạy PostgreSQL + pgvector** (có thể dùng ngay service `db` của Compose):
   ```bash
   docker compose up -d db
   ```
   *(Nếu dùng PostgreSQL cài ngoài, tạo DB `lawbot_db` và chạy `CREATE EXTENSION IF NOT EXISTS vector;`.)*

2. **Chạy Backend Django:**
   ```bash
   python -m venv venv
   # Windows PowerShell:
   .\venv\Scripts\Activate.ps1
   # Linux/macOS:
   # source venv/bin/activate

   cd lawbot
   pip install -r requirements.txt
   python manage.py migrate
   python manage.py createsuperuser   # Tạo tài khoản đăng nhập /quan-tri và /admin/
   python manage.py runserver 8000
   ```

3. **Chạy Frontend Vite** (ở terminal khác):
   ```bash
   cd frontend
   npm install
   npm run dev
   ```
   Mở `http://localhost:5173/` (`vite.config.ts` tự chuyển tiếp các request `/api/*` sang `http://127.0.0.1:8000`).

---

### Nạp dữ liệu & Các lệnh quản trị (`lawbot/`)

```bash
cd lawbot
python manage.py import_crawled_data         # Nạp dữ liệu VBPL & TTHC đã cào (data/raw/)
python manage.py import_official_documents   # Cập nhật toàn văn chính thức vbpl.vn & văn bản sửa đổi
python manage.py sync_dvc_procedures         # Đồng bộ TTHC với Cổng DVC (hỗ trợ --fetch / --dry-run)
python manage.py run_embedding               # Phân đoạn & sinh vector BGE-M3 (1024d)
python manage.py update_cross_references     # Trích xuất metadata tham chiếu chéo
# (Tùy chọn) Xuất và lượng tử hóa mô hình Reranker ONNX INT8:
python manage.py export_reranker_onnx
```

*(Khi chạy trong Docker, thêm tiền tố `docker compose exec web` trước các lệnh `python manage.py ...`.)*

---

### Kiểm thử & CI/CD

- **Backend unit tests** *(giả lập LLM và mô hình AI, không cần tải Hugging Face hay gọi API thật; đảm bảo test DB đã bật `CREATE EXTENSION IF NOT EXISTS vector`)*:
  ```bash
  cd lawbot
  HF_HUB_OFFLINE=1 TRANSFORMERS_OFFLINE=1 python manage.py test --noinput
  ```
- **Frontend typecheck & lint:**
  ```bash
  cd frontend
  npx tsc -b --noEmit
  npx oxlint
  ```
- **CI/CD (`.github/workflows/deploy.yml`):** Tự động chạy mỗi khi push/merge vào nhánh `main` — dựng image backend, chạy `manage.py test --noinput` trên dịch vụ `pgvector/pgvector:pg16`, đẩy image backend/frontend lên Docker Hub rồi triển khai lên máy chủ qua SSH (`deploy/deploy.sh`).

---

## 6. Kết quả Đánh giá Thực nghiệm

Hệ thống được đánh giá trên bộ kiểm thử chuẩn hóa 100 câu hỏi (tài liệu và kịch bản benchmark được lưu trữ/nộp riêng ngoài GitHub theo `.gitignore`), gồm các câu TTHC, quy định VBPL (tích hợp câu hỏi ALQAC), kiểm tra hiệu lực/sửa đổi và câu hỏi ngoài phạm vi/tranh chấp, cùng bộ kịch bản hội thoại đa lượt.

| Hạng mục | Kết quả đo | Ngưỡng / Ghi chú |
|---|---:|---|
| **HNSW Index vs Quét tuần tự** *(đo 15/11/2026; `m=16, ef_construction=64, ef_search=40`)* | **0,373 ms** vs 17,562 ms | Nhanh hơn **47,1 lần**; Recall@20 đạt **96,9%** |
| **Retrieval Recall@1 / @3 / @5** *(77 câu trong phạm vi 5 luật, đo 26/11/2026)* | **62,34% / 79,22% / 85,71%** | Recall@5 đạt ngưỡng `≥ 85%` |
| **Khả năng từ chối an toàn (Refusal Rate)** *(23 câu, đo 26/11/2026)* | **100,00%** (`23/23`) | Đạt ngưỡng `≥ 90%` |
| **Answer Accuracy** *(100 câu, đo 26/11/2026)* | **85,5%** (`78` Đúng / `15` Một phần / `7` Sai) | Đạt ngưỡng `≥ 80%` |
| **Citation Accuracy** *(77 câu trong phạm vi, đo 26/11/2026)* | **88,31%** (`68/77`) | Đạt ngưỡng `≥ 75%` |
| **Hallucination Rate** *(100 câu)* | **1%** (`1/100`) | Đạt ngưỡng `≤ 10%` |
| **Độ trễ trung bình 100 câu trên máy phát triển** *(PyTorch FP32 lô 8, đo 26/11/2026)* | **16,1 s** (`16.096,7 ms`) | Đạt NFR-01 `≤ 20 s` |
| **Độ trễ trên máy chủ Google Cloud 4 vCPU** *(`n2-standard-4`, PyTorch FP32 lô 8, hỏi lần lượt, 26/11/2026)* | **14,9–18,1 s/câu** | Đạt NFR-01 `≤ 20 s` |
| **Hội thoại nhiều lượt** *(10 phiên × 3 lượt, đo 15/11/2026)* | **30/30** lượt phản hồi | **20/20** câu nối tiếp viết lại đúng chủ đề; **2/2** xã giao đi tắt (~`0,02 s`) |
