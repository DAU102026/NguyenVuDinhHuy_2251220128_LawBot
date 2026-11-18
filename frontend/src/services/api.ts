/**
 * API Service tương tác với Django Backend LawBot — Chuẩn hóa 24 APIs theo Bảng 3.3
 */

import type {
  ChatSession,
  Message,
  InspectorResponse,
  ChunkDetail,
  CitationSource,
  TimingBreakdown,
  ProcedureDetailItem,
  SystemStats,
} from '../types';

import { getAdminSession } from './adminAuth';

export type { SystemStats };

const API_BASE = ''; // Đã cấu hình Vite Proxy chuyển hướng /api -> http://127.0.0.1:8000

// Helper gắn JWT của phiên quản trị (xem services/adminAuth.ts)
function getAdminAuthHeaders(): Record<string, string> {
  const token = getAdminSession()?.access;
  const headers: Record<string, string> = { 'Content-Type': 'application/json' };
  if (token) {
    headers['Authorization'] = `Bearer ${token}`;
  }
  return headers;
}

// API 4: chỉ trả về các phiên mà trình duyệt này giữ token (nhiều token ngăn cách bằng dấu phẩy)
export async function fetchSessions(sessionTokens: string[]): Promise<ChatSession[]> {
  if (sessionTokens.length === 0) return [];
  const headers: Record<string, string> = { 'X-Session-Token': sessionTokens.join(',') };

  const res = await fetch(`${API_BASE}/api/chat/sessions/`, { headers });
  if (!res.ok) throw new Error('Không thể tải danh sách phiên trò chuyện');
  const data = await res.json();
  return data.sessions || [];
}

export async function createNewSession(title?: string): Promise<{ session_id: string; session_token: string; title: string }> {
  const res = await fetch(`${API_BASE}/api/chat/sessions/new/`, {
    method: 'POST',
    headers: { 'Content-Type': 'application/json' },
    body: JSON.stringify({ title: title || 'Cuộc trò chuyện mới' }),
  });
  if (!res.ok) {
    const body = await res.json().catch(() => null);
    if (res.status === 429 && body && typeof body.error === 'string') {
      throw new Error(body.error);
    }
    throw new Error('Không thể tạo phiên trò chuyện mới');
  }
  const data = await res.json();
  return {
    session_id: data.session_id,
    session_token: data.session_token,
    title: data.title,
  };
}

export async function fetchSessionMessages(
  sessionId: string,
  sessionToken?: string
): Promise<{ session: ChatSession; messages: Message[] }> {
  const headers: Record<string, string> = {};
  if (sessionToken) headers['X-Session-Token'] = sessionToken;

  const res = await fetch(`${API_BASE}/api/chat/sessions/${sessionId}/`, { headers });
  if (!res.ok) throw new Error('Không thể tải lịch sử phiên trò chuyện');
  const data = await res.json();
  return {
    session: data.session,
    messages: (data.messages || []).map((m: any) => ({
      id: m.id,
      role: m.role || (m.sender === 'bot' ? 'assistant' : 'user'),
      sender: m.sender || (m.role === 'assistant' ? 'bot' : 'user'),
      // Giữ intent để phân biệt câu xã giao với câu pháp lý khi nạp lại lịch sử phiên
      intent: m.intent,
      content: m.content,
      rewritten_query: m.rewritten_query,
      confidence_score: m.confidence_score,
      is_unanswered: m.is_unanswered,
      is_resolved: m.is_resolved,
      sources: m.sources,
      timing: m.timing,
      rating: m.rating,
      feedback_comment: m.feedback_comment,
      created_at: m.created_at,
    })),
  };
}

export async function deleteSession(sessionId: string, sessionToken: string): Promise<boolean> {
  const headers: Record<string, string> = {
    'X-Session-Token': sessionToken,
  };

  const res = await fetch(`${API_BASE}/api/chat/sessions/${sessionId}/delete/`, {
    method: 'POST',
    headers,
  });
  if (!res.ok) return false;
  const data = await res.json();
  return !!data.success;
}

export async function updateSessionTitle(
  sessionId: string,
  title: string,
  sessionToken: string
): Promise<boolean> {
  const headers: Record<string, string> = {
    'Content-Type': 'application/json',
    'X-Session-Token': sessionToken,
  };

  const res = await fetch(`${API_BASE}/api/chat/sessions/${sessionId}/`, {
    method: 'POST',
    headers,
    body: JSON.stringify({ title }),
  });
  if (!res.ok) return false;
  const data = await res.json();
  return !!data.success;
}

export async function fetchChunkDetail(chunkId: number): Promise<ChunkDetail | null> {
  const res = await fetch(`${API_BASE}/api/chat/chunks/${chunkId}/`);
  if (!res.ok) return null;
  const data = await res.json();
  if (!data.success || !data.chunk) return null;
  const c = data.chunk;
  return {
    id: c.id,
    reference: c.reference || c.article_ref,
    content: c.content,
    source_type: c.chunk_type || (c.legal_document ? 'law' : 'procedure'),
    document_info: c.legal_document || undefined,
    procedure_info: c.procedure || undefined,
    cross_references: c.cross_references || [],
    metadata: c.metadata || {},
  };
}

