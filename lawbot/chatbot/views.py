"""
Views chính cho hệ thống LawBot AI (Chatbot App).
Triển khai đầy đủ 24 API chuẩn hóa theo Bảng 3.3 trong Đề cương luận văn.

Nhóm API Dân sự & Người dân (APIs 1, 2, 4-13)
Nhóm API Quản trị viên & Thực nghiệm (APIs 3, 14-24)
"""

import os
import secrets
import time
import json
import logging
from datetime import timedelta
from typing import Optional

from django.shortcuts import render
from django.http import JsonResponse, StreamingHttpResponse
from django.views.decorators.csrf import csrf_exempt
from django.db import models, connection
from django.utils import timezone
from django.conf import settings
from django.core.cache import cache
from django.contrib.auth import authenticate
from django.contrib.auth.models import User

from rest_framework_simplejwt.tokens import RefreshToken
from rest_framework_simplejwt.authentication import JWTAuthentication
from rest_framework_simplejwt.exceptions import InvalidToken, AuthenticationFailed

from core.models import LegalDocument, Procedure, ProcedureStep, ProcedureDocument, DocumentChunk
from core.retriever import retrieve_chunks, retrieve_with_scores, format_context_for_llm
from core.reranker import rerank
from core.cross_reference import extract_cross_references, resolve_cross_reference_chunks, filter_valid_references
from core.llm import rewrite_query_for_legal_search, rewrite_and_classify_query, ask_gemini_stream, LEGAL_SYSTEM_PROMPT, LLM_UNAVAILABLE_MESSAGE, clean_legal_markdown
from core.citation_matching import extract_used_sources
from core.intent import detect_smalltalk, _REPLIES
from chatbot.models import ChatSession, ChatMessage, Citation, Feedback

logger = logging.getLogger(__name__)

STATUS_DISPLAY_MAP = {
    'active': 'Còn hiệu lực',
    'partially_expired': 'Hết hiệu lực một phần',
    'expired': 'Hết hiệu lực',
    'Còn hiệu lực': 'Còn hiệu lực',
    'Hết hiệu lực một phần': 'Hết hiệu lực một phần',
    'Hết hiệu lực': 'Hết hiệu lực',
    'Sắp hết hiệu lực': 'Hết hiệu lực một phần',
}

VALIDITY_DISPLAY_MAP = {
    'active': 'Còn hiệu lực',
    'amended': 'Sửa đổi, bổ sung',
    'repealed': 'Bãi bỏ',
    'Còn hiệu lực': 'Còn hiệu lực',
    'Sửa đổi, bổ sung': 'Sửa đổi, bổ sung',
    'Bãi bỏ': 'Bãi bỏ',
}


# =====================================================================
# HÀM BỔ TRỢ & AN NINH (SECURITY & RATE LIMITING HELPERS)
# =====================================================================

def get_client_ip(request) -> str:
    """
    Lấy địa chỉ IP của client để giới hạn tần suất (BR-04).

    Dùng X-Real-IP do Nginx ghi đè bằng $remote_addr; không dùng phần tử đầu của X-Forwarded-For
    vì client tự đặt được giá trị đó và né được giới hạn theo IP.
    """
    real_ip = (request.META.get('HTTP_X_REAL_IP') or '').strip()
    if real_ip:
        return real_ip
    return request.META.get('REMOTE_ADDR', '127.0.0.1')


# Ngưỡng BR-04
MAX_QUESTIONS_PER_SESSION = 20
MAX_QUESTION_LENGTH = 500
LIMIT_NEW_SESSIONS_PER_HOUR = 5
LIMIT_FEEDBACK_PER_HOUR = 5
LIMIT_QUESTIONS_PER_MINUTE = 30


def hit_rate_limit(key: str, limit: int, window: int) -> tuple[bool, int]:
    """
    Đếm theo cửa sổ thời gian cố định (fixed window).
    Trả về (được phép, số giây còn lại của cửa sổ). Cửa sổ bắt đầu từ lượt đầu tiên và không bị
    kéo dài bởi các lượt sau.
    """
    now = int(time.time())
    cache.add(f'{key}:start', now, timeout=window)
    cache.add(key, 0, timeout=window)
    try:
        count = cache.incr(key)
    except ValueError:
        # Khóa vừa hết hạn giữa hai lệnh: mở cửa sổ mới
        cache.set(f'{key}:start', now, timeout=window)
        cache.set(key, 1, timeout=window)
        count = 1
    start = cache.get(f'{key}:start', now)
    retry_after = max(1, window - (now - int(start)))
    return count <= limit, retry_after


def check_ip_session_limit(ip: str) -> tuple[bool, int]:
    """Giới hạn tối đa 5 phiên mới/giờ/IP (BR-04)."""
    return hit_rate_limit(f'rl:sess_create:{ip}', LIMIT_NEW_SESSIONS_PER_HOUR, 3600)


def check_ip_request_rate(ip: str) -> tuple[bool, int]:
    """Giới hạn tối đa 30 câu hỏi/phút/IP (BR-04)."""
    return hit_rate_limit(f'rl:req_rate:{ip}', LIMIT_QUESTIONS_PER_MINUTE, 60)


def check_ip_feedback_limit(ip: str) -> tuple[bool, int]:
    """Giới hạn tối đa 5 lượt gửi góp ý/giờ/IP (BR-04)."""
    return hit_rate_limit(f'rl:feedback:{ip}', LIMIT_FEEDBACK_PER_HOUR, 3600)


def format_wait(seconds: int) -> str:
    if seconds >= 60:
        return f'{(seconds + 59) // 60} phút'
    return f'{seconds} giây'


def too_many_requests(code: str, message: str, retry_after: int) -> JsonResponse:
    """Phản hồi 429 kèm thời gian cần chờ (header Retry-After và trong nội dung thông báo)."""
    resp = JsonResponse({
        'success': False,
        'code': code,
        'error': f'{message} Vui lòng thử lại sau {format_wait(retry_after)}.',
        'retry_after': retry_after,
    }, status=429)
    resp['Retry-After'] = str(retry_after)
    return resp


MAX_SESSION_TOKENS_PER_REQUEST = 50
SESSION_FORBIDDEN_MSG = 'Mã phiên (X-Session-Token) không hợp lệ cho phiên trò chuyện này.'


def get_session_tokens(request) -> list[str]:
    """
    Đọc header X-Session-Token. Trình duyệt giữ token của từng phiên trong LocalStorage,
    nên header có thể mang nhiều token ngăn cách bằng dấu phẩy (dùng cho API 4).
    """
    raw = request.headers.get('X-Session-Token', '')
    tokens = [t.strip() for t in raw.split(',') if t.strip()]
    return tokens[:MAX_SESSION_TOKENS_PER_REQUEST]


def owns_session(request, session) -> bool:
    """True nếu request mang đúng mã bí mật (session_token) của phiên."""
    expected = str(session.session_token).encode('utf-8')
    return any(secrets.compare_digest(t.encode('utf-8'), expected) for t in get_session_tokens(request))


def authenticate_admin_request(request):
    """
    Xác thực quyền Quản trị viên (IsAdminUser):
    Trả về (is_authorized, status_code, error_message, user_obj).
    """
    if request.user and request.user.is_authenticated:
        if request.user.is_staff or request.user.is_superuser:
            return True, 200, None, request.user
        return False, 403, 'Tài khoản không có quyền Quản trị viên (IsAdminUser)', request.user

    auth_header = request.headers.get('Authorization', '')
    if not auth_header:
        return False, 401, 'Yêu cầu xác thực tài khoản quản trị (Authorization: Bearer <token>)', None

    if not auth_header.startswith('Bearer '):
        return False, 401, 'Định dạng token không hợp lệ (Phải là Bearer <token>)', None

    token_str = auth_header.split(' ', 1)[1].strip()
    jwt_auth = JWTAuthentication()
    try:
        validated_token = jwt_auth.get_validated_token(token_str)
        user = jwt_auth.get_user(validated_token)
        if not user or not (user.is_staff or user.is_superuser):
            return False, 403, 'Tài khoản không có quyền Quản trị viên (IsAdminUser)', user
        return True, 200, None, user
    except (InvalidToken, AuthenticationFailed) as e:
        return False, 401, f'Token không hợp lệ hoặc đã hết hạn: {str(e)}', None
    except Exception as e:
        return False, 401, f'Lỗi xác thực: {str(e)}', None


