import os
import time
import json
import logging
from django.shortcuts import render
from django.http import JsonResponse, StreamingHttpResponse
from django.views.decorators.csrf import csrf_exempt
from django.db import models, connection

from core.models import DocumentChunk
from core.retriever import retrieve_with_scores, format_context_for_llm
from core.reranker import rerank
from core.cross_reference import extract_cross_references, resolve_cross_reference_chunks
from core.llm import rewrite_query_for_legal_search, answer_legal_question, ask_gemini_stream, LEGAL_SYSTEM_PROMPT
from chatbot.models import ChatSession, ChatMessage

logger = logging.getLogger(__name__)


def index_view(request):
    """API Root & Health Check cho LawBot AI Backend."""
    total_chunks = DocumentChunk.objects.count()
    return JsonResponse({
        'service': 'LawBot AI - Vietnamese Legal Assistant Backend',
        'status': 'online',
        'total_chunks': total_chunks,
        'frontend_url': 'http://localhost:5173/',
        'admin_url': '/admin/',
        'endpoints': {
            'chat_stream': '/api/chat/stream/',
            'query_inspector': '/api/query/',
            'sessions': '/api/chat/sessions/',
        }
    })


# =====================================================================
# 1. API TRA CỨU SOI LUỒNG RAG (INSPECTOR - PHỤC VỤ BÁO CÁO & BẢO VỆ ĐỒ ÁN)
# =====================================================================

def format_cross_reference_label(ref) -> str:
    """Chuyển đổi một tham chiếu (dict hoặc str) thành chuỗi hiển thị chuẩn cho UI."""
    if isinstance(ref, str):
        return ref.strip()
    if isinstance(ref, dict):
        clause = ref.get('clause')
        article = ref.get('article')
        doc = ref.get('target_doc')
        is_internal = ref.get('is_internal', True)

        parts = []
        if clause:
            parts.append(f"Khoản {clause}")
        if article:
            parts.append(f"Điều {article}")
        label = " ".join(parts).strip()
        if doc and doc != 'this' and not is_internal:
            label = f"{label} ({doc})" if label else doc
        return label or ref.get('raw_text', '')[:40] or 'Dẫn chiếu'
    return str(ref)


def format_cross_references(refs: list) -> list:
    """Lọc trùng và chuẩn hóa danh sách tham chiếu chéo thành mảng string an toàn cho React."""
    if not refs:
        return []
    formatted = []
    seen = set()
    for r in refs:
        label = format_cross_reference_label(r)
        if label and label not in seen:
            seen.add(label)
            formatted.append(label)
    return formatted