export async function runRAGAnalysis(params: {
  q: string;
  rerank?: boolean;
  use_rerank?: boolean;
  use_llm?: boolean;
  use_rewrite?: boolean;
  top_k?: number;
  initial_k?: number;
  chunk_type?: string;
}): Promise<InspectorResponse> {
  const headers = getAdminAuthHeaders();
  const res = await fetch(`${API_BASE}/api/query/`, {
    method: 'POST',
    headers,
    body: JSON.stringify({
      q: params.q,
      rerank: params.use_rerank ?? params.rerank ?? true,
      use_llm: params.use_llm ?? true,
      use_rewrite: params.use_rewrite ?? true,
      top_k: params.top_k ?? 5,
      ...(params.initial_k ? { initial_k: params.initial_k } : {}),
      chunk_type: params.chunk_type || 'all',
    }),
  });

  if (!res.ok) {
    if (res.status === 401 || res.status === 403) {
      throw new Error('Tính năng Soi luồng RAG yêu cầu quyền Quản trị viên (IsAdminUser)');
    }
    const err = await res.json().catch(() => ({}));
    throw new Error(err.error || `HTTP error ${res.status}`);
  }

  const data = await res.json();
  return {
    success: data.success,
    // Khóa theo Bảng 3.3: rewritten_q, initial_chunks, reranked_chunks, llm_answer
    query: data.query || params.q,
    rewritten_query: data.rewritten_q || null,
    use_rerank: params.use_rerank ?? true,
    use_llm: params.use_llm ?? true,
    use_rewrite: params.use_rewrite ?? true,
    ai_answer: data.llm_answer || null,
    timing: data.timing || {},
    initial_count: data.initial_chunks?.length || 0,
    initial_results: data.initial_chunks || [],
    reranked_results: data.reranked_chunks || [],
  };
}

export interface StreamChatCallbacks {
  onSession?: (data: { session_id: string; session_token?: string; title: string; is_new: boolean }) => void;
  onRewrite?: (data: { original: string; rewritten: string | null; duration_ms: number }) => void;
  // Đã tìm kiếm xong, đang xếp hạng lại (sự kiện SSE "progress")
  onProgress?: (data: { stage: string; retriever_ms?: number }) => void;
  onSources?: (data: { sources: CitationSource[]; timing?: any }) => void;
  onToken?: (token: string) => void;
  onDone?: (data: {
    message_id?: number | null;
    session_id?: string;
    confidence_score?: number;
    is_refused?: boolean;
    sources?: CitationSource[];
    used_sources?: number[];
    intent?: string;
    timing?: Partial<TimingBreakdown>;
    grounding?: 'high' | 'medium' | 'low';
    llm_error?: boolean;
    answer?: string;
  }) => void;
  onError?: (err: Error) => void;
}

export class ChatRequestError extends Error {
  status: number;
  code?: string;
  constructor(message: string, status: number, code?: string) {
    super(message);
    this.name = 'ChatRequestError';
    this.status = status;
    this.code = code;
  }
}

export async function streamChat(
  params: {
    session_id?: string;
    q: string;
    use_rewrite?: boolean;
    use_rerank?: boolean;
    top_k?: number;
    initial_k?: number;
    sessionToken?: string;
    // Nút "Dừng": hủy request, server dừng ở lần ghi sự kiện kế tiếp
    signal?: AbortSignal;
  },
  callbacks: StreamChatCallbacks
): Promise<void> {
  const headers: Record<string, string> = { 'Content-Type': 'application/json' };
  if (params.sessionToken) {
    headers['X-Session-Token'] = params.sessionToken;
  }

  const res = await fetch(`${API_BASE}/api/chat/stream/`, {
    method: 'POST',
    headers,
    body: JSON.stringify({
      session_id: params.session_id,
      q: params.q,
      use_rewrite: params.use_rewrite ?? true,
      use_rerank: params.use_rerank ?? true,
      top_k: params.top_k ?? 5,
      ...(params.initial_k ? { initial_k: params.initial_k } : {}),
    }),
    signal: params.signal,
  });

  if (!res.ok) {
    // 429 (BR-04: quá 20 câu/phiên, 5 phiên mới/giờ, 30 câu/phút) và 400 (câu hỏi quá 500 ký tự):
    // hiển thị đúng thông báo server trả về, trong đó có thời gian cần chờ
    const body = await res.json().catch(() => null);
    const serverMsg = body && typeof body.error === 'string' ? body.error : '';
    throw new ChatRequestError(serverMsg || `Lỗi kết nối (${res.status}).`, res.status, body?.code);
  }

  if (!res.body) throw new Error('Không nhận được ReadableStream từ server');

  const reader = res.body.getReader();
  const decoder = new TextDecoder('utf-8');
  let buffer = '';

  try {
    while (true) {
      const { done, value } = await reader.read();
      if (done) break;

      buffer += decoder.decode(value, { stream: true });
      const blocks = buffer.split('\n\n');
      buffer = blocks.pop() || '';

      for (const block of blocks) {
        if (!block.trim()) continue;

        let eventType = 'message';
        let eventData = '';

        const lines = block.split('\n');
        for (const line of lines) {
          if (line.startsWith('event: ')) {
            eventType = line.substring(7).trim();
          } else if (line.startsWith('data: ')) {
            eventData = line.substring(6);
          }
        }

        if (!eventData) continue;

        try {
          const parsed = JSON.parse(eventData);

          switch (eventType) {
            case 'session':
              callbacks.onSession?.(parsed);
              break;
            case 'rewrite':
              callbacks.onRewrite?.(parsed);
              break;
            case 'progress':
              callbacks.onProgress?.(parsed);
              break;
            case 'sources':
              callbacks.onSources?.(parsed);
              break;
            case 'token':
              callbacks.onToken?.(parsed.text);
              break;
            case 'done':
              callbacks.onDone?.(parsed);
              break;
            case 'error':
              callbacks.onError?.(new Error(parsed.message || 'Lỗi từ luồng SSE'));
              break;
          }
        } catch (e) {
          console.warn('Lỗi parse SSE JSON:', e, eventData);
        }
      }
    }
  } catch (err: any) {
    callbacks.onError?.(err);
    throw err;
  }
}