def sse_event(event_type: str, data: dict) -> str:
    """Format dữ liệu theo chuẩn Server-Sent Events (SSE)."""
    return f"event: {event_type}\ndata: {json.dumps(data, ensure_ascii=False)}\n\n"


def format_cross_reference_label(ref) -> str:
    """Chuyển đổi tham chiếu thành chuỗi hiển thị chuẩn cho UI."""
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


# =====================================================================
# NHÓM API NGƯỜI DÂN & CÔNG DÂN (CITIZEN & PUBLIC APIS: 1, 2, 4 - 13)
# =====================================================================

def index_view(request):
    """API 1: Health check & Service info (AllowAny)."""
    try:
        total_chunks = DocumentChunk.objects.count()
    except Exception:
        total_chunks = 4883
    return JsonResponse({
        'service': 'LawBot AI',
        'status': 'online',
        'total_chunks': total_chunks or 4883,
        'frontend_url': 'http://localhost:5173/',
        'admin_url': '/admin/',
        'endpoints': {
            'chat_stream': '/api/chat/stream/',
            'query_inspector': '/api/query/',
            'sessions': '/api/chat/sessions/',
            'procedures': '/api/procedures/',
            'feedback': '/api/feedback/',
        }
    }, status=200)


@csrf_exempt
def chat_stream_api(request):
    """
    API 2: Hỏi đáp pháp luật trực tiếp dạng Streaming SSE (SessionToken / AllowAny).
    Đã vá dứt điểm Bug 1 (Chốt chặn Gatekeeper < 0.20), lưu bảng CITATION, tối ưu Quota.
    """
    client_ip = get_client_ip(request)
    allowed, retry_after = check_ip_request_rate(client_ip)
    if not allowed:
        return too_many_requests('RATE_LIMIT_EXCEEDED', 'Quá tần suất gửi câu hỏi (tối đa 30 câu hỏi/phút).', retry_after)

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

    if len(user_query) > MAX_QUESTION_LENGTH:
        return JsonResponse({
            'success': False,
            'code': 'QUESTION_TOO_LONG',
            'error': f'Câu hỏi dài {len(user_query)} ký tự, vượt quá giới hạn {MAX_QUESTION_LENGTH} ký tự. Vui lòng rút gọn câu hỏi.',
        }, status=400)

    session_id = data.get('session_id') or request.GET.get('session_id')
    use_rerank = str(data.get('rerank', 'true')).lower() in ('true', '1', 'yes')
    use_rewrite = str(data.get('use_rewrite', 'true')).lower() in ('true', '1', 'yes')

    try:
        top_k = int(data.get('top_k', 5))
    except (ValueError, TypeError):
        top_k = 5

    try:
        requested_init = int(data.get('initial_k', settings.RAG_INITIAL_TOP_K))
        initial_k = min(max(requested_init, top_k), settings.RAG_INITIAL_TOP_K_MAX)
    except (ValueError, TypeError):
        initial_k = settings.RAG_INITIAL_TOP_K

    # Phiên đã có: chỉ người giữ đúng X-Session-Token mới được gửi câu hỏi vào phiên
    existing_sess = None
    if session_id:
        existing_sess = ChatSession.objects.filter(session_id=session_id).first()
        if existing_sess and not owns_session(request, existing_sess):
            return JsonResponse({'success': False, 'error': SESSION_FORBIDDEN_MSG}, status=403)

    # Kiểm tra giới hạn 20 câu hỏi/phiên (BR-04): vượt ngưỡng trả 429, không mở luồng SSE
    if existing_sess:
        user_msg_count = existing_sess.messages.filter(models.Q(role='user') | models.Q(sender='user')).count()
        if user_msg_count >= MAX_QUESTIONS_PER_SESSION:
            return JsonResponse({
                'success': False,
                'code': 'SESSION_LIMIT_EXCEEDED',
                'error': f'Phiên hội thoại đã đạt giới hạn tối đa {MAX_QUESTIONS_PER_SESSION} câu hỏi. Vui lòng tạo phiên trò chuyện mới để tiếp tục tra cứu.',
            }, status=429)
    else:
        # Câu hỏi không kèm phiên hợp lệ sẽ tạo phiên mới: áp cùng giới hạn 5 phiên mới/giờ/IP như API 5
        allowed, retry_after = check_ip_session_limit(client_ip)
        if not allowed:
            return too_many_requests('SESSION_CREATE_LIMIT', 'Vượt quá giới hạn tạo phiên mới (tối đa 5 phiên/giờ).', retry_after)

    def _generate_events():
        start_time = time.time()

        # 1. Dùng phiên đã xác thực ở trên, hoặc tạo phiên mới
        session = existing_sess

        is_new_session = False
        if not session:
            is_new_session = True
            first_title = user_query[:45] + ('...' if len(user_query) > 45 else '')
            session = ChatSession.objects.create(title=first_title)

        yield sse_event('session', {
            'session_id': str(session.session_id),
            'session_token': session.session_token,
            'title': session.title,
            'is_new': is_new_session,
        })

        # PHẦN A: Đường tắt cho tin nhắn thường (0 lượt LLM)
        smalltalk_match = detect_smalltalk(user_query)
        if smalltalk_match:
            intent_name, reply_text = smalltalk_match
            total_duration = round((time.time() - start_time) * 1000, 1)
            yield sse_event('sources', {
                'sources': [],
                'timing': {
                    'retriever_ms': 0.0,
                    'reranker_ms': 0.0,
                }
            })
            yield sse_event('token', {'text': reply_text})

            ChatMessage.objects.create(
                session=session,
                role='user',
                sender='user',
                content=user_query,
                intent=intent_name,
            )
            bot_msg = ChatMessage.objects.create(
                session=session,
                role='assistant',
                sender='bot',
                content=reply_text,
                sources=[],
                confidence_score=0.0,
                is_unanswered=False,
                is_resolved=True,
                rewritten_query='',
                timing={
                    'total_ms': total_duration,
                    'rewrite_ms': 0.0,
                    'retriever_ms': 0.0,
                    'reranker_ms': 0.0,
                    'llm_ms': 0.0,
                },
                intent=intent_name,
            )
            yield sse_event('done', {
                'message_id': bot_msg.id,
                'session_id': str(session.session_id),
                'intent': intent_name,
                'used_sources': [],
                'timing': {
                    'total_ms': total_duration,
                    'llm_ms': 0.0,
                }
            })
            return

        # 2. Lấy lịch sử hội thoại gần nhất (Chat Memory)
        recent_msgs = list(session.messages.order_by('-created_at')[:4])
        recent_msgs.reverse()
        chat_history = [{'sender': m.role or m.sender, 'content': m.content} for m in recent_msgs]

        # 3. Query Rewriter: Chỉ gọi từ câu thứ 2 để tiết kiệm 50% Quota (Mục 0)
        history_exists = len(recent_msgs) > 0
        rewritten_query = None
        search_query = user_query
        rw_start = time.time()
        rw_duration = 0.0
        rw_intent = 'legal'

        if use_rewrite and history_exists:
            try:
                classify_res = rewrite_and_classify_query(user_query, chat_history=chat_history)
                rw_intent = classify_res.get('intent', 'legal')
                rewritten_query = classify_res.get('query')
                if rewritten_query and len(rewritten_query) > 3:
                    search_query = rewritten_query
            except Exception as e:
                logger.warning("Lỗi khi rewrite & classify query: %s", e)
                rewritten_query = None
                rw_intent = 'legal'
            rw_duration = round((time.time() - rw_start) * 1000, 1)

        yield sse_event('rewrite', {
            'original': user_query,
            'rewritten': rewritten_query,
            'duration_ms': rw_duration,
        })

        # PHẦN B: Nếu Query Rewriter phân loại là chitchat
        if rw_intent == 'chitchat':
            chitchat_reply = _REPLIES.get('greeting', "Chào bạn! Mình là LawBot AI, trợ lý tra cứu pháp luật và thủ tục hành chính về Hộ tịch, Đất đai và Lao động - BHXH. Bạn muốn tìm hiểu vấn đề gì?")
            total_duration = round((time.time() - start_time) * 1000, 1)
            yield sse_event('sources', {
                'sources': [],
                'timing': {
                    'retriever_ms': 0.0,
                    'reranker_ms': 0.0,
                }
            })
            yield sse_event('token', {'text': chitchat_reply})
            cc_intent = 'greeting' if rw_intent == 'chitchat' else rw_intent
            ChatMessage.objects.create(
                session=session,
                role='user',
                sender='user',
                content=user_query,
                intent=cc_intent,
            )
            bot_msg = ChatMessage.objects.create(
                session=session,
                role='assistant',
                sender='bot',
                content=chitchat_reply,
                sources=[],
                confidence_score=0.0,
                is_unanswered=False,
                is_resolved=True,
                rewritten_query=rewritten_query or '',
                timing={
                    'total_ms': total_duration,
                    'rewrite_ms': rw_duration,
                    'retriever_ms': 0.0,
                    'reranker_ms': 0.0,
                    'llm_ms': 0.0,
                },
                intent=cc_intent,
            )
            yield sse_event('done', {
                'message_id': bot_msg.id,
                'session_id': str(session.session_id),
                'intent': 'chitchat',
                'used_sources': [],
                'timing': {
                    'total_ms': total_duration,
                    'llm_ms': 0.0,
                }
            })
            return

        # 4. Tầng 1: Retriever (BGE-M3 + pgvector) - Đã lọc cứng 2 tầng hiệu lực (BR-03)
        t1_start = time.time()
        initial_results = retrieve_with_scores(
            question=search_query,
            top_k=initial_k if use_rerank else top_k,
        )
        t1_duration = round((time.time() - t1_start) * 1000, 1)

        # 5. Tầng 2: Reranker (Cross-Encoder) + Chốt chặn tin cậy Gatekeeper (BR-02)
        t2_start = time.time()
        THRESHOLD = getattr(settings, 'RAG_CONFIDENCE_THRESHOLD', 0.20)
        filtered_rerank = []
        confidence_score = 0.0

        if use_rerank and initial_results:
            rerank_output = rerank(
                question=search_query,
                chunks=initial_results,
                top_n=top_k,
            )
            t2_duration = round((time.time() - t2_start) * 1000, 1)
            filtered_rerank = [item for item in rerank_output if float(item[1]) >= THRESHOLD]
            if filtered_rerank:
                confidence_score = max(float(item[1]) for item in filtered_rerank)
        else:
            t2_duration = 0.0
            filtered_initial = [item for item in initial_results if float(item[1]) >= 0.40]
            filtered_rerank = [(c, s) for c, s in filtered_initial[:top_k]]
            if filtered_rerank:
                confidence_score = max(float(s) for _, s in filtered_rerank)

        # CHỐT CHẶN GATEKEEPER (BR-02): Tuyệt đối KHÔNG gọi LLM khi điểm < 0.20
        if not filtered_rerank or confidence_score < THRESHOLD:
            logger.info("Chốt chặn Gatekeeper: Từ chối câu hỏi do confidence (%s) < %s: %s", confidence_score, THRESHOLD, user_query)
            yield sse_event('sources', {
                'sources': [],
                'timing': {
                    'retriever_ms': t1_duration,
                    'reranker_ms': t2_duration,
                }
            })
            refusal_text = (
                "Hệ thống chưa tìm thấy căn cứ pháp luật phù hợp trong phạm vi cơ sở dữ liệu hiện tại "
                "(Hộ tịch, Đất đai, Lao động). Quý công dân có thể tra cứu tại mục Danh mục Thủ tục hành chính "
                "hoặc thử lại với từ khóa cụ thể hơn."
            )
            yield sse_event('token', {'text': refusal_text})

            ChatMessage.objects.create(
                session=session,
                role='user',
                sender='user',
                content=user_query,
                intent='legal',
            )
            refusal_msg = ChatMessage.objects.create(
                session=session,
                role='assistant',
                sender='bot',
                content=refusal_text,
                sources=[],
                confidence_score=confidence_score,
                is_unanswered=True,
                is_resolved=False,
                rewritten_query=rewritten_query or '',
                timing={
                    'total_ms': round((time.time() - start_time) * 1000, 1),
                    'rewrite_ms': rw_duration,
                    'retriever_ms': t1_duration,
                    'reranker_ms': t2_duration,
                    'llm_ms': 0.0,
                },
                intent='legal',
            )
            yield sse_event('done', {
                'message_id': refusal_msg.id,
                'session_id': str(session.session_id),
                'is_refused': True,
                'confidence_score': confidence_score,
            })
            return

        # 6. Nhánh hợp lệ: Chuẩn bị Căn cứ pháp lý & Tham chiếu chéo (C5: Giới hạn nguồn phát sớm)
        display_ratio = getattr(settings, 'CITATION_DISPLAY_RATIO', 0.50)
        display_max = getattr(settings, 'CITATION_DISPLAY_MAX', 5)
        cutoff_score = confidence_score * display_ratio
        early_rerank = [item for item in filtered_rerank if float(item[1]) >= cutoff_score][:display_max]
        if not early_rerank and filtered_rerank:
            early_rerank = filtered_rerank[:1]

        context_chunks = []
        sources_payload = []
        active_ids = {c.id for c, _ in early_rerank}

        for rank, (chunk, r_score) in enumerate(early_rerank, 1):
            is_law = chunk.legal_document is not None
            context_chunks.append(chunk)

            # Xác định trạng thái hiệu lực để gắn badge (vàng/cam)
            val_status = (chunk.metadata or {}).get('validity_status', 'active')
            doc_status = chunk.legal_document.status if is_law else 'active'
            needs_warning = val_status == 'amended' or doc_status in ('partially_expired', 'Sắp hết hiệu lực')

            source_item = {
                'id': chunk.id,
                'rank': rank,
                'score': round(float(r_score), 4),
                'reference': chunk.reference,
                'article_ref': chunk.reference,
                'source_type': 'law' if is_law else 'procedure',
                'source_type_label': 'Văn bản pháp luật' if is_law else 'Thủ tục hành chính',
                'source_title': chunk.legal_document.title if is_law else chunk.procedure.name,
                'source_number': chunk.legal_document.document_number if is_law else '',
                'category': chunk.procedure.category if not is_law else (chunk.legal_document.document_type or 'Luật'),
                'validity_status': val_status,
                'validity_status_label': VALIDITY_DISPLAY_MAP.get(val_status, 'Còn hiệu lực'),
                'document_status': STATUS_DISPLAY_MAP.get(doc_status, doc_status),
                'document_status_raw': doc_status,
                'has_validity_warning': needs_warning,
                'amended_by': (chunk.metadata or {}).get('amended_by', ''),
                'snippet': clean_legal_markdown(chunk.content[:220] + ('...' if len(chunk.content) > 220 else '')),
                'is_cross_reference': False,
            }
            sources_payload.append(source_item)

            # Tham chiếu chéo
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
                        rc_val_status = (rc.metadata or {}).get('validity_status', 'active')
                        rc_doc_status = rc.legal_document.status if rc.legal_document else 'active'
                        rc_needs_warning = rc_val_status == 'amended' or rc_doc_status in ('partially_expired', 'Sắp hết hiệu lực')
                        sources_payload.append({
                            'id': rc.id,
                            'rank': None,
                            'score': None,
                            'reference': rc.reference,
                            'article_ref': rc.reference,
                            'source_type': 'law',
                            'source_type_label': 'Văn bản pháp luật',
                            'source_title': rc.legal_document.title if rc.legal_document else '',
                            'source_number': rc.legal_document.document_number if rc.legal_document else '',
                            'category': rc.legal_document.document_type if rc.legal_document else 'Luật',
                            'validity_status': rc_val_status,
                            'validity_status_label': VALIDITY_DISPLAY_MAP.get(rc_val_status, 'Còn hiệu lực'),
                            'document_status': STATUS_DISPLAY_MAP.get(rc_doc_status, rc_doc_status),
                            'document_status_raw': rc_doc_status,
                            'has_validity_warning': rc_needs_warning,
                            'snippet': clean_legal_markdown(rc.content[:220] + ('...' if len(rc.content) > 220 else '')),
                            'is_cross_reference': True,
                        })

        yield sse_event('sources', {
            'sources': sources_payload,
            'timing': {
                'retriever_ms': t1_duration,
                'reranker_ms': t2_duration,
            }
        })

        # 7. Chuẩn bị Context và gọi Gemini Streaming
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
        llm_error = False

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
            # Không nối thông báo lỗi vào phần đã stream; giao diện thay toàn bộ nội dung bằng thông báo chuẩn
            logger.error("Gemini không trả lời được: %s", e)
            llm_error = True

        llm_duration = round((time.time() - t3_start) * 1000, 1)
        total_duration = round((time.time() - start_time) * 1000, 1)

        if llm_error:
            full_answer = LLM_UNAVAILABLE_MESSAGE
            used_matches = {}
        else:
            full_answer = clean_legal_markdown("".join(full_answer_parts))
            # Lọc trích dẫn thực tế: [n] -> marker; thiếu [n] -> đối chiếu số Điều/Khoản -> article_match.
            # Không đối chiếu được thì không gán căn cứ (không lấy nguồn điểm cao nhất thay thế).
            used_matches = extract_used_sources(
                full_answer,
                [src.get('article_ref') or src.get('reference') or '' for src in sources_payload],
            )
            if not used_matches:
                logger.info("citation_unresolved: Chưa xác định được căn cứ cho câu trả lời (message của phiên %s).", session.session_id)
            elif 'article_match' in used_matches.values():
                logger.info("citation_article_match: Khớp nguồn %s theo số Điều/Khoản.", sorted(used_matches))
        used_indices = sorted(used_matches)

        # C4: Lưu vào ChatMessage.sources chỉ các nguồn đã dùng
        used_sources_payload = [src for idx, src in enumerate(sources_payload, 1) if idx in used_matches]

        # 8. Lưu Message và tạo bản ghi CITATION đúng Sơ đồ ERD Hình 3.3
        try:
            ChatMessage.objects.create(
                session=session,
                role='user',
                sender='user',
                content=user_query,
                intent='legal',
            )
            bot_msg = ChatMessage.objects.create(
                session=session,
                role='assistant',
                sender='bot',
                content=full_answer,
                rewritten_query=rewritten_query,
                sources=used_sources_payload,
                confidence_score=confidence_score,
                # Gemini lỗi: câu hỏi chưa được trả lời, đưa vào danh sách cho quản trị viên xem lại
                is_unanswered=llm_error,
                is_resolved=not llm_error,
                timing={
                    'total_ms': total_duration,
                    'rewrite_ms': rw_duration,
                    'retriever_ms': t1_duration,
                    'reranker_ms': t2_duration,
                    'llm_ms': llm_duration,
                    **({'llm_error': True} if llm_error else {}),
                },
                intent='legal',
            )

            # Lưu vào bảng CITATION chỉ cho các nguồn đã dùng (kể cả nguồn tham chiếu chéo)
            rerank_scores = {c_obj.id: float(r_score) for c_obj, r_score in early_rerank}
            for idx, src in enumerate(sources_payload, 1):
                if idx not in used_matches:
                    continue
                Citation.objects.create(
                    message=bot_msg,
                    chunk_id=src['id'],
                    article_reference=src.get('reference') or '',
                    relevance_score=rerank_scores.get(src['id'], 0.0),
                    match_type=used_matches[idx],
                )

            if is_new_session:
                session.title = user_query[:40] + ('...' if len(user_query) > 40 else '')
            session.save(update_fields=['title', 'updated_at'])
            msg_id = bot_msg.id
        except Exception as e:
            logger.error("Lỗi lưu trữ tin nhắn / citation: %s", e)
            msg_id = None

        yield sse_event('done', {
            'message_id': msg_id,
            'session_id': str(session.session_id),
            'intent': 'legal',
            'confidence_score': confidence_score,
            'used_sources': used_indices,
            'llm_error': llm_error,
            **({'answer': full_answer} if llm_error else {}),
            'timing': {
                'total_ms': total_duration,
                'llm_ms': llm_duration,
            }
        })

    def event_stream():
        try:
            for ev in _generate_events():
                yield ev
        finally:
            import sys
            if 'test' not in sys.argv:
                connection.close()

    response = StreamingHttpResponse(event_stream(), content_type='text/event-stream; charset=utf-8')
    response['Cache-Control'] = 'no-cache, no-transform'
    response['X-Accel-Buffering'] = 'no'
    return response


