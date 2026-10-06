# ⚖️ LawBot - Trợ Lý Pháp Lý Thông Minh (AI Legal Assistant)

> **Hệ thống tư vấn & tra cứu thủ tục pháp lý, dịch vụ công trực tuyến dựa trên mô hình RAG Hai Giai Đoạn (Two-Stage RAG) kết hợp Google Gemini và Mô hình Ngôn ngữ Lớn (LLM).**

---

## 📌 1. Giới thiệu Đề tài

**LawBot** là giải pháp phần mềm thông minh ứng dụng Trí tuệ Nhân tạo phục vụ cộng đồng, người lao động và doanh nghiệp tra cứu nhanh chóng, chính xác các quy định pháp luật Việt Nam (Luật Đất Đai 2024, Luật Lao Động 2019, Luật BHXH 2024, Luật Hộ Tịch...) cùng hệ thống thủ tục hành chính công trực tuyến (DVC).

### 🎯 Điểm nổi bật & Đột phá kỹ thuật
1. **Kiến trúc RAG Hai Giai Đoạn (Two-Stage Retrieval-Augmented Generation):**
   - **Giai đoạn 1 (Bi-Encoder Retrieval):** Sử dụng `BAAI/bge-m3` đa ngôn ngữ cùng pgvector (Supabase PostgreSQL) để truy vấn nhanh không gian ngữ nghĩa top-k candidate.
   - **Giai đoạn 2 (Cross-Encoder Re-ranking):** Sử dụng `BAAI/bge-reranker-v2-m3` tối ưu lại thứ hạng, giải quyết triệt để vấn đề *Semantic Gap* (đặc biệt trong các trường hợp thuật ngữ dân gian vs thuật ngữ pháp lý chuẩn).
2. **Streaming phản hồi thời gian thực (Server-Sent Events - SSE):**
   - Trải nghiệm gõ phím mượt mà, phản hồi ngay lập tức, không để người dùng chờ đợi.
3. **Drawer trích dẫn thông minh (Interactive Citation Drawer):**
   - Mọi câu trả lời của AI đều gắn thẻ `[Nguồn X]`. Bấm vào nguồn sẽ mở ngay panel trích dẫn hiển thị nguyên văn điều luật, cơ quan ban hành, ngày hiệu lực và mức phạt liên quan.
4. **Chế độ Giám sát RAG Inspector (Dành cho Chuyên gia & Đánh giá):**
   - Cho phép soi trực tiếp điểm Bi-Encoder, Re-ranker score, Context similarity và thời gian xử lý từng chặng.
5. **Cross-Reference & Liên thông dữ liệu:**
   - Tự động liên kết chéo giữa quy trình Dịch vụ công (DVC) và các điều luật quy định tương ứng (VBPL).

---

## 🏗️ 2. Kiến trúc Hệ thống

```
+-------------------------------------------------------------+
|                       GIAO DIỆN CLIENT                      |
|      (HTML5 / TailwindCSS / Vanilla JS / EventSource SSE)    |
+------------------------------+------------------------------+
                               |
                               v
+-------------------------------------------------------------+
|                      DJANGO BACKEND API                     |
|            (Multi-turn Session / Chatbot Views)             |
+------------------------------+------------------------------+
                               |
             +-----------------+-----------------+
             |                                   |
             v                                   v
+--------------------------+       +--------------------------+
|      TWO-STAGE RAG       |       |       GOOGLE GEMINI      |
|  - Bi-Encoder (bge-m3)   |       |  - Gemini 2.5 / 2.0      |
|  - Re-ranker (bge-rerank)|       |  - Strict Legal Prompt   |
|  - pgvector (Supabase)   |       |  - Anti-Hallucination    |
+--------------------------+       +--------------------------+
```

Sơ đồ chi tiết có thể xem tại thư mục [`ImageDiagram/`](./ImageDiagram):
- `SystemArchitecture.drawio.png`: Kiến trúc tổng thể hệ thống
- `FlowchartPipeline.drawio.png`: Quy trình RAG Pipeline chi tiết
- `ERD.drawio.png`: Sơ đồ Cơ sở Dữ liệu Quan hệ & Vector Store
- `BDTT.drawio.png`: Sơ đồ trạng thái hội thoại

