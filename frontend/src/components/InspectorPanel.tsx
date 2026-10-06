import React, { useState } from 'react';
import { Search, Play, Sparkles, Clock, ArrowRight, Layers, FileCheck2, Loader2 } from 'lucide-react';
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
  const [initialK, setInitialK] = useState(15);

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
    <div className="flex-1 overflow-y-auto p-4 sm:p-6 lg:p-8 space-y-6 max-w-7xl mx-auto w-full">
      
      {/* Top Banner */}
      <div className="p-5 rounded-2xl bg-gradient-to-r from-navy-850 via-navy-800 to-navy-750 border border-surface-border">
        <div className="flex flex-col sm:flex-row sm:items-center justify-between gap-4">
          <div>
            <h2 className="text-xl font-bold text-white flex items-center gap-2">
              <span className="p-1.5 rounded-lg bg-gold-600/20 text-gold-400 border border-gold-600/30">🔬</span>
              <span>Bảng Soi Luồng RAG (RAG Inspector Mode)</span>
            </h2>
            <p className="text-xs sm:text-sm text-slate-300 mt-1">
              Dành cho chuyên gia, kiểm thử và bảo vệ đồ án: Giám sát toàn bộ luồng tiền xử lý truy vấn, đối chiếu Bi-Encoder vs Cross-Encoder và đo lường độ trễ từng chặng.
            </p>
          </div>
        </div>

        {/* Query Input Box */}
        <div className="mt-4 flex flex-col sm:flex-row gap-2">
          <div className="relative flex-1">
            <input
              type="text"
              value={query}
              onChange={(e) => setQuery(e.target.value)}
              onKeyDown={(e) => e.key === 'Enter' && handleAnalyze()}
              placeholder="Nhập câu hỏi để soi luồng RAG..."
              className="w-full pl-10 pr-4 py-3 rounded-xl bg-navy-950 border border-surface-border focus:border-gold-500 focus:outline-none text-slate-100 text-sm placeholder:text-slate-500"
            />
            <Search className="w-4 h-4 text-slate-400 absolute left-3.5 top-3.5" />
          </div>

          <button
            onClick={handleAnalyze}
            disabled={loading}
            className="flex items-center justify-center gap-2 px-6 py-3 rounded-xl bg-gradient-to-r from-gold-600 to-gold-500 hover:from-gold-500 hover:to-gold-400 text-navy-950 font-bold text-sm shadow-glow-gold transition disabled:opacity-50"
          >
            {loading ? <Loader2 className="w-4 h-4 animate-spin" /> : <Play className="w-4 h-4 fill-navy-950" />}
            <span>{loading ? 'Đang phân tích...' : 'Phân Tích RAG'}</span>
          </button>
        </div>

        {/* Sample queries pills */}
        <div className="mt-3 flex flex-wrap items-center gap-2 text-xs">
          <span className="text-slate-500 font-medium">Câu hỏi mẫu:</span>
          {SAMPLE_QUESTIONS.map((q, idx) => (
            <button
              key={idx}
              onClick={() => setQuery(q)}
              className="px-2.5 py-1 rounded-lg bg-navy-900/80 hover:bg-navy-750 text-slate-300 hover:text-gold-300 border border-surface-border transition truncate max-w-[280px]"
            >
              {q}
            </button>
          ))}
        </div>
      </div>

      {/* Control Parameters Bar */}
      <div className="p-4 rounded-xl bg-navy-850/80 border border-surface-border flex flex-wrap items-center justify-between gap-4 text-xs">
        <div className="flex flex-wrap items-center gap-4 sm:gap-6">
          {/* Toggle Rewriter */}
          <label className="flex items-center gap-2 cursor-pointer text-slate-200">
            <input
              type="checkbox"
              checked={useRewrite}
              onChange={(e) => setUseRewrite(e.target.checked)}
              className="w-4 h-4 rounded text-gold-500 bg-navy-900 border-surface-border"
            />
            <span>Query Rewriter</span>
          </label>

          {/* Toggle Reranker */}
          <label className="flex items-center gap-2 cursor-pointer text-slate-200">
            <input
              type="checkbox"
              checked={useRerank}
              onChange={(e) => setUseRerank(e.target.checked)}
              className="w-4 h-4 rounded text-gold-500 bg-navy-900 border-surface-border"
            />
            <span>BGE Reranker v2</span>
          </label>

          {/* Toggle LLM */}
          <label className="flex items-center gap-2 cursor-pointer text-slate-200">
            <input
              type="checkbox"
              checked={useLlm}
              onChange={(e) => setUseLlm(e.target.checked)}
              className="w-4 h-4 rounded text-gold-500 bg-navy-900 border-surface-border"
            />
            <span>Gemini Generation</span>
          </label>

          {/* Chunk Type Filter */}
          <div className="flex items-center gap-2">
            <span className="text-slate-400">Dữ liệu:</span>
            <select
              value={chunkType}
              onChange={(e) => setChunkType(e.target.value)}
              className="bg-navy-900 border border-surface-border rounded-lg px-2.5 py-1 text-slate-200 focus:outline-none"
            >
              <option value="all">Tất cả (Luật + DVC)</option>
              <option value="law">Chỉ Văn bản Luật</option>
              <option value="procedure">Chỉ Thủ tục DVC</option>
            </select>
          </div>
        </div>

        {/* Sliders for Top-K & Initial-K */}
        <div className="flex items-center gap-4 text-slate-300">
          <div className="flex items-center gap-2">
            <span>Top-K:</span>
            <span className="font-bold text-gold-400">{topK}</span>
            <input
              type="range"
              min={3}
              max={10}
              value={topK}
              onChange={(e) => setTopK(Number(e.target.value))}
              className="w-20 accent-gold-500"
            />
          </div>

          <div className="flex items-center gap-2">
            <span>Ứng viên Rerank:</span>
            <span className="font-bold text-gold-400">{initialK}</span>
            <input
              type="range"
              min={10}
              max={25}
              value={initialK}
              onChange={(e) => setInitialK(Number(e.target.value))}
              className="w-20 accent-gold-500"
            />
          </div>
        </div>
      </div>

      {error && (
        <div className="p-4 rounded-xl bg-rose-950/60 border border-rose-500/30 text-rose-300 text-sm">
          {error}
        </div>
      )}

      {/* Results Section */}
      {result && (
        <div className="space-y-6">
          
          {/* Timing Breakdown Card */}
          <div className="p-5 rounded-2xl bg-navy-850 border border-surface-border space-y-4">
            <div className="flex items-center justify-between">
              <h3 className="font-bold text-sm text-white flex items-center gap-2">
                <Clock className="w-4 h-4 text-gold-400" />
                <span>Phân Rã Độ Trễ Thời Gian (Latency Breakdown)</span>
              </h3>
              <span className="text-sm font-mono font-bold text-gold-400 px-2.5 py-1 rounded-lg bg-navy-950 border border-surface-border">
                Tổng: {timing?.total_ms} ms ({(totalMs / 1000).toFixed(2)}s)
              </span>
            </div>

            {/* Visual Progress Bar */}
            <div className="h-3 rounded-full bg-navy-950 flex overflow-hidden border border-surface-border">
              {rwPct > 0 && <div style={{ width: `${rwPct}%` }} className="bg-emerald-500" title={`Query Rewriter: ${timing?.rewrite_ms}ms`} />}
              {retPct > 0 && <div style={{ width: `${retPct}%` }} className="bg-blue-500" title={`Bi-Encoder: ${timing?.retriever_ms}ms`} />}
              {rerankPct > 0 && <div style={{ width: `${rerankPct}%` }} className="bg-amber-500" title={`Cross-Encoder: ${timing?.reranker_ms}ms`} />}
              {llmPct > 0 && <div style={{ width: `${llmPct}%` }} className="bg-purple-500" title={`Gemini LLM: ${timing?.llm_ms}ms`} />}
            </div>

            {/* Timing Legend Cards */}
            <div className="grid grid-cols-2 sm:grid-cols-4 gap-3 text-xs">
              <div className="p-3 rounded-xl bg-navy-900 border border-surface-border">
                <div className="flex items-center gap-1.5 text-emerald-400 font-semibold mb-1">
                  <span className="w-2 h-2 rounded-full bg-emerald-500" />
                  <span>1. Query Rewriter</span>
                </div>
                <div className="text-base font-mono font-bold text-slate-100">{timing?.rewrite_ms || 0} ms</div>
                <div className="text-[11px] text-slate-500">Gemini Flash API</div>
              </div>

              <div className="p-3 rounded-xl bg-navy-900 border border-surface-border">
                <div className="flex items-center gap-1.5 text-blue-400 font-semibold mb-1">
                  <span className="w-2 h-2 rounded-full bg-blue-500" />
                  <span>2. Bi-Encoder</span>
                </div>
                <div className="text-base font-mono font-bold text-slate-100">{timing?.retriever_ms || 0} ms</div>
                <div className="text-[11px] text-slate-500">BGE-M3 + pgvector</div>
              </div>

              <div className="p-3 rounded-xl bg-navy-900 border border-surface-border">
                <div className="flex items-center gap-1.5 text-amber-400 font-semibold mb-1">
                  <span className="w-2 h-2 rounded-full bg-amber-500" />
                  <span>3. Cross-Encoder</span>
                </div>
                <div className="text-base font-mono font-bold text-slate-100">{timing?.reranker_ms || 0} ms</div>
                <div className="text-[11px] text-slate-500">bge-reranker-v2-m3</div>
              </div>

              <div className="p-3 rounded-xl bg-navy-900 border border-surface-border">
                <div className="flex items-center gap-1.5 text-purple-400 font-semibold mb-1">
                  <span className="w-2 h-2 rounded-full bg-purple-500" />
                  <span>4. LLM Generation</span>
                </div>
                <div className="text-base font-mono font-bold text-slate-100">{timing?.llm_ms || 0} ms</div>
                <div className="text-[11px] text-slate-500">Gemini 2.5 Flash</div>
              </div>
            </div>
          </div>

          {/* Query Rewriter Comparison Box */}
          {result.rewritten_query && (
            <div className="p-4 rounded-xl bg-emerald-950/30 border border-emerald-500/30 flex flex-col sm:flex-row items-start sm:items-center justify-between gap-3 text-xs">
              <div className="space-y-1">
                <span className="text-[11px] font-bold uppercase tracking-wider text-emerald-400 flex items-center gap-1">
                  <Sparkles className="w-3.5 h-3.5" />
                  Chuẩn hóa câu hỏi ngôn ngữ đời thường (Semantic Gap Resolved):
                </span>
                <div className="flex flex-col sm:flex-row sm:items-center gap-2">
                  <span className="text-slate-400 font-mono">"{result.query}"</span>
                  <ArrowRight className="w-3.5 h-3.5 text-emerald-400 hidden sm:block flex-shrink-0" />
                  <span className="font-bold text-emerald-300">"{result.rewritten_query}"</span>
                </div>
              </div>
            </div>
          )}

          {/* AI Answer Summary (if generated) */}
          {result.ai_answer && (
            <div className="p-5 rounded-2xl bg-navy-800/90 border border-surface-border space-y-2">
              <h4 className="font-bold text-sm text-gold-400 flex items-center gap-1.5">
                <FileCheck2 className="w-4 h-4" />
                <span>Câu trả lời tư vấn pháp lý từ Gemini LLM:</span>
              </h4>
              <p className="text-sm text-slate-200 leading-relaxed whitespace-pre-wrap bg-navy-950/60 p-4 rounded-xl border border-surface-border">
                {result.ai_answer}
              </p>
            </div>
          )}

          {/* 2-Column Side-by-side Comparison (CORE INSPECTOR VIEW) */}
          <div>
            <div className="flex items-center justify-between mb-3">
              <h3 className="font-bold text-base text-white flex items-center gap-2">
                <Layers className="w-4 h-4 text-gold-400" />
                <span>So Sánh Đối Chiếu 2 Tầng RAG (Two-Stage Comparison)</span>
              </h3>
              <span className="text-xs text-slate-400">
                Lọc ban đầu: {result.initial_results.length} | Sau Rerank: {result.reranked_results.length}
              </span>
            </div>

            <div className="grid grid-cols-1 lg:grid-cols-2 gap-6">
              
              {/* Column 1: Initial Retrieval (Bi-Encoder) */}
              <div className="space-y-3">
                <div className="p-3 rounded-xl bg-blue-950/40 border border-blue-500/30 flex items-center justify-between">
                  <div className="flex items-center gap-2">
                    <span className="w-2.5 h-2.5 rounded-full bg-blue-400" />
                    <span className="font-bold text-xs text-blue-300">TẦNG 1: BI-ENCODER (BGE-M3)</span>
                  </div>
                  <span className="text-xs text-slate-400 font-mono">
                    Top {result.initial_results.length} Chunks
                  </span>
                </div>

                <div className="space-y-3">
                  {result.initial_results.map((c, i) => (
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
                <div className="p-3 rounded-xl bg-amber-950/40 border border-amber-500/30 flex items-center justify-between">
                  <div className="flex items-center gap-2">
                    <span className="w-2.5 h-2.5 rounded-full bg-gold-400" />
                    <span className="font-bold text-xs text-gold-300">TẦNG 2: CROSS-ENCODER RERANKER</span>
                  </div>
                  <span className="text-xs text-gold-400 font-mono font-bold">
                    Top {result.reranked_results.length} Chọn Lọc
                  </span>
                </div>

                <div className="space-y-3">
                  {result.reranked_results.map((c, i) => (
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