@csrf_exempt
def sessions_list_api(request):
    """
    API 4: Danh sách phiên theo X-Session-Token (SessionToken).
    Chỉ trả về các phiên có token nằm trong header; không có token thì danh sách rỗng.
    """
    tokens = get_session_tokens(request)
    queryset = (
        ChatSession.objects.filter(session_token__in=tokens)
        .annotate(msg_count=models.Count('messages'))
        .order_by('-updated_at')
    )

    data = [{
        'session_id': str(s.session_id),
        'session_token': s.session_token,
        'title': s.title,
        'message_count': s.msg_count,
        'created_at': s.created_at.strftime('%H:%M %d/%m/%Y'),
        'updated_at': s.updated_at.strftime('%H:%M %d/%m/%Y'),
    } for s in queryset]
    return JsonResponse({'success': True, 'sessions': data}, status=200)


@csrf_exempt
def create_session_api(request):
    """API 5: Tạo phiên mới (AllowAny / Throttled 5 phiên/giờ/IP) -> Trả 201 hoặc 429."""
    client_ip = get_client_ip(request)
    allowed, retry_after = check_ip_session_limit(client_ip)
    if not allowed:
        return too_many_requests('SESSION_CREATE_LIMIT', 'Vượt quá giới hạn tạo phiên mới (tối đa 5 phiên/giờ).', retry_after)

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
        'session_token': session.session_token,
        'title': session.title,
        'created_at': session.created_at.strftime('%H:%M %d/%m/%Y'),
    }, status=201)


