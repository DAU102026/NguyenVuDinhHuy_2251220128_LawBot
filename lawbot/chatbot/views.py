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
from urllib.parse import urlparse
import logging
from collections import Counter
from datetime import datetime, timedelta
from typing import Optional

import re
from django.shortcuts import render
from django.utils.html import strip_tags
from django.http import JsonResponse, StreamingHttpResponse
from django.views.decorators.csrf import csrf_exempt
from django.db import models, connection, transaction
from django.utils import timezone
from django.conf import settings
from django.core.cache import cache
from django.contrib.auth import authenticate
from django.contrib.auth.models import User

from rest_framework_simplejwt.tokens import RefreshToken
from rest_framework_simplejwt.authentication import JWTAuthentication
from rest_framework_simplejwt.exceptions import InvalidToken, AuthenticationFailed

from core.models import LegalDocument, Procedure, ProcedureStep, ProcedureDocument, DocumentChunk
from core.retriever import retrieve_chunks, retrieve_with_scores, format_context_for_llm, RETRIEVAL_SCOPES, SCOPE_LABELS
from core.reranker import rerank, wait_for_turn, release_turn
from core.cross_reference import extract_cross_references, resolve_cross_reference_chunks, filter_valid_references
from core.llm import rewrite_query_for_legal_search, rewrite_and_classify_query, ask_gemini_stream, LEGAL_SYSTEM_PROMPT, LLM_UNAVAILABLE_MESSAGE, clean_legal_markdown, llm_status, STREAM_RESET
from core.citation_matching import extract_used_sources
from core.indexing import rebuild_procedure_chunks
from core.procedure_content import (
    ProcedureInputError, clean_text, parse_required_docs, parse_steps, required_docs_to_text, steps_to_text,
)
from core.intent import detect_smalltalk, _REPLIES
from core.query_prep import prepare_first_turn_query
from core.law_scope import LAW_NAMES, apply_law_scope, out_of_scope_law, scope_refusal_text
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
# Góp ý của người dùng ẩn danh (giao diện giới hạn 1000 ký tự; báo sai ghép thêm các lý do đã chọn)
MAX_FEEDBACK_LENGTH = 2000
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


LIMIT_LOGIN_FAILURES = 5
LOGIN_FAILURE_WINDOW = 15 * 60


def login_blocked(ip: str) -> tuple[bool, int]:
    """IP đã đăng nhập sai quá LIMIT_LOGIN_FAILURES lần trong cửa sổ hiện tại chưa (không tính thêm lượt)."""
    key = f'rl:login_fail:{ip}'
    count = cache.get(key, 0)
    if count < LIMIT_LOGIN_FAILURES:
        return False, 0
    start = cache.get(f'{key}:start', int(time.time()))
    return True, max(1, LOGIN_FAILURE_WINDOW - (int(time.time()) - int(start)))


def format_wait(seconds: int) -> str:
    if seconds >= 60:
        return f'{(seconds + 59) // 60} phút'
    return f'{seconds} giây'


def method_not_allowed(*allowed: str) -> JsonResponse:
    """405 kèm header Allow."""
    resp = JsonResponse({'success': False, 'error': 'Method not allowed'}, status=405)
    resp['Allow'] = ', '.join(allowed)
    return resp


def public_url(value) -> str:
    """Chỉ trả đường dẫn http/https cho giao diện (thẻ <a href>): chặn javascript:, data:... nếu lỡ có trong DB."""
    value = (value or '').strip()
    try:
        parts = urlparse(value)
    except ValueError:              # ví dụ "https://[sai" (IPv6 thiếu dấu ])
        return ''
    return value if parts.scheme.lower() in ('http', 'https') and parts.netloc else ''


def clean_source_url(value):
    """Kiểm tra source_url quản trị viên nhập. Trả (url, lỗi); chuỗi rỗng = không có nguồn."""
    if not isinstance(value, str):
        return '', '"source_url" phải là chuỗi văn bản.'
    value = value.strip()
    if not value:
        return '', None
    if len(value) > 200:
        return '', '"source_url" dài tối đa 200 ký tự.'
    if not public_url(value):
        return '', '"source_url" phải là đường dẫn bắt đầu bằng http:// hoặc https://.'
    return value, None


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
    Chỉ nhận Bearer JWT, không nhận cookie phiên Django Admin: các API này @csrf_exempt, nếu nhận cookie thì
    trang khác có thể lợi dụng trình duyệt của quản trị viên để gọi (CSRF).
    """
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


_SCRIPT_STYLE_BLOCK = re.compile(r'(?is)<(script|style)\b[^>]*>.*?</\1\s*>')


def sanitize_question(text: str) -> str:
    """
    Input Sanitization (mục 4.x Đề cương): bỏ khối <script>/<style> kèm nội dung, bỏ mọi thẻ HTML còn lại
    và gộp khoảng trắng. Dấu so sánh trong câu bình thường ("lương < 5 triệu") được giữ nguyên.
    """
    text = _SCRIPT_STYLE_BLOCK.sub(' ', text or '')
    return ' '.join(strip_tags(text).split())


# Số câu hỏi pháp lý trước đó (nguyên văn) đưa vào prompt trả lời từ lượt 2: lượt 3 vẫn thấy chủ đề ở lượt 1
MAX_PREVIOUS_QUESTIONS = 2


def previous_legal_questions(session) -> list:
    """Các câu hỏi pháp lý gần nhất của người dùng trong phiên, nguyên văn, cũ trước mới sau.
    Bỏ câu xã giao để "cảm ơn" chen giữa không đẩy mất câu gốc."""
    rows = list(session.messages.filter(role='user', intent='legal').order_by('-created_at', '-id')
                .values_list('content', flat=True)[:MAX_PREVIOUS_QUESTIONS])
    return rows[::-1]


def format_question_for_llm(question: str, previous_questions=None, rewritten: Optional[str] = None) -> str:
    """Khối câu hỏi trong prompt trả lời. Không có câu hỏi trước (lượt đầu): trả nguyên câu hỏi, prompt không đổi.

    Từ lượt 2, câu ngắn như "không xác định thời hạn" chỉ có nghĩa khi đi cùng câu trước. Dùng lời nguyên văn của
    người dùng làm ngữ cảnh; câu do Query Rewriter viết lại chỉ để tham khảo vì có lúc tự thêm ý."""
    if not previous_questions:
        return question
    parts = ['[CÁC CÂU HỎI TRƯỚC CỦA NGƯỜI DÙNG - nguyên văn, cũ trước mới sau]:']
    parts += [f'- {q}' for q in previous_questions]
    parts += ['', '[CÂU HỎI HIỆN TẠI - trả lời câu này]:', question]
    if rewritten and rewritten.strip().lower() != question.strip().lower():
        parts += ['', '[DIỄN GIẢI ĐỂ TÌM KIẾM - do máy viết lại, chỉ tham khảo]:', rewritten.strip()]
    parts += ['', 'Cách dùng: chỉ dùng các câu hỏi trước để hiểu câu hiện tại đang nói về việc gì. Nếu câu hiện tại đã đủ '
              'nghĩa hoặc chuyển sang việc khác thì không dùng các câu trước. Không trả lời lại các câu hỏi trước. Phần '
              'diễn giải có ý không nằm trong các câu hỏi của người dùng thì bỏ qua ý đó.']
    return '\n'.join(parts)


def build_legal_prompt(context_chunks, question: str, previous_questions=None, rewritten: Optional[str] = None) -> str:
    """Prompt gửi Gemini: ngữ cảnh đánh số [1..N] theo thứ tự context_chunks + câu hỏi (dùng chung API 2 và API 3).
    previous_questions, rewritten: chỉ API chat truyền, có tác dụng từ lượt 2 (xem format_question_for_llm)."""
    context_text = format_context_for_llm(context_chunks)
    question = format_question_for_llm(question, previous_questions, rewritten)
    return f"""[NGỮ CẢNH TÀI LIỆU PHÁP LUẬT VÀ THỦ TỤC ĐÃ ĐƯỢC TRA CỨU]:
{context_text}

---
[CÂU HỎI CỦA NGƯỜI DÙNG]:
{question}