---

## 📂 3. Cấu trúc Dự án

```
.
├── ImageDiagram/                  # Các sơ đồ thiết kế hệ thống, ERD, Flowchart, UseCase
├── lawbot/                        # Mã nguồn ứng dụng Django
│   ├── chatbot/                   # App giao diện trò chuyện, SSE controller, session
│   │   ├── templates/chatbot/     # UI HTML, Drawer, SSE EventSource logic
│   │   └── views.py               # Xử lý luồng hỏi đáp, multi-turn chat & SSE stream
│   ├── core/                      # Trọng tâm AI, RAG Pipeline
│   │   ├── chunking.py            # Phân đoạn điều luật & quy trình DVC thông minh
│   │   ├── embedding.py           # Module sinh vector BGE-M3 (PyTorch native)
│   │   ├── reranker.py            # Module Re-ranking BGE-Reranker-v2-M3
│   │   ├── retriever.py           # Phối hợp 2-stage retrieval + Supabase pgvector
│   │   ├── llm.py                 # Tích hợp Google GenAI SDK (Gemini)
│   │   ├── cross_reference.py     # Trích xuất và đối chiếu VBPL <-> DVC
│   │   └── models.py              # Models LegalDocument, Procedure, Chunk, Log
│   ├── config/                    # Cấu hình dự án Django (settings, urls, asgi, wsgi)
│   ├── data/                      # Dữ liệu mẫu & Crawler tự động (VBPL, DVC)
│   ├── manage.py
│   ├── requirements.txt
│   └── .env.example               # Mẫu biến môi trường an toàn
└── README.md
```

---

## 🚀 4. Hướng dẫn Cài đặt & Chạy Thực nghiệm

### Yêu cầu tiên quyết
- Python 3.10 trở lên
- Git
- Tài khoản Supabase (PostgreSQL có extension `pgvector`)
- Google Gemini API Key

### Bước 1: Clone kho mã nguồn
```bash
git clone https://github.com/Huykosao/lawbot.git
cd lawbot
```

### Bước 2: Thiết lập Môi trường Ảo
```bash
python -m venv venv
# Trên Windows (PowerShell):
.\venv\Scripts\Activate.ps1
# Trên Linux/macOS:
source venv/bin/activate
```

### Bước 3: Cài đặt Thư viện
```bash
cd lawbot
pip install -r requirements.txt
```

### Bước 4: Cấu hình Biến môi trường
Tạo file `.env` từ `.env.example`:
```bash
cp .env.example .env
```
Điền các giá trị thực tế vào file `.env`:
```env
DEBUG=True
SECRET_KEY=your-django-secret-key-here
DATABASE_URL=postgresql://postgres:[PASSWORD]@[HOST]:[PORT]/postgres
GEMINI_API_KEY=your-gemini-api-key-here
```

### Bước 5: Chạy Database Migration & Khởi động Server
```bash
python manage.py migrate
python manage.py runserver
```
Truy cập giao diện tại: `http://127.0.0.1:8000/`

---

## 📊 5. Dữ liệu & Đánh giá Thử nghiệm (Benchmark)

Hệ thống được kiểm thử kỹ lưỡng qua các kịch bản thực tế:
- **Câu hỏi đơn lĩnh vực:** Mức phạt vi phạm nồng độ cồn, thủ tục đăng ký kết hôn, sang tên sổ đỏ...
- **Câu hỏi đa lĩnh vực (Multi-domain):** Chấm dứt hợp đồng lao động đồng thời rút BHXH một lần và đăng ký trợ cấp thất nghiệp.
- **Thời gian xử lý trung bình:**
  - Bi-Encoder Vector Search: ~200 - 350ms
  - Re-ranking (Dynamic Batching & Truncation): ~1.5 - 2.5s
  - First Token Streaming (TTFT): < 3s

---

## 👥 Nhóm Tác Giả & Đồ Án
- **Đề tài:** Ứng dụng Trí tuệ Nhân tạo xây dựng Hệ thống Trợ lý Pháp lý và Thủ tục Hành chính Công trực tuyến (LawBot).
- **Trường/Khoa:** Công nghệ Thông tin - Ngành Trí tuệ Nhân tạo.