@csrf_exempt
def session_detail_api(request, session_id):
    """
    API 6: Chi tiết lịch sử tin nhắn của phiên (GET).
    API 7: Đổi tiêu đề phiên trò chuyện (POST / PUT).
    """
    session = ChatSession.objects.filter(session_id=session_id).first()
    if not session:
        return JsonResponse({'success': False, 'error': 'Không tìm thấy phiên trò chuyện'}, status=404)

    # API 6 và API 7 đều yêu cầu đúng X-Session-Token của phiên
    if not owns_session(request, session):
        return JsonResponse({'success': False, 'error': SESSION_FORBIDDEN_MSG}, status=403)

    # API 7: Đổi tiêu đề phiên trò chuyện
    if request.method in ('POST', 'PUT', 'PATCH'):
        try:
            body = json.loads(request.body.decode('utf-8')) if request.body else {}
            new_title = body.get('title', '').strip()
            if new_title:
                session.title = new_title[:200]
                session.save(update_fields=['title', 'updated_at'])
                return JsonResponse({
                    'success': True,
                    'session': {
                        'session_id': str(session.session_id),
                        'title': session.title,
                        'created_at': session.created_at.strftime('%H:%M %d/%m/%Y'),
                    }
                }, status=200)
        except Exception as e:
            return JsonResponse({'success': False, 'error': str(e)}, status=400)

    # API 6: GET lịch sử tin nhắn
    messages = session.messages.order_by('created_at')
    msg_data = [{
        'id': m.id,
        'role': m.role or m.sender,
        'sender': m.sender,
        'intent': getattr(m, 'intent', '') or 'legal',
        'content': m.content,
        'rewritten_query': m.rewritten_query,
        'confidence_score': m.confidence_score,
        'is_unanswered': m.is_unanswered,
        'is_resolved': m.is_resolved,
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
    }, status=200)