@csrf_exempt
def query_api(request):
    """API tìm kiếm ngữ nghĩa: Query Rewriting + Retriever + Reranker + Cross-Ref + Gemini LLM."""
    data = {}
    if request.body:
        try:
            data = json.loads(request.body.decode('utf-8'))
        except Exception:
            pass

    if not data:
        if request.method == 'POST' and request.POST:
            data = request.POST.dict()
        else:
            data = request.GET.dict()

    query = data.get('q', '').strip()
    if not query:
        query = request.GET.get('q', '').strip()

    if not query:
        return JsonResponse({'success': False, 'error': 'Vui lòng nhập câu hỏi.'}, status=400)

    use_rerank = str(data.get('rerank', 'true')).lower() in ('true', '1', 'yes')
    use_llm = str(data.get('use_llm', 'true')).lower() in ('true', '1', 'yes')
    use_rewrite = str(data.get('use_rewrite', 'true')).lower() in ('true', '1', 'yes')

    try:
        top_k = int(data.get('top_k', 5))
    except (ValueError, TypeError):
        top_k = 5

    try:
        requested_init = int(data.get('initial_k', 20 if use_rewrite else 35))
        initial_k = min(max(requested_init, top_k), 40)
    except (ValueError, TypeError):
        initial_k = 20 if use_rewrite else 35

    chunk_type = data.get('chunk_type') or None
    if chunk_type == 'all':
        chunk_type = None

    start_time = time.time()

    # Bước 1: Query Rewriter (Chuẩn hóa câu hỏi ngôn ngữ đời thường -> Thuật ngữ pháp lý)
    rewritten_query = None
    rewrite_duration = 0.0
    search_query = query

    if use_rewrite:
        rw_start = time.time()
        try:
            rewritten_query = rewrite_query_for_legal_search(query)
            if rewritten_query and len(rewritten_query) > 3:
                search_query = rewritten_query
        except Exception:
            rewritten_query = None
        rewrite_duration = round((time.time() - rw_start) * 1000, 1)

    # Bước 2: Tầng 1 - Bi-Encoder (BGE-M3 + pgvector)
    t1_start = time.time()
    initial_results = retrieve_with_scores(
        question=search_query,
        top_k=initial_k if use_rerank else top_k,
        chunk_type=chunk_type
    )
    t1_duration = round((time.time() - t1_start) * 1000, 1)

    initial_list = []
    seen_ids = set()
    for rank, (chunk, score) in enumerate(initial_results, 1):
        is_law = chunk.legal_document is not None
        seen_ids.add(chunk.id)
        refs = chunk.metadata.get('cross_references', [])
        if not refs:
            refs = extract_cross_references(chunk.content)

        initial_list.append({
            'id': chunk.id,
            'rank': rank,
            'score': round(float(score), 4),
            'reference': chunk.reference,
            'content': chunk.content,
            'source_type': 'law' if is_law else 'procedure',
            'source_type_label': 'Văn bản pháp luật' if is_law else 'Thủ tục hành chính',
            'source_title': chunk.legal_document.title if is_law else chunk.procedure.name,
            'source_number': chunk.legal_document.document_number if is_law else '',
            'category': chunk.procedure.category if not is_law else (chunk.legal_document.document_type or 'Luật'),
            'cross_references': format_cross_references(refs),
            'referenced_chunks': [],
        })

    reranked_list = []
    t2_duration = 0.0
    context_chunks_for_llm = []
    RELEVANCE_THRESHOLD = 0.20

    if use_rerank and initial_results:
        t2_start = time.time()
        # Tầng 2: Cross-Encoder (bge-reranker-v2-m3)
        rerank_output = rerank(
            question=search_query,
            chunks=initial_results,
            top_n=top_k
        )
        t2_duration = round((time.time() - t2_start) * 1000, 1)

        # Lọc các chunks đạt ngưỡng tin cậy >= RELEVANCE_THRESHOLD
        filtered_rerank = [item for item in rerank_output if float(item[1]) >= RELEVANCE_THRESHOLD]
        active_ids = {c.id for c, _ in filtered_rerank}

        for new_rank, (chunk, r_score) in enumerate(rerank_output, 1):
            is_law = chunk.legal_document is not None
            is_relevant = float(r_score) >= RELEVANCE_THRESHOLD
            if is_relevant:
                context_chunks_for_llm.append(chunk)

            # Tìm vị trí cũ ở bước 1
            old_rank = next((item['rank'] for item in initial_list if item['id'] == chunk.id), None)
            old_score = next((item['score'] for item in initial_list if item['id'] == chunk.id), None)

            rank_diff = (old_rank - new_rank) if old_rank else 0

            # Lấy thông tin tham chiếu chéo
            refs = chunk.metadata.get('cross_references', [])
            if not refs:
                refs = extract_cross_references(chunk.content)

            # Tự động nạp nội dung của các Điều được tham chiếu (chỉ khi chunk chính là relevant)
            resolved_chunks = []
            if refs and is_law and is_relevant:
                matched_rcs = resolve_cross_reference_chunks(
                    chunk, seen_chunk_ids=active_ids, max_refs_per_chunk=2
                )
                for rc in matched_rcs:
                    setattr(rc, 'is_cross_reference', True)
                    context_chunks_for_llm.append(rc)
                    resolved_chunks.append({
                        'id': rc.id,
                        'reference': rc.reference,
                        'source_title': rc.legal_document.title if rc.legal_document else '',
                        'source_number': rc.legal_document.document_number if rc.legal_document else '',
                        'content': rc.content,
                    })

            reranked_list.append({
                'id': chunk.id,
                'new_rank': new_rank,
                'old_rank': old_rank,
                'rank_diff': rank_diff,
                'rerank_score': round(float(r_score), 4),
                'old_score': old_score,
                'is_relevant': is_relevant,
                'reference': chunk.reference,
                'content': chunk.content,
                'source_type': 'law' if is_law else 'procedure',
                'source_type_label': 'Văn bản pháp luật' if is_law else 'Thủ tục hành chính',
                'source_title': chunk.legal_document.title if is_law else chunk.procedure.name,
                'source_number': chunk.legal_document.document_number if is_law else '',
                'category': chunk.procedure.category if not is_law else (chunk.legal_document.document_type or 'Luật'),
                'cross_references': format_cross_references(refs),
                'referenced_chunks': resolved_chunks,
            })
    else:
        context_chunks_for_llm = [c for c, s in initial_results[:top_k] if float(s) >= 0.40]

    # Bước 3: Gemini LLM Sinh câu trả lời tư vấn pháp lý
    ai_answer = None
    llm_duration = 0.0

    if use_llm and context_chunks_for_llm:
        t3_start = time.time()
        try:
            context_text = format_context_for_llm(context_chunks_for_llm)
            ai_answer = answer_legal_question(
                question=query,
                context=context_text,
                stream=False
            )
        except Exception as e:
            ai_answer = f"Không thể tạo câu trả lời tự động: {e}"
        llm_duration = round((time.time() - t3_start) * 1000, 1)

    total_duration = round((time.time() - start_time) * 1000, 1)

    return JsonResponse({
        'success': True,
        'query': query,
        'rewritten_query': rewritten_query,
        'use_rerank': use_rerank,
        'use_llm': use_llm,
        'use_rewrite': use_rewrite,
        'ai_answer': ai_answer,
        'timing': {
            'total_ms': total_duration,
            'rewrite_ms': rewrite_duration,
            'retriever_ms': t1_duration,
            'reranker_ms': t2_duration,
            'llm_ms': llm_duration,
        },
        'initial_count': len(initial_results),
        'initial_results': initial_list[:top_k] if not use_rerank else initial_list,
        'reranked_results': reranked_list,
    })


