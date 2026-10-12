/**
 * API Service tương tác với Django Backend LawBot
 */

import type { ChatSession, Message, InspectorResponse, ChunkDetail, CitationSource, TimingBreakdown } from '../types';

const API_BASE = ''; // Đã cấu hình Vite Proxy chuyển hướng /api -> http://127.0.0.1:8000

export async function fetchSessions(): Promise<ChatSession[]> {
  const res = await fetch(`${API_BASE}/api/chat/sessions/`);
  if (!res.ok) throw new Error('Không thể tải danh sách phiên trò chuyện');
  const data = await res.json();
  return data.sessions || [];
}

export async function createNewSession(title?: string): Promise<{ session_id: string; title: string }> {
  const res = await fetch(`${API_BASE}/api/chat/sessions/new/`, {
    method: 'POST',
    headers: { 'Content-Type': 'application/json' },
    body: JSON.stringify({ title: title || 'Cuộc trò chuyện mới' }),
  });
  if (!res.ok) throw new Error('Không thể tạo phiên trò chuyện mới');
  const data = await res.json();
  return { session_id: data.session_id, title: data.title };
}

export async function fetchSessionMessages(sessionId: string): Promise<{ session: ChatSession; messages: Message[] }> {
  const res = await fetch(`${API_BASE}/api/chat/sessions/${sessionId}/`);
  if (!res.ok) throw new Error('Không thể tải lịch sử phiên trò chuyện');
  const data = await res.json();
  return {
    session: data.session,
    messages: (data.messages || []).map((m: any) => ({
      id: m.id,
      sender: m.sender,
      content: m.content,
      rewritten_query: m.rewritten_query,
      sources: m.sources,
      timing: m.timing,
      created_at: m.created_at,
    })),
  };
}

export async function deleteSession(sessionId: string): Promise<boolean> {
  const res = await fetch(`${API_BASE}/api/chat/sessions/${sessionId}/delete/`, {
    method: 'POST',
  });
  if (!res.ok) return false;
  const data = await res.json();
  return !!data.success;
}

export async function updateSessionTitle(sessionId: string, title: string): Promise<boolean> {
  const res = await fetch(`${API_BASE}/api/chat/sessions/${sessionId}/`, {
    method: 'POST',
    headers: { 'Content-Type': 'application/json' },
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
    reference: c.reference,
    content: c.content,
    source_type: c.chunk_type || (c.legal_document ? 'law' : 'procedure'),
    document_info: c.legal_document || c.document || undefined,
    procedure_info: c.procedure || undefined,
    cross_references: c.cross_references || c.metadata?.cross_references || [],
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
  const res = await fetch(`${API_BASE}/api/query/`, {
    method: 'POST',
    headers: { 'Content-Type': 'application/json' },
    body: JSON.stringify({
      q: params.q,
      rerank: params.use_rerank ?? params.rerank ?? true,
      use_llm: params.use_llm ?? true,
      use_rewrite: params.use_rewrite ?? true,
      top_k: params.top_k ?? 5,
      initial_k: params.initial_k ?? 15,
      chunk_type: params.chunk_type || 'all',
    }),
  });
  if (!res.ok) {
    const err = await res.json().catch(() => ({}));
    throw new Error(err.error || 'Lỗi khi gọi API phân tích RAG');
  }
  return await res.json();
}

/**
 * Xử lý luồng SSE Streaming cho giao diện Chat
 */
export interface StreamChatCallbacks {
  onSession?: (data: { session_id: string; title: string; is_new: boolean }) => void;
  onRewrite?: (data: { original: string; rewritten: string | null; duration_ms: number }) => void;
  onSources?: (data: { sources: CitationSource[]; timing: { retriever_ms: number; reranker_ms: number } }) => void;
  onToken?: (token: string) => void;
  onDone?: (data: { timing: TimingBreakdown; grounding?: 'high' | 'medium' | 'low'; message_id?: number; sources?: CitationSource[] }) => void;
  onError?: (error: Error) => void;
}

export async function streamChat(
  params: {
    session_id?: string;
    q: string;
    use_rewrite?: boolean;
    use_rerank?: boolean;
    top_k?: number;
    initial_k?: number;
  },
  callbacks: StreamChatCallbacks
): Promise<void> {
  const res = await fetch(`${API_BASE}/api/chat/stream/`, {
    method: 'POST',
    headers: { 'Content-Type': 'application/json' },
    body: JSON.stringify({
      session_id: params.session_id,
      q: params.q,
      use_rewrite: params.use_rewrite ?? true,
      use_rerank: params.use_rerank ?? true,
      top_k: params.top_k ?? 5,
      initial_k: params.initial_k ?? (params.use_rewrite ? 20 : 35),
    }),
  });

  if (!res.ok) {
    const errorText = await res.text();
    throw new Error(`Lỗi kết nối (${res.status}): ${errorText}`);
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
  comment?: string
): Promise<boolean> {
  try {
    const res = await fetch(`${API_BASE}/api/chat/messages/${messageId}/feedback/`, {
      method: 'POST',
      headers: { 'Content-Type': 'application/json' },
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

