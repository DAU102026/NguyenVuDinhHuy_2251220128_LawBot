#!/usr/bin/env python
"""
Script so sánh hiệu năng và chất lượng giữa MAX_RERANK_CANDIDATES = 25 và 40.
Chỉ thực hiện Bi-Encoder Retrieval và Cross-Encoder Reranking, không gọi Gemini.
"""

import os
import sys
import time
import json
import statistics

# Setup Django path
CURRENT_DIR = os.path.dirname(os.path.abspath(__file__))
PROJECT_ROOT = os.path.abspath(os.path.join(CURRENT_DIR, '..'))
LAWBOT_DIR = os.path.join(PROJECT_ROOT, 'lawbot')
if LAWBOT_DIR not in sys.path:
    sys.path.insert(0, LAWBOT_DIR)

os.environ.setdefault('DJANGO_SETTINGS_MODULE', 'config.settings')
import django
django.setup()

from core.retriever import retrieve_with_scores
from core.reranker import rerank

# 10 câu hỏi mẫu trong phạm vi (Trích từ benchmark/test_suite_100.json)
candidate_paths = [
    os.path.join(PROJECT_ROOT, 'benchmark', 'test_suite_100.json'),
    os.path.join(CURRENT_DIR, 'test_suite_100.json'),
    '/app/test_suite_100.json',
]
BENCHMARK_PATH = next((p for p in candidate_paths if os.path.exists(p)), None)
if not BENCHMARK_PATH:
    raise FileNotFoundError("Không tìm thấy tệp test_suite_100.json")

with open(BENCHMARK_PATH, 'r', encoding='utf-8') as f:
    suite = json.load(f)

SAMPLE_QUESTIONS = [item for item in suite[:10]]

def run_benchmark():
    print("=" * 80)
    print("THỬ NGHIỆM ĐO HIỆU NĂNG: MAX_RERANK_CANDIDATES = 25 VS 40")
    print("Nguồn câu hỏi: benchmark/test_suite_100.json (10 câu TTHC Đất đai)")
    print("=" * 80)

    # Warmup reranker first
    print("\nWarmup Reranker trước khi đo...")
    from core.reranker import _get_reranker
    _get_reranker()
    print("Reranker sẵn sàng.\n")

    results = []

    for i, item in enumerate(SAMPLE_QUESTIONS, 1):
        qid = item.get('id', f'Q_{i}')
        question = item.get('question')

        # Thu thập 40 ứng viên từ Bi-Encoder (dùng chung cho cả 2 lượt rerank để công bằng)
        candidates_40 = retrieve_with_scores(question=question, top_k=40)

        # Lượt 1: max_candidates = 25
        t0 = time.perf_counter()
        res_25 = rerank(question=question, chunks=candidates_40, top_n=5, max_candidates=25)
        dur_25 = (time.perf_counter() - t0) * 1000

        # Lượt 2: max_candidates = 40
        t0 = time.perf_counter()
        res_40 = rerank(question=question, chunks=candidates_40, top_n=5, max_candidates=40)
        dur_40 = (time.perf_counter() - t0) * 1000

        # Phân tích top-5
        ids_25 = [c.id for c, _ in res_25]
        ids_40 = [c.id for c, _ in res_40]

        identical_rank = (ids_25 == ids_40)
        overlap_count = len(set(ids_25).intersection(set(ids_40)))
        overlap_pct = (overlap_count / 5.0) * 100

        results.append({
            'id': qid,
            'question': question,
            'dur_25': dur_25,
            'dur_40': dur_40,
            'identical_rank': identical_rank,
            'overlap_pct': overlap_pct,
            'ids_25': ids_25,
            'ids_40': ids_40,
        })

        print(f"[{i:02d}/10] {qid}: 25 candidates = {dur_25:.1f}ms | 40 candidates = {dur_40:.1f}ms | Trùng top-5: {overlap_count}/5 ({overlap_pct:.0f}%) | Thứ tự y hệt: {identical_rank}")

    print("\n" + "=" * 80)
    print("BẢNG TỔNG HỢP KẾT QUẢ ĐO LƯỜNG")
    print("=" * 80)
    print(f"{'Mã':<12} | {'T/g (K=25)':<12} | {'T/g (K=40)':<12} | {'Tỉ lệ trùng Top-5':<18} | {'Khớp 100% thứ tự'}")
    print("-" * 80)
    for r in results:
        print(f"{r['id']:<12} | {r['dur_25']:>8.1f} ms | {r['dur_40']:>8.1f} ms | {r['overlap_pct']:>14.0f}% | {str(r['identical_rank']):<10}")

    avg_25 = statistics.mean(r['dur_25'] for r in results)
    avg_40 = statistics.mean(r['dur_40'] for r in results)
    speedup = ((avg_40 - avg_25) / avg_40) * 100
    avg_overlap = statistics.mean(r['overlap_pct'] for r in results)
    perfect_match_count = sum(1 for r in results if r['identical_rank'])

    print("-" * 80)
    print(f"TRUNG BÌNH    | {avg_25:>8.1f} ms | {avg_40:>8.1f} ms | {avg_overlap:>14.1f}% | {perfect_match_count}/10 câu")
    print(f"=> Thời gian rerank với K=25 nhanh hơn K=40: {speedup:.1f}%")
    print(f"=> Độ tương đồng tập Top-5 chunks: {avg_overlap:.1f}%")
    print("=" * 80)

if __name__ == '__main__':
    run_benchmark()