# =====================================================================
# 2. API QUẢN LÝ PHIÊN TRÒ CHUYỆN (SESSIONS & CHAT MEMORY)
# =====================================================================

@csrf_exempt
def sessions_list_api(request):
    """Lấy danh sách các phiên trò chuyện gần nhất."""
    sessions = (
        ChatSession.objects
        .annotate(msg_count=models.Count('messages'))
        .order_by('-updated_at')[:40]
    )
    data = [{
        'session_id': str(s.session_id),
        'title': s.title,
        'message_count': s.msg_count,
        'created_at': s.created_at.strftime('%H:%M %d/%m/%Y'),
        'updated_at': s.updated_at.strftime('%H:%M %d/%m/%Y'),
    } for s in sessions]
    return JsonResponse({'success': True, 'sessions': data})


@csrf_exempt
def create_session_api(request):
    """Khởi tạo phiên trò chuyện mới."""
    title = 'Cuộc trò chuyện mới'
    if request.body:
        try:
            body = json.loads(request.body.decode('utf-8'))
            if body.get('title'):
                title = body.get('title').strip()[:200]
        except Exception:
            pass

    session = ChatSession.objects.create(title=title)
    return JsonResponse({
        'success': True,
        'session_id': str(session.session_id),
        'title': session.title,
        'created_at': session.created_at.strftime('%H:%M %d/%m/%Y'),
    })


@csrf_exempt
def session_detail_api(request, session_id):
    """Lấy chi tiết lịch sử tin nhắn của một phiên, hoặc cập nhật tiêu đề phiên."""
    session = ChatSession.objects.filter(session_id=session_id).first()
    if not session:
        return JsonResponse({'success': False, 'error': 'Không tìm thấy phiên trò chuyện'}, status=404)

    # Cập nhật tiêu đề phiên chat
    if request.method in ('POST', 'PUT', 'PATCH'):
        try:
            body = json.loads(request.body.decode('utf-8')) if request.body else {}
            new_title = body.get('title', '').strip()
            if new_title:
                session.title = new_title[:200]
                session.save(update_fields=['title'])
                return JsonResponse({
                    'success': True,
                    'session': {
                        'session_id': str(session.session_id),
                        'title': session.title,
                        'created_at': session.created_at.strftime('%H:%M %d/%m/%Y'),
                    }
                })
        except Exception as e:
            return JsonResponse({'success': False, 'error': str(e)}, status=400)

    messages = session.messages.order_by('created_at')
    msg_data = [{
        'id': m.id,
        'sender': m.sender,
        'content': m.content,
        'rewritten_query': m.rewritten_query,
        'sources': m.sources or [],
        'timing': m.timing or {},
        'rating': m.rating,
        'feedback_comment': m.feedback_comment,
        'created_at': m.created_at.strftime('%H:%M %d/%m/%Y'),
    } for m in messages]

    return JsonResponse({
        'success': True,
        'session': {
            'session_id': str(session.session_id),
            'title': session.title,
            'created_at': session.created_at.strftime('%H:%M %d/%m/%Y'),
        },
        'messages': msg_data,
    })


