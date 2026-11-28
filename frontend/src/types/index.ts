/**
 * TypeScript definitions cho LawBot AI Frontend — Chuẩn hóa Phiên bản 3
 */

export interface ChatSession {
  session_id: string;
  session_token?: string;
  title: string;
  message_count?: number;
  created_at: string;
  updated_at?: string;
}

export interface CitationSource {
  id: number;
  rank: number | null;
  score: number | null;
  reference: string;
  article_ref?: string;
  source_type: 'law' | 'procedure';
  source_type_label: string;
  source_title: string;
  source_number: string;
  category: string;
  validity_status?: string;
  validity_status_label?: string;
  document_status?: string;
  document_status_raw?: string;
  has_validity_warning?: boolean;
  amended_by?: string;
  snippet: string;
  is_cross_reference: boolean;
  // Thủ tục bản địa phương (do UBND một tỉnh/thành công bố): giao diện gắn nhãn phạm vi
  is_local?: boolean;
  issuing_authority?: string;
  // Số [n] gốc trong câu trả lời (server lưu kèm nguồn đã dùng, để ghép lại khi nạp lịch sử)
  marker?: number;
}

export interface TimingBreakdown {
  total_ms: number;
  rewrite_ms: number;
  retriever_ms: number;
  reranker_ms: number;
  llm_ms: number;
  cross_ref_ms?: number;
  llm_error?: boolean;
}

export interface Message {
  id?: number | string;
  // Khóa React cố định cho tin nhắn tạo trên trình duyệt: id tạm bị thay bằng id thật khi server trả "done",
  // giữ khóa này để component không bị dựng lại (hiệu ứng chữ chạy không bị cắt ngang)
  clientKey?: number;
  // Lĩnh vực người dùng đã chọn khi gửi câu hỏi này ('' hoặc không có = toàn bộ); chỉ có ở tin nhắn vừa gửi
  scope?: string;
  role?: 'user' | 'assistant';
  sender: 'user' | 'bot';
  content: string;
  rewritten_query?: string | null;
  confidence_score?: number;
  is_unanswered?: boolean;
  is_resolved?: boolean;
  sources?: CitationSource[];
  used_sources?: number[];
  intent?: string;
  timing?: Partial<TimingBreakdown>;
  grounding?: 'high' | 'medium' | 'low';
  rating?: number | null;
  feedback_comment?: string;
  created_at?: string;
  isStreaming?: boolean;
  // Tiến trình xử lý khi đang stream (Figma Screen 2): tìm kiếm -> xếp hạng lại -> soạn câu trả lời
  stage?: 'retrieve' | 'rerank' | 'answer';
  stageStartedAt?: number;
  retrieverMs?: number;
  rerankerMs?: number;
  // Số đoạn bước tìm kiếm trả về (sự kiện "progress"), hiện trong khung chờ
  candidateCount?: number;
  // Đang chờ lượt xếp hạng lại (sự kiện "progress" stage "queue"): số câu khác máy chủ đang xử lý hoặc đang chờ.
  // Không có giá trị là không phải chờ hoặc đã tới lượt
  queueOthers?: number;
  // Mô hình bị ngắt giữa chừng và câu trả lời đang được sinh lại bằng mô hình dự phòng (sự kiện "reset")
  restarted?: boolean;
  // Toàn bộ nguồn đã gửi cho mô hình, đúng thứ tự [n] trong câu trả lời (chỉ có ở phiên đang mở)
  all_sources?: CitationSource[];
  // Người dùng bấm "Dừng" khi đang trả lời
  stopped?: boolean;
  // Đo ở trình duyệt (đầu-cuối như người dùng thấy): lúc gửi, tới token đầu, tới khi hoàn tất
  sentAt?: number;
  firstTokenMs?: number;
  doneMs?: number;
  // Mã lỗi khi server từ chối trước khi mở luồng (vd. SESSION_LIMIT_EXCEEDED, QUESTION_TOO_LONG)
  errorCode?: string;
}

export interface ChunkDetail {
  id: number;
  reference: string;
  content: string;
  source_type: 'law' | 'procedure';
  document_info?: {
    title: string;
    document_number: string;
    document_type: string;
    effective_date: string | null;
    status: string;
    status_raw?: string;
    source_url?: string;
  };
  procedure_info?: {
    name: string;
    code: string;
    category: string;
    submission_place: string;
    fee: string;
    processing_time: string;
    level: string;
    source_url?: string;
  };
  cross_references?: string[];
  metadata?: Record<string, any>;
}

export interface ProcedureStepItem {
  id: number;
  step_order: number;
  title: string;
  description: string;
  note: string;
}

export interface ProcedureDetailItem {
  id: number;
  title: string;
  name: string;
  procedure_code: string;
  category: string;
  level: string;
  description: string;
  required_docs: Array<{
    name: string;
    original_qty?: number;
    copy_qty?: number;
    is_mandatory?: boolean;
    type?: string;
  }>;
  required_documents: string;
  submission_place: string;
  fee: string;
  processing_time: string;
  steps_text: string;
  legal_basis_text: string;
  steps: ProcedureStepItem[];
  legal_documents: Array<{
    id: number;
    document_number: string;
    title: string;
    status: string;
    status_raw?: string;
    note: string;
    document_type?: string;
    issued_date?: string | null;
    effective_date?: string | null;
    source_url?: string;
  }>;
  source_url: string;
  issuing_authority?: string;
  is_local?: boolean;
  updated_at: string;
}

export interface SystemStats {
  total_documents: number;
  total_procedures: number;
  total_chunks: number;
  overdue_review_documents: number;
  feedback_summary: {
    total: number;
    likes: number;
    dislikes: number;
    approval_rate: number;
  };
  models_config: {
    primary: string;
    fallbacks: string[];
    rag_threshold: number;
  };
}
