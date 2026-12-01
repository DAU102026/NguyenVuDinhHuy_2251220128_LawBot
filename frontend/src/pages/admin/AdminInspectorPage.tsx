import React, { useEffect, useState } from 'react';
import { useNavigate } from 'react-router-dom';
import { AdminAuthError, RAG_INITIAL_K_RANGE, RAG_TOP_K, type RagChunk, type RagInspectResult, type RagLlmStatus, inspectRag } from '../../services/adminApi';
import bgGeometry from '../../assets/figma/bg-rag-geometry.svg';
import iconQuery from '../../assets/figma/icon-rag-query.svg';
import iconAnalyze from '../../assets/figma/icon-rag-analyze.svg';
import iconTimer from '../../assets/figma/icon-rag-timer.svg';
import iconFunnel from '../../assets/figma/icon-rag-funnel.svg';
import iconWand from '../../assets/figma/icon-rag-wand.svg';
import iconExpand from '../../assets/figma/icon-rag-expand.svg';
import iconPayload from '../../assets/figma/icon-rag-payload.svg';
import iconCopy from '../../assets/figma/icon-rag-copy.svg';

// Soi luồng RAG (Figma 1:660), API 3: chạy một câu hỏi qua từng tầng (viết lại → Bi-Encoder → Cross-Encoder → Gemini)
// để đối chiếu thứ hạng trước/sau rerank, thời gian từng chặng và đúng gói ngữ cảnh gửi cho LLM.
const PREVIEW_ROWS = 5;

const ms = (v: number) => `${Math.round(v).toLocaleString('vi-VN')}ms`;
const pct = (v: number, total: number) => (total > 0 ? `${((v / total) * 100).toLocaleString('vi-VN', { maximumFractionDigits: 1 })}%` : '0%');
const score = (v: number | undefined) => (v == null ? '—' : v.toFixed(3));
const sourceLabel = (c: { source_type: string; source_number: string; source_title: string }) =>
  c.source_type === 'law' ? c.source_number || c.source_title : c.source_title;

const LLM_STATUS: Record<RagLlmStatus, { label: string; cls: string; dot: string }> = {
  answered: { label: 'Đã trả lời', cls: 'text-[#16a34a]', dot: 'bg-[#16a34a]' },
  refused_low_confidence: { label: 'Từ chối (dưới ngưỡng)', cls: 'text-law-amber', dot: 'bg-law-amber' },
  llm_error: { label: 'Gemini lỗi', cls: 'text-red-700', dot: 'bg-red-700' },
  skipped: { label: 'Không gọi LLM', cls: 'text-law-subtle', dot: 'bg-law-subtle' },
};

const Switch: React.FC<{ on: boolean; onChange: (v: boolean) => void; label: string }> = ({ on, onChange, label }) => (
  <button
    type="button"
    role="switch"
    aria-checked={on}
    aria-label={label}
    onClick={() => onChange(!on)}
    className={`flex h-5 w-9 shrink-0 items-start rounded-xl p-0.5 transition-colors ${on ? 'justify-end bg-law-blue' : 'justify-start bg-[#ccd1db]'}`}
  >
    <span className="size-4 rounded-xl bg-white shadow-[0_1px_3px_rgba(0,0,0,0.1),0_1px_2px_-1px_rgba(0,0,0,0.1)]" />
  </button>
);

// Nhãn hiệu lực của văn bản gốc (thủ tục hành chính không có hiệu lực)
const StatusChip: React.FC<{ c: RagChunk }> = ({ c }) => {
  if (c.source_type !== 'law') return <span className="rounded-sm bg-law-chip px-1 text-[10px] font-semibold leading-[14px] tracking-[0.4px] text-law-subtle">Thủ tục hành chính</span>;
  const changed = c.doc_status && c.doc_status !== 'active' && c.doc_status !== 'Còn hiệu lực';
  return (
    <span className={`rounded-sm px-1 text-[10px] font-semibold leading-[14px] tracking-[0.4px] ${changed ? 'bg-[#ffdea6] text-law-amber' : 'bg-[#dfe9f7] text-law-subtle'}`}>
      {c.doc_status_label || 'Còn hiệu lực'}
      {c.replaced_by_number && ` · thay bởi ${c.replaced_by_number}`}
    </span>
  );
};

