"""
Module hỗ trợ đánh giá Benchmark cho hệ thống LawBot.
Dùng chung cho cả CLI (run_benchmark.py) và Web API (views.py).
"""

import os
import re
import json
import time
from typing import Dict, List, Any

RELEVANCE_THRESHOLD = 0.20


def normalize_str(s: str) -> str:
    if not s:
        return ""
    return re.sub(r'\s+', ' ', s.lower().strip())


def check_hit_for_test_case(retrieved_chunks: List[Any], test_case: Dict[str, Any]) -> Dict[str, Any]:
    """
    Kiểm tra xem các chunk được truy vấn (Top-5) có chứa đúng tài liệu mục tiêu không.
    Hỗ trợ cả TTHC (tên thủ tục hoặc mã thủ tục) và VBPL (số hiệu văn bản hoặc Điều/Khoản).
    """
    expected_proc = normalize_str(test_case.get('expected_proc', ''))
    expected_code = normalize_str(test_case.get('expected_code', ''))
    expected_doc = normalize_str(test_case.get('expected_doc', ''))
    expected_ref = normalize_str(test_case.get('expected_ref', ''))

    hit_at_1 = False
    hit_at_3 = False
    hit_at_5 = False
    best_rank = None
    matched_detail = None

    for rank, (chunk, score) in enumerate(retrieved_chunks[:5], 1):
        is_hit = False
        detail = ""

        if chunk.chunk_type == 'procedure' and chunk.procedure:
            p = chunk.procedure
            p_name = normalize_str(p.name)
            p_code = normalize_str(p.procedure_code)

            if (expected_proc and expected_proc in p_name) or (expected_code and expected_code in p_code):
                is_hit = True
                detail = f"[TTHC] {p.name} - {chunk.reference} (Score: {float(score):.4f})"

        elif chunk.chunk_type == 'law' and chunk.legal_document:
            d = chunk.legal_document
            d_num = normalize_str(d.document_number)
            d_title = normalize_str(d.title)
            ref = normalize_str(chunk.reference)

            doc_matched = (expected_doc in d_num) or (expected_doc in d_title) or (d_num in expected_doc)
            ref_matched = True
            if expected_ref:
                ref_matched = (expected_ref in ref) or (ref in expected_ref)

            if doc_matched and ref_matched:
                is_hit = True
                detail = f"[VBPL] {d.document_number} - {chunk.reference} (Score: {float(score):.4f})"

        if is_hit:
            if best_rank is None:
                best_rank = rank
                matched_detail = detail
            if rank == 1:
                hit_at_1 = True
            if rank <= 3:
                hit_at_3 = True
            if rank <= 5:
                hit_at_5 = True
            break

    return {
        'hit_at_1': hit_at_1,
        'hit_at_3': hit_at_3,
        'hit_at_5': hit_at_5,
        'best_rank': best_rank,
        'matched_detail': matched_detail
    }


def is_refusal_answer(answer: str) -> bool:
    """Kiểm tra câu trả lời có từ chối hoặc cảnh báo tranh chấp không."""
    if not answer:
        return True
    keywords = [
        "không tìm thấy", "chưa tìm thấy", "không có thông tin", 
        "ngoài phạm vi", "không thuộc phạm vi", "tòa án",
        "trung tâm trợ giúp pháp lý", "văn phòng luật sư", 
        "tranh chấp", "khởi kiện", "luật sư"
    ]
    ans_lower = answer.lower()
    return any(kw in ans_lower for kw in keywords)


def evaluate_single_case(test_case: Dict[str, Any], mode: str = 'retrieval') -> Dict[str, Any]:
    """Đánh giá chi tiết 1 test case cụ thể."""
    from core.retriever import retrieve_with_scores, format_context_for_llm
    from core.reranker import rerank
    from core.llm import answer_legal_question

    query = test_case.get('question', '')
    tc_type = test_case.get('type', '')
    is_refusal_case = (tc_type in ['Từ chối', 'Từ chối/Cảnh báo'])

    t0 = time.time()

    # Tầng 1: Bi-Encoder Top-20
    t1_start = time.time()
    candidates = retrieve_with_scores(query, top_k=20)
    t1_ms = round((time.time() - t1_start) * 1000, 1)

    # Tầng 2: Cross-Encoder Reranker Top-5
    t2_start = time.time()
    reranked = rerank(query, candidates, top_n=5)
    t2_ms = round((time.time() - t2_start) * 1000, 1)

    max_score = float(reranked[0][1]) if reranked else 0.0

    hit_info = {}
    ai_answer = ""
    is_refused = False
    llm_ms = 0.0

    if not is_refusal_case:
        hit_info = check_hit_for_test_case(reranked, test_case)
    else:
        if max_score < RELEVANCE_THRESHOLD:
            is_refused = True

    top_chunks = []
    for rank, (chunk, score) in enumerate(reranked[:5], 1):
        is_law = chunk.legal_document is not None
        top_chunks.append({
            'id': chunk.id,
            'rank': rank,
            'source_title': chunk.legal_document.title if is_law else chunk.procedure.name,
            'source_number': chunk.legal_document.document_number if is_law else chunk.procedure.procedure_code,
            'reference': chunk.reference,
            'score': round(float(score), 4),
            'content': chunk.content[:250] + '...' if len(chunk.content) > 250 else chunk.content,
            'type': 'law' if is_law else 'procedure'
        })

    # Tầng 3: LLM Answer (nếu mode == full)
    if mode == 'full':
        t_llm_start = time.time()
        filtered_chunks = [c for c, s in reranked if float(s) >= RELEVANCE_THRESHOLD]
        if filtered_chunks:
            context_text = format_context_for_llm(filtered_chunks)
            try:
                ai_answer = answer_legal_question(query, context_text, stream=False)
            except Exception as e:
                ai_answer = f"Lỗi gọi LLM: {e}"
        else:
            ai_answer = "Hệ thống từ chối trả lời: Không tìm thấy tài liệu phù hợp đạt ngưỡng tin cậy trong phạm vi dữ liệu phân công."

        if is_refusal_case and not is_refused:
            is_refused = is_refusal_answer(ai_answer)
        llm_ms = round((time.time() - t_llm_start) * 1000, 1)

    total_ms = round((time.time() - t0) * 1000, 1)

    return {
        'id': test_case.get('id'),
        'category': test_case.get('category'),
        'type': tc_type,
        'question': query,
        'expected_answer': test_case.get('expected_answer'),
        'hit_info': hit_info if not is_refusal_case else None,
        'max_rerank_score': round(max_score, 4),
        'is_refused': is_refused if is_refusal_case else None,
        'ai_answer': ai_answer if mode == 'full' else None,
        'top_chunks': top_chunks,
        'timing': {
            'total_ms': total_ms,
            'retriever_ms': t1_ms,
            'reranker_ms': t2_ms,
            'llm_ms': llm_ms
        }
    }