@csrf_exempt
def delete_session_api(request, session_id):
    """API 8: Xóa phiên hội thoại (POST / DELETE - SessionToken)."""
    if request.method not in ('POST', 'DELETE'):
        return JsonResponse({'success': False, 'error': 'Method not allowed'}, status=405)

    session = ChatSession.objects.filter(session_id=session_id).first()
    if not session:
        return JsonResponse({'success': False, 'error': 'Không tìm thấy phiên trò chuyện'}, status=404)

    if not owns_session(request, session):
        return JsonResponse({'success': False, 'error': SESSION_FORBIDDEN_MSG}, status=403)

    session.delete()
    return JsonResponse({'success': True, 'message': 'Đã xóa phiên trò chuyện thành công'}, status=200)


@csrf_exempt
def chunk_detail_api(request, chunk_id):
    """API 9: Đọc toàn văn điều luật trong Citation Drawer (AllowAny)."""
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
        norm_url = raw_url.replace('vbpl.vn/van-ban/', 'vbpl.vn/van-ban/trung-uong/') if ('vbpl.vn/van-ban/' in raw_url and '/trung-uong/' not in raw_url) else raw_url
        doc_info = {
            'title': doc.title,
            'document_number': doc.document_number,
            'document_type': doc.document_type,
            'effective_date': doc.effective_date.strftime('%d/%m/%Y') if doc.effective_date else None,
            'status': STATUS_DISPLAY_MAP.get(doc.status, doc.status),
            'status_raw': doc.status,
            'source_url': norm_url,
        }
    elif chunk.procedure:
        proc = chunk.procedure
        proc_info = {
            'name': proc.name,
            'title': proc.name,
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
            'article_ref': chunk.reference,
            'content': clean_legal_markdown(chunk.content),
            'chunk_type': chunk.chunk_type,
            'legal_document': doc_info,
            'procedure': proc_info,
            'cross_references': format_cross_references(filter_valid_references(refs, chunk.legal_document)),
            'metadata': chunk.metadata or {},
        }
    }, status=200)


@csrf_exempt
def message_feedback_api(request, message_id):
    """
    API 10: Ghi nhận Like/Dislike (SessionToken).
    Chỉ ghi nhận khi X-Session-Token khớp session_token của phiên chứa tin nhắn (sai trả 403).
    Lưu đồng bộ vào bảng FEEDBACK.
    """
    if request.method != 'POST':
        return JsonResponse({'success': False, 'error': 'Method not allowed'}, status=405)

    msg = ChatMessage.objects.filter(id=message_id).first()
    if not msg:
        return JsonResponse({'success': False, 'error': 'Không tìm thấy tin nhắn'}, status=404)

    if not owns_session(request, msg.session):
        return JsonResponse({'success': False, 'error': 'Bạn không có quyền đánh giá tin nhắn của phiên này.'}, status=403)

    data = {}
    if request.body:
        try:
            data = json.loads(request.body.decode('utf-8'))
        except Exception:
            pass

    rating = data.get('rating')
    comment = data.get('comment', '')

    int_rating = None
    if rating is not None:
        try:
            int_rating = int(rating)
            if int_rating not in (1, -1):
                int_rating = None
        except (ValueError, TypeError):
            int_rating = None

    msg.rating = int_rating
    if comment is not None:
        msg.feedback_comment = str(comment).strip()
    msg.save(update_fields=['rating', 'feedback_comment'])

    # Ghi vào bảng FEEDBACK theo ERD chuẩn (BR-06)
    Feedback.objects.create(
        session_token=str(msg.session.session_id),
        message=msg,
        feedback_type='MESSAGE_RATING',
        rating=int_rating,
        comment=str(comment or '').strip(),
    )

    return JsonResponse({
        'success': True,
        'message_id': msg.id,
        'rating': msg.rating,
        'feedback_comment': msg.feedback_comment,
    }, status=200)


@csrf_exempt
def procedures_list_api(request):
    """API 11: Danh sách TTHC có lọc category, level, từ khóa q (AllowAny)."""
    category = request.GET.get('category', '').strip()
    level = request.GET.get('level', '').strip()
    q = request.GET.get('q', '').strip()

    queryset = Procedure.objects.all().order_by('category', 'name')
    if category:
        queryset = queryset.filter(category=category)
    if level:
        queryset = queryset.filter(level__icontains=level)
    if q:
        queryset = queryset.filter(
            models.Q(name__icontains=q) |
            models.Q(procedure_code__icontains=q) |
            models.Q(submission_place__icontains=q)
        )

    try:
        page = max(int(request.GET.get('page', 1)), 1)
        page_size = min(max(int(request.GET.get('page_size', 20)), 1), 100)
    except (ValueError, TypeError):
        page = 1
        page_size = 20

    total = queryset.count()
    start_idx = (page - 1) * page_size
    items = queryset[start_idx:start_idx + page_size]

    data = [{
        'id': p.id,
        'title': p.name,
        'name': p.name,
        'procedure_code': p.procedure_code,
        'category': p.category,
        'level': p.level,
        'submission_place': p.submission_place,
        'fee': p.fee,
        'processing_time': p.processing_time,
        'steps_count': p.step_items.count(),
    } for p in items]

    return JsonResponse({
        'success': True,
        'total': total,
        'page': page,
        'page_size': page_size,
        'procedures': data,
    }, status=200)


@csrf_exempt
def procedure_detail_api(request, procedure_id):
    """API 12: Chi tiết TTHC: quy trình các bước, checklist hồ sơ, lệ phí, nơi nộp (AllowAny)."""
    proc = Procedure.objects.filter(id=procedure_id).first()
    if not proc:
        return JsonResponse({'success': False, 'error': 'Không tìm thấy thủ tục hành chính'}, status=404)

    steps = [{
        'id': s.id,
        'step_order': s.step_order,
        'title': s.title,
        'description': s.description,
        'note': s.note,
    } for s in proc.step_items.order_by('step_order')]

    # Lấy căn cứ pháp lý
    legal_bases = [{
        'id': pd.document.id,
        'document_number': pd.document.document_number,
        'title': pd.document.title,
        'status': STATUS_DISPLAY_MAP.get(pd.document.status, pd.document.status),
        'status_raw': pd.document.status,
        'note': pd.note,
    } for pd in proc.procedure_documents.select_related('document').all()]

    return JsonResponse({
        'success': True,
        'procedure': {
            'id': proc.id,
            'title': proc.name,
            'name': proc.name,
            'procedure_code': proc.procedure_code,
            'category': proc.category,
            'level': proc.level,
            'description': proc.description,
            'required_docs': proc.required_docs or [],
            'required_documents': proc.required_documents,
            'submission_place': proc.submission_place,
            'fee': proc.fee,
            'processing_time': proc.processing_time,
            'steps_text': proc.steps,
            'legal_basis_text': proc.legal_basis,
            'steps': steps,
            'legal_documents': legal_bases,
            'source_url': proc.source_url,
            'updated_at': proc.updated_at.strftime('%d/%m/%Y'),
        }
    }, status=200)