export async function submitMessageFeedback(
  messageId: number | string,
  rating: number | null,
  comment?: string,
  sessionToken?: string
): Promise<boolean> {
  try {
    const headers: Record<string, string> = { 'Content-Type': 'application/json' };
    if (sessionToken) headers['X-Session-Token'] = sessionToken;

    const res = await fetch(`${API_BASE}/api/chat/messages/${messageId}/feedback/`, {
      method: 'POST',
      headers,
      body: JSON.stringify({ rating, comment: comment || '' }),
    });
    if (!res.ok) return false;
    const data = await res.json();
    return !!data.success;
  } catch (err) {
    console.error('Lỗi gửi feedback:', err);
    return false;
  }
}

// API 13: góp ý hệ thống. Trả thông báo lỗi của server (vd. vượt 5 lượt/giờ) để hiển thị cho người dùng.
export async function submitGeneralFeedback(
  content: string,
  sessionToken?: string,
): Promise<{ ok: boolean; error?: string }> {
  try {
    const headers: Record<string, string> = { 'Content-Type': 'application/json' };
    if (sessionToken) headers['X-Session-Token'] = sessionToken;

    const res = await fetch(`${API_BASE}/api/feedback/`, {
      method: 'POST',
      headers,
      body: JSON.stringify({ content }),
    });
    if (res.ok) return { ok: true };
    const body = await res.json().catch(() => null);
    return { ok: false, error: (body && typeof body.error === 'string' && body.error) || `Không gửi được góp ý (mã ${res.status}).` };
  } catch (err) {
    console.error('Lỗi gửi góp ý hệ thống:', err);
    return { ok: false, error: 'Không kết nối được máy chủ. Vui lòng thử lại sau.' };
  }
}

export async function fetchProcedures(params?: {
  category?: string;
  level?: string;
  q?: string;
  page?: number;
  pageSize?: number;
}): Promise<{ total: number; procedures: any[] }> {
  const query = new URLSearchParams();
  if (params?.category) query.append('category', params.category);
  if (params?.level) query.append('level', params.level);
  if (params?.q) query.append('q', params.q);
  if (params?.page) query.append('page', String(params.page));
  if (params?.pageSize) query.append('page_size', String(params.pageSize));

  const res = await fetch(`${API_BASE}/api/procedures/?${query.toString()}`);
  if (!res.ok) throw new Error('Không thể tải danh sách TTHC');
  const data = await res.json();
  return {
    total: data.total || 0,
    procedures: data.procedures || [],
  };
}

export async function fetchProcedureDetail(id: number): Promise<ProcedureDetailItem | null> {
  const res = await fetch(`${API_BASE}/api/procedures/${id}/`);
  if (!res.ok) return null;
  const data = await res.json();
  return data.procedure || null;
}

// API 14: đăng nhập quản trị. Trả nguyên thông báo lỗi của server (sai mật khẩu, không có quyền, bị khóa 15 phút).
export async function adminLogin(
  username: string,
  password: string,
): Promise<{ ok: true; access: string; username: string; expires_in: number } | { ok: false; error: string; status: number }> {
  try {
    const res = await fetch(`${API_BASE}/api/admin/login/`, {
      method: 'POST',
      headers: { 'Content-Type': 'application/json' },
      body: JSON.stringify({ username, password }),
    });
    const body = await res.json().catch(() => null);
    if (res.ok && body?.access) return { ok: true, access: body.access, username: body.user?.username || username, expires_in: body.expires_in || 3600 };
    // Lỗi 429 của server đã kèm thời gian cần chờ trong câu báo
    const error = (body && typeof body.error === 'string' && body.error) || `Đăng nhập không thành công (mã ${res.status}).`;
    return { ok: false, error, status: res.status };
  } catch {
    return { ok: false, error: 'Không kết nối được máy chủ. Vui lòng thử lại sau.', status: 0 };
  }
}
