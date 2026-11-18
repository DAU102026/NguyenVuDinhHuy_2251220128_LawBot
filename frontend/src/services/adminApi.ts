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
