import { clearAdminSession, getAdminSession } from './adminAuth';

// Gọi API quản trị kèm JWT. 401 = token hết hạn/không hợp lệ: xóa phiên để RequireAdmin đưa về màn đăng nhập.
export class AdminAuthError extends Error {}

// Lỗi API kèm mã HTTP và nội dung trả về (vd. 409 trùng số hiệu có document_id của văn bản đã có)
export class AdminApiError extends Error {
  status: number;
  body: Record<string, unknown> | null;
  constructor(message: string, status: number, body: Record<string, unknown> | null) {
    super(message);
    this.status = status;
    this.body = body;
  }
}

export async function adminRequest<T>(path: string, init: RequestInit = {}): Promise<T> {
  const session = getAdminSession();
  if (!session) throw new AdminAuthError('Phiên đăng nhập đã hết hạn.');
  const headers = new Headers(init.headers);
  headers.set('Authorization', `Bearer ${session.access}`);
  if (init.body && !(init.body instanceof FormData) && !headers.has('Content-Type')) headers.set('Content-Type', 'application/json');
  const res = await fetch(path, { ...init, headers });
  if (res.status === 401) {
    clearAdminSession();
    throw new AdminAuthError('Phiên đăng nhập đã hết hạn.');
  }
  const body = await res.json().catch(() => null);
  if (!res.ok) throw new AdminApiError((body && typeof body.error === 'string' && body.error) || `Lỗi máy chủ (mã ${res.status}).`, res.status, body);
  return body as T;
}

/* ---------- API 21: thống kê ---------- */
export interface AdminAnalytics {
  period: { days: number; from: string; to: string };
  questions: {
    total: number;
    avg_per_day: number;
    per_day: { date: string; count: number }[];
    peak: { date: string; count: number } | null;
    low: { date: string; count: number } | null;
    top: { text: string; count: number }[];
  };
  answers: { legal_total: number; grounded: number; refused: number; llm_errors: number; grounded_rate: number | null; refused_rate: number | null };
  latency: { median_total_ms: number | null; sample_size: number };
  confidence: { mean: number | null; threshold: number };
  domains: { name: string; count: number; pct: number }[];
  domains_basis: number;
  ratings: { likes: number; dislikes: number; approval_rate: number | null };
}

export interface AdminStatsResponse {
  analytics: AdminAnalytics;
  total_docs: number;
  total_procedures: number;
  total_chunks: number;
  details: {
    unanswered_questions: number;
    unanswered_unresolved: number;
    overdue_review_documents: number;
    models_config: { primary: string; fallbacks: string[]; rag_threshold: number };
  };
}

export const fetchAdminStats = (days: number) => adminRequest<AdminStatsResponse>(`/api/admin/system-stats/?days=${days}`);

/* ---------- API 15, 22, 23, 24: văn bản pháp luật ---------- */
export const DOCUMENT_TYPES = ['Luật', 'Bộ luật', 'Nghị định', 'Thông tư', 'Quyết định']; // khớp LegalDocument.DOCUMENT_TYPE_CHOICES

export interface AdminDocument {
  id: number;
  title: string;
  document_number: string;
  document_type: string;
  status: string;
  status_display: string;
  effective_date: string | null;
  effective_date_iso: string | null;
  issued_date: string | null;
  issued_date_iso: string | null;
  last_checked_at: string | null;
  needs_review: boolean;
  chunk_count: number;
  domain: string;
  // Lĩnh vực đã gán cho bộ lọc phạm vi ('' = chưa phân loại)
  category?: string;
  source_url: string;
  updated_at: string;
  last_checked_iso: string | null;
  replaced_by_id: number | null;
  replaced_by_number: string | null;
}

export const fetchAdminDocuments = () =>
  adminRequest<{ total: number; documents: AdminDocument[] }>('/api/admin/documents/?page_size=100');

export const uploadAdminDocument = (form: FormData) =>
  adminRequest<{ document_id: number; total_chunks: number; message: string; extraction?: { method: string; pages: number | null; ocr_warnings: string[] } }>(
    '/api/admin/documents/upload/',
    { method: 'POST', body: form },
  );

export const updateAdminDocument = (id: number, data: Record<string, string>) =>
  adminRequest<{ total_chunks?: number | null }>(`/api/admin/documents/${id}/`, { method: 'PUT', body: JSON.stringify(data) });

export const deleteAdminDocument = (id: number) =>
  adminRequest<{ deleted_chunks: number }>(`/api/admin/documents/${id}/`, { method: 'DELETE' });

/* ---------- API 16: cập nhật hiệu lực văn bản ---------- */
export const DOCUMENT_STATUSES = [
  { value: 'active', label: 'Còn hiệu lực' },
  { value: 'partially_expired', label: 'Hết hiệu lực một phần' },
  { value: 'expired', label: 'Hết hiệu lực' },
] as const;

// Không gửi last_checked_at thì server lấy hôm nay làm ngày rà soát
export const updateDocumentValidity = (
  id: number,
  body: { status?: string; replaced_by_id?: number | null; last_checked_at?: string },
) => adminRequest<{ status: string; status_display: string; last_checked_at: string }>(`/api/admin/documents/${id}/validity/`, {
  method: 'PATCH',
  body: JSON.stringify(body),
});