@csrf_exempt
def message_feedback_api(request, message_id):
    """Ghi nhận đánh giá (Like/Dislike) và nhận xét của người dùng cho tin nhắn."""
    if request.method != 'POST':
        return JsonResponse({'success': False, 'error': 'Method not allowed'}, status=405)

    msg = ChatMessage.objects.filter(id=message_id).first()
    if not msg:
        return JsonResponse({'success': False, 'error': 'Không tìm thấy tin nhắn'}, status=404)

    data = {}
    if request.body:
        try:
            data = json.loads(request.body.decode('utf-8'))
        except Exception:
            pass

    rating = data.get('rating')
    comment = data.get('comment', '')

    if rating is not None:
        try:
            msg.rating = int(rating)
        except (ValueError, TypeError):
            msg.rating = None
    else:
        msg.rating = None

    if comment is not None:
        msg.feedback_comment = str(comment).strip()

    msg.save(update_fields=['rating', 'feedback_comment'])
    return JsonResponse({
        'success': True,
        'message_id': msg.id,
        'rating': msg.rating,
        'feedback_comment': msg.feedback_comment,
    })


@csrf_exempt
def delete_session_api(request, session_id):
    """Xóa một phiên trò chuyện."""
    session = ChatSession.objects.filter(session_id=session_id).first()
    if not session:
        return JsonResponse({'success': False, 'error': 'Không tìm thấy phiên trò chuyện'}, status=404)
    session.delete()
    return JsonResponse({'success': True})


@csrf_exempt
def chunk_detail_api(request, chunk_id):
    """Lấy thông tin chi tiết một chunk pháp lý phục vụ Citation Drawer."""
    chunk = (
        DocumentChunk.objects
        .select_related('legal_document', 'procedure')
        .filter(id=chunk_id)
        .first()
    )
    if not chunk:
        return JsonResponse({'success': False, 'error': 'Không tìm thấy căn cứ pháp lý'}, status=404)

    is_law = chunk.legal_document is not None
    doc_info = None
    proc_info = None

    if is_law:
        doc = chunk.legal_document
        raw_url = doc.source_url or ''
        if raw_url and 'vbpl.vn/van-ban/' in raw_url and '/trung-uong/' not in raw_url:
            norm_url = raw_url.replace('vbpl.vn/van-ban/', 'vbpl.vn/van-ban/trung-uong/')
        else:
            norm_url = raw_url

        doc_info = {
            'title': doc.title,
            'document_number': doc.document_number,
            'document_type': doc.document_type,
            'effective_date': doc.effective_date.strftime('%d/%m/%Y') if doc.effective_date else None,
            'status': doc.status,
            'source_url': norm_url,
        }
    elif chunk.procedure:
        proc = chunk.procedure
        proc_info = {
            'name': proc.name,
            'code': proc.procedure_code,
            'category': proc.category,
            'submission_place': proc.submission_place,
            'fee': proc.fee,
            'processing_time': proc.processing_time,
            'level': proc.level,
            'source_url': proc.source_url,
        }

    refs = chunk.metadata.get('cross_references', [])
    if not refs:
        refs = extract_cross_references(chunk.content)

    return JsonResponse({
        'success': True,
        'chunk': {
            'id': chunk.id,
            'reference': chunk.reference,
            'content': chunk.content,
            'chunk_type': chunk.chunk_type,
            'legal_document': doc_info,
            'procedure': proc_info,
            'cross_references': format_cross_references(refs),
        }
    })


