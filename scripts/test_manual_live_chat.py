#!/usr/bin/env python
"""
Kiểm thử trực tiếp luồng Chat SSE qua HTTP endpoint:
1. "xin chào" (0 lượt Gemini, siêu tốc)
2. "Đăng ký khai sinh cần giấy tờ gì?" (có trích dẫn, chỉ các thẻ thực sự dùng)
3. "Người lao động nghỉ việc cần làm gì để chốt sổ BHXH?" (có trích dẫn, lọc nguồn)
4. "mức phạt nồng độ cồn" (từ chối bởi Gatekeeper, 0 lượt Gemini)
"""

import sys
import time
import json
import urllib.request

sys.stdout.reconfigure(encoding='utf-8')

API_URL = "http://localhost:8000/api/chat/stream/"

QUERIES = [
    ("xin chào", "Chào hỏi xã giao (Smalltalk - 0 lượt LLM)"),
    ("Đăng ký khai sinh cần giấy tờ gì?", "Tra cứu thủ tục Hộ tịch (Luồng RAG + Lọc căn cứ)"),
    ("Người lao động nghỉ việc cần làm gì để chốt sổ BHXH?", "Tra cứu Lao động - BHXH (Luồng RAG + Lọc căn cứ)"),
    ("mức phạt nồng độ cồn", "Ngoài phạm vi (Chốt chặn Gatekeeper từ chối - 0 lượt LLM)"),
]

def run_query(query_text, desc):
    print("\n" + "=" * 80)
    print(f"TEST: '{query_text}' — [{desc}]")
    print("=" * 80)

    payload = json.dumps({"q": query_text}).encode('utf-8')
    req = urllib.request.Request(
        API_URL,
        data=payload,
        headers={"Content-Type": "application/json"}
    )

    t0 = time.time()
    events = []
    current_tokens = []

    try:
        with urllib.request.urlopen(req, timeout=120) as resp:
            buffer = ""
            for raw_chunk in resp:
                line = raw_chunk.decode('utf-8')
                buffer += line
                if buffer.endswith("\n\n"):
                    blocks = buffer.strip().split("\n\n")
                    buffer = ""
                    for b in blocks:
                        if not b.strip():
                            continue
                        ev_type = "message"
                        ev_data = ""
                        for bline in b.split("\n"):
                            if bline.startswith("event: "):
                                ev_type = bline[7:].strip()
                            elif bline.startswith("data: "):
                                ev_data = bline[6:].strip()
                        if ev_data:
                            try:
                                parsed = json.loads(ev_data)
                                events.append((ev_type, parsed))
                                if ev_type == "token":
                                    current_tokens.append(parsed.get("text", ""))
                            except Exception:
                                pass
    except Exception as e:
        print(f"LỖI KẾT NỐI: {e}")
        return None

    elapsed = round((time.time() - t0) * 1000, 1)

    # Tổng hợp các sự kiện
    session_ev = next((d for t, d in events if t == 'session'), {})
    rewrite_ev = next((d for t, d in events if t == 'rewrite'), None)
    sources_ev = next((d for t, d in events if t == 'sources'), {})
    done_ev = next((d for t, d in events if t == 'done'), {})
    full_text = "".join(current_tokens)

    print(f"Thời gian HTTP Roundtrip: {elapsed} ms")
    if session_ev:
        print(f"Phiên: {session_ev.get('session_id')} (is_new={session_ev.get('is_new')})")
    if rewrite_ev:
        print(f"Rewrite: original='{rewrite_ev.get('original')}' -> '{rewrite_ev.get('rewritten')}' ({rewrite_ev.get('duration_ms')}ms)")
    if sources_ev:
        all_src = sources_ev.get('sources', [])
        timing = sources_ev.get('timing', {})
        print(f"Nguồn ứng viên ban đầu: {len(all_src)} nguồn (Retriever={timing.get('retriever_ms')}ms, Reranker={timing.get('reranker_ms')}ms)")
    
    print(f"\nPhản hồi AI:\n{full_text[:350]}{'...' if len(full_text) > 350 else ''}\n")

    if done_ev:
        print(f"Sự kiện done:")
        print(f"  - intent: {done_ev.get('intent')}")
        print(f"  - is_refused: {done_ev.get('is_refused')}")
        print(f"  - confidence_score: {done_ev.get('confidence_score')}")
        print(f"  - used_sources: {done_ev.get('used_sources')}")
        print(f"  - timing: {done_ev.get('timing')}")

    return {
        "query": query_text,
        "desc": desc,
        "elapsed_ms": elapsed,
        "intent": done_ev.get('intent'),
        "is_refused": done_ev.get('is_refused', False),
        "confidence_score": done_ev.get('confidence_score'),
        "used_sources": done_ev.get('used_sources', []),
        "early_sources_count": len(sources_ev.get('sources', [])) if sources_ev else 0,
        "timing": done_ev.get('timing', {}),
    }

if __name__ == '__main__':
    all_results = []
    for q, desc in QUERIES:
        res = run_query(q, desc)
        if res:
            all_results.append(res)
    print("\n" + "=" * 80)
    print("TỔNG HỢP KIỂM THỬ THỰC TẾ:")
    for r in all_results:
        print(f"- '{r['query']}': intent={r['intent']} | refused={r['is_refused']} | used_sources={r['used_sources']} | HTTP={r['elapsed_ms']}ms")

