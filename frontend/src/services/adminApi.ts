import { clearAdminSession, getAdminSession } from './adminAuth';

// Gọi API quản trị kèm JWT. 401 = token hết hạn/không hợp lệ: xóa phiên để RequireAdmin đưa về màn đăng nhập.
export class AdminAuthError extends Error {}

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
  if (!res.ok) throw new Error((body && typeof body.error === 'string' && body.error) || `Lỗi máy chủ (mã ${res.status}).`);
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