# =====================================================================
# 3. STREAMING CHAT API (SERVER-SENT EVENTS - SSE)
# =====================================================================

def sse_event(event_name: str, data: dict) -> str:
    """Format một Server-Sent Event chuẩn."""
    return f"event: {event_name}\ndata: {json.dumps(data, ensure_ascii=False)}\n\n"


@csrf_exempt
def chat_stream_api(request):
    """
    API hội thoại trực tiếp dạng Streaming SSE (Server-Sent Events).
    
    Quy trình:
    1. Tiếp nhận câu hỏi & ID phiên.
    2. Đọc lịch sử hội thoại gần nhất (Multi-turn Chat Memory).
    3. Query Rewriter: Chuẩn hóa ngữ cảnh và đối tượng ngầm định.
    4. Retriever (BGE-M3) + Reranker (Cross-Encoder) + Tham chiếu chéo.
    5. Phát event 'sources' chứa danh sách các căn cứ pháp lý.
    6. Gọi Gemini stream và phát liên tục các event 'token'.
    7. Lưu trữ tin nhắn User & Bot vào PostgreSQL và phát event 'done'.
    """
    data = {}
    if request.body:
        try:
            data = json.loads(request.body.decode('utf-8'))
        except Exception:
            pass

    if not data:
        if request.method == 'POST' and request.POST:
            data = request.POST.dict()
        else:
            data = request.GET.dict()

    user_query = data.get('q', '').strip()
    if not user_query:
        user_query = request.GET.get('q', '').strip()

    if not user_query:
        return JsonResponse({'success': False, 'error': 'Vui lòng nhập câu hỏi.'}, status=400)

    session_id = data.get('session_id') or request.GET.get('session_id')
    use_rerank = str(data.get('rerank', 'true')).lower() in ('true', '1', 'yes')
    use_rewrite = str(data.get('use_rewrite', 'true')).lower() in ('true', '1', 'yes')

    try:
        top_k = int(data.get('top_k', 5))
    except (ValueError, TypeError):
        top_k = 5

    try:
        requested_init = int(data.get('initial_k', 20 if use_rewrite else 35))
        initial_k = min(max(requested_init, top_k), 40)
    except (ValueError, TypeError):
        initial_k = 20 if use_rewrite else 35

    def _generate_events():
        start_time = time.time()

        # 1. Tìm hoặc tạo phiên trò chuyện
        session = None
        if session_id:
            session = ChatSession.objects.filter(session_id=session_id).first()

        is_new_session = False
        if not session:
            is_new_session = True
            first_title = user_query[:45] + ('...' if len(user_query) > 45 else '')
            session = ChatSession.objects.create(title=first_title)

        yield sse_event('session', {
            'session_id': str(session.session_id),
            'title': session.title,
            'is_new': is_new_session,
        })

        # 2. Lấy lịch sử hội thoại gần nhất (Chat Memory)
        recent_msgs = list(session.messages.order_by('-created_at')[:4])
        recent_msgs.reverse()
        chat_history = [{'sender': m.sender, 'content': m.content} for m in recent_msgs]

        # 3. Query Rewriter (Chuẩn hóa câu hỏi kết hợp ngữ cảnh lịch sử)
        rewritten_query = None
        search_query = user_query
        rw_start = time.time()

        if use_rewrite:
            try:
                rewritten_query = rewrite_query_for_legal_search(user_query, chat_history=chat_history)
                if rewritten_query and len(rewritten_query) > 3:
                    search_query = rewritten_query
            except Exception as e:
                logger.warning("Lỗi khi rewrite query: %s", e)
                rewritten_query = None

        rw_duration = round((time.time() - rw_start) * 1000, 1)

        yield sse_event('rewrite', {
            'original': user_query,
            'rewritten': rewritten_query,
            'duration_ms': rw_duration,
        })

        # 4. Tầng 1: Retriever (BGE-M3 + pgvector)
        t1_start = time.time()
        initial_results = retrieve_with_scores(
            question=search_query,
            top_k=initial_k if use_rerank else top_k,
        )
        t1_duration = round((time.time() - t1_start) * 1000, 1)

        # 5. Tầng 2: Reranker (Cross-Encoder) + Tham chiếu chéo
        t2_start = time.time()
        context_chunks = []
        sources_payload = []
        RELEVANCE_THRESHOLD = 0.20  # Ngưỡng tin cậy tối thiểu của Cross-Encoder Reranker

        if use_rerank and initial_results:
            rerank_output = rerank(
                question=search_query,
                chunks=initial_results,
                top_n=top_k,
            )
            t2_duration = round((time.time() - t2_start) * 1000, 1)

            # Lọc chỉ các chunks có độ liên quan >= RELEVANCE_THRESHOLD
            # Nếu điểm cao nhất < 0.20 -> Câu hỏi ngoại vi (Out-of-domain) -> Không nạp căn cứ rác
            filtered_rerank = [item for item in rerank_output if float(item[1]) >= RELEVANCE_THRESHOLD]

            if not filtered_rerank:
                logger.info("Câu hỏi ngoại vi / Out-of-domain (rerank score < %s): %s", RELEVANCE_THRESHOLD, user_query)
                context_chunks = []
                sources_payload = []
            else:
                active_ids = {c.id for c, _ in filtered_rerank}

                for rank, (chunk, r_score) in enumerate(filtered_rerank, 1):
                    is_law = chunk.legal_document is not None
                    context_chunks.append(chunk)

                    source_item = {
                        'id': chunk.id,
                        'rank': rank,
                        'score': round(float(r_score), 4),
                        'reference': chunk.reference,
                        'source_type': 'law' if is_law else 'procedure',
                        'source_type_label': 'Văn bản pháp luật' if is_law else 'Thủ tục hành chính',
                        'source_title': chunk.legal_document.title if is_law else chunk.procedure.name,
                        'source_number': chunk.legal_document.document_number if is_law else '',
                        'category': chunk.procedure.category if not is_law else (chunk.legal_document.document_type or 'Luật'),
                        'snippet': chunk.content[:220] + ('...' if len(chunk.content) > 220 else ''),
                        'is_cross_reference': False,
                    }
                    sources_payload.append(source_item)

                    # Nạp tham chiếu chéo (Cross-Reference)
                    if is_law:
                        refs = chunk.metadata.get('cross_references', [])
                        if not refs:
                            refs = extract_cross_references(chunk.content)
                        if refs:
                            matched_rcs = resolve_cross_reference_chunks(
                                chunk, seen_chunk_ids=active_ids, max_refs_per_chunk=2
                            )
                            for rc in matched_rcs:
                                setattr(rc, 'is_cross_reference', True)
                                context_chunks.append(rc)
                                sources_payload.append({
                                    'id': rc.id,
                                    'rank': None,
                                    'score': None,
                                    'reference': rc.reference,
                                    'source_type': 'law',
                                    'source_type_label': 'Văn bản pháp luật',
                                    'source_title': rc.legal_document.title if rc.legal_document else '',
                                    'source_number': rc.legal_document.document_number if rc.legal_document else '',
                                    'category': rc.legal_document.document_type if rc.legal_document else 'Luật',
                                    'snippet': rc.content[:220] + ('...' if len(rc.content) > 220 else ''),
                                    'is_cross_reference': True,
                                })
        else:
            t2_duration = 0.0
            filtered_initial = [item for item in initial_results if float(item[1]) >= 0.40]
            for rank, (chunk, sim_score) in enumerate(filtered_initial[:top_k], 1):
                is_law = chunk.legal_document is not None
                context_chunks.append(chunk)
                sources_payload.append({
                    'id': chunk.id,
                    'rank': rank,
                    'score': round(float(sim_score), 4),
                    'reference': chunk.reference,
                    'source_type': 'law' if is_law else 'procedure',
                    'source_type_label': 'Văn bản pháp luật' if is_law else 'Thủ tục hành chính',
                    'source_title': chunk.legal_document.title if is_law else chunk.procedure.name,
                    'source_number': chunk.legal_document.document_number if is_law else '',
                    'category': chunk.procedure.category if not is_law else (chunk.legal_document.document_type or 'Luật'),
                    'snippet': str(chunk.content)[:220] + ('...' if len(str(chunk.content)) > 220 else ''),
                    'is_cross_reference': False,
                })

        # Phát event thông báo các căn cứ pháp lý đã được chọn
        yield sse_event('sources', {
            'sources': sources_payload,
            'timing': {
                'retriever_ms': t1_duration,
                'reranker_ms': t2_duration,
            }
        })

        # 6. Chuẩn bị context và gọi Gemini Streaming
        context_text = format_context_for_llm(context_chunks)
        llm_prompt = f"""[NGỮ CẢNH TÀI LIỆU PHÁP LUẬT VÀ THỦ TỤC ĐÃ ĐƯỢC TRA CỨU]:
{context_text}

---
[CÂU HỎI CỦA NGƯỜI DÙNG]:
{user_query}

---
Hãy căn cứ nghiêm ngặt vào các thông tin trong phần [NGỮ CẢNH TÀI LIỆU] ở trên để trả lời đầy đủ, chính xác, có trích dẫn điều khoản luật rõ ràng cho người dùng:"""

        full_answer_parts = []
        t3_start = time.time()

        try:
            stream_gen = ask_gemini_stream(
                prompt=llm_prompt,
                system_instruction=LEGAL_SYSTEM_PROMPT,
                temperature=0.2,
            )
            for chunk_text in stream_gen:
                if chunk_text:
                    full_answer_parts.append(chunk_text)
                    yield sse_event('token', {'text': chunk_text})
        except Exception as e:
            err_msg = f"\n[Lỗi kết nối Gemini: {e}]"
            full_answer_parts.append(err_msg)
            yield sse_event('token', {'text': err_msg})

        llm_duration = round((time.time() - t3_start) * 1000, 1)
        total_duration = round((time.time() - start_time) * 1000, 1)
        full_answer = "".join(full_answer_parts)

        # Kiểm tra nếu câu trả lời của bot nói rõ chưa tìm thấy quy định / ngoài phạm vi CSDL
        is_not_found = any(phrase in full_answer.lower() for phrase in [
            'chưa tìm thấy quy định',
            'chưa tìm thấy thông tin',
            'không tìm thấy thông tin',
            'không tìm thấy quy định',
            'hệ thống chưa tìm thấy',
            'chưa có thông tin về vấn đề này trong tài liệu',
            'chưa tìm thấy chi tiết'
        ])
        if is_not_found:
            sources_payload = []
            yield sse_event('sources', {
                'sources': [],
                'timing': {
                    'retriever_ms': t1_duration,
                    'reranker_ms': t2_duration,
                }
            })

        # 7. Lưu tin nhắn vào Database (Chat Memory)
        try:
            # Lưu tin nhắn người dùng
            user_msg = ChatMessage.objects.create(
                session=session,
                sender='user',
                content=user_query,
            )

            # Lưu tin nhắn bot kèm căn cứ và thời gian
            bot_msg = ChatMessage.objects.create(
                session=session,
                sender='bot',
                content=full_answer,
                rewritten_query=rewritten_query,
                sources=sources_payload,
                timing={
                    'total_ms': total_duration,
                    'rewrite_ms': rw_duration,
                    'retriever_ms': t1_duration,
                    'reranker_ms': t2_duration,
                    'llm_ms': llm_duration,
                }
            )

            # Cập nhật thời điểm phiên và tiêu đề nếu là phiên mới
            if is_new_session:
                first_line = user_query[:40] + ('...' if len(user_query) > 40 else '')
                session.title = first_line
            session.save(update_fields=['title', 'updated_at'])

            msg_id = bot_msg.id
        except Exception as e:
            logger.error("Lỗi lưu trữ tin nhắn chat: %s", e)
            msg_id = None

        # 8. Phát event hoàn tất
        yield sse_event('done', {
            'message_id': msg_id,
            'session_id': str(session.session_id),
            'sources': sources_payload,
            'timing': {
                'total_ms': total_duration,
                'rewrite_ms': rw_duration,
                'retriever_ms': t1_duration,
                'reranker_ms': t2_duration,
                'llm_ms': llm_duration,
            }
        })

    def event_stream():
        try:
            for event in _generate_events():
                yield event
        finally:
            connection.close()

    response = StreamingHttpResponse(event_stream(), content_type='text/event-stream; charset=utf-8')
    response['Cache-Control'] = 'no-cache'
    response['X-Accel-Buffering'] = 'no'
    return response

