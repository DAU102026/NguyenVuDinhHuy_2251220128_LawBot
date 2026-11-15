import React, { useState } from 'react';
import { Search, Play, ArrowRight, Layers, FileCheck2, Loader2, Clock } from 'lucide-react';
import type { InspectorResponse } from '../types';
import { runRAGAnalysis } from '../services/api';
import { ChunkCard } from './ChunkCard';

interface InspectorPanelProps {
  onSelectChunk: (chunkId: number) => void;
}

const SAMPLE_QUESTIONS = [
  'Người lao động nghỉ việc cần làm gì để chốt sổ BHXH?',
  'Uống rượu lái xe máy bị phạt bao nhiêu tiền và giữ bằng mấy tháng?',
  'Thủ tục đăng ký kết hôn với người nước ngoài cần giấy tờ gì?',
  'Trường hợp nào được cấp giấy chứng nhận quyền sử dụng đất lần đầu?',
];

export const InspectorPanel: React.FC<InspectorPanelProps> = ({ onSelectChunk }) => {
  const [query, setQuery] = useState('Người lao động nghỉ việc cần làm gì để chốt sổ BHXH?');
  const [useRewrite, setUseRewrite] = useState(true);
  const [useRerank, setUseRerank] = useState(true);
  const [useLlm, setUseLlm] = useState(true);
  const [chunkType, setChunkType] = useState('all');
  const [topK, setTopK] = useState(5);
  const [initialK, setInitialK] = useState(20);

  const [loading, setLoading] = useState(false);
  const [result, setResult] = useState<InspectorResponse | null>(null);
  const [error, setError] = useState<string | null>(null);

  const handleAnalyze = async () => {
    if (!query.trim()) return;
    setLoading(true);
    setError(null);

    try {
      const data = await runRAGAnalysis({
        q: query,
        use_rewrite: useRewrite,
        use_rerank: useRerank,
        use_llm: useLlm,
        chunk_type: chunkType,
        top_k: topK,
        initial_k: initialK,
      });
      setResult(data);
    } catch (err: any) {
      setError(err.message || 'Lỗi khi chạy phân tích RAG');
    } finally {
      setLoading(false);
    }
  };

  const timing = result?.timing;
  const totalMs = timing?.total_ms || 1;
  const rwPct = timing?.rewrite_ms ? Math.round((timing.rewrite_ms / totalMs) * 100) : 0;
  const retPct = timing?.retriever_ms ? Math.round((timing.retriever_ms / totalMs) * 100) : 0;
  const rerankPct = timing?.reranker_ms ? Math.round((timing.reranker_ms / totalMs) * 100) : 0;
  const llmPct = timing?.llm_ms ? Math.round((timing.llm_ms / totalMs) * 100) : 0;

  return (
    <div className="flex-1 overflow-y-auto px-4 sm:px-8 py-6 space-y-6 max-w-7xl mx-auto w-full bg-paper text-ink">
      
      {/* Top Banner - Clean Dark Editorial */}
      <div className="p-5 sm:p-6 rounded-2xl bg-paper-pure border border-paper-border shadow-subtle space-y-4">
        <div>
          <div className="inline-flex items-center gap-1.5 px-2 py-0.5 rounded bg-navy/20 text-navy-300 text-xs font-medium mb-1.5 border border-navy-border/40">
            Chế độ Thanh tra Kỹ thuật (RAG Inspector)
          </div>
          <h2 className="font-sans text-xl sm:text-2xl font-bold text-white tracking-tight">
            Thực nghiệm & Soi Luồng Xử Lý RAG
          </h2>
          <p className="text-xs sm:text-sm text-ink-muted mt-1 leading-relaxed max-w-3xl">
            Phục vụ kiểm thử và báo cáo hội đồng: Giám sát trực quan quá trình chuẩn hóa câu hỏi, đối chiếu thứ hạng giữa Bi-Encoder và Cross-Encoder Reranker, và phân rã thời gian xử lý từng chặng.
          </p>
        </div>

        {/* Query Input Box */}
        <div className="flex flex-col sm:flex-row gap-2 pt-1">
          <div className="relative flex-1">
            <input
              type="text"
              value={query}
              onChange={(e) => setQuery(e.target.value)}
              onKeyDown={(e) => e.key === 'Enter' && handleAnalyze()}
              placeholder="Nhập câu hỏi để soi luồng RAG..."
              className="w-full pl-9 pr-4 py-2.5 rounded-xl bg-paper border border-paper-border focus:border-navy focus:outline-none text-white text-sm placeholder:text-ink-subtle shadow-inner"
            />
            <Search className="w-4 h-4 text-ink-subtle absolute left-3 top-3" />
          </div>

          <button
            onClick={handleAnalyze}
            disabled={loading}
            className="flex items-center justify-center gap-2 px-5 py-2.5 rounded-xl bg-navy hover:bg-navy-hover text-white font-medium text-xs transition shadow-subtle disabled:opacity-40"
          >
            {loading ? <Loader2 className="w-3.5 h-3.5 animate-spin" /> : <Play className="w-3.5 h-3.5 fill-white" />}
            <span>{loading ? 'Đang phân tích...' : 'Phân tích luồng'}</span>
          </button>
        </div>

        {/* Sample queries pills */}
        <div className="flex flex-wrap items-center gap-1.5 text-xs pt-1">
          <span className="text-ink-muted font-medium text-xs">Câu hỏi mẫu:</span>
          {SAMPLE_QUESTIONS.map((q, idx) => (
            <button
              key={idx}
              onClick={() => setQuery(q)}
              className="px-2.5 py-1 rounded-lg bg-paper border border-paper-border hover:border-gold/40 text-ink-muted hover:text-white text-xs transition truncate max-w-[280px]"
            >
              {q}
            </button>
          ))}
        </div>
      </div>

      {/* Control Parameters Bar */}
      <div className="p-4 rounded-xl bg-paper-pure border border-paper-border flex flex-wrap items-center justify-between gap-4 text-xs shadow-subtle">
        <div className="flex flex-wrap items-center gap-4 sm:gap-6">
          <label className="flex items-center gap-2 cursor-pointer text-white font-medium">
            <input
              type="checkbox"
              checked={useRewrite}
              onChange={(e) => setUseRewrite(e.target.checked)}
              className="w-3.5 h-3.5 rounded accent-navy"
            />
            <span>Tái viết câu hỏi (Rewriter)</span>
          </label>

          <label className="flex items-center gap-2 cursor-pointer text-white font-medium">
            <input
              type="checkbox"
              checked={useRerank}
              onChange={(e) => setUseRerank(e.target.checked)}
              className="w-3.5 h-3.5 rounded accent-navy"
            />
            <span>Cross-Encoder Reranker</span>
          </label>

          <label className="flex items-center gap-2 cursor-pointer text-white font-medium">
            <input
              type="checkbox"
              checked={useLlm}
              onChange={(e) => setUseLlm(e.target.checked)}
              className="w-3.5 h-3.5 rounded accent-navy"
            />
            <span>LLM Synthesis</span>
          </label>

          {/* Chunk Type Filter */}
          <div className="flex items-center gap-2">
            <span className="text-ink-muted">Dữ liệu:</span>
            <select
              value={chunkType}
              onChange={(e) => setChunkType(e.target.value)}
              className="bg-paper border border-paper-border rounded-md px-2.5 py-1 text-white focus:outline-none"
            >
              <option value="all">Tất cả (Luật + Dịch vụ công)</option>
              <option value="law">Chỉ Văn bản Luật</option>
              <option value="procedure">Chỉ Thủ tục DVC</option>
            </select>
          </div>
        </div>

        {/* Sliders for Top-K & Initial-K */}
        <div className="flex items-center gap-4 text-ink-muted">
          <div className="flex items-center gap-2">
            <span>Top-K:</span>
            <span className="font-semibold font-mono text-gold">{topK}</span>
            <input
              type="range"
              min={3}
              max={10}
              value={topK}
              onChange={(e) => setTopK(Number(e.target.value))}
              className="w-16 accent-navy"
            />
          </div>

          <div className="flex items-center gap-2">
            <span>Ứng viên Rerank:</span>
            <span className="font-semibold font-mono text-gold">{initialK}</span>
            <input
              type="range"
              min={10}
              max={40}
              value={initialK}
              onChange={(e) => setInitialK(Number(e.target.value))}
              className="w-16 accent-navy"
            />
          </div>
        </div>
      </div>

      {error && (
        <div className="p-4 rounded-xl bg-rose-950/60 border border-rose-500/40 text-rose-300 text-sm">
          {error}
        </div>
      )}

      {/* Results Section */}
      {result && (
        <div className="space-y-6">
          
          {/* Timing Breakdown Card */}
          <div className="p-5 rounded-2xl bg-paper-pure border border-paper-border space-y-4 shadow-subtle">
            <div className="flex items-center justify-between">
              <h3 className="font-sans font-bold text-sm text-white flex items-center gap-1.5">
                <Clock className="w-4 h-4 text-gold" />
                <span>Phân rã thời gian xử lý từng chặng (Latency Breakdown)</span>
              </h3>
              <span className="text-xs font-mono font-semibold text-gold px-2.5 py-0.5 rounded bg-paper border border-paper-border">
                Tổng: {timing?.total_ms} ms ({(totalMs / 1000).toFixed(2)}s)
              </span>
            </div>

            {/* Visual Progress Bar */}
            <div className="h-2 rounded-full bg-paper flex overflow-hidden border border-paper-border">
              {rwPct > 0 && <div style={{ width: `${rwPct}%` }} className="bg-emerald-500" title={`Query Rewriter: ${timing?.rewrite_ms}ms`} />}
              {retPct > 0 && <div style={{ width: `${retPct}%` }} className="bg-navy" title={`Bi-Encoder: ${timing?.retriever_ms}ms`} />}
              {rerankPct > 0 && <div style={{ width: `${rerankPct}%` }} className="bg-gold" title={`Cross-Encoder: ${timing?.reranker_ms}ms`} />}
              {llmPct > 0 && <div style={{ width: `${llmPct}%` }} className="bg-indigo-500" title={`Gemini LLM: ${timing?.llm_ms}ms`} />}
            </div>

            {/* Timing Legend Cards */}
            <div className="grid grid-cols-2 sm:grid-cols-4 gap-3 text-xs">
              <div className="p-3 rounded-xl bg-paper border border-paper-border">
                <div className="flex items-center gap-1.5 text-emerald-400 font-medium mb-1">
                  <span className="w-2 h-2 rounded-full bg-emerald-500" />
                  <span>1. Query Rewriter</span>
                </div>
                <div className="text-sm font-mono font-bold text-white">{timing?.rewrite_ms || 0} ms</div>
                <div className="text-xs text-ink-muted">Gemini API</div>
              </div>

              <div className="p-3 rounded-xl bg-paper border border-paper-border">
                <div className="flex items-center gap-1.5 text-navy-300 font-medium mb-1">
                  <span className="w-2 h-2 rounded-full bg-navy" />
                  <span>2. Bi-Encoder</span>
                </div>
                <div className="text-sm font-mono font-bold text-white">{timing?.retriever_ms || 0} ms</div>
                <div className="text-xs text-ink-muted">PostgreSQL + pgvector (HNSW) • BAAI/bge-m3 (1024d)</div>
              </div>

              <div className="p-3 rounded-xl bg-paper border border-paper-border">
                <div className="flex items-center gap-1.5 text-gold font-medium mb-1">
                  <span className="w-2 h-2 rounded-full bg-gold" />
                  <span>3. Cross-Encoder</span>
                </div>
                <div className="text-sm font-mono font-bold text-white">{timing?.reranker_ms || 0} ms</div>
                <div className="text-xs text-ink-muted">BAAI/bge-reranker-v2-m3</div>
              </div>

              <div className="p-3 rounded-xl bg-paper border border-paper-border">
                <div className="flex items-center gap-1.5 text-indigo-400 font-medium mb-1">
                  <span className="w-2 h-2 rounded-full bg-indigo-500" />
                  <span>4. LLM Synthesis</span>
                </div>
                <div className="text-sm font-mono font-bold text-white">{timing?.llm_ms || 0} ms</div>
                <div className="text-xs text-ink-muted">Gemini 3.5 Flash Lite</div>
              </div>
            </div>
          </div>

          {/* Query Rewriter Comparison Box */}
          {result.rewritten_query && (
            <div className="p-4 rounded-xl bg-paper-pure border border-paper-border flex flex-col sm:flex-row items-start sm:items-center justify-between gap-3 text-xs shadow-subtle">
              <div className="space-y-1">
                <span className="text-xs font-semibold text-ink-muted">
                  Kết quả chuẩn hóa ngôn ngữ đời thường sang thuật ngữ pháp lý:
                </span>
                <div className="flex flex-col sm:flex-row sm:items-center gap-2 pt-0.5">
                  <span className="text-ink-muted">"{result.query}"</span>
                  <ArrowRight className="w-3.5 h-3.5 text-gold hidden sm:block flex-shrink-0" />
                  <span className="font-semibold text-gold">"{result.rewritten_query}"</span>
                </div>
              </div>
            </div>
          )}

          {/* AI Answer Summary (if generated) */}
          {result.ai_answer && (
            <div className="p-5 rounded-2xl bg-paper-pure border border-paper-border space-y-2 shadow-subtle">
              <h4 className="font-sans font-bold text-sm text-gold flex items-center gap-1.5">
                <FileCheck2 className="w-4 h-4" />
                <span>Câu trả lời tư vấn pháp lý từ LLM:</span>
              </h4>
              <p className="text-sm text-white leading-relaxed whitespace-pre-wrap text-legal bg-paper p-4 rounded-xl border border-paper-border font-sans">
                {result.ai_answer}
              </p>
            </div>
          )}

          {/* 2-Column Side-by-side Comparison (CORE INSPECTOR VIEW) */}
          <div>
            <div className="flex items-center justify-between mb-3">
              <h3 className="font-sans font-bold text-base text-white flex items-center gap-2">
                <Layers className="w-4 h-4 text-gold" />
                <span>So sánh đối chiếu 2 tầng RAG (Two-Stage Comparison)</span>
              </h3>
              <span className="text-xs text-ink-muted">
                Lọc ban đầu: {(result.initial_results || []).length} | Sau Rerank: {(result.reranked_results || []).length}
              </span>
            </div>

            <div className="grid grid-cols-1 lg:grid-cols-2 gap-5">
              
              {/* Column 1: Initial Retrieval (Bi-Encoder) */}
              <div className="space-y-3">
                <div className="p-3 rounded-xl bg-paper-pure border border-paper-border flex items-center justify-between">
                  <div className="flex items-center gap-2">
                    <span className="w-2 h-2 rounded-full bg-navy" />
                    <span className="font-semibold text-xs text-navy-300">Tầng 1: Bi-Encoder (BGE-M3)</span>
                  </div>
                  <span className="text-xs text-ink-muted">
                    Top {(result.initial_results || []).length} ứng viên
                  </span>
                </div>

                <div className="space-y-2.5">
                  {(result.initial_results || []).map((c, i) => (
                    <ChunkCard
                      key={c.id || i}
                      chunk={c}
                      isReranked={false}
                      onSelectChunk={onSelectChunk}
                    />
                  ))}
                </div>
              </div>

              {/* Column 2: Reranked Results (Cross-Encoder) */}
              <div className="space-y-3">
                <div className="p-3 rounded-xl bg-paper-pure border border-paper-border flex items-center justify-between">
                  <div className="flex items-center gap-2">
                    <span className="w-2 h-2 rounded-full bg-gold" />
                    <span className="font-semibold text-xs text-gold">Tầng 2: Cross-Encoder (BGE-Reranker v2)</span>
                  </div>
                  <span className="text-xs text-gold font-semibold font-mono">
                    Top {(result.reranked_results || []).length} chọn lọc
                  </span>
                </div>

                <div className="space-y-2.5">
                  {(result.reranked_results || []).map((c, i) => (
                    <ChunkCard
                      key={c.id || i}
                      chunk={c}
                      isReranked={true}
                      onSelectChunk={onSelectChunk}
                    />
                  ))}
                </div>
              </div>

            </div>
          </div>

        </div>
      )}

    </div>
  );
};
