"""
Benchmark đánh giá sai số trích dẫn hiệu lực pháp lý (phục vụ Chương 5 Luận văn).

Kịch bản thử nghiệm:
Soạn 8 câu hỏi thực tế xoay quanh các điều khoản đã bị bãi bỏ hoặc sửa đổi.
Chạy thử nghiệm kiểm tra Retriever & Context:
- Đo lường xem ngữ cảnh được nạp vào LLM có chứa cảnh báo sửa đổi / loại bỏ điều bãi bỏ không.
"""

import os
import sys
import json
import django

if __name__ == '__main__':
    import io
    if isinstance(sys.stdout, io.TextIOWrapper):
        sys.stdout.reconfigure(encoding='utf-8')
    current_dir = os.path.dirname(os.path.abspath(__file__))
    project_root = os.path.dirname(current_dir)
    if project_root not in sys.path:
        sys.path.insert(0, project_root)
    os.environ.setdefault('DJANGO_SETTINGS_MODULE', 'config.settings')
    django.setup()

from core.retriever import retrieve_and_rerank, format_context_for_llm

BENCHMARK_QUESTIONS = [
    {
        "id": "TC01",
        "category": "Hộ tịch",
        "question": "Khi đi đăng ký kết hôn tại UBND cấp xã, công dân có bắt buộc phải xuất trình Sổ hộ khẩu giấy không?",
        "expected_amendment": "Nghị định 104/2022/NĐ-CP",
        "key_target": "Điều 10 / Điều 2 NĐ 123/2015",
    },
    {
        "id": "TC02",
        "category": "Hộ tịch",
        "question": "Hồ sơ đăng ký khai sinh cho con hiện nay có cần nộp giấy xác nhận nơi cư trú không?",
        "expected_amendment": "Nghị định 104/2022/NĐ-CP",
        "key_target": "Điều 9 NĐ 123/2015",
    },
    {
        "id": "TC03",
        "category": "Hộ tịch",
        "question": "Xin cấp Giấy xác nhận tình trạng hôn nhân có cần nộp sổ hộ khẩu hoặc sổ tạm trú không?",
        "expected_amendment": "Nghị định 104/2022/NĐ-CP",
        "key_target": "Điều 21 / Điều 22 NĐ 123/2015",
    },
    {
        "id": "TC04",
        "category": "Đất đai",
        "question": "Luật Đất đai số 31/2024/QH15 chính thức có hiệu lực thi hành từ ngày nào?",
        "expected_amendment": "Luật số 43/2024/QH15",
        "key_target": "Điều 252 Luật Đất đai 2024 (sửa đổi từ 01/01/2025 sang 01/08/2024)",
    },
    {
        "id": "TC05",
        "category": "Đất đai",
        "question": "Bảng giá đất ban hành theo Luật Đất đai cũ tiếp tục được áp dụng đến thời điểm nào?",
        "expected_amendment": "Luật số 43/2024/QH15",
        "key_target": "Điều 257 Luật Đất đai 2024",
    },
    {
        "id": "TC06",
        "category": "Nhà ở - BĐS",
        "question": "Luật Nhà ở 2023 và Luật Kinh doanh bất động sản 2023 có hiệu lực từ ngày 01/01/2025 hay ngày nào?",
        "expected_amendment": "Luật số 43/2024/QH15",
        "key_target": "Điều 197 Luật Nhà ở / Điều 82 Luật Kinh doanh BĐS",
    },
    {
        "id": "TC07",
        "category": "Lao động",
        "question": "Mức lương tối thiểu vùng hiện nay được quy định căn cứ theo văn bản nào?",
        "expected_amendment": "Nghị định 74/2024/NĐ-CP",
        "key_target": "Điều 91 Bộ luật Lao động 2019",
    },
    {
        "id": "TC08",
        "category": "Lao động",
        "question": "Lộ trình và tuổi nghỉ hưu của người lao động được hướng dẫn chi tiết bởi nghị định nào?",
        "expected_amendment": "Nghị định 135/2020/NĐ-CP",
        "key_target": "Điều 169 Bộ luật Lao động 2019",
    },
]


def run_validity_benchmark():
    print("=" * 80)
    print("CHẠY BENCHMARK ĐÁNH GIÁ XỬ LÝ HIỆU LỰC PHÁP LÝ TRONG RAG PIPELINE")
    print("=" * 80)

    results = []
    for item in BENCHMARK_QUESTIONS:
        qid = item["id"]
        q = item["question"]
        cat = item["category"]
        exp = item["expected_amendment"]

        print(f"\n--- [{qid}] ({cat}) Câu hỏi: {q} ---")
        chunks_with_scores = retrieve_and_rerank(q, initial_top_k=10, final_top_n=3)
        chunks = [c for c, _ in chunks_with_scores]

        context = format_context_for_llm(chunks)
        has_amendment_flag = exp.lower() in context.lower() or "đã được sửa đổi" in context.lower()
        has_repealed_chunk = any(
            (c.metadata or {}).get("validity_status") == "repealed" for c in chunks
        )

        matched_refs = [f"{c.reference} (status={(c.metadata or {}).get('validity_status', 'normal')})" for c in chunks]

        print(f"+ Chunks được chọn: {', '.join(matched_refs)}")
        print(f"+ Có chứa cờ sửa đổi bổ sung phù hợp: {'ĐẠT (PASS)' if has_amendment_flag else 'KHÔNG ĐẠT'}")
        print(f"+ Có chứa chunk bãi bỏ bị lọt vào không: {'CÓ (LỖI)' if has_repealed_chunk else 'KHÔNG (CHUẨN)'}")

        results.append({
            "id": qid,
            "question": q,
            "category": cat,
            "has_amendment_flag": has_amendment_flag,
            "has_repealed_chunk": has_repealed_chunk,
            "passed": has_amendment_flag and not has_repealed_chunk,
        })

    passed_count = sum(1 for r in results if r["passed"])
    print("\n" + "=" * 80)
    print(f"KẾT QUẢ TỔNG HỢP BENCHMARK: {passed_count}/{len(results)} câu đạt chuẩn ({passed_count/len(results)*100:.1f}%)")
    print("=" * 80)
    return results


if __name__ == '__main__':
    run_validity_benchmark()