---
Hãy căn cứ nghiêm ngặt vào các thông tin trong phần [NGỮ CẢNH TÀI LIỆU] ở trên để trả lời đầy đủ, chính xác, có trích dẫn điều khoản luật rõ ràng cho người dùng:"""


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
    # Báo đúng tình trạng: CSDL lỗi thì trả "degraded" (503), không trả số chunk giả
    try:
        total_chunks = DocumentChunk.objects.count()
        db_ok = True
    except Exception as e:
        logger.error("Health check: không truy vấn được CSDL: %s", e)
        total_chunks, db_ok = None, False
    return JsonResponse({
        'service': 'LawBot AI',
        'status': 'online' if db_ok else 'degraded',
        'database': 'ok' if db_ok else 'unavailable',
        'total_chunks': total_chunks,
        'frontend_url': 'http://localhost:5173/',
        'admin_url': '/admin/',
        'endpoints': {
            'chat_stream': '/api/chat/stream/',
            'query_inspector': '/api/query/',
            'sessions': '/api/chat/sessions/',
            'procedures': '/api/procedures/',
            'feedback': '/api/feedback/',
        }
    }, status=200 if db_ok else 503)


def health_api(request):
    """Trạng thái cho nút "Trực tuyến" trên thanh đầu trang (AllowAny, GET).

    Không gọi Gemini (tốn hạn mức): trạng thái Gemini lấy từ lần gọi gần nhất của hệ thống (core.llm.llm_status).
    status: 'ok' | 'degraded' (Gemini đang quá tải, vẫn tra cứu được thủ tục) | 'down' (CSDL lỗi, 503).
    """
    if request.method != 'GET':
        return JsonResponse({'success': False, 'error': 'Method not allowed'}, status=405)
    try:
        with connection.cursor() as cur:
            cur.execute('SELECT 1')
        db_ok = True
    except Exception as e:
        logger.error("Health: không truy vấn được CSDL: %s", e)
        db_ok = False
    llm = llm_status()

    def iso(ts):
        return datetime.fromtimestamp(ts, tz=timezone.get_current_timezone()).isoformat() if ts else None

    status = 'down' if not db_ok else ('degraded' if llm['state'] == 'overloaded' else 'ok')
    resp = JsonResponse({
        'status': status,
        'database': 'ok' if db_ok else 'unavailable',
        'llm': llm['state'],
        'llm_last_ok_at': iso(llm['last_ok']),
        'llm_last_unavailable_at': iso(llm['last_unavailable']),
        'checked_at': timezone.now().isoformat(),
    }, status=200 if db_ok else 503)
    resp['Cache-Control'] = 'no-store'
    return resp


@csrf_exempt
def chat_stream_api(request):
    """
    API 2: Hỏi đáp pháp luật trực tiếp dạng Streaming SSE (SessionToken / AllowAny).
    Đã vá dứt điểm Bug 1 (Chốt chặn Gatekeeper < 0.20), lưu bảng CITATION, tối ưu Quota.
    Chỉ nhận POST: GET để một đường link hay thẻ <img> ở trang khác cũng gửi được câu hỏi, tốn quota Gemini.
    """
    if request.method != 'POST':
        return method_not_allowed('POST')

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

    if not data and request.POST:
        data = request.POST.dict()

    raw_query = str(data.get('q', ''))
    if len(raw_query) > MAX_QUESTION_LENGTH * 10:
        return JsonResponse({
            'success': False,
            'code': 'QUESTION_TOO_LONG',
            'error': f'Câu hỏi vượt quá giới hạn {MAX_QUESTION_LENGTH} ký tự. Vui lòng rút gọn câu hỏi.',
        }, status=400)
    user_query = sanitize_question(raw_query)

    if not user_query:
        return JsonResponse({'success': False, 'error': 'Vui lòng nhập câu hỏi.'}, status=400)

    if len(user_query) > MAX_QUESTION_LENGTH:
        return JsonResponse({
            'success': False,
            'code': 'QUESTION_TOO_LONG',
            'error': f'Câu hỏi dài {len(user_query)} ký tự, vượt quá giới hạn {MAX_QUESTION_LENGTH} ký tự. Vui lòng rút gọn câu hỏi.',
        }, status=400)

    session_id = data.get('session_id')
    use_rerank = str(data.get('rerank', 'true')).lower() in ('true', '1', 'yes')
    use_rewrite = str(data.get('use_rewrite', 'true')).lower() in ('true', '1', 'yes')

    # API công khai: top_k chỉ được giảm, không vượt Top-5 (token gửi Gemini là hạn mức dùng chung);
    # số ứng viên xếp hạng lại cố định Top-20, không nhận initial_k từ người dùng (rerank chạy trên CPU,
    # 1 worker, tăng ứng viên làm mọi người phải chờ). Thử nghiệm Top-40 dùng RAG Inspector (/api/query/, cần admin).
    try:
        top_k = int(data.get('top_k', settings.RAG_TOP_K))
    except (ValueError, TypeError):
        top_k = settings.RAG_TOP_K
    top_k = min(max(top_k, 1), settings.RAG_TOP_K)
    initial_k = settings.RAG_INITIAL_TOP_K

    # Phạm vi tra cứu theo lĩnh vực người dùng chọn ở khung soạn câu hỏi; giá trị lạ coi như toàn bộ
    scope = str(data.get('category') or '').strip()
    scope = scope if scope in RETRIEVAL_SCOPES else None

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
        previous_questions = previous_legal_questions(session)

        # 3. Query Rewriter: Chỉ gọi từ câu thứ 2 để tiết kiệm 50% Quota (Mục 0)
        history_exists = len(recent_msgs) > 0
        rewritten_query = None
        search_query = user_query
        rw_start = time.time()
        rw_duration = 0.0
        rw_intent = 'legal'

        # Chuẩn hóa viết tắt / văn nói không dùng LLM (core/query_prep.py). Câu viết chuẩn giữ nguyên.
        # Lượt đầu: câu vẫn "bẩn" (không dấu, viết tắt nhập nhằng) thì gọi Query Rewriter ngay, không đợi lượt 2.
        prep = prepare_first_turn_query(user_query, use_rewrite=use_rewrite and not history_exists)
        if prep['rewritten']:
            search_query = prep['search_query']
            rewritten_query = prep['rewritten']
        if prep['rewrite_called']:
            rw_intent = prep['intent']
            rw_duration = round((time.time() - rw_start) * 1000, 1)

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
                # Cùng nhãn đã lưu ở ChatMessage.intent (giá trị trong ERD), không dùng nhãn 'chitchat' của Rewriter
                'intent': cc_intent,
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
            category=scope,
        )
        t1_duration = round((time.time() - t1_start) * 1000, 1)
        # Báo giao diện đã xong bước tìm kiếm và đang xếp hạng lại (bước chiếm phần lớn thời gian chờ)
        # candidates: số đoạn tìm được, để khung chờ trên giao diện ghi "Tìm thấy 20 đoạn liên quan..."
        yield sse_event('progress', {'stage': 'rerank', 'retriever_ms': t1_duration, 'candidates': len(initial_results)})

        # 5. Tầng 2: Reranker (Cross-Encoder) + Chốt chặn tin cậy Gatekeeper (BR-02)
        t2_start = time.time()
        THRESHOLD = getattr(settings, 'RAG_CONFIDENCE_THRESHOLD', 0.20)
        filtered_rerank = []
        confidence_score = 0.0

        if use_rerank and initial_results:
            # Mỗi lúc chỉ một câu được xếp hạng lại (core/reranker.py). Phải chờ lượt thì báo giao diện số câu khác
            # đang xử lý; tới lượt thì báo lại bước xếp hạng lại. Thời gian chờ không tính vào rerank_ms
            try:
                waited = False
                for others in wait_for_turn():
                    waited = True
                    yield sse_event('progress', {'stage': 'queue', 'others': others})
                if waited:
                    queue_ms = round((time.time() - t2_start) * 1000, 1)
                    logger.info('Chờ lượt xếp hạng lại %s ms: %s', queue_ms, user_query)
                    yield sse_event('progress', {'stage': 'rerank', 'retriever_ms': t1_duration,
                                                 'candidates': len(initial_results), 'queue_ms': queue_ms})
                    t2_start = time.time()
                rerank_output = rerank(
                    question=search_query,
                    chunks=initial_results,
                    top_n=top_k,
                )
            finally:
                release_turn()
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

        # Ngữ cảnh gửi Gemini: Top-5 đạt ngưỡng và >= 50% điểm cao nhất (C5: giới hạn nguồn phát sớm)
        display_ratio = getattr(settings, 'CITATION_DISPLAY_RATIO', 0.50)
        display_max = getattr(settings, 'CITATION_DISPLAY_MAX', 5)
        early_rerank = [item for item in filtered_rerank if float(item[1]) >= confidence_score * display_ratio][:display_max]
        if not early_rerank and filtered_rerank:
            early_rerank = filtered_rerank[:1]
        # Phạm vi 5 luật liên quan (core/law_scope.py): cả ngữ cảnh ngoài phạm vi thì từ chối, không lấy đoạn khác
        # thế chỗ; còn lại chỉ bỏ các đoạn ngoài phạm vi
        early_rerank, scope_laws = apply_law_scope(early_rerank)
        if early_rerank:
            confidence_score = max(float(s) for _, s in early_rerank)
        elif scope_laws:
            filtered_rerank = []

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
            if scope_laws:
                refusal_text = scope_refusal_text(scope_laws)
            elif scope:
                # Người dùng đã giới hạn lĩnh vực: câu hỏi có thể thuộc lĩnh vực khác, nhắc chọn lại "Toàn bộ"
                refusal_text = (
                    f"Hệ thống chưa tìm thấy căn cứ pháp luật phù hợp trong lĩnh vực {SCOPE_LABELS[scope]} mà bạn đã chọn. "
                    "Nếu câu hỏi thuộc lĩnh vực khác, hãy chọn phạm vi \"Toàn bộ\" rồi hỏi lại, "
                    "hoặc thử lại với từ khóa cụ thể hơn."
                )
            else:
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
                'scope': scope,
                'out_of_scope_laws': scope_laws,
            })
            return

        # 6. Nhánh hợp lệ: Chuẩn bị Căn cứ pháp lý & Tham chiếu chéo (early_rerank đã tính ở trên)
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
                # Thủ tục bản địa phương (mục 6.1.2): giao diện gắn nhãn phạm vi dưới câu trả lời
                'is_local': bool(not is_law and chunk.procedure.is_local),
                'issuing_authority': (chunk.procedure.issuing_authority or '') if not is_law and chunk.procedure.is_local else '',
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
                    # Đoạn trong phạm vi không được kéo ngược đoạn ngoài phạm vi 5 luật vào ngữ cảnh
                    matched_rcs = [rc for rc in matched_rcs if out_of_scope_law(rc) is None]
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
        llm_prompt = build_legal_prompt(context_chunks, user_query, previous_questions, rewritten_query)

        full_answer_parts = []
        t3_start = time.time()
        llm_error = False

        try:
            stream_gen = ask_gemini_stream(
                prompt=llm_prompt,
                system_instruction=LEGAL_SYSTEM_PROMPT,
                temperature=0.2,
                restart_on_interrupt=True,
            )
            for chunk_text in stream_gen:
                if chunk_text is STREAM_RESET:
                    # Mô hình bị ngắt giữa chừng: bỏ phần đã gửi, giao diện xóa nội dung và chờ câu trả lời sinh lại
                    full_answer_parts.clear()
                    yield sse_event('reset', {'reason': 'interrupted'})
                    continue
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
        # Mỗi nguồn giữ số [n] gốc (marker) để khi nạp lại lịch sử, giao diện vẫn ghép được ký hiệu [n] trong câu trả lời
        used_sources_payload = [
            {**src, 'marker': idx} for idx, src in enumerate(sources_payload, 1) if idx in used_matches
        ]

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
            # Người dùng đóng trang lúc đang chờ hoặc đang giữ lượt xếp hạng lại: trả lượt cho câu khác
            release_turn()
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
        'created_at': timezone.localtime(s.created_at).strftime('%H:%M %d/%m/%Y'),
        'updated_at': s.updated_at.strftime('%H:%M %d/%m/%Y'),
    } for s in queryset]
    return JsonResponse({'success': True, 'sessions': data}, status=200)


@csrf_exempt
def create_session_api(request):
    """API 5: Tạo phiên mới (AllowAny / Throttled 5 phiên/giờ/IP) -> Trả 201 hoặc 429. Chỉ nhận POST."""
    if request.method != 'POST':
        return method_not_allowed('POST')

    client_ip = get_client_ip(request)
    allowed, retry_after = check_ip_session_limit(client_ip)
    if not allowed:
        return too_many_requests('SESSION_CREATE_LIMIT', 'Vượt quá giới hạn tạo phiên mới (tối đa 5 phiên/giờ).', retry_after)

    title = 'Cuộc trò chuyện mới'
    if request.body:
        try:
            body = json.loads(request.body.decode('utf-8'))
            if body.get('title'):
                title = sanitize_question(str(body.get('title')))[:200] or title
        except Exception:
            pass

    session = ChatSession.objects.create(title=title)
    return JsonResponse({
        'success': True,
        'session_id': str(session.session_id),
        'session_token': session.session_token,
        'title': session.title,
        'created_at': timezone.localtime(session.created_at).strftime('%H:%M %d/%m/%Y'),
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
            new_title = sanitize_question(body.get('title', ''))
            if new_title:
                session.title = new_title[:200]
                session.save(update_fields=['title', 'updated_at'])
                return JsonResponse({
                    'success': True,
                    'session': {
                        'session_id': str(session.session_id),
                        'title': session.title,
                        'created_at': timezone.localtime(session.created_at).strftime('%H:%M %d/%m/%Y'),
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
        'created_at': timezone.localtime(m.created_at).strftime('%H:%M %d/%m/%Y'),
    } for m in messages]

    return JsonResponse({
        'success': True,
        'session': {
            'session_id': str(session.session_id),
            'title': session.title,
            'created_at': timezone.localtime(session.created_at).strftime('%H:%M %d/%m/%Y'),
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
            'source_url': public_url(norm_url),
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
            'source_url': public_url(proc.source_url),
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

    try:
        int_rating = int(rating)
    except (ValueError, TypeError):
        int_rating = None
    if int_rating not in (1, -1):
        return JsonResponse({'success': False, 'code': 'INVALID_RATING', 'error': 'Đánh giá chỉ nhận giá trị 1 (hữu ích) hoặc -1 (chưa chính xác).'}, status=400)

    # Mỗi câu trả lời chỉ được đánh giá một lần, không hủy hay đổi lại
    if msg.rating is not None:
        return JsonResponse({'success': False, 'code': 'ALREADY_RATED', 'error': 'Câu trả lời này đã được đánh giá.', 'rating': msg.rating}, status=409)

    comment = '' if comment is None else str(comment).strip()
    if len(comment) > MAX_FEEDBACK_LENGTH:
        return JsonResponse({'success': False, 'code': 'COMMENT_TOO_LONG',
                             'error': f'Ý kiến dài tối đa {MAX_FEEDBACK_LENGTH} ký tự.'}, status=400)

    msg.rating = int_rating
    msg.feedback_comment = comment
    msg.save(update_fields=['rating', 'feedback_comment'])

    # Ghi vào bảng FEEDBACK theo ERD chuẩn (BR-06)
    Feedback.objects.create(
        session_token=str(msg.session.session_id),
        message=msg,
        feedback_type='MESSAGE_RATING',
        rating=int_rating,
        comment=comment,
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
        # Dùng cho thẻ danh sách (Figma 58:2): mô tả ngắn, nhãn bản địa phương, ngày cập nhật
        'description': (p.description or '')[:400],
        'is_local': p.is_local,
        'issuing_authority': p.issuing_authority,
        'updated_at': timezone.localtime(p.updated_at).strftime('%H:%M %d/%m/%Y'),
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
        # Thẻ căn cứ pháp lý ở trang chi tiết (Figma 58:357)
        'document_type': pd.document.document_type,
        'issued_date': pd.document.issued_date.strftime('%d/%m/%Y') if pd.document.issued_date else None,
        'effective_date': pd.document.effective_date.strftime('%d/%m/%Y') if pd.document.effective_date else None,
        'source_url': public_url(pd.document.source_url),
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
            'source_url': public_url(proc.source_url),
            'issuing_authority': proc.issuing_authority,
            'is_local': proc.is_local,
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
    if len(str(content).strip()) > MAX_FEEDBACK_LENGTH:
        return JsonResponse({'success': False, 'code': 'COMMENT_TOO_LONG',
                             'error': f'Nội dung góp ý dài tối đa {MAX_FEEDBACK_LENGTH} ký tự.'}, status=400)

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
        'feedback_id': fb.id,
        'message': 'Cảm ơn quý công dân đã đóng góp ý kiến hoàn thiện hệ thống.',
    }, status=201)


# =====================================================================
# NHÓM API QUẢN TRỊ VIÊN & THỰC NGHIỆM (ADMIN APIS: 3, 14 - 24)
# =====================================================================

@csrf_exempt
def _inspector_doc_fields(chunk) -> dict:
    """Thông tin hiệu lực của văn bản gốc để Inspector gắn nhãn từng chunk (thủ tục thì để trống),
    kèm luật nếu đoạn thuộc phần ngoài phạm vi 5 luật liên quan (core/law_scope.py)."""
    doc = chunk.legal_document
    law = out_of_scope_law(chunk)
    scope = {'out_of_scope_law': law, 'out_of_scope_law_name': LAW_NAMES.get(law, '') if law else ''}
    if doc is None:
        return {'doc_status': None, 'doc_status_label': '', 'replaced_by_number': '', 'char_count': len(chunk.content or ''), **scope}
    return {
        'doc_status': doc.status,
        'doc_status_label': doc.get_status_display(),
        'replaced_by_number': doc.replaced_by.document_number if doc.replaced_by_id else '',
        'char_count': len(chunk.content or ''),
        **scope,
    }


@csrf_exempt
def query_api(request):
    """API 3: Soi luồng RAG chuyên sâu cho Inspector Dashboard (Bảo vệ bằng JWT IsAdminUser)."""
    is_admin, status_code, err_msg, _ = authenticate_admin_request(request)
    if not is_admin:
        return JsonResponse({'success': False, 'error': err_msg}, status=status_code)

    if request.method != 'POST':
        return JsonResponse({'success': False, 'error': 'Method not allowed'}, status=405)

    data, error = parse_json_object(request)
    if error:
        return error

    query = sanitize_question(str(data.get('q', '')))
    if not query:
        query = request.GET.get('q', '').strip()

    if not query:
        return JsonResponse({'success': False, 'error': 'Vui lòng nhập câu hỏi.'}, status=400)

    use_rerank = str(data.get('rerank', 'true')).lower() in ('true', '1', 'yes')
    use_llm = str(data.get('use_llm', 'true')).lower() in ('true', '1', 'yes')
    use_rewrite = str(data.get('use_rewrite', 'true')).lower() in ('true', '1', 'yes')

    try:
        top_k = int(data.get('top_k', settings.RAG_TOP_K))
    except (ValueError, TypeError):
        top_k = settings.RAG_TOP_K
    top_k = min(max(top_k, 1), settings.RAG_INITIAL_TOP_K_MAX)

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
            **_inspector_doc_fields(chunk),
        })

    # Bước 3: Tầng 2 - Cross-Encoder Reranker
    t2_start = time.time()
    rerank_duration = 0.0
    final_list = []
    cross_ref_chunks = []
    cross_ref_objs = []
    rerank_output = []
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
                **_inspector_doc_fields(chunk),
            }
            final_list.append(chunk_info)

            # Tham chiếu chéo
            if is_law and refs:
                matched_rcs = resolve_cross_reference_chunks(
                    chunk, seen_chunk_ids=active_ids, max_refs_per_chunk=2
                )
                for rc in matched_rcs:
                    cross_ref_objs.append(rc)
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

    # Bước 4: Sinh câu trả lời (use_llm). Áp dụng cùng chốt chặn Gatekeeper như API 2 (BR-02):
    # điểm tin cậy dưới ngưỡng thì không gọi Gemini.
    llm_answer = None
    llm_status = 'skipped'
    used_sources = []
    llm_duration = 0.0
    threshold = getattr(settings, 'RAG_CONFIDENCE_THRESHOLD', 0.20)
    # Gói ngữ cảnh đúng như sẽ gửi Gemini, trả về để Inspector hiển thị (kể cả khi bị chặn dưới ngưỡng)
    context_chunks = []
    prompt_payload = ''
    if final_list:
        context_chunks = [c for c, _ in rerank_output] if rerank_output else [
            c for c, _ in initial_results[:top_k]
        ]
        context_chunks = context_chunks + cross_ref_objs
        prompt_payload = build_legal_prompt(context_chunks, query)
    if use_llm and final_list:
        if confidence_score < threshold:
            llm_status = 'refused_low_confidence'
        else:
            t3_start = time.time()
            try:
                parts = []
                for part in ask_gemini_stream(
                    prompt=prompt_payload,
                    system_instruction=LEGAL_SYSTEM_PROMPT,
                    temperature=0.2,
                    restart_on_interrupt=True,
                ):
                    if part is STREAM_RESET:
                        parts.clear()  # mô hình bị ngắt giữa chừng: chỉ giữ câu trả lời sinh lại
                    elif part:
                        parts.append(part)
                llm_answer = clean_legal_markdown(''.join(parts))
                llm_status = 'answered'
                matches = extract_used_sources(llm_answer, [c.reference or '' for c in context_chunks])
                used_sources = [{'index': i, 'chunk_id': context_chunks[i - 1].id, 'match_type': t}
                                for i, t in sorted(matches.items())]
            except Exception as e:
                logger.error("API 3: Gemini không trả lời được: %s", e)
                llm_answer = None
                llm_status = 'llm_error'
            llm_duration = round((time.time() - t3_start) * 1000, 1)

    total_duration = round((time.time() - start_time) * 1000, 1)

    # Phạm vi 5 luật: chỉ báo trang chat sẽ làm gì với câu này, không bỏ đoạn nào khỏi kết quả soi.
    # Cùng ngữ cảnh như API 2: đạt ngưỡng (không rerank: >= 0,40), >= 50% điểm cao nhất, tối đa 5 đoạn.
    if rerank_output:
        passed = [(c, float(s)) for c, s in rerank_output if float(s) >= threshold]
    else:
        passed = [(c, float(s)) for c, s in initial_results[:top_k] if float(s) >= 0.40]
    top_score = max((s for _, s in passed), default=0.0)
    window = [it for it in passed if it[1] >= top_score * getattr(settings, 'CITATION_DISPLAY_RATIO', 0.50)]
    window = window[:getattr(settings, 'CITATION_DISPLAY_MAX', 5)]
    kept, scope_laws = apply_law_scope(window)
    kept_ids = {c.id for c, _ in kept}
    law_scope = {
        'refused': bool(scope_laws) and not kept,
        'laws': scope_laws,
        'law_names': [LAW_NAMES.get(n, n) for n in scope_laws],
        'dropped_chunk_ids': [c.id for c, _ in window if c.id not in kept_ids],
    }

    # Khóa theo Bảng 3.3: rewritten_q, initial_chunks, reranked_chunks, llm_answer
    return JsonResponse({
        'success': True,
        'query': query,
        'rewritten_q': rewritten_query,
        'search_used': search_query,
        'confidence_score': confidence_score,
        'initial_chunks': initial_list,
        'reranked_chunks': final_list,
        'cross_references_expanded': cross_ref_chunks,
        'llm_answer': llm_answer,
        'llm_status': llm_status,
        'used_sources': used_sources,
        'confidence_threshold': threshold,
        'context_chunk_ids': [c.id for c in context_chunks],
        'law_scope': law_scope,
        'prompt_payload': prompt_payload,
        'system_instruction': LEGAL_SYSTEM_PROMPT,
        'timing': {
            'total_ms': total_duration,
            'rewrite_ms': rewrite_duration,
            'retriever_ms': t1_duration,
            'reranker_ms': rerank_duration,
            'llm_ms': llm_duration,
        },
    }, status=200)


@csrf_exempt
def admin_login_api(request):
    """
    API 14: Đăng nhập Quản trị viên, cấp JWT Token đôi (AllowAny).
    Chặn dò mật khẩu: sai quá 5 lần trong 15 phút từ cùng IP thì khóa tới hết cửa sổ (429).
    """
    if request.method != 'POST':
        return JsonResponse({'success': False, 'error': 'Method not allowed'}, status=405)

    data, error = parse_json_object(request)
    if error:
        return error

    client_ip = get_client_ip(request)
    blocked, retry_after = login_blocked(client_ip)
    if blocked:
        return too_many_requests('LOGIN_LOCKED', f'Đăng nhập sai quá {LIMIT_LOGIN_FAILURES} lần.', retry_after)

    username = str(data.get('username') or '').strip()
    password = data.get('password') or ''   # không strip: khoảng trắng là một phần của mật khẩu
    if not username or not isinstance(password, str) or not password:
        return JsonResponse({'success': False, 'error': 'Vui lòng cung cấp username và password.'}, status=400)

    user = authenticate(request, username=username, password=password)
    if not user:
        hit_rate_limit(f'rl:login_fail:{client_ip}', LIMIT_LOGIN_FAILURES, LOGIN_FAILURE_WINDOW)
        return JsonResponse({'success': False, 'error': 'Tài khoản hoặc mật khẩu không chính xác.'}, status=401)

    if not (user.is_staff or user.is_superuser):
        return JsonResponse({'success': False, 'error': 'Tài khoản không có quyền Quản trị viên.'}, status=403)

    cache.delete_many([f'rl:login_fail:{client_ip}', f'rl:login_fail:{client_ip}:start'])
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
        'expires_in': int(settings.SIMPLE_JWT['ACCESS_TOKEN_LIFETIME'].total_seconds()),
    }, status=200)


@csrf_exempt
def admin_document_upload_api(request):
    """
    API 15: Tải lên VBPL mới (PDF/HTML/TXT hoặc nội dung văn bản), cắt Điều/Khoản & embedding theo lô 32 -> 201.
    Multipart (Bảng 3.3): file, title, doc_type, number (nhận thêm document_type, document_number, content).
    Số hiệu đã có trả 409: sửa văn bản có sẵn dùng API 23, để không ghi đè trạng thái hiệu lực.
    """
    is_admin, status_code, err_msg, user = authenticate_admin_request(request)
    if not is_admin:
        return JsonResponse({'success': False, 'error': err_msg}, status=status_code)

    if request.method != 'POST':
        return JsonResponse({'success': False, 'error': 'Method not allowed'}, status=405)

    title = request.POST.get('title', '').strip()
    doc_number = (request.POST.get('number') or request.POST.get('document_number') or '').strip()
    doc_type = (request.POST.get('doc_type') or request.POST.get('document_type') or 'Luật').strip()
    content = request.POST.get('content', '').strip()
    issued_date, err1 = parse_optional_date(request.POST.get('issued_date'), 'issued_date')
    effective_date, err2 = parse_optional_date(request.POST.get('effective_date'), 'effective_date')
    if err1 or err2:
        return JsonResponse({'success': False, 'error': err1 or err2}, status=400)
    source_url, url_err = clean_source_url(request.POST.get('source_url') or '')
    if url_err:
        return JsonResponse({'success': False, 'error': url_err}, status=400)
    # Lĩnh vực cho bộ lọc phạm vi tra cứu; để trống thì văn bản được tìm ở mọi phạm vi
    category = (request.POST.get('category') or '').strip()

    if doc_type not in DOCUMENT_TYPES:
        return JsonResponse({'success': False, 'error': f'"doc_type" phải là một trong: {", ".join(DOCUMENT_TYPES)}.'}, status=400)
    if category and category not in RETRIEVAL_SCOPES:
        return JsonResponse({'success': False, 'error': f'"category" phải là một trong: {", ".join(RETRIEVAL_SCOPES)} (hoặc để trống).'}, status=400)

    uploaded_file = request.FILES.get('file')
    extraction = {'method': 'content', 'pages': None, 'warnings': []}
    if uploaded_file and not content:
        from core.ocr import OcrError
        try:
            extraction = extract_uploaded_text(uploaded_file)
        except ValueError as e:
            return JsonResponse({'success': False, 'error': str(e)}, status=400)
        except OcrError as e:
            logger.error("API 15: OCR lỗi: %s", e)
            return JsonResponse({'success': False, 'error': f'Không OCR được tệp scan: {e}'}, status=422)
        content = extraction['text']
        if not content:
            return JsonResponse({'success': False, 'error': 'Không trích xuất được chữ từ tệp, kể cả sau OCR.'}, status=400)

    if not title or not doc_number or not content:
        return JsonResponse({'success': False, 'error': 'Vui lòng cung cấp tiêu đề, số hiệu và nội dung (hoặc tệp) văn bản.'}, status=400)

    existing = LegalDocument.objects.filter(document_number=doc_number).first()
    if existing:
        return JsonResponse({
            'success': False,
            'error': f'Văn bản số {doc_number} đã có trong kho. Hãy sửa văn bản đó thay vì tải lên lại.',
            'document_id': existing.id,
        }, status=409)

    from core.indexing import rebuild_document_chunks

    # Lưu văn bản và chunk trong cùng transaction: nếu sinh vector lỗi thì không để lại văn bản thiếu chunk
    try:
        with transaction.atomic():
            doc = LegalDocument.objects.create(
                document_number=doc_number,
                title=title,
                document_type=doc_type,
                content=content,
                status='active',
                issued_date=issued_date,
                effective_date=effective_date,
                source_url=source_url,
                category=category,
                uploaded_by=user,
                last_checked_at=timezone.now(),
            )
            total_chunks = rebuild_document_chunks(doc)
    except Exception as e:
        logger.error("API 15: không nạp được văn bản %s: %s", doc_number, e)
        return JsonResponse({
            'success': False,
            'error': 'Không sinh được vector cho văn bản; văn bản chưa được lưu. Vui lòng thử lại sau.',
        }, status=503)

    return JsonResponse({
        'success': True,
        'document_id': doc.id,
        'document_number': doc.document_number,
        'total_chunks': total_chunks,
        'status': 'embedded_success',
        # method = "ocr" khi PDF là ảnh scan; ocr_warnings: các điểm quản trị viên cần đối soát thủ công
        'extraction': {'method': extraction['method'], 'pages': extraction['pages'], 'ocr_warnings': extraction['warnings']},
        'message': f'Đã nạp và nhúng thành công {total_chunks} chunks cho văn bản {doc.document_number}.',
    }, status=201)


@csrf_exempt
def admin_document_validity_api(request, document_id):
    """
    API 16: Cập nhật trạng thái hiệu lực văn bản (PATCH - IsAdminUser).
    Body: {"status": "active"|"partially_expired"|"expired", "last_checked_at": "YYYY-MM-DD", "replaced_by_id": 5|null}
    """
    is_admin, status_code, err_msg, _ = authenticate_admin_request(request)
    if not is_admin:
        return JsonResponse({'success': False, 'error': err_msg}, status=status_code)

    if request.method != 'PATCH':
        return JsonResponse({'success': False, 'error': 'Method not allowed'}, status=405)

    doc = LegalDocument.objects.filter(id=document_id).first()
    if not doc:
        return JsonResponse({'success': False, 'error': 'Không tìm thấy văn bản'}, status=404)

    data, error = parse_json_object(request)
    if error:
        return error

    def bad(msg):
        return JsonResponse({'success': False, 'error': msg}, status=400)

    if 'status' in data:
        if data['status'] not in DOCUMENT_STATUSES:
            return bad(f'"status" phải là một trong: {", ".join(DOCUMENT_STATUSES)}.')
        doc.status = data['status']

    if 'replaced_by_id' in data:
        rid = data['replaced_by_id']
        if rid is None:
            doc.replaced_by = None
        else:
            if not isinstance(rid, int) or isinstance(rid, bool):
                return bad('"replaced_by_id" phải là số nguyên hoặc null.')
            if rid == doc.id:
                return bad('Văn bản không thể thay thế chính nó.')
            target = LegalDocument.objects.filter(id=rid).first()
            if not target:
                return bad(f'Không tìm thấy văn bản thay thế id={rid}.')
            doc.replaced_by = target

    checked = timezone.now()
    if data.get('last_checked_at'):
        from datetime import date, datetime as dt
        try:
            day = date.fromisoformat(str(data['last_checked_at']))
        except ValueError:
            return bad('"last_checked_at" phải có dạng YYYY-MM-DD.')
        if day > timezone.localdate():
            return bad('"last_checked_at" không được ở tương lai.')
        if day != timezone.localdate():
            checked = timezone.make_aware(dt.combine(day, dt.min.time()))
    doc.last_checked_at = checked

    doc.save(update_fields=['status', 'replaced_by', 'last_checked_at', 'updated_at'])

    return JsonResponse({
        'success': True,
        'document_id': doc.id,
        'status': doc.status,
        'status_display': STATUS_DISPLAY_MAP.get(doc.status, doc.status),
        'replaced_by_id': doc.replaced_by_id,
        'last_checked_at': timezone.localtime(doc.last_checked_at).strftime('%d/%m/%Y %H:%M'),
        'updated_at': doc.updated_at.isoformat(),
    }, status=200)


@csrf_exempt
def admin_chunk_validity_api(request, chunk_id):
    """API 17: Cập nhật metadata chunk (validity_status: active | amended | repealed, amended_by) (PATCH - IsAdminUser)."""
    is_admin, status_code, err_msg, _ = authenticate_admin_request(request)
    if not is_admin:
        return JsonResponse({'success': False, 'error': err_msg}, status=status_code)

    if request.method != 'PATCH':
        return JsonResponse({'success': False, 'error': 'Method not allowed'}, status=405)

    chunk = DocumentChunk.objects.filter(id=chunk_id).first()
    if not chunk:
        return JsonResponse({'success': False, 'error': 'Không tìm thấy chunk'}, status=404)

    data, error = parse_json_object(request)
    if error:
        return error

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


PROCEDURE_CATEGORIES = [value for value, _ in Procedure.CATEGORY_CHOICES]
DOCUMENT_TYPES = [value for value, _ in LegalDocument.DOCUMENT_TYPE_CHOICES]


def parse_optional_date(value, field: str):
    """Ngày tùy chọn dạng YYYY-MM-DD (ô <input type="date">). Trả (date|None, lỗi|None); chuỗi rỗng = xóa ngày."""
    from datetime import date
    if value in (None, ''):
        return None, None
    try:
        return date.fromisoformat(str(value).strip()), None
    except ValueError:
        return None, f'"{field}" phải có dạng YYYY-MM-DD.'
DOCUMENT_STATUSES = ('active', 'partially_expired', 'expired')


def extract_uploaded_text(uploaded_file) -> dict:
    """
    Trích chữ từ tệp tải lên: PDF (lớp chữ bằng pypdf; PDF scan ảnh thì OCR Tesseract tiếng Việt,
    xem core/ocr.py), HTML (BeautifulSoup) hoặc TXT (UTF-8).
    Returns {"text", "method", "pages", "warnings"}. Raises ValueError (400) hoặc OcrError.
    """
    name = (uploaded_file.name or '').lower()
    if name.endswith('.pdf'):
        from core.ocr import extract_pdf_text, OcrError
        try:
            return extract_pdf_text(uploaded_file.read())
        except OcrError:
            raise
        except Exception as e:
            raise ValueError(f'Không đọc được tệp PDF: {e}')
    return {'text': _extract_non_pdf(uploaded_file, name), 'method': 'text', 'pages': None, 'warnings': []}


def _extract_non_pdf(uploaded_file, name: str) -> str:
    if name.endswith(('.html', '.htm')):
        from bs4 import BeautifulSoup
        soup = BeautifulSoup(uploaded_file.read(), 'html.parser')
        for tag in soup(['script', 'style']):
            tag.decompose()
        return soup.get_text('\n').strip()
    if name.endswith('.txt'):
        try:
            return uploaded_file.read().decode('utf-8').strip()
        except UnicodeDecodeError:
            raise ValueError('Tệp .txt phải được mã hóa UTF-8.')
    raise ValueError('Chỉ hỗ trợ tệp PDF, HTML hoặc TXT.')


PROCEDURE_TEXT_FIELDS = ('level', 'description', 'submission_place', 'fee', 'processing_time',
                         'legal_basis', 'required_documents')


def parse_json_object(request):
    """Đọc body JSON dạng object. Trả về (data, None) hoặc ({}, JsonResponse 400)."""
    if not request.body:
        return {}, None
    try:
        data = json.loads(request.body.decode('utf-8'))
    except (ValueError, UnicodeDecodeError):
        return {}, JsonResponse({'success': False, 'error': 'Body không phải JSON hợp lệ.'}, status=400)
    if not isinstance(data, dict):
        return {}, JsonResponse({'success': False, 'error': 'Body JSON phải là một object.'}, status=400)
    return data, None


def replace_procedure_steps(proc, steps: list) -> None:
    """Thay toàn bộ các bước (ProcedureStep) của TTHC theo danh sách đã chuẩn hóa."""
    ProcedureStep.objects.filter(procedure=proc).delete()
    ProcedureStep.objects.bulk_create([
        ProcedureStep(procedure=proc, step_order=i, title=st['title'], description=st['description'], note=st['note'])
        for i, st in enumerate(steps, 1)
    ])


def reindex_procedure(proc) -> dict:
    """Dựng lại chunk RAG của TTHC. Lỗi embedding không làm mất dữ liệu đã lưu; báo lại để admin lưu lại sau."""
    try:
        return {'total_chunks': rebuild_procedure_chunks(proc), 'index_status': 'embedded_success'}
    except Exception as e:
        logger.error("Không dựng lại được chunk cho TTHC %s: %s", proc.id, e)
        return {
            'total_chunks': DocumentChunk.objects.filter(procedure=proc).count(),
            'index_status': 'embedding_failed',
            'index_error': 'Đã lưu thủ tục nhưng chưa cập nhật được dữ liệu tra cứu. Vui lòng lưu lại sau.',
        }


@csrf_exempt
def admin_procedure_create_api(request):
    """API 18: Thêm mới TTHC (POST - IsAdminUser) -> Trả 201. Tạo luôn chunk để chatbot tra cứu được."""
    is_admin, status_code, err_msg, user = authenticate_admin_request(request)
    if not is_admin:
        return JsonResponse({'success': False, 'error': err_msg}, status=status_code)

    if request.method != 'POST':
        return JsonResponse({'success': False, 'error': 'Method not allowed'}, status=405)

    data, error = parse_json_object(request)
    if error:
        return error

    try:
        name = clean_text(data, 'name', None) or clean_text(data, 'title', '')
        if not name:
            raise ProcedureInputError('Tên thủ tục là bắt buộc.')
        category = clean_text(data, 'category', 'Khác')
        if category not in PROCEDURE_CATEGORIES:
            raise ProcedureInputError(f'"category" phải là một trong: {", ".join(PROCEDURE_CATEGORIES)}.')
        code = clean_text(data, 'procedure_code', '')
        if Procedure.objects.filter(procedure_code=code).exists():
            raise ProcedureInputError(
                f'Mã thủ tục "{code}" đã tồn tại.' if code
                else 'Mã thủ tục (procedure_code) là bắt buộc vì mỗi thủ tục phải có mã riêng.'
            )
        steps = parse_steps(data['steps']) if 'steps' in data else []
        docs = parse_required_docs(data['required_docs']) if 'required_docs' in data else []
        fields = {k: clean_text(data, k, '') for k in PROCEDURE_TEXT_FIELDS}
    except ProcedureInputError as e:
        return JsonResponse({'success': False, 'error': str(e)}, status=400)

    with transaction.atomic():
        proc = Procedure.objects.create(
            name=name,
            procedure_code=code,
            category=category,
            level=fields['level'] or 'Cấp Xã',
            description=fields['description'],
            required_docs=docs,
            required_documents=fields['required_documents'] or required_docs_to_text(docs),
            submission_place=fields['submission_place'],
            fee=fields['fee'],
            processing_time=fields['processing_time'],
            legal_basis=fields['legal_basis'],
            steps=steps_to_text(steps),
            created_by=user,
        )
        replace_procedure_steps(proc, steps)

    return JsonResponse({
        'success': True,
        'id': proc.id,
        'title': proc.name,
        **reindex_procedure(proc),
    }, status=201)


@csrf_exempt
def admin_procedure_update_api(request, procedure_id):
    """
    API 19: Chỉnh sửa TTHC (PUT - IsAdminUser).
    Body (Bảng 3.3): {"steps": "text", "required_docs": [json], "fee": "text", "processing_time": "text"};
    nhận thêm name/title, category, level, description, submission_place, legal_basis, required_documents.
    Sau khi lưu, chunk của TTHC được dựng lại để chatbot trả lời theo nội dung mới.
    """
    is_admin, status_code, err_msg, _ = authenticate_admin_request(request)
    if not is_admin:
        return JsonResponse({'success': False, 'error': err_msg}, status=status_code)

    if request.method != 'PUT':
        return JsonResponse({'success': False, 'error': 'Method not allowed'}, status=405)

    proc = Procedure.objects.filter(id=procedure_id).first()
    if not proc:
        return JsonResponse({'success': False, 'error': 'Không tìm thấy thủ tục'}, status=404)

    data, error = parse_json_object(request)
    if error:
        return error

    try:
        name = clean_text(data, 'name', None) or clean_text(data, 'title', None)
        if ('name' in data or 'title' in data) and not name:
            raise ProcedureInputError('Tên thủ tục không được để trống.')
        category = clean_text(data, 'category', None)
        if category is not None and category not in PROCEDURE_CATEGORIES:
            raise ProcedureInputError(f'"category" phải là một trong: {", ".join(PROCEDURE_CATEGORIES)}.')
        steps = parse_steps(data['steps']) if 'steps' in data else None
        docs = parse_required_docs(data['required_docs']) if 'required_docs' in data else None
        fields = {k: clean_text(data, k, None) for k in PROCEDURE_TEXT_FIELDS}
    except ProcedureInputError as e:
        return JsonResponse({'success': False, 'error': str(e)}, status=400)

    with transaction.atomic():
        if name:
            proc.name = name
        if category is not None:
            proc.category = category
        for key, value in fields.items():
            if value is not None:
                setattr(proc, key, value)
        if docs is not None:
            proc.required_docs = docs
            if fields['required_documents'] is None:
                proc.required_documents = required_docs_to_text(docs)
        if steps is not None:
            proc.steps = steps_to_text(steps)
            replace_procedure_steps(proc, steps)
        proc.save()

    return JsonResponse({
        'success': True,
        'procedure_id': proc.id,
        'updated_at': proc.updated_at.isoformat(),
        'status': 'updated',
        **reindex_procedure(proc),
    }, status=200)


def _question_for(bot_msg) -> str:
    """Câu hỏi gốc của người dân: tin nhắn user gần nhất trước câu trả lời trong cùng phiên."""
    user_msg = (ChatMessage.objects
                .filter(session_id=bot_msg.session_id, role='user', id__lt=bot_msg.id)
                .order_by('-id').values_list('content', flat=True).first())
    return user_msg or ''


def review_queue():
    """
    Hàng đợi "Câu hỏi chưa trả lời được" (FR-11, UC-11): câu trả lời bị Gatekeeper từ chối / Gemini lỗi
    (is_unanswered) hoặc bị người dùng đánh giá Dislike, để quản trị viên bổ sung kho dữ liệu.
    """
    return ChatMessage.objects.filter(role='assistant').filter(models.Q(is_unanswered=True) | models.Q(rating=-1))


def _review_reason(m) -> str:
    if m.is_unanswered:
        return 'llm_error' if (m.timing or {}).get('llm_error') else 'low_confidence'
    return 'disliked'


@csrf_exempt
def admin_unanswered_questions_api(request, message_id: Optional[int] = None):
    """
    API 20 (IsAdminUser):
    - GET  /api/admin/unanswered-questions/?page=1&limit=20&is_resolved=false
      -> {"total", "page", "limit", "items": [{"id", "query", "confidence_score", ...}]}
    - PATCH /api/admin/unanswered-questions/<id>/  Body: {"is_resolved": true}
    "Câu hỏi chưa trả lời được" (FR-11): câu trả lời bị Gatekeeper từ chối (confidence_score < 0.20),
    Gemini không phản hồi được, hoặc bị người dùng đánh giá Dislike (reason = "disliked", kèm ý kiến).
    """
    is_admin, status_code, err_msg, _ = authenticate_admin_request(request)
    if not is_admin:
        return JsonResponse({'success': False, 'error': err_msg}, status=status_code)

    base = review_queue()

    if message_id is not None:
        if request.method != 'PATCH':
            return JsonResponse({'success': False, 'error': 'Method not allowed'}, status=405)
        msg = base.filter(id=message_id).first()
        if not msg:
            return JsonResponse({'success': False, 'error': 'Không tìm thấy câu hỏi chưa trả lời được'}, status=404)
        data, error = parse_json_object(request)
        if error:
            return error
        if not isinstance(data.get('is_resolved'), bool):
            return JsonResponse({'success': False, 'error': 'Body phải có "is_resolved": true hoặc false.'}, status=400)
        msg.is_resolved = data['is_resolved']
        msg.save(update_fields=['is_resolved'])
        return JsonResponse({'success': True, 'id': msg.id, 'is_resolved': msg.is_resolved}, status=200)

    if request.method != 'GET':
        return JsonResponse({'success': False, 'error': 'Method not allowed'}, status=405)

    try:
        page = max(int(request.GET.get('page', 1)), 1)
        limit = min(max(int(request.GET.get('limit', 20)), 1), 100)
    except (TypeError, ValueError):
        return JsonResponse({'success': False, 'error': '"page" và "limit" phải là số nguyên.'}, status=400)

    qs = base
    resolved_param = request.GET.get('is_resolved')
    if resolved_param is not None:
        if resolved_param.lower() not in ('true', 'false', '1', '0'):
            return JsonResponse({'success': False, 'error': '"is_resolved" phải là true hoặc false.'}, status=400)
        qs = qs.filter(is_resolved=resolved_param.lower() in ('true', '1'))

    total = qs.count()
    page_items = qs.select_related('session').order_by('-created_at')[(page - 1) * limit:page * limit]
    items = [{
        'id': m.id,
        'query': _question_for(m),
        'rewritten_query': m.rewritten_query or '',
        'confidence_score': m.confidence_score,
        'reason': _review_reason(m),
        'is_disliked': m.rating == -1,
        'feedback_comment': m.feedback_comment or '' if m.rating == -1 else '',
        'is_resolved': m.is_resolved,
        'session_id': str(m.session.session_id),
        'created_at': timezone.localtime(m.created_at).strftime('%d/%m/%Y %H:%M'),
    } for m in page_items]

    return JsonResponse({'success': True, 'total': total, 'page': page, 'limit': limit, 'items': items}, status=200)


# ---------- Thống kê theo kỳ cho màn Thống kê quản trị (Figma 58:1521) ----------
# Câu hỏi không lưu lĩnh vực: suy ra từ căn cứ xếp hạng 1 của câu trả lời
# (thủ tục: theo lĩnh vực của thủ tục; văn bản: theo từ khóa trong tên văn bản).
_DOMAIN_KEYWORDS = [
    ('Đất đai', ('đất', 'nhà ở', 'bất động sản', 'quy hoạch', 'tái định cư')),
    ('Lao động', ('lao động', 'bảo hiểm', 'việc làm', 'bhxh', 'tiền lương')),
    ('Hộ tịch', ('hộ tịch', 'hôn nhân', 'cư trú', 'nuôi con', 'căn cước', 'quốc tịch', 'chứng thực', 'bộ tư pháp')),
]
ANALYTICS_PERIODS = (7, 30, 90)


def _domain_of_source(src: dict) -> str:
    if src.get('source_type') == 'procedure':
        cat = src.get('category') or ''
        return 'Lao động' if cat in ('Lao động', 'Bảo hiểm') else (cat if cat in ('Đất đai', 'Hộ tịch') else 'Khác')
    title = (src.get('source_title') or '').lower()
    for name, keys in _DOMAIN_KEYWORDS:
        if any(k in title for k in keys):
            return name
    return 'Khác'


def _median(values):
    vals = sorted(values)
    if not vals:
        return None
    mid = len(vals) // 2
    return round(vals[mid] if len(vals) % 2 else (vals[mid - 1] + vals[mid]) / 2, 1)


def build_admin_analytics(days: int) -> dict:
    tz_now = timezone.localtime()
    end_date = tz_now.date()
    start_date = end_date - timedelta(days=days - 1)
    start_dt = timezone.make_aware(datetime.combine(start_date, datetime.min.time()), timezone.get_current_timezone())

    user_msgs = ChatMessage.objects.filter(models.Q(role='user') | models.Q(sender='user'), created_at__gte=start_dt)
    bot_msgs = ChatMessage.objects.filter(models.Q(role='assistant') | models.Q(sender='bot'), created_at__gte=start_dt)

    # Số câu hỏi theo ngày (giờ Việt Nam), đủ mọi ngày trong kỳ kể cả ngày không có câu nào
    per_day = {start_date + timedelta(days=i): 0 for i in range(days)}
    questions = Counter()
    for created, content, intent in user_msgs.values_list('created_at', 'content', 'intent'):
        d = timezone.localtime(created).date()
        if d in per_day:
            per_day[d] += 1
        # "Câu hỏi hay gặp" chỉ tính câu pháp lý, bỏ câu chào hỏi / cảm ơn
        key = ' '.join(str(content or '').lower().split()).rstrip('?.! ')
        if key and intent == 'legal':
            questions[key] += 1
    series = [{'date': d.isoformat(), 'count': c} for d, c in sorted(per_day.items())]
    total_q = sum(per_day.values())
    active = [x for x in series if x['count'] > 0]
    peak = max(active, key=lambda x: x['count']) if active else None
    low = min(active, key=lambda x: x['count']) if active else None

    legal = list(bot_msgs.filter(intent='legal').values('is_unanswered', 'timing', 'confidence_score', 'sources', 'rating'))
    llm_errors = [m for m in legal if isinstance(m['timing'], dict) and m['timing'].get('llm_error')]
    refused = [m for m in legal if m['is_unanswered'] and m not in llm_errors]
    answered = [m for m in legal if not m['is_unanswered'] and m not in llm_errors]
    totals = [float(m['timing']['total_ms']) for m in answered
              if isinstance(m['timing'], dict) and isinstance(m['timing'].get('total_ms'), (int, float))]
    confs = [float(m['confidence_score']) for m in answered if isinstance(m['confidence_score'], (int, float))]

    domains = Counter()
    for m in answered:
        srcs = [x for x in (m['sources'] or []) if isinstance(x, dict)]
        if srcs:
            domains[_domain_of_source(sorted(srcs, key=lambda x: x.get('rank') or 99)[0])] += 1
    dom_total = sum(domains.values())
    order = ['Đất đai', 'Lao động', 'Hộ tịch', 'Khác']
    domain_rows = [{'name': n, 'count': domains[n], 'pct': round(domains[n] / dom_total * 100, 1) if dom_total else 0.0}
                   for n in order if domains[n] or n != 'Khác']

    likes = sum(1 for m in legal if m['rating'] == 1)
    dislikes = sum(1 for m in legal if m['rating'] == -1)
    judged = len(answered) + len(refused)
    return {
        'period': {'days': days, 'from': start_date.strftime('%d/%m/%Y'), 'to': end_date.strftime('%d/%m/%Y')},
        'questions': {
            'total': total_q,
            'avg_per_day': round(total_q / days, 1),
            'per_day': series,
            'peak': peak,
            'low': low,
            'top': [{'text': t, 'count': c} for t, c in questions.most_common(3)],
        },
        'answers': {
            'legal_total': len(legal),
            'grounded': len(answered),
            'refused': len(refused),
            'llm_errors': len(llm_errors),
            # Tỷ lệ có căn cứ: trong các câu pháp lý hệ thống xét được (bỏ lượt Gemini lỗi)
            'grounded_rate': round(len(answered) / judged * 100, 1) if judged else None,
            'refused_rate': round(len(refused) / judged * 100, 1) if judged else None,
        },
        'latency': {'median_total_ms': _median(totals), 'sample_size': len(totals)},
        'confidence': {'mean': round(sum(confs) / len(confs), 3) if confs else None,
                       'threshold': getattr(settings, 'RAG_CONFIDENCE_THRESHOLD', 0.20)},
        'domains': domain_rows,
        'domains_basis': dom_total,
        'ratings': {'likes': likes, 'dislikes': dislikes,
                    'approval_rate': round(likes / (likes + dislikes) * 100, 1) if (likes + dislikes) else None},
    }


@csrf_exempt
def admin_system_stats_api(request):
    """
    API 21 (IsAdminUser): {"total_docs", "total_procedures", "total_chunks", "avg_latency_ms"} theo Bảng 3.3,
    kèm "details": văn bản quá 90 ngày chưa rà soát, câu hỏi chưa trả lời được, đánh giá, cấu hình mô hình.
    """
    is_admin, status_code, err_msg, _ = authenticate_admin_request(request)
    if not is_admin:
        return JsonResponse({'success': False, 'error': err_msg}, status=status_code)

    if request.method != 'GET':
        return JsonResponse({'success': False, 'error': 'Method not allowed'}, status=405)

    # Độ trễ trung bình: chỉ tính câu pháp lý đã được trả lời (bỏ câu xã giao, câu bị từ chối, lượt Gemini lỗi)
    latencies = [
        float(t['total_ms'])
        for t in ChatMessage.objects.filter(role='assistant', intent='legal', is_unanswered=False)
        .values_list('timing', flat=True)
        if isinstance(t, dict) and isinstance(t.get('total_ms'), (int, float)) and not t.get('llm_error')
    ]
    avg_latency = round(sum(latencies) / len(latencies), 1) if latencies else None

    cutoff_date = timezone.now() - timedelta(days=90)
    # Đánh giá theo trạng thái hiện tại của từng tin nhắn (bấm lại like/dislike không bị đếm trùng)
    rated = ChatMessage.objects.filter(role='assistant', rating__isnull=False)
    likes = rated.filter(rating=1).count()
    dislikes = rated.filter(rating=-1).count()
    unanswered = ChatMessage.objects.filter(role='assistant', is_unanswered=True)

    try:
        days = int(request.GET.get('days', 30))
    except (TypeError, ValueError):
        days = 30
    if days not in ANALYTICS_PERIODS:
        days = 30

    return JsonResponse({
        'success': True,
        'analytics': build_admin_analytics(days),
        'total_docs': LegalDocument.objects.count(),
        'total_procedures': Procedure.objects.count(),
        'total_chunks': DocumentChunk.objects.count(),
        'avg_latency_ms': avg_latency,
        'details': {
            'latency_sample_size': len(latencies),
            'overdue_review_documents': LegalDocument.objects.filter(last_checked_at__lt=cutoff_date).count(),
            'unanswered_questions': unanswered.count(),
            # Số câu đang chờ ở hàng đợi API 20 (cả câu bị Dislike): khớp huy hiệu sidebar và trang Câu hỏi
            'unanswered_unresolved': review_queue().filter(is_resolved=False).count(),
            'feedback_summary': {
                'likes': likes,
                'dislikes': dislikes,
                'approval_rate': round(likes / (likes + dislikes) * 100, 1) if (likes + dislikes) else None,
                'system_feedback': Feedback.objects.filter(feedback_type='SYSTEM_FEEDBACK').count(),
            },
            'models_config': {
                'primary': getattr(settings, 'GEMINI_PRIMARY_MODEL', 'gemini-3.5-flash-lite'),
                'fallbacks': getattr(settings, 'GEMINI_FALLBACK_MODELS', ['gemini-3.8-flash', 'gemini-3.1-flash-lite']),
                'rag_threshold': getattr(settings, 'RAG_CONFIDENCE_THRESHOLD', 0.20),
            },
        },
    }, status=200)


@csrf_exempt
def admin_documents_list_api(request):
    """API 22: Danh sách văn bản luật Admin phân trang & tìm kiếm (IsAdminUser)."""
    is_admin, status_code, err_msg, _ = authenticate_admin_request(request)
    if not is_admin:
        return JsonResponse({'success': False, 'error': err_msg}, status=status_code)

    q = request.GET.get('q', '').strip()
    status_filter = request.GET.get('status', '').strip()

    queryset = LegalDocument.objects.select_related('replaced_by').annotate(chunk_count=models.Count('chunks')).order_by('-created_at')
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
        # Màn Quản lý văn bản (Figma 58:948): lĩnh vực đã gán (bộ lọc phạm vi); chưa gán thì suy từ tên văn bản
        'domain': d.category or _domain_of_source({'source_type': 'law', 'source_title': d.title}),
        'category': d.category,
        'issued_date': d.issued_date.strftime('%d/%m/%Y') if d.issued_date else None,
        'issued_date_iso': d.issued_date.isoformat() if d.issued_date else None,
        'effective_date_iso': d.effective_date.isoformat() if d.effective_date else None,
        'source_url': public_url(d.source_url),
        'updated_at': timezone.localtime(d.updated_at).strftime('%H:%M %d/%m/%Y'),
        # Màn Cập nhật hiệu lực (Figma 58:3052): ngày rà soát để tính số ngày, văn bản thay thế
        'last_checked_iso': timezone.localtime(d.last_checked_at).date().isoformat() if d.last_checked_at else None,
        'replaced_by_id': d.replaced_by_id,
        'replaced_by_number': d.replaced_by.document_number if d.replaced_by else None,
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
    API 23: Sửa thông tin văn bản luật (PUT - IsAdminUser). Đổi nội dung thì cắt lại chunk + vector.
    API 24: Xóa văn bản luật, xóa kèm toàn bộ chunk và vector (DELETE - IsAdminUser).
    """
    is_admin, status_code, err_msg, _ = authenticate_admin_request(request)
    if not is_admin:
        return JsonResponse({'success': False, 'error': err_msg}, status=status_code)

    doc = LegalDocument.objects.filter(id=document_id).first()
    if not doc:
        return JsonResponse({'success': False, 'error': 'Không tìm thấy văn bản'}, status=404)

    # API 24: Xóa văn bản (chunk xóa theo CASCADE; trích dẫn cũ giữ lại với chunk = NULL)
    if request.method == 'DELETE':
        num_chunks = doc.chunks.count()
        doc_id = doc.id
        doc.delete()
        return JsonResponse({
            'success': True,
            'document_id': doc_id,
            'deleted_chunks': num_chunks,
            'message': 'Xóa văn bản và toàn bộ chunks thành công',
        }, status=200)

    if request.method != 'PUT':
        return JsonResponse({'success': False, 'error': 'Method not allowed'}, status=405)

    # API 23: Chỉnh sửa văn bản
    data, error = parse_json_object(request)
    if error:
        return error

    def bad(msg):
        return JsonResponse({'success': False, 'error': msg}, status=400)

    for key in ('title', 'document_number', 'document_type', 'content', 'status'):
        if key in data and not isinstance(data[key], str):
            return bad(f'"{key}" phải là chuỗi văn bản.')
    if 'title' in data:
        if not data['title'].strip():
            return bad('"title" không được để trống.')
        doc.title = data['title'].strip()
    if 'document_number' in data:
        number = data['document_number'].strip()
        if not number:
            return bad('"document_number" không được để trống.')
        if LegalDocument.objects.filter(document_number=number).exclude(id=doc.id).exists():
            return bad(f'Số hiệu {number} đã thuộc văn bản khác.')
        doc.document_number = number
    if 'document_type' in data:
        if data['document_type'] not in DOCUMENT_TYPES:
            return bad(f'"document_type" phải là một trong: {", ".join(DOCUMENT_TYPES)}.')
        doc.document_type = data['document_type']
    if 'status' in data:
        if data['status'] not in DOCUMENT_STATUSES:
            return bad(f'"status" phải là một trong: {", ".join(DOCUMENT_STATUSES)}.')
        doc.status = data['status']
    for key in ('issued_date', 'effective_date'):
        if key in data:
            day, err = parse_optional_date(data[key], key)
            if err:
                return bad(err)
            setattr(doc, key, day)
    if 'source_url' in data:
        url, err = clean_source_url(data['source_url'])
        if err:
            return bad(err)
        doc.source_url = url
    if 'category' in data:
        # Lĩnh vực cho bộ lọc phạm vi tra cứu; chuỗi rỗng = chưa phân loại (tìm ở mọi phạm vi)
        if not isinstance(data['category'], str) or (data['category'] and data['category'] not in RETRIEVAL_SCOPES):
            return bad(f'"category" phải là một trong: {", ".join(RETRIEVAL_SCOPES)} (hoặc chuỗi rỗng).')
        doc.category = data['category']
    content_changed = 'content' in data and data['content'].strip() != (doc.content or '').strip()
    if 'content' in data:
        if not data['content'].strip():
            return bad('"content" không được để trống.')
        doc.content = data['content']

    from core.indexing import rebuild_document_chunks
    total_chunks = None
    try:
        with transaction.atomic():
            doc.save()
            if content_changed:
                total_chunks = rebuild_document_chunks(doc)
    except Exception as e:
        logger.error("API 23: không cập nhật được văn bản %s: %s", doc.id, e)
        return JsonResponse({
            'success': False,
            'error': 'Không sinh được vector cho nội dung mới; văn bản giữ nguyên như trước. Vui lòng thử lại sau.',
        }, status=503)

    return JsonResponse({
        'success': True,
        'id': doc.id,
        'title': doc.title,
        'rechunked': content_changed,
        'total_chunks': total_chunks if total_chunks is not None else doc.chunks.count(),
    }, status=200)