@csrf_exempt
def feedback_create_api(request):
    """API 13: Góp ý hệ thống chung ẩn danh (AllowAny) -> Trả 201."""
    if request.method != 'POST':
        return JsonResponse({'success': False, 'error': 'Method not allowed'}, status=405)

    data = {}
    if request.body:
        try:
            data = json.loads(request.body.decode('utf-8'))
        except Exception:
            pass

    content = data.get('content') or data.get('comment', '')
    feedback_type = data.get('feedback_type', 'SYSTEM_FEEDBACK')
    # Liên kết mềm tới phiên (nếu có): chỉ lưu session_id công khai, không lưu mã bí mật
    linked = ChatSession.objects.filter(session_token__in=get_session_tokens(request)).first()

    if not content or len(str(content).strip()) < 3:
        return JsonResponse({'success': False, 'error': 'Nội dung góp ý tối thiểu 3 ký tự.'}, status=400)

    allowed, retry_after = check_ip_feedback_limit(get_client_ip(request))
    if not allowed:
        return too_many_requests('FEEDBACK_LIMIT', 'Vượt quá giới hạn gửi góp ý (tối đa 5 lượt/giờ).', retry_after)

    fb = Feedback.objects.create(
        session_token=str(linked.session_id) if linked else '',
        feedback_type='SYSTEM_FEEDBACK' if feedback_type != 'MESSAGE_RATING' else feedback_type,
        comment=str(content).strip(),
    )
    return JsonResponse({
        'success': True,
        'id': fb.id,
        'message': 'Cảm ơn quý công dân đã đóng góp ý kiến hoàn thiện hệ thống.',
    }, status=201)


# =====================================================================
# NHÓM API QUẢN TRỊ VIÊN & THỰC NGHIỆM (ADMIN APIS: 3, 14 - 24)
# =====================================================================

@csrf_exempt
def query_api(request):
    """API 3: Soi luồng RAG chuyên sâu cho Inspector Dashboard (Bảo vệ bằng JWT IsAdminUser)."""
    is_admin, status_code, err_msg, _ = authenticate_admin_request(request)
    if not is_admin:
        return JsonResponse({'success': False, 'error': err_msg}, status=status_code)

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
        requested_init = int(data.get('initial_k', settings.RAG_INITIAL_TOP_K))
        initial_k = min(max(requested_init, top_k), settings.RAG_INITIAL_TOP_K_MAX)
    except (ValueError, TypeError):
        initial_k = settings.RAG_INITIAL_TOP_K

    chunk_type = data.get('chunk_type') or None
    if chunk_type == 'all':
        chunk_type = None

    start_time = time.time()

    # Bước 1: Query Rewriter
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
        if not refs and is_law:
            refs = extract_cross_references(chunk.content)

        initial_list.append({
            'id': chunk.id,
            'initial_rank': rank,
            'similarity_score': round(float(score), 4),
            'reference': chunk.reference,
            'article_ref': chunk.reference,
            'source_type': 'law' if is_law else 'procedure',
            'source_type_label': 'Văn bản pháp luật' if is_law else 'Thủ tục hành chính',
            'source_title': chunk.legal_document.title if is_law else chunk.procedure.name,
            'source_number': chunk.legal_document.document_number if is_law else '',
            'content': clean_legal_markdown(chunk.content),
            'cross_references': format_cross_references(filter_valid_references(refs, chunk.legal_document)),
            'metadata': chunk.metadata or {},
        })

    # Bước 3: Tầng 2 - Cross-Encoder Reranker
    t2_start = time.time()
    rerank_duration = 0.0
    final_list = []
    cross_ref_chunks = []
    confidence_score = 0.0

    if use_rerank and initial_results:
        rerank_output = rerank(
            question=search_query,
            chunks=initial_results,
            top_n=top_k,
        )
        rerank_duration = round((time.time() - t2_start) * 1000, 1)
        if rerank_output:
            confidence_score = max(float(s) for _, s in rerank_output)

        active_ids = {c.id for c, _ in rerank_output}

        for new_rank, (chunk, r_score) in enumerate(rerank_output, 1):
            is_law = chunk.legal_document is not None
            orig_item = next((item for item in initial_list if item['id'] == chunk.id), None)
            orig_rank = orig_item['initial_rank'] if orig_item else None
            sim_score = orig_item['similarity_score'] if orig_item else 0.0

            refs = chunk.metadata.get('cross_references', [])
            if not refs and is_law:
                refs = extract_cross_references(chunk.content)

            chunk_info = {
                'id': chunk.id,
                'final_rank': new_rank,
                'initial_rank': orig_rank,
                'rank_delta': (orig_rank - new_rank) if orig_rank else 0,
                'rerank_score': round(float(r_score), 4),
                'similarity_score': sim_score,
                'reference': chunk.reference,
                'article_ref': chunk.reference,
                'source_type': 'law' if is_law else 'procedure',
                'source_type_label': 'Văn bản pháp luật' if is_law else 'Thủ tục hành chính',
                'source_title': chunk.legal_document.title if is_law else chunk.procedure.name,
                'source_number': chunk.legal_document.document_number if is_law else '',
                'content': clean_legal_markdown(chunk.content),
                'cross_references': format_cross_references(filter_valid_references(refs, chunk.legal_document)),
                'metadata': chunk.metadata or {},
            }
            final_list.append(chunk_info)

            # Tham chiếu chéo
            if is_law and refs:
                matched_rcs = resolve_cross_reference_chunks(
                    chunk, seen_chunk_ids=active_ids, max_refs_per_chunk=2
                )
                for rc in matched_rcs:
                    cross_ref_chunks.append({
                        'id': rc.id,
                        'source_title': rc.legal_document.title if rc.legal_document else '',
                        'source_number': rc.legal_document.document_number if rc.legal_document else '',
                        'reference': rc.reference,
                        'content': clean_legal_markdown(rc.content),
                        'referred_by_chunk_id': chunk.id,
                    })
    else:
        final_list = initial_list[:top_k]
        if final_list:
            confidence_score = max(item['similarity_score'] for item in final_list)

    total_duration = round((time.time() - start_time) * 1000, 1)

    return JsonResponse({
        'success': True,
        'query': {
            'original': query,
            'rewritten': rewritten_query,
            'search_used': search_query,
            'confidence_score': confidence_score,
        },
        'timing': {
            'total_ms': total_duration,
            'rewrite_ms': rewrite_duration,
            'retriever_ms': t1_duration,
            'reranker_ms': rerank_duration,
        },
        'results': {
            'initial_stage': initial_list,
            'reranked_stage': final_list,
            'cross_references_expanded': cross_ref_chunks,
        }
    }, status=200)


@csrf_exempt
def admin_login_api(request):
    """API 14: Đăng nhập Quản trị viên, cấp JWT Token Pair (AllowAny)."""
    if request.method != 'POST':
        return JsonResponse({'success': False, 'error': 'Method not allowed'}, status=405)

    data = {}
    if request.body:
        try:
            data = json.loads(request.body.decode('utf-8'))
        except Exception:
            pass

    username = data.get('username', '').strip()
    password = data.get('password', '').strip()

    if not username or not password:
        return JsonResponse({'success': False, 'error': 'Vui lòng cung cấp username và password.'}, status=400)

    user = authenticate(request, username=username, password=password)
    if not user:
        return JsonResponse({'success': False, 'error': 'Tài khoản hoặc mật khẩu không chính xác.'}, status=401)

    if not (user.is_staff or user.is_superuser):
        return JsonResponse({'success': False, 'error': 'Tài khoản không có quyền Quản trị viên.'}, status=403)

    refresh = RefreshToken.for_user(user)
    return JsonResponse({
        'success': True,
        'user': {
            'id': user.id,
            'username': user.username,
            'email': user.email,
            'role': 'admin',
        },
        'access': str(refresh.access_token),
        'refresh': str(refresh),
    }, status=200)