/* ---------- API 18, 19: thủ tục hành chính ---------- */
export const PROCEDURE_CATEGORIES = ['Hộ tịch', 'Đất đai', 'Lao động', 'Bảo hiểm', 'Khác']; // khớp Procedure.CATEGORY_CHOICES
export const PROCEDURE_LEVELS = ['Cấp Xã', 'Cấp Tỉnh', 'Cấp Tỉnh, Cấp Xã'];

export interface ProcedureStepInput { title: string; description: string; note?: string }
export type ProcedurePayload = Partial<{
  name: string;
  procedure_code: string;
  category: string;
  level: string;
  description: string;
  submission_place: string;
  fee: string;
  processing_time: string;
  legal_basis: string;
  required_documents: string;
  steps: ProcedureStepInput[];
}>;

interface ReindexResult { total_chunks: number; index_status: 'embedded_success' | 'embedding_failed'; index_error?: string }

export const createAdminProcedure = (data: ProcedurePayload) =>
  adminRequest<{ id: number; title: string } & ReindexResult>('/api/admin/procedures/', { method: 'POST', body: JSON.stringify(data) });

export const updateAdminProcedure = (id: number, data: ProcedurePayload) =>
  adminRequest<{ procedure_id: number; updated_at: string } & ReindexResult>(`/api/admin/procedures/${id}/`, { method: 'PUT', body: JSON.stringify(data) });

/* ---------- API 20: câu hỏi chưa trả lời được ---------- */
export interface UnansweredItem {
  id: number;
  query: string;
  rewritten_query: string;
  confidence_score: number | null;
  // disliked: câu trả lời bị người dùng đánh giá Dislike (FR-11), kèm ý kiến nếu có
  reason: 'low_confidence' | 'llm_error' | 'disliked';
  is_disliked: boolean;
  feedback_comment: string;
  is_resolved: boolean;
  session_id: string;
  created_at: string; // "dd/mm/YYYY HH:MM" giờ Việt Nam
}

// API giới hạn 100 dòng/trang: tải lần lượt tới hết
export async function fetchAllUnanswered(): Promise<UnansweredItem[]> {
  const all: UnansweredItem[] = [];
  for (let page = 1; page <= 50; page++) {
    const res = await adminRequest<{ total: number; items: UnansweredItem[] }>(`/api/admin/unanswered-questions/?page=${page}&limit=100`);
    all.push(...res.items);
    if (all.length >= res.total || !res.items.length) break;
  }
  return all;
}

export const setUnansweredResolved = (id: number, isResolved: boolean) =>
  adminRequest<{ success: boolean }>(`/api/admin/unanswered-questions/${id}/`, { method: 'PATCH', body: JSON.stringify({ is_resolved: isResolved }) });

// Báo cho huy hiệu "Câu hỏi chưa trả lời" ở sidebar cập nhật ngay.
// Có count thì đặt thẳng số đó, không có thì sidebar tự tải lại từ API 21.
export const UNANSWERED_CHANGED = 'lawbot:unanswered-changed';
export const notifyUnansweredChanged = (count?: number) =>
  window.dispatchEvent(new CustomEvent<number | undefined>(UNANSWERED_CHANGED, { detail: count }));

/* ---------- API 3: soi luồng RAG (Inspector) ---------- */
export interface RagChunk {
  id: number;
  initial_rank?: number | null;
  final_rank?: number;
  rank_delta?: number;
  similarity_score: number;
  rerank_score?: number;
  reference: string;
  source_type: 'law' | 'procedure';
  source_title: string;
  source_number: string;
  content: string;
  cross_references: string[];
  doc_status: string | null;
  doc_status_label: string;
  replaced_by_number: string;
  char_count: number;
  // Phạm vi 5 luật liên quan: đoạn thuộc phần không gắn thủ tục trong kho (trang chat bỏ đoạn này)
  out_of_scope_law?: string | null;
  out_of_scope_law_name?: string;
}
export interface RagCrossRef { id: number; source_title: string; source_number: string; reference: string; content: string; referred_by_chunk_id: number }
export type RagLlmStatus = 'answered' | 'refused_low_confidence' | 'llm_error' | 'skipped';
export interface RagInspectResult {
  query: string;
  rewritten_q: string | null;
  search_used: string;
  confidence_score: number;
  initial_chunks: RagChunk[];
  reranked_chunks: RagChunk[];
  cross_references_expanded: RagCrossRef[];
  llm_answer: string | null;
  llm_status: RagLlmStatus;
  used_sources: { index: number; chunk_id: number; match_type: string }[];
  confidence_threshold: number;
  context_chunk_ids: number[];
  // Trang chat sẽ làm gì theo phạm vi 5 luật: refused = cả ngữ cảnh ngoài phạm vi nên từ chối
  law_scope?: { refused: boolean; laws: string[]; law_names: string[]; dropped_chunk_ids: number[] };
  prompt_payload: string;
  system_instruction: string;
  timing: { total_ms: number; rewrite_ms: number; retriever_ms: number; reranker_ms: number; llm_ms: number };
}
export const RAG_TOP_K = 5;
export const RAG_INITIAL_K_RANGE = [10, 40] as const; // khớp RAG_INITIAL_TOP_K_MAX ở settings
export const inspectRag = (p: { q: string; initialK: number; rewrite: boolean; rerank: boolean }) =>
  adminRequest<RagInspectResult>('/api/query/', {
    method: 'POST',
    body: JSON.stringify({ q: p.q, initial_k: p.initialK, top_k: RAG_TOP_K, use_rewrite: p.rewrite, rerank: p.rerank, use_llm: true }),
  });