const ExpandButton: React.FC<{ open: boolean; onClick: () => void }> = ({ open, onClick }) => (
  <button type="button" onClick={onClick} aria-expanded={open} className="flex shrink-0 items-center gap-0.5 text-[10px] font-semibold leading-[14px] tracking-[0.4px] text-law-navy hover:underline">
    {open ? 'Thu gọn' : 'Toàn văn trích đoạn'}
    <img src={iconExpand} alt="" width={7} height={4.317} className={open ? 'rotate-180' : ''} />
  </button>
);

export function AdminInspectorPage() {
  const navigate = useNavigate();
  const [q, setQ] = useState('');
  const [initialK, setInitialK] = useState(20);
  const [rewrite, setRewrite] = useState(true);
  const [rerank, setRerank] = useState(true);
  const [busy, setBusy] = useState(false);
  const [error, setError] = useState('');
  const [result, setResult] = useState<RagInspectResult | null>(null);
  // Tham số của lần chạy đang hiển thị (công tắc có thể đã đổi sau đó)
  const [ran, setRan] = useState({ rewrite: true, rerank: true, initialK: 20 });
  const [showAllInitial, setShowAllInitial] = useState(false);
  const [open, setOpen] = useState<Set<string>>(new Set());
  const [toast, setToast] = useState('');

  useEffect(() => {
    if (!toast) return;
    const t = window.setTimeout(() => setToast(''), 3000);
    return () => window.clearTimeout(t);
  }, [toast]);

  const run = async () => {
    const text = q.trim();
    if (!text || busy) return;
    setBusy(true);
    setError('');
    try {
      const r = await inspectRag({ q: text, initialK, rewrite, rerank });
      setResult(r);
      setRan({ rewrite, rerank, initialK });
      setShowAllInitial(false);
      setOpen(new Set());
    } catch (e) {
      if (e instanceof AdminAuthError) navigate('/quan-tri/dang-nhap', { replace: true, state: { from: '/quan-tri/soi-luong', expired: true } });
      else setError((e as Error).message || 'Không chạy được phân tích RAG.');
    } finally {
      setBusy(false);
    }
  };

  const toggle = (key: string) =>
    setOpen((s) => {
      const n = new Set(s);
      if (n.has(key)) n.delete(key);
      else n.add(key);
      return n;
    });

  const copyPayload = async () => {
    if (!result) return;
    try {
      await navigator.clipboard.writeText(`[SYSTEM INSTRUCTION]\n${result.system_instruction}\n\n[PROMPT]\n${result.prompt_payload}`);
      setToast('Đã sao chép gói ngữ cảnh.');
    } catch {
      setToast('Trình duyệt không cho sao chép.');
    }
  };

  const t = result?.timing;
  const total = t?.total_ms || 0;
  const threshold = result?.confidence_threshold ?? 0.2;
  const finalRank = new Map((result?.reranked_chunks || []).map((c, i) => [c.id, c.final_rank ?? i + 1]));
  // Đoạn được trích -> số [n] gốc trong ngữ cảnh gửi Gemini (khớp ký hiệu trong câu trả lời bên dưới; khác thứ hạng #k khi có
  // điều khoản dẫn chiếu chen vào ngữ cảnh). Giao diện người dân đánh lại số liên tục 1, 2, 3… nên chỉ ở đây mới thấy số gốc.
  const cited = new Map((result?.used_sources || []).map((s) => [s.chunk_id, s.index]));
  const initialShown = result ? (showAllInitial ? result.initial_chunks : result.initial_chunks.slice(0, PREVIEW_ROWS)) : [];
  const stages = t
    ? [
        { label: '1. Query Rewriter', v: t.rewrite_ms, off: !ran.rewrite || !t.rewrite_ms, why: ran.rewrite ? 'không chạy' : 'đang tắt', color: 'bg-[#a7c8ff]' },
        { label: '2. Dense Retriever', v: t.retriever_ms, off: false, why: '', color: 'bg-[#325f9c]' },
        { label: '3. BGE Reranker (CPU)', v: t.reranker_ms, off: !ran.rerank || !t.reranker_ms, why: ran.rerank ? 'không chạy' : 'đang tắt', color: 'bg-law-blue' },
        { label: '4. LLM Gemini', v: t.llm_ms, off: !t.llm_ms, why: result?.llm_status === 'refused_low_confidence' ? 'dưới ngưỡng' : 'không gọi', color: 'bg-law-navy' },
      ]
    : [];
  const st = result ? LLM_STATUS[result.llm_status] : null;

  return (
    <div className="flex flex-col">
      {/* Đầu trang: tiêu đề, cấu hình hệ thống, ô câu hỏi và tham số */}
      <section className="relative overflow-hidden bg-law-surface px-4 py-6 sm:px-10">
        <img src={bgGeometry} alt="" aria-hidden="true" width={384} height={384} className="pointer-events-none absolute -right-20 -top-24 opacity-[0.04]" />
        <div className="relative flex flex-col gap-4">
          <div className="flex flex-wrap items-end justify-between gap-3 pb-1">
            <div className="flex flex-col gap-1">
              <span className="flex items-center gap-1 text-[10px] font-semibold uppercase leading-[14px] tracking-[0.5px] text-law-muted">
                <span className="size-2 rounded-xl bg-law-amber" aria-hidden="true" />
                Pipeline telemetry
                <span className="text-law-border">/</span>
                <span className="text-law-amber">Can thiệp chuyên sâu</span>
              </span>
              <h1 className="font-serif text-2xl font-medium leading-[34px] text-law-navy">Soi Luồng Truy Xuất &amp; Tái Xếp Hạng (RAG Inspector)</h1>
            </div>
            <div className="flex flex-wrap gap-2 text-xs font-medium leading-4 tracking-[0.24px] text-law-ink">
              <span className="rounded-sm bg-law-chip px-1 py-0.5">Vector DB: PostgreSQL 16 + pgvector (HNSW)</span>
              <span className="rounded-sm bg-law-chip px-1 py-0.5">Embedder: BGE-M3 (1024d)</span>
              <span className="rounded-sm bg-law-chip px-1 py-0.5">Search: Dense vector (pgvector cosine)</span>
            </div>
          </div>

          <form
            className="flex flex-col gap-2 rounded-sm bg-white p-2 drop-shadow-[0_2px_4px_rgba(0,0,0,0.02)] sm:flex-row sm:items-center"
            onSubmit={(e) => {
              e.preventDefault();
              run();
            }}
          >
            <label className="flex min-w-0 flex-1 items-center gap-2 px-2">
              <img src={iconQuery} alt="" width={16.667} height={10.833} className="shrink-0" />
              <span className="flex min-w-0 flex-1 flex-col">
                <span className="text-[10px] font-semibold uppercase leading-[14px] tracking-[0.5px] text-law-border">Câu hỏi kiểm định pháp lý (query)</span>
                <input
                  value={q}
                  onChange={(e) => setQ(e.target.value)}
                  maxLength={1000}
                  placeholder="Vd. Người lao động nghỉ việc thì cần làm gì để chốt sổ bảo hiểm xã hội?"
                  className="w-full bg-transparent py-0.5 text-base font-semibold leading-6 text-law-ink placeholder:font-normal placeholder:text-law-subtle focus:outline-none"
                />
              </span>
            </label>
            <button
              type="submit"
              disabled={busy || !q.trim()}
              className="flex shrink-0 items-center justify-center gap-1 rounded-sm bg-law-blue px-6 py-2.5 text-base font-semibold leading-6 text-white drop-shadow-[0_1px_1px_rgba(0,0,0,0.05)] hover:bg-law-navy disabled:opacity-50"
            >
              {busy ? <span className="size-3.5 animate-spin rounded-full border-2 border-white/40 border-t-white" aria-hidden="true" /> : <img src={iconAnalyze} alt="" width={15} height={12} />}
              {busy ? 'Đang phân tích…' : 'Phân tích RAG'}
            </button>
          </form>
          {result?.rewritten_q && (
            <p className="-mt-2 px-2 text-xs leading-5 text-law-muted">
              <span className="font-semibold text-law-amber">Câu dùng để tìm (đã viết lại):</span> {result.search_used}
            </p>
          )}

          <div className="grid grid-cols-1 gap-2 pt-1 sm:grid-cols-2 xl:grid-cols-4">
            <label className="flex flex-col justify-between gap-1 rounded-sm bg-law-chip p-2">
              <span className="flex items-center justify-between gap-3 text-xs leading-4 tracking-[0.24px] text-law-muted">
                Số lượng ứng viên (K candidates)
                <span className="rounded-sm bg-white px-1.5 font-semibold text-law-navy">{initialK}</span>
              </span>
              <span className="flex items-center gap-2 text-[10px] font-semibold leading-[14px] tracking-[0.4px] text-law-subtle">
                {RAG_INITIAL_K_RANGE[0]}
                <input
                  type="range"
                  min={RAG_INITIAL_K_RANGE[0]}
                  max={RAG_INITIAL_K_RANGE[1]}
                  step={5}
                  value={initialK}
                  onChange={(e) => setInitialK(Number(e.target.value))}
                  className="h-1 min-w-0 flex-1 accent-law-blue"
                  aria-label="Số lượng ứng viên lấy từ tầng 1"
                />
                {RAG_INITIAL_K_RANGE[1]}
              </span>
            </label>
            <div className="flex items-center justify-between gap-3 rounded-sm bg-law-chip px-2 py-[11px]">
              <span className="flex flex-col">
                <span className="text-xs font-medium leading-4 tracking-[0.24px] text-law-ink">Query Rewriter</span>
                <span className="text-[10px] font-semibold leading-[14px] tracking-[0.4px] text-law-muted">{rewrite ? 'Gemini viết lại câu hỏi trước khi tìm' : 'Tắt: dùng nguyên văn câu hỏi'}</span>
              </span>
              <Switch on={rewrite} onChange={setRewrite} label="Bật tắt Query Rewriter" />
            </div>
            <div className="flex items-center justify-between gap-3 rounded-sm bg-law-chip px-2 py-[11px]">
              <span className="flex flex-col">
                <span className="text-xs font-medium leading-4 tracking-[0.24px] text-law-ink">Cross-Encoder Reranker</span>
                <span className="text-[10px] font-semibold leading-[14px] tracking-[0.4px] text-law-muted">BAAI/bge-reranker-v2-m3</span>
              </span>
              <Switch on={rerank} onChange={setRerank} label="Bật tắt Cross-Encoder Reranker" />
            </div>
            <div className="flex flex-col justify-center rounded-sm bg-law-chip px-2 py-[11px]">
              <span className="text-[10px] font-semibold uppercase leading-[14px] tracking-[0.5px] text-law-muted">Phương thức hợp nhất</span>
              <span className="flex items-center gap-1.5 pt-0.5 text-xs leading-[18px] text-law-ink">
                <span className={`size-1.5 shrink-0 rounded-xl ${rerank ? 'bg-[#16a34a]' : 'bg-law-amber'}`} aria-hidden="true" />
                <span>{rerank ? 'Two-Stage RAG: Bi-Encoder + Cross-Encoder' : 'Một tầng: chỉ Bi-Encoder'}</span>
              </span>
            </div>
          </div>
        </div>
      </section>

      <div className="flex flex-col gap-6 px-4 py-4 sm:px-10">
        {error && <p className="rounded-sm bg-red-50 px-4 py-3 text-sm text-red-800">{error}</p>}

        {!result && !error && (
          <div className="rounded-sm bg-white px-6 py-14 text-center shadow-law-panel">
            <p className="font-serif text-lg text-law-navy">{busy ? 'Đang chạy từng tầng của luồng RAG…' : 'Nhập câu hỏi rồi bấm “Phân tích RAG”'}</p>
            <p className="mt-1 text-sm text-law-muted">
              {busy
                ? 'Reranker chạy trên CPU nên có thể mất vài chục giây.'
                : `Hệ thống lấy ${initialK} ứng viên bằng BGE-M3, xếp hạng lại bằng Cross-Encoder, giữ Top-${RAG_TOP_K} rồi gửi cho Gemini.`}
            </p>
          </div>
        )}

        {result && t && st && (
          <>
            {/* Thời gian từng chặng */}
            <section className="flex flex-col gap-2 rounded-sm bg-white p-4 shadow-law-panel" aria-label="Tiến trình thực thi">
              <div className="flex flex-wrap items-center justify-between gap-3">
                <h2 className="flex items-center gap-1 text-[13px] font-semibold uppercase leading-[22px] text-law-navy">
                  <img src={iconTimer} alt="" width={12} height={14} />
                  Tiến trình thực thi (end-to-end pipeline)
                </h2>
                <div className="flex flex-wrap items-center gap-4 text-xs leading-4 tracking-[0.24px] text-law-muted">
                  <span>
                    Tổng thời gian: <b className="text-[13px] text-law-navy">{ms(total)}</b>
                  </span>
                  <span className="text-law-border">·</span>
                  <span>
                    Đoạn nạp vào prompt: <b className="text-[13px] text-law-ink">{result.context_chunk_ids.length}</b>
                  </span>
                  <span className="text-law-border">·</span>
                  <span className={`flex items-center gap-1 ${st.cls}`}>
                    <span className={`size-1.5 rounded-xl ${st.dot}`} aria-hidden="true" />
                    {st.label}
                  </span>
                </div>
              </div>
              <div className="flex h-3 overflow-hidden rounded-xl bg-law-chip" role="img" aria-label="Tỷ lệ thời gian từng chặng">
                {stages.map((s) => !s.off && <span key={s.label} className={`h-full ${s.color}`} style={{ width: `${(s.v / (total || 1)) * 100}%` }} title={`${s.label}: ${ms(s.v)}`} />)}
              </div>
              <div className="grid grid-cols-2 gap-2 pt-1 lg:grid-cols-4">
                {stages.map((s) => (
                  <div key={s.label} className="flex items-center gap-2">
                    <span className={`size-2.5 shrink-0 rounded-sm ${s.color}`} aria-hidden="true" />
                    <span className="flex flex-col">
                      <span className="text-[10px] font-semibold leading-[14px] tracking-[0.4px] text-law-muted">{s.label}</span>
                      <span className="text-xs font-semibold leading-4 text-law-ink">
                        {s.off ? 'bỏ qua' : ms(s.v)} <span className="text-[10px] font-normal text-law-subtle">{s.off ? `(${s.why})` : `(${pct(s.v, total)})`}</span>
                      </span>
                    </span>
                  </div>
                ))}
              </div>
            </section>

            {/* Đối chiếu trước / sau rerank */}
            <div className="grid grid-cols-1 items-start gap-6 xl:grid-cols-2">
              <section className="overflow-hidden rounded-sm bg-white shadow-law-panel" aria-label="Truy xuất ban đầu">
                <header className="flex items-center justify-between gap-3 bg-law-surface p-4">
                  <h2 className="flex items-center gap-1 font-serif text-xl font-medium leading-7 text-law-ink">
                    <img src={iconFunnel} alt="" width={12.031} height={12} className="shrink-0" />
                    Truy xuất ban đầu (Dense pgvector)
                  </h2>
                  <span className="shrink-0 rounded-sm bg-law-chip px-1 py-0.5 text-[10px] font-semibold leading-[14px] tracking-[0.4px] text-law-muted">
                    Top {result.initial_chunks.length}
                    {result.initial_chunks.length > PREVIEW_ROWS && !showAllInitial && ` / hiển thị ${PREVIEW_ROWS}`}
                  </span>
                </header>
                <div className="flex items-center justify-between gap-3 bg-law-chip px-4 py-1.5 text-[11px] uppercase leading-[22px] text-law-muted">
                  <span>Thuật toán: BGE-M3 cosine (pgvector HNSW)</span>
                  <span className="text-right">Độ khớp không ngữ cảnh</span>
                </div>
                {!result.initial_chunks.length && <p className="p-4 text-sm text-law-muted">Không tìm thấy đoạn nào.</p>}
                {initialShown.map((c) => {
                  const key = `i${c.id}`;
                  const kept = finalRank.get(c.id);
                  return (
                    <article key={key} className={`flex flex-col gap-1 border-b border-law-chip p-4 last:border-0 ${kept && ran.rerank ? 'bg-law-surface/50' : ''}`}>
                      <div className="flex items-start justify-between gap-3">
                        <h3 className="flex min-w-0 items-start gap-1 text-base font-semibold leading-6 text-law-ink">
                          <span className="mt-0.5 shrink-0 rounded-sm bg-law-chip px-1.5 py-0.5 text-xs leading-4">#{c.initial_rank}</span>
                          <span>
                            {c.reference} · {sourceLabel(c)}
                          </span>
                        </h3>
                        <span className="shrink-0 text-[13px] leading-[22px] text-law-muted">
                          Score: <b className="text-law-ink">{score(c.similarity_score)}</b>
                        </span>
                      </div>
                      <p className={`whitespace-pre-line text-justify text-sm leading-[22px] text-law-muted ${open.has(key) ? '' : 'line-clamp-2'}`}>{c.content}</p>
                      <div className="flex items-center justify-between gap-3 pt-1">
                        <span className="flex flex-wrap items-center gap-1">
                          <StatusChip c={c} />
                          <span className="text-[10px] font-semibold leading-[14px] tracking-[0.4px] text-law-subtle">{c.char_count.toLocaleString('vi-VN')} ký tự</span>
                          {kept && ran.rerank && <span className="text-[10px] font-semibold leading-[14px] tracking-[0.4px] text-law-navy">→ #{kept} sau rerank</span>}
                        </span>
                        <ExpandButton open={open.has(key)} onClick={() => toggle(key)} />
                      </div>
                    </article>
                  );
                })}
                {result.initial_chunks.length > PREVIEW_ROWS && (
                  <button type="button" onClick={() => setShowAllInitial((v) => !v)} className="w-full bg-law-bg py-2.5 text-xs font-semibold text-law-navy hover:bg-law-chip">
                    {showAllInitial ? `Chỉ hiện ${PREVIEW_ROWS} đoạn đầu` : `Xem cả ${result.initial_chunks.length} ứng viên`}
                  </button>
                )}
              </section>

              <section className="overflow-hidden rounded-sm bg-white shadow-law-panel" aria-label="Sau khi rerank">
                <header className="flex items-center justify-between gap-3 bg-[#dfe9f7] p-4">
                  <h2 className="flex items-center gap-1 font-serif text-xl font-medium leading-7 text-law-navy">
                    <img src={iconWand} alt="" width={15.75} height={15.75} className="shrink-0" />
                    {ran.rerank ? 'Sau khi Rerank (Cross-Encoder)' : `Top-${RAG_TOP_K} gửi LLM (không rerank)`}
                  </h2>
                  <span className="shrink-0 rounded-sm bg-law-navy px-1 py-0.5 text-[10px] leading-[14px] tracking-[0.4px] text-white">
                    Ngưỡng tin cậy ≥ {threshold.toFixed(2)}
                  </span>
                </header>
                <div className="flex items-center justify-between gap-3 bg-law-hover px-4 py-1.5 text-[11px] uppercase leading-[22px] text-law-navy">
                  <span>{ran.rerank ? 'Model: BAAI/bge-reranker-v2-m3 · Cross-Encoder' : 'Reranker đang tắt: dùng thẳng điểm tầng 1'}</span>
                  <span className="text-right">Độ khớp theo ngữ nghĩa trọng tâm</span>
                </div>
                {result.law_scope?.refused && (
                  <p className="bg-[#ffdea6]/60 px-4 py-2 text-xs leading-5 text-law-ink" role="status">
                    Ở trang chat, câu này sẽ bị từ chối: toàn bộ ngữ cảnh thuộc phần ngoài phạm vi của {result.law_scope.law_names.join(', ')}.
                    Câu trả lời Gemini bên dưới chỉ để soi, người dân không nhận được.
                  </p>
                )}
                {!result.reranked_chunks.length && <p className="p-4 text-sm text-law-muted">Không có đoạn nào sau rerank.</p>}
                {result.reranked_chunks.map((c, i) => {
                  const key = `r${c.id}`;
                  const rank = c.final_rank ?? i + 1;
                  const s = c.rerank_score ?? c.similarity_score;
                  const delta = c.rank_delta ?? 0;
                  const low = s < threshold;
                  return (
                    <article key={key} className="flex flex-col gap-1 border-b border-white bg-law-navy/5 p-4 last:border-0">
                      <div className="flex items-start justify-between gap-3">
                        <h3 className="flex min-w-0 items-start gap-1 text-base font-semibold leading-6 text-law-ink">
                          <span className={`mt-0.5 shrink-0 rounded-sm px-1.5 py-0.5 text-xs leading-4 text-white ${rank === 1 ? 'bg-law-navy' : 'bg-law-blue'}`}>#{rank}</span>
                          {ran.rerank && c.initial_rank != null && (
                            <span
                              className={`mt-0.5 flex shrink-0 items-center gap-0.5 rounded-sm bg-law-chip px-1.5 text-[11px] leading-5 ${delta > 0 ? 'text-law-navy' : 'text-law-muted'}`}
                              title={`Hạng ở tầng 1: #${c.initial_rank}`}
                            >
                              {delta > 0 ? `▲ +${delta}` : delta < 0 ? `▼ ${delta}` : '= 0'}
                            </span>
                          )}
                          <span>
                            {c.reference} · {sourceLabel(c)}
                          </span>
                        </h3>
                        <span className="flex shrink-0 flex-col items-end">
                          <span className="text-[13px] leading-[22px] text-law-muted">
                            {ran.rerank ? 'Rerank' : 'Score'}: <b className={low ? 'text-law-amber' : 'text-law-navy'}>{score(s)}</b>
                          </span>
                          <span className="mt-1 h-1 w-16 overflow-hidden rounded-xl bg-law-chip">
                            <span className={`block h-full ${low ? 'bg-law-amber' : 'bg-law-navy'}`} style={{ width: `${Math.max(0, Math.min(1, s)) * 100}%` }} />
                          </span>
                        </span>
                      </div>
                      <p className={`whitespace-pre-line text-justify text-sm leading-[22px] text-law-ink ${open.has(key) ? '' : 'line-clamp-2'}`}>{c.content}</p>
                      <div className="flex items-center justify-between gap-3 pt-1">
                        <span className="flex flex-wrap items-center gap-1">
                          {cited.has(c.id) && (
                            <span
                              className="rounded-sm bg-law-navy px-1 text-[10px] font-semibold leading-[14px] tracking-[0.4px] text-white"
                              title={`Số [${cited.get(c.id)}] trong ngữ cảnh gửi Gemini và trong câu trả lời gốc; giao diện người dân đánh lại số liên tục 1, 2, 3…`}
                            >
                              Được Gemini trích dẫn [{cited.get(c.id)}]
                            </span>
                          )}
                          {low && <span className="rounded-sm bg-[#ffdea6] px-1 text-[10px] font-semibold leading-[14px] tracking-[0.4px] text-law-amber">Dưới ngưỡng</span>}
                          {c.out_of_scope_law && (
                            <span
                              className="rounded-sm bg-[#ffdea6] px-1 text-[10px] font-semibold leading-[14px] tracking-[0.4px] text-law-amber"
                              title="Phần của luật này không gắn với thủ tục trong kho (phạm vi 5 luật liên quan)"
                            >
                              Ngoài phạm vi 5 luật · {c.out_of_scope_law_name || c.out_of_scope_law}
                              {result.law_scope?.dropped_chunk_ids.includes(c.id) && ' · bị bỏ khi trả lời người dân'}
                            </span>
                          )}
                          <StatusChip c={c} />
                          {ran.rerank && c.rerank_score != null && (
                            <span className="text-[10px] font-semibold leading-[14px] tracking-[0.4px] text-law-muted" title="Điểm rerank trừ điểm tầng 1">
                              Delta score: {c.rerank_score - c.similarity_score >= 0 ? '+' : ''}
                              {(c.rerank_score - c.similarity_score).toFixed(3)}
                            </span>
                          )}
                        </span>
                        <ExpandButton open={open.has(key)} onClick={() => toggle(key)} />
                      </div>
                    </article>
                  );
                })}
                {!!result.cross_references_expanded.length && (
                  <div className="flex flex-col gap-1 bg-law-bg px-4 py-3">
                    <span className="text-[10px] font-semibold uppercase leading-[14px] tracking-[0.5px] text-law-muted">Dẫn chiếu được nạp thêm vào ngữ cảnh</span>
                    {result.cross_references_expanded.map((r) => {
                      // Số [n] của đoạn dẫn chiếu trong ngữ cảnh gửi Gemini (sau các đoạn đã xếp hạng)
                      const pos = (result.context_chunk_ids || []).indexOf(r.id) + 1;
                      return (
                        <span key={r.id} className="flex flex-wrap items-center gap-1 text-xs leading-5 text-law-ink">
                          {pos > 0 && <span className="rounded-sm bg-law-chip px-1 text-[10px] font-semibold leading-[14px] text-law-navy">[{pos}]</span>}
                          {r.reference} · {r.source_number || r.source_title}
                          <span className="text-law-subtle"> (được dẫn từ #{finalRank.get(r.referred_by_chunk_id) ?? '?'})</span>
                          {cited.has(r.id) && <span className="rounded-sm bg-law-navy px-1 text-[10px] font-semibold leading-[14px] tracking-[0.4px] text-white">Được Gemini trích dẫn</span>}
                        </span>
                      );
                    })}
                  </div>
                )}
              </section>
            </div>

            {/* Gói ngữ cảnh gửi LLM và câu trả lời */}
            <section className="flex flex-col gap-2 rounded-sm bg-law-surface p-4 shadow-law-panel" aria-label="Gói ngữ cảnh gửi LLM">
              <div className="flex flex-wrap items-center justify-between gap-2">
                <h2 className="flex items-center gap-1 text-base font-semibold leading-6 text-law-ink">
                  <img src={iconPayload} alt="" width={13.5} height={13.5} />
                  Gói ngữ cảnh được nạp vào Prompt LLM (Context Ingestion Payload)
                </h2>
                <button type="button" onClick={copyPayload} disabled={!result.prompt_payload} className="flex items-center gap-1 rounded-sm bg-law-chip px-2 py-1 text-[10px] font-semibold leading-[14px] tracking-[0.4px] text-law-navy hover:bg-law-hover disabled:opacity-50">
                  <img src={iconCopy} alt="" width={9.917} height={11.667} />
                  Sao chép payload
                </button>
              </div>
              {result.prompt_payload ? (
                <pre className="max-h-[360px] overflow-auto whitespace-pre-wrap break-words rounded-sm bg-white px-2 py-3 font-sans text-xs leading-[19.5px] text-law-muted">{result.prompt_payload}</pre>
              ) : (
                <p className="rounded-sm bg-white px-2 py-3 text-xs text-law-muted">Không có đoạn nào để nạp vào prompt.</p>
              )}
              <details className="rounded-sm bg-white px-2 py-2 text-xs text-law-muted">
                <summary className="cursor-pointer font-semibold text-law-navy">System instruction gửi kèm</summary>
                <pre className="mt-2 max-h-[240px] overflow-auto whitespace-pre-wrap break-words font-sans leading-[19.5px]">{result.system_instruction}</pre>
              </details>
              <div className="flex flex-wrap items-center justify-between gap-2 pt-1 text-[10px] font-semibold leading-[14px] tracking-[0.4px] text-law-muted">
                <span className="flex items-center gap-1">
                  <span className="size-1.5 rounded-xl bg-law-amber" aria-hidden="true" />
                  Chiến lược RAG: Top-{ran.rerank ? ran.initialK : RAG_TOP_K} → {ran.rerank ? 'rerank → ' : ''}Top-{RAG_TOP_K} · Từ chối khi confidence &lt; {threshold.toFixed(2)} (BR-02)
                </span>
                <span className="flex items-center gap-2">
                  Confidence cao nhất: <b className={result.confidence_score < threshold ? 'text-law-amber' : 'text-law-navy'}>{score(result.confidence_score)}</b>
                  <span className="text-law-border">·</span>
                  Đoạn ngữ cảnh: {result.context_chunk_ids.length}
                </span>
              </div>
            </section>

            <section className="flex flex-col gap-2 rounded-sm bg-white p-4 shadow-law-panel" aria-label="Câu trả lời của Gemini">
              <h2 className="flex items-center gap-2 text-base font-semibold leading-6 text-law-ink">
                Câu trả lời của Gemini
                <span className={`flex items-center gap-1 text-xs font-medium ${st.cls}`}>
                  <span className={`size-1.5 rounded-xl ${st.dot}`} aria-hidden="true" />
                  {st.label}
                </span>
              </h2>
              {result.llm_answer ? (
                <p className="whitespace-pre-line text-justify text-sm leading-6 text-law-ink">{result.llm_answer}</p>
              ) : (
                <p className="text-sm leading-6 text-law-muted">
                  {result.llm_status === 'refused_low_confidence'
                    ? `Không gọi Gemini vì điểm tin cậy cao nhất ${score(result.confidence_score)} thấp hơn ngưỡng ${threshold.toFixed(2)}. Ở trang chat, câu này sẽ vào danh sách “Câu hỏi chưa trả lời”.`
                    : result.llm_status === 'llm_error'
                      ? 'Gemini không phản hồi (hết hạn mức hoặc lỗi mạng). Thử lại sau.'
                      : 'Không có đoạn nào để gửi cho Gemini.'}
                </p>
              )}
            </section>
          </>
        )}
      </div>

      {toast && (
        <div role="status" className="fixed bottom-6 right-6 z-50 rounded bg-law-ink px-4 py-2.5 text-sm text-white shadow-lift">
          {toast}
        </div>
      )}
    </div>
  );
}