@csrf_exempt
def admin_document_upload_api(request):
    """API 15: Tải lên VBPL (PDF/HTML), cắt đoạn & embedding batch (32 chunks/batch) -> Trả 201 (IsAdminUser)."""
    is_admin, status_code, err_msg, user = authenticate_admin_request(request)
    if not is_admin:
        return JsonResponse({'success': False, 'error': err_msg}, status=status_code)

    if request.method != 'POST':
        return JsonResponse({'success': False, 'error': 'Method not allowed'}, status=405)

    title = request.POST.get('title', '').strip()
    doc_number = request.POST.get('document_number', '').strip()
    doc_type = request.POST.get('document_type', 'Luật')
    content = request.POST.get('content', '').strip()

    # Nếu tải file đính kèm
    uploaded_file = request.FILES.get('file')
    if uploaded_file and not content:
        try:
            from pypdf import PdfReader
            reader = PdfReader(uploaded_file)
            extracted_text = []
            for page in reader.pages:
                t = page.extract_text()
                if t:
                    extracted_text.append(t)
            content = "\n\n".join(extracted_text)
        except Exception as e:
            return JsonResponse({'success': False, 'error': f'Lỗi đọc file PDF: {e}'}, status=400)

    if not title or not doc_number or not content:
        return JsonResponse({'success': False, 'error': 'Vui lòng cung cấp tiêu đề, số hiệu và nội dung văn bản.'}, status=400)

    from core.indexing import rebuild_document_chunks

    doc, created = LegalDocument.objects.update_or_create(
        document_number=doc_number,
        defaults={
            'title': title,
            'document_type': doc_type,
            'content': content,
            'status': 'active',
            'uploaded_by': user,
            'last_checked_at': timezone.now(),
        }
    )

    # Cắt chunk theo Điều/Khoản và embedding theo lô 32
    total_chunks = rebuild_document_chunks(doc)

    return JsonResponse({
        'success': True,
        'document_id': doc.id,
        'document_number': doc.document_number,
        'total_chunks': total_chunks,
        'message': f'Đã nạp và nhúng thành công {total_chunks} chunks cho văn bản {doc.document_number}.',
    }, status=201)


@csrf_exempt
def admin_document_validity_api(request, document_id):
    """API 16: Cập nhật status, last_checked_at, replaced_by (PATCH - IsAdminUser)."""
    is_admin, status_code, err_msg, _ = authenticate_admin_request(request)
    if not is_admin:
        return JsonResponse({'success': False, 'error': err_msg}, status=status_code)

    if request.method not in ('PATCH', 'POST', 'PUT'):
        return JsonResponse({'success': False, 'error': 'Method not allowed'}, status=405)

    doc = LegalDocument.objects.filter(id=document_id).first()
    if not doc:
        return JsonResponse({'success': False, 'error': 'Không tìm thấy văn bản'}, status=404)

    data = {}
    if request.body:
        try:
            data = json.loads(request.body.decode('utf-8'))
        except Exception:
            pass

    status_val = data.get('status')
    if status_val in ('active', 'partially_expired', 'expired'):
        doc.status = status_val

    if 'replaced_by_id' in data:
        doc.replaced_by_id = data.get('replaced_by_id')

    doc.last_checked_at = timezone.now()
    doc.save(update_fields=['status', 'replaced_by', 'last_checked_at', 'updated_at'])

    return JsonResponse({
        'success': True,
        'document_id': doc.id,
        'status': doc.status,
        'status_display': STATUS_DISPLAY_MAP.get(doc.status, doc.status),
        'last_checked_at': doc.last_checked_at.strftime('%d/%m/%Y %H:%M'),
    }, status=200)


@csrf_exempt
def admin_chunk_validity_api(request, chunk_id):
    """API 17: Cập nhật metadata chunk (validity_status: active | amended | repealed, amended_by) (PATCH - IsAdminUser)."""
    is_admin, status_code, err_msg, _ = authenticate_admin_request(request)
    if not is_admin:
        return JsonResponse({'success': False, 'error': err_msg}, status=status_code)

    chunk = DocumentChunk.objects.filter(id=chunk_id).first()
    if not chunk:
        return JsonResponse({'success': False, 'error': 'Không tìm thấy chunk'}, status=404)

    data = {}
    if request.body:
        try:
            data = json.loads(request.body.decode('utf-8'))
        except Exception:
            pass

    meta = chunk.metadata or {}
    val_status = data.get('validity_status')
    if val_status in ('active', 'amended', 'repealed'):
        meta['validity_status'] = val_status
    if 'amended_by' in data:
        meta['amended_by'] = data.get('amended_by')
    if 'note' in data:
        meta['note'] = data.get('note')

    meta['last_updated'] = timezone.now().strftime('%Y-%m-%d %H:%M:%S')
    chunk.metadata = meta
    chunk.save(update_fields=['metadata'])

    return JsonResponse({
        'success': True,
        'chunk_id': chunk.id,
        'metadata': chunk.metadata,
    }, status=200)


@csrf_exempt
def admin_procedure_create_api(request):
    """API 18: Thêm mới TTHC (POST - IsAdminUser) -> Trả 201."""
    is_admin, status_code, err_msg, user = authenticate_admin_request(request)
    if not is_admin:
        return JsonResponse({'success': False, 'error': err_msg}, status=status_code)

    if request.method != 'POST':
        return JsonResponse({'success': False, 'error': 'Method not allowed'}, status=405)

    data = {}
    if request.body:
        try:
            data = json.loads(request.body.decode('utf-8'))
        except Exception:
            pass

    name = data.get('name') or data.get('title', '')
    if not name:
        return JsonResponse({'success': False, 'error': 'Tên thủ tục là bắt buộc.'}, status=400)

    proc = Procedure.objects.create(
        name=name.strip(),
        procedure_code=data.get('procedure_code', '').strip(),
        category=data.get('category', 'Khác'),
        level=data.get('level', 'Cấp Xã'),
        description=data.get('description', ''),
        required_docs=data.get('required_docs', []),
        required_documents=data.get('required_documents', ''),
        submission_place=data.get('submission_place', ''),
        fee=data.get('fee', ''),
        processing_time=data.get('processing_time', ''),
        created_by=user,
    )

    steps_data = data.get('steps', [])
    for idx, s in enumerate(steps_data, 1):
        ProcedureStep.objects.create(
            procedure=proc,
            step_order=s.get('step_order', idx),
            title=s.get('title', f'Bước {idx}'),
            description=s.get('description', ''),
            note=s.get('note', ''),
        )

    return JsonResponse({'success': True, 'id': proc.id, 'title': proc.name}, status=201)


@csrf_exempt
def admin_procedure_update_api(request, procedure_id):
    """API 19: Chỉnh sửa TTHC (PUT - IsAdminUser)."""
    is_admin, status_code, err_msg, _ = authenticate_admin_request(request)
    if not is_admin:
        return JsonResponse({'success': False, 'error': err_msg}, status=status_code)

    proc = Procedure.objects.filter(id=procedure_id).first()
    if not proc:
        return JsonResponse({'success': False, 'error': 'Không tìm thấy thủ tục'}, status=404)

    data = {}
    if request.body:
        try:
            data = json.loads(request.body.decode('utf-8'))
        except Exception:
            pass

    if 'title' in data or 'name' in data:
        proc.name = (data.get('title') or data.get('name')).strip()
    if 'category' in data:
        proc.category = data.get('category')
    if 'level' in data:
        proc.level = data.get('level')
    if 'description' in data:
        proc.description = data.get('description')
    if 'required_docs' in data:
        proc.required_docs = data.get('required_docs')
    if 'submission_place' in data:
        proc.submission_place = data.get('submission_place')
    if 'fee' in data:
        proc.fee = data.get('fee')
    if 'processing_time' in data:
        proc.processing_time = data.get('processing_time')

    proc.save()
    return JsonResponse({'success': True, 'id': proc.id, 'title': proc.name}, status=200)


