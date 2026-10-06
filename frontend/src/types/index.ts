/**
 * TypeScript definitions cho LawBot AI Frontend
 */

export interface ChatSession {
  session_id: string;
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
  source_type: 'law' | 'procedure';
  source_type_label: string;
  source_title: string;
  source_number: string;
  category: string;
  snippet: string;
  is_cross_reference: boolean;
}

export interface TimingBreakdown {
  total_ms: number;
  rewrite_ms: number;
  retriever_ms: number;
  reranker_ms: number;
  llm_ms: number;
  cross_ref_ms?: number;
}

export interface Message {
  id?: number | string;
  sender: 'user' | 'bot';
  content: string;
  rewritten_query?: string | null;
  sources?: CitationSource[];
  timing?: Partial<TimingBreakdown>;
  grounding?: 'high' | 'medium' | 'low';
  rating?: number | null;
  feedback_comment?: string;
  created_at?: string;
  isStreaming?: boolean;
}

export interface InspectorChunk {
  id?: number;
  rank?: number;
  new_rank?: number;
  old_rank?: number;
  rank_diff?: number;
  score?: number;
  rerank_score?: number;
  old_score?: number;
  reference: string;
  content: string;
  source_type: 'law' | 'procedure';
  source_type_label: string;
  source_title: string;
  source_number: string;
  category: string;
  cross_references?: string[];
  referenced_chunks?: Array<{
    id: number;
    reference: string;
    source_title: string;
    source_number: string;
    content: string;
  }>;
}

export interface InspectorResponse {
  success: boolean;
  query: string;
  rewritten_query: string | null;
  use_rerank: boolean;
  use_llm: boolean;
  use_rewrite: boolean;
  ai_answer: string | null;
  timing: TimingBreakdown;
  initial_count: number;
  initial_results: InspectorChunk[];
  reranked_results: InspectorChunk[];
  error?: string;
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
}