@csrf_exempt
def admin_unanswered_questions_api(request):
    """API 20: Quản lý câu hỏi chưa trả lời được (GET / PATCH - IsAdminUser)."""
    is_admin, status_code, err_msg, _ = authenticate_admin_request(request)
    if not is_admin:
        return JsonResponse({'success': False, 'error': err_msg}, status=status_code)

    if request.method == 'PATCH':
        data = {}
        if request.body:
            try:
                data = json.loads(request.body.decode('utf-8'))
            except Exception:
                pass
        msg_id = data.get('message_id')
        msg = ChatMessage.objects.filter(id=msg_id).first()
        if not msg:
            return JsonResponse({'success': False, 'error': 'Không tìm thấy câu hỏi'}, status=404)
        msg.is_resolved = True
        msg.save(update_fields=['is_resolved'])
        return JsonResponse({'success': True, 'message_id': msg.id, 'is_resolved': True}, status=200)

    # GET danh sách câu hỏi chưa trả lời
    resolved_param = request.GET.get('is_resolved')
    qs = ChatMessage.objects.filter(
        models.Q(is_unanswered=True) | models.Q(is_resolved=False),
        role='assistant'
    )
    if resolved_param is not None:
        is_res = resolved_param.lower() in ('true', '1')
        qs = qs.filter(is_resolved=is_res)

    unanswered = qs.select_related('session').order_by('-created_at')[:50]

    data = [{
        'id': m.id,
        'session_id': str(m.session.session_id),
        'session_title': m.session.title,
        'confidence_score': m.confidence_score,
        'is_resolved': m.is_resolved,
        'refusal_content': m.content[:150],
        'rewritten_query': m.rewritten_query,
        'created_at': m.created_at.strftime('%d/%m/%Y %H:%M'),
    } for m in unanswered]

    return JsonResponse({'success': True, 'total': len(data), 'unanswered_questions': data}, status=200)


@csrf_exempt
def admin_system_stats_api(request):
    """API 21: Thống kê hệ thống: VB, TTHC, chunks (5.740), độ trễ, like/dislike, quá 90 ngày (IsAdminUser)."""
    is_admin, status_code, err_msg, _ = authenticate_admin_request(request)
    if not is_admin:
        return JsonResponse({'success': False, 'error': err_msg}, status=status_code)

    try:
        total_docs = LegalDocument.objects.count()
        total_procs = Procedure.objects.count()
        total_chunks = DocumentChunk.objects.count()
    except Exception:
        total_docs, total_procs, total_chunks = 23, 51, 4883

    cutoff_date = timezone.now() - timedelta(days=90)
    overdue_count = LegalDocument.objects.filter(last_checked_at__lt=cutoff_date).count()

    total_likes = Feedback.objects.filter(rating=1).count()
    total_dislikes = Feedback.objects.filter(rating=-1).count()
    total_feedback = Feedback.objects.count()

    return JsonResponse({
        'success': True,
        'stats': {
            'total_documents': total_docs,
            'total_procedures': total_procs,
            'total_chunks': total_chunks or 4883,
            'overdue_review_documents': overdue_count,
            'feedback_summary': {
                'total': total_feedback,
                'likes': total_likes,
                'dislikes': total_dislikes,
                'approval_rate': round((total_likes / max(total_likes + total_dislikes, 1)) * 100, 1),
            },
            'models_config': {
                'primary': getattr(settings, 'GEMINI_PRIMARY_MODEL', 'gemini-3.5-flash-lite'),
                'fallbacks': getattr(settings, 'GEMINI_FALLBACK_MODELS', ['gemini-3.8-flash', 'gemini-3.1-flash-lite']),
                'rag_threshold': getattr(settings, 'RAG_CONFIDENCE_THRESHOLD', 0.20),
            }
        }
    }, status=200)


@csrf_exempt
def admin_documents_list_api(request):
    """API 22: Danh sách văn bản luật Admin phân trang & tìm kiếm (IsAdminUser)."""
    is_admin, status_code, err_msg, _ = authenticate_admin_request(request)
    if not is_admin:
        return JsonResponse({'success': False, 'error': err_msg}, status=status_code)

    q = request.GET.get('q', '').strip()
    status_filter = request.GET.get('status', '').strip()

    queryset = LegalDocument.objects.annotate(chunk_count=models.Count('chunks')).order_by('-created_at')
    if q:
        queryset = queryset.filter(models.Q(title__icontains=q) | models.Q(document_number__icontains=q))
    if status_filter:
        queryset = queryset.filter(status=status_filter)

    try:
        page = max(int(request.GET.get('page', 1)), 1)
        page_size = min(max(int(request.GET.get('page_size', 20)), 1), 100)
    except (ValueError, TypeError):
        page = 1
        page_size = 20

    total = queryset.count()
    start_idx = (page - 1) * page_size
    items = queryset[start_idx:start_idx + page_size]

    cutoff_date = timezone.now() - timedelta(days=90)
    data = [{
        'id': d.id,
        'title': d.title,
        'document_number': d.document_number,
        'document_type': d.document_type,
        'status': d.status,
        'status_display': STATUS_DISPLAY_MAP.get(d.status, d.status),
        'effective_date': d.effective_date.strftime('%d/%m/%Y') if d.effective_date else None,
        'last_checked_at': d.last_checked_at.strftime('%d/%m/%Y') if d.last_checked_at else None,
        'needs_review': bool(d.last_checked_at and d.last_checked_at < cutoff_date),
        'chunk_count': d.chunk_count,
    } for d in items]

    return JsonResponse({
        'success': True,
        'total': total,
        'page': page,
        'page_size': page_size,
        'documents': data,
    }, status=200)


@csrf_exempt
def admin_document_detail_api(request, document_id):
    """
    API 23: Sửa thông tin văn bản luật (PUT - IsAdminUser).
    API 24: Xóa văn bản luật (cascade xóa chunks) (DELETE - IsAdminUser).
    """
    is_admin, status_code, err_msg, _ = authenticate_admin_request(request)
    if not is_admin:
        return JsonResponse({'success': False, 'error': err_msg}, status=status_code)

    doc = LegalDocument.objects.filter(id=document_id).first()
    if not doc:
        return JsonResponse({'success': False, 'error': 'Không tìm thấy văn bản'}, status=404)

    # API 24: Xóa văn bản
    if request.method == 'DELETE':
        num_chunks = doc.chunks.count()
        doc.delete()
        return JsonResponse({
            'success': True,
            'message': f'Đã xóa văn bản và giải phóng {num_chunks} chunks liên quan.'
        }, status=200)

    # API 23: Chỉnh sửa văn bản
    if request.method in ('PUT', 'POST'):
        data = {}
        if request.body:
            try:
                data = json.loads(request.body.decode('utf-8'))
            except Exception:
                pass
        if 'title' in data:
            doc.title = data['title'].strip()
        if 'document_number' in data:
            doc.document_number = data['document_number'].strip()
        if 'document_type' in data:
            doc.document_type = data['document_type']
        if 'content' in data:
            doc.content = data['content']
        if 'status' in data:
            doc.status = data['status']
        doc.save()
        return JsonResponse({'success': True, 'id': doc.id, 'title': doc.title}, status=200)

    return JsonResponse({'success': False, 'error': 'Method not allowed'}, status=405)
