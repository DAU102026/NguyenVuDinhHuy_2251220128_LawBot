import React, { useEffect, useMemo, useRef, useState } from 'react';
import { Link, useNavigate } from 'react-router-dom';
import { AdminAuthError, fetchAdminStats, type AdminStatsResponse } from '../../services/adminApi';
import statQuestions from '../../assets/figma/stat-questions.svg';
import statGrounded from '../../assets/figma/stat-grounded.svg';
import statTimer from '../../assets/figma/stat-timer.svg';
import statThumb from '../../assets/figma/stat-thumb.svg';
import statPie from '../../assets/figma/stat-pie.svg';
import statConfidence from '../../assets/figma/stat-confidence.svg';
import iconCalendar from '../../assets/figma/icon-calendar.svg';
import iconDownload from '../../assets/figma/icon-download.svg';
import iconArrowNavy from '../../assets/figma/icon-arrow-navy.svg';

// Thống kê & đo lường hiệu quả (Figma 58:1521). Mọi số liệu lấy từ API 21 theo kỳ đã chọn.
const PERIODS = [
  { days: 7, label: '7 ngày qua' },
  { days: 30, label: '30 ngày qua' },
  { days: 90, label: '90 ngày qua' },
];
const NFR_LATENCY_S = 20; // NFR-01: phản hồi hoàn tất ≤ 20 giây

const fmtInt = (n: number) => n.toLocaleString('vi-VN');
const fmtPct = (n: number | null | undefined) => (n == null ? '—' : `${n.toLocaleString('vi-VN', { maximumFractionDigits: 1 })}%`);
const fmtSec = (ms: number | null | undefined) => (ms == null ? '—' : `${(ms / 1000).toLocaleString('vi-VN', { maximumFractionDigits: 1 })}s`);
const ddmm = (iso: string) => `${iso.slice(8, 10)}/${iso.slice(5, 7)}`;
const WEEKDAY = ['Chủ nhật', 'Thứ hai', 'Thứ ba', 'Thứ tư', 'Thứ năm', 'Thứ sáu', 'Thứ bảy'];
const weekday = (iso: string) => WEEKDAY[new Date(`${iso}T00:00:00`).getDay()];

export function AdminStatsPage() {
  const navigate = useNavigate();
  const [days, setDays] = useState(30);
  const [data, setData] = useState<{ days: number; stats: AdminStatsResponse } | null>(null);
  const [error, setError] = useState('');

  useEffect(() => {
    let alive = true;
    fetchAdminStats(days)
      .then((stats) => {
        if (!alive) return;
        setData({ days, stats });
        setError('');
      })
      .catch((e) => {
        if (!alive) return;
        if (e instanceof AdminAuthError) navigate('/quan-tri/dang-nhap', { replace: true, state: { from: '/quan-tri/thong-ke', expired: true } });
        else setError(e.message || 'Không tải được số liệu thống kê.');
      });
    return () => {
      alive = false;
    };
  }, [days, navigate]);

  const stats = data?.stats;
  const a = stats?.analytics;
  const loading = !data || data.days !== days;

  const exportCsv = () => {
    if (!a || !stats) return;
    const rows: (string | number)[][] = [
      ['LawBot AI - Thống kê', `${a.period.from} - ${a.period.to}`],
      [],
      ['Chỉ số', 'Giá trị'],
      ['Tổng số câu hỏi', a.questions.total],
      ['Trung bình câu/ngày', a.questions.avg_per_day],
      ['Câu pháp lý có căn cứ', a.answers.grounded],
      ['Câu bị chặn (dưới ngưỡng tin cậy)', a.answers.refused],
      ['Lượt Gemini lỗi', a.answers.llm_errors],
      ['Tỷ lệ có căn cứ (%)', a.answers.grounded_rate ?? ''],
      ['Thời gian hoàn tất trung vị (ms)', a.latency.median_total_ms ?? ''],
      ['Điểm tin cậy trung bình', a.confidence.mean ?? ''],
      ['Hữu ích / Chưa chính xác', `${a.ratings.likes} / ${a.ratings.dislikes}`],
      [],
      ['Ngày', 'Số câu hỏi'],
      ...a.questions.per_day.map((d) => [d.date, d.count]),
      [],
      ['Lĩnh vực (theo căn cứ trích dẫn)', 'Số câu', 'Tỷ trọng (%)'],
      ...a.domains.map((d) => [d.name, d.count, d.pct]),
    ];
    const csv = rows.map((r) => r.map((c) => `"${String(c).replace(/"/g, '""')}"`).join(',')).join('\r\n');
    // BOM để Excel đọc đúng tiếng Việt
    const url = URL.createObjectURL(new Blob(['﻿', csv], { type: 'text/csv;charset=utf-8' }));
    const link = document.createElement('a');
    link.href = url;
    link.download = `lawbot-thong-ke-${days}-ngay.csv`;
    link.click();
    URL.revokeObjectURL(url);
  };

  return (
    <div className="flex flex-col gap-6 px-4 py-6 sm:px-10">
      {/* Phần đầu trang */}
      <div className="flex flex-wrap items-end justify-between gap-4 pb-2">
        <div className="flex max-w-[768px] flex-col gap-1">
          <span className="flex items-center gap-2 text-[10px] font-semibold uppercase leading-[14px] tracking-[0.5px] text-law-muted">
            <span className="size-1.5 rounded-full bg-law-navy" aria-hidden="true" />
            Trung tâm phân tích dữ liệu &amp; hiệu suất trợ lý ảo
          </span>
          <h1 className="font-serif text-[28px] font-semibold leading-10 tracking-[-0.8px] text-law-navy sm:text-[32px] sm:leading-[44px]">
            Thống kê &amp; Đo lường hiệu quả LawBot AI
          </h1>
          <p className="text-sm leading-[22.75px] text-law-muted">
            Tần suất câu hỏi, tỷ lệ câu có căn cứ (độ tin cậy ≥ {a?.confidence.threshold.toLocaleString('vi-VN') ?? '0,2'}), thời gian phản hồi và đánh giá hữu ích, tính trực tiếp từ dữ liệu hội thoại.
          </p>
        </div>
        {/* Ngày, chọn kỳ và nút xuất trên một hàng, luôn nằm bên phải (ml-auto) kể cả khi xuống dưới tiêu đề */}
        <div className="ml-auto flex flex-wrap items-center justify-end gap-2 max-sm:ml-0 max-sm:w-full max-sm:justify-between">
          <span className="flex items-center gap-1.5 text-xs text-law-muted">
            <img src={iconCalendar} alt="" width={13.5} height={15} />
            {a ? `${a.period.from} – ${a.period.to}` : '…'}
          </span>
          <div className="flex rounded bg-[#dfe9f7] p-0.5" role="radiogroup" aria-label="Khoảng thời gian">
            {PERIODS.map((p) => (
              <button
                key={p.days}
                type="button"
                role="radio"
                aria-checked={days === p.days}
                onClick={() => setDays(p.days)}
                className={`whitespace-nowrap rounded-sm px-3 py-1 text-[10px] font-semibold leading-[14px] tracking-[0.4px] ${
                  days === p.days ? 'bg-white text-law-navy shadow-law-panel ring-1 ring-law-border/40' : 'text-law-muted hover:text-law-ink'
                }`}
              >
                {p.label}
              </button>
            ))}
          </div>
          <button
            type="button"
            onClick={exportCsv}
            disabled={!a}
            className="flex items-center justify-center gap-2 whitespace-nowrap rounded bg-law-blue px-3.5 py-2 text-xs font-medium leading-4 tracking-[0.24px] text-white drop-shadow-[0_1px_1px_rgba(0,0,0,0.05)] hover:bg-law-navy disabled:opacity-50"
          >
            <img src={iconDownload} alt="" width={12} height={12} />
            Xuất báo cáo (CSV, mở bằng Excel)
          </button>
        </div>
      </div>

      {error && <p className="rounded bg-red-50 px-4 py-3 text-sm text-red-800" role="alert">{error}</p>}

      <div className={`flex flex-col gap-6 transition-opacity ${loading && data ? 'opacity-60' : ''}`} aria-busy={loading}>
        {/* 4 thẻ chỉ số */}
        <section className="grid grid-cols-1 gap-4 sm:grid-cols-2 xl:grid-cols-4" aria-label="Chỉ số chính">
          <MetricCard
            label="Tổng số câu hỏi"
            icon={statQuestions}
            iw={15}
            ih={15}
            value={a ? fmtInt(a.questions.total) : '…'}
            accent={a ? `${PERIODS.find((p) => p.days === days)?.label}` : ''}
            note={a ? `Trung bình ~${a.questions.avg_per_day.toLocaleString('vi-VN')} câu/ngày` : ''}
          />
          <MetricCard
            label="Tỷ lệ trả lời có căn cứ"
            icon={statGrounded}
            iw={16.5}
            ih={15.75}
            value={a ? fmtPct(a.answers.grounded_rate) : '…'}
            accent={a ? `độ tin cậy ≥ ${a.confidence.threshold.toLocaleString('vi-VN')}` : ''}
            note={a ? `${fmtInt(a.answers.grounded)} câu có căn cứ · ${fmtInt(a.answers.refused)} câu bị chặn${a.answers.llm_errors ? ` · ${a.answers.llm_errors} lượt Gemini lỗi (không tính)` : ''}` : ''}
          />
          <MetricCard
            label="Thời gian hoàn tất (trung vị)"
            icon={statTimer}
            iw={13.5}
            ih={15.75}
            value={a ? fmtSec(a.latency.median_total_ms) : '…'}
            accent={a?.latency.median_total_ms != null ? (a.latency.median_total_ms / 1000 <= NFR_LATENCY_S ? `Đạt NFR-01 (≤ ${NFR_LATENCY_S}s)` : `Vượt NFR-01 (≤ ${NFR_LATENCY_S}s)`) : ''}
            note={a ? `Từ lúc gửi tới khi xong câu trả lời, ${fmtInt(a.latency.sample_size)} câu đã trả lời` : ''}
          />
          <MetricCard
            label="Tỷ lệ hài lòng (đánh giá)"
            icon={statThumb}
            iw={15.75}
            ih={15}
            value={a ? fmtPct(a.ratings.approval_rate) : '…'}
            accent={a ? `${fmtInt(a.ratings.likes)} hữu ích / ${fmtInt(a.ratings.likes + a.ratings.dislikes)} lượt đánh giá` : ''}
            note={a ? `${fmtInt(a.ratings.dislikes)} lượt chưa hài lòng` : ''}
          />
        </section>

        {/* 2 biểu đồ */}
        <section className="grid grid-cols-1 gap-6 xl:grid-cols-12">
          <div className="flex flex-col overflow-hidden rounded-lg bg-white shadow-law-panel ring-1 ring-law-border/40 xl:col-span-7">
            <div className="flex flex-col gap-4 p-6">
              <div>
                <h2 className="font-serif text-xl font-medium leading-7 text-law-navy">Tần suất câu hỏi theo ngày</h2>
                <p className="text-xs leading-[18px] text-law-muted">{a ? `${a.period.from} – ${a.period.to} · ${fmtInt(a.questions.total)} câu hỏi` : ' '}</p>
              </div>
              {a ? <DailyChart series={a.questions.per_day} /> : <div className="h-[256px] rounded-lg border border-law-chip" />}
            </div>
            <div className="mt-auto grid grid-cols-3 gap-2 bg-law-chip/60 p-4">
              <FootStat label="Ngày cao điểm" value={a?.questions.peak ? `${fmtInt(a.questions.peak.count)} câu` : '—'} note={a?.questions.peak ? `Ngày ${ddmm(a.questions.peak.date)} (${weekday(a.questions.peak.date)})` : ''} />
              <FootStat label="Ngày thấp điểm (có hỏi)" value={a?.questions.low ? `${fmtInt(a.questions.low.count)} câu` : '—'} note={a?.questions.low ? `Ngày ${ddmm(a.questions.low.date)} (${weekday(a.questions.low.date)})` : ''} />
              <FootStat
                label="Trả lời không lỗi"
                value={a && a.answers.legal_total ? fmtPct(Math.round(((a.answers.legal_total - a.answers.llm_errors) / a.answers.legal_total) * 1000) / 10) : '—'}
                note={a ? `${a.answers.llm_errors} lượt Gemini không phản hồi` : ''}
              />
            </div>
          </div>

          <div className="flex flex-col gap-6 rounded-lg bg-white p-6 shadow-law-panel ring-1 ring-law-border/40 xl:col-span-5">
            <div className="flex items-start justify-between gap-3">
              <div>
                <h2 className="font-serif text-xl font-medium leading-7 text-law-navy">Cơ cấu truy vấn theo lĩnh vực</h2>
                <p className="text-xs leading-[18px] text-law-muted">
                  Theo lĩnh vực của căn cứ đầu tiên được trích dẫn{a ? ` · ${fmtInt(a.domains_basis)} câu có căn cứ` : ''}
                </p>
              </div>
              <img src={statPie} alt="" width={16.625} height={16.583} />
            </div>
            <ul className="flex flex-col gap-3.5">
              {(a?.domains || []).map((d) => (
                <li key={d.name} className="flex flex-col gap-1">
                  <span className="flex items-center justify-between text-xs font-medium leading-4 tracking-[0.24px]">
                    <span className="text-law-ink">{DOMAIN_LABEL[d.name] || d.name}</span>
                    <span className="font-bold text-law-navy tabular-nums">{fmtInt(d.count)} câu · {fmtPct(d.pct)}</span>
                  </span>
                  <span className="h-2.5 overflow-hidden rounded-full bg-law-chip" title={`${DOMAIN_LABEL[d.name] || d.name}: ${d.count} câu (${fmtPct(d.pct)})`}>
                    <span className="block h-full rounded-full bg-law-navy" style={{ width: `${Math.max(d.pct, d.count ? 1.5 : 0)}%` }} />
                  </span>
                </li>
              ))}
            </ul>
            <div className="mt-auto flex flex-col gap-1.5 rounded bg-law-surface p-3.5">
              <span className="text-[10px] font-semibold uppercase leading-[14px] tracking-[0.5px] text-law-muted">Câu hỏi pháp lý gặp nhiều nhất</span>
              {a && a.questions.top.length ? (
                a.questions.top.map((q) => (
                  <span key={q.text} className="flex w-fit max-w-full items-center gap-2 rounded-sm bg-white px-2 py-0.5 text-xs leading-[18px] text-law-ink shadow-law-panel ring-1 ring-law-border/40">
                    <span className="truncate first-letter:uppercase">{q.text}</span>
                    <span className="shrink-0 text-[10px] font-semibold text-law-subtle">×{q.count}</span>
                  </span>
                ))
              ) : (
                <span className="text-xs text-law-subtle">Chưa có câu hỏi pháp lý trong kỳ này.</span>
              )}
            </div>
          </div>
        </section>

        {/* Chỉ số tin cậy RAG */}
        <section className="flex flex-col gap-4 rounded-lg bg-white p-6 shadow-law-panel ring-1 ring-law-border/40">
          <div className="flex flex-wrap items-center justify-between gap-3 pb-2">
            <div className="flex items-center gap-3">
              <span className="flex size-8 items-center justify-center rounded bg-law-chip">
                <img src={statConfidence} alt="" width={15.843} height={16.667} />
              </span>
              <div>
                <h2 className="font-serif text-xl font-medium leading-7 text-law-navy">Chỉ số tin cậy suy luận RAG</h2>
                <p className="text-xs leading-[18px] text-law-muted">Điểm Cross-Encoder của đoạn luật tốt nhất cho mỗi câu đã trả lời</p>
              </div>
            </div>
            {!!stats?.details.unanswered_unresolved && (
              <Link to="/quan-tri/cau-hoi" className="flex items-center gap-1.5 text-xs font-semibold leading-4 tracking-[0.24px] text-law-navy hover:underline">
                Xem {fmtInt(stats.details.unanswered_unresolved)} câu hỏi chưa trả lời đang chờ xử lý
                <img src={iconArrowNavy} alt="" width={10.667} height={10.667} />
              </Link>
            )}
          </div>
          <div className="grid grid-cols-1 gap-4 md:grid-cols-3">
            <TeleCard
              label="Điểm tin cậy trung bình"
              tag={a ? `Ngưỡng: ≥ ${a.confidence.threshold.toLocaleString('vi-VN')}` : ''}
              value={a?.confidence.mean != null ? a.confidence.mean.toLocaleString('vi-VN', { minimumFractionDigits: 2, maximumFractionDigits: 2 }) : '—'}
              unit="/ 1,00"
              note="Dense retrieval (pgvector HNSW cosine) + Cross-Encoder bge-reranker-v2-m3."
            />
            <TeleCard
              label="Tỷ lệ câu bị chặn (dưới ngưỡng)"
              tag="Hàng đợi rà soát"
              warn
              value={a ? fmtPct(a.answers.refused_rate) : '—'}
              unit={a ? `(${fmtInt(a.answers.refused)} câu)` : ''}
              note="Hệ thống từ chối trả lời, câu hỏi được đưa vào danh sách chưa trả lời để quản trị viên bổ sung dữ liệu."
            />
            <TeleCard
              label="Kho vector điều luật"
              tag={stats ? `${fmtInt(stats.total_docs)} văn bản` : ''}
              value={stats ? fmtInt(stats.total_chunks) : '—'}
              unit="đoạn (1024 chiều)"
              note={stats ? `Điều, Khoản của ${fmtInt(stats.total_docs)} văn bản và ${fmtInt(stats.total_procedures)} thủ tục, lập chỉ mục HNSW.` : ''}
            />
          </div>
        </section>
      </div>
    </div>
  );
}

const DOMAIN_LABEL: Record<string, string> = {
  'Đất đai': 'Đất đai & Nhà ở',
  'Lao động': 'Lao động & Bảo hiểm',
  'Hộ tịch': 'Hộ tịch & Hôn nhân',
  Khác: 'Khác',
};

const MetricCard: React.FC<{ label: string; icon: string; iw: number; ih: number; value: string; accent: string; note: string }> = ({ label, icon, iw, ih, value, accent, note }) => (
  <div className="flex flex-col gap-3.5 rounded-lg bg-white p-6 shadow-law-panel ring-1 ring-law-border/40">
    <div className="flex items-start justify-between gap-2">
      <span className="text-xs font-medium leading-4 tracking-[0.24px] text-law-muted">{label}</span>
      <img src={icon} alt="" width={iw} height={ih} className="shrink-0" />
    </div>
    <p className="py-3 text-[40px] font-bold leading-[52px] tracking-[-1px] text-law-navy tabular-nums">{value}</p>
    <div className="flex flex-col gap-0.5 pt-1">
      {accent && (
        <span className="flex items-center gap-1.5 text-[10px] font-semibold leading-[14px] tracking-[0.4px] text-law-navy">
          <span className="size-1.5 shrink-0 rounded-full bg-law-navy" aria-hidden="true" />
          {accent}
        </span>
      )}
      {note && <span className="text-xs leading-[18px] text-law-subtle">{note}</span>}
    </div>
  </div>
);

const FootStat: React.FC<{ label: string; value: string; note: string }> = ({ label, value, note }) => (
  <div className="flex flex-col px-3">
    <span className="text-xs leading-[18px] text-law-muted">{label}</span>
    <span className="text-base font-semibold leading-6 text-law-navy tabular-nums">{value}</span>
    <span className="text-[10px] font-semibold leading-[14px] tracking-[0.4px] text-law-subtle">{note}</span>
  </div>
);

const TeleCard: React.FC<{ label: string; tag: string; value: string; unit: string; note: string; warn?: boolean }> = ({ label, tag, value, unit, note, warn }) => (
  <div className="flex flex-col gap-1 rounded bg-law-surface p-4">
    <div className="flex items-start justify-between gap-2">
      <span className="text-xs font-medium leading-4 tracking-[0.24px] text-law-muted">{label}</span>
      {tag && <span className={`shrink-0 text-[10px] font-bold leading-[14px] tracking-[0.4px] ${warn ? 'text-law-amber' : 'text-law-navy'}`}>{tag}</span>}
    </div>
    <p className="flex items-baseline gap-2 py-2">
      <span className={`text-[40px] font-bold leading-[52px] tracking-[-0.4px] tabular-nums ${warn ? 'text-law-amber' : 'text-law-navy'}`}>{value}</span>
      <span className="text-xs leading-[18px] text-law-subtle">{unit}</span>
    </p>
    <p className="text-xs leading-[18px] text-law-muted">{note}</p>
  </div>
);

/* ---------- Biểu đồ đường: số câu hỏi theo ngày (một chuỗi, một màu; rê chuột hoặc phím ←/→ để xem từng ngày) ---------- */
// Số câu hỏi là số nguyên: bước chia là số "tròn" nhỏ nhất (1, 2, 5, 10, 20, 50...) mà tối đa 5 khoảng vẫn phủ hết
function niceAxis(max: number) {
  let step = 1;
  for (let p = 1; ; p *= 10) {
    const s = [1, 2, 5].map((m) => m * p).find((v) => v * 5 >= max);
    if (s) {
      step = s;
      break;
    }
  }
  const intervals = Math.max(2, Math.ceil(max / step));
  return { step, top: step * intervals, intervals };
}

const DailyChart: React.FC<{ series: { date: string; count: number }[] }> = ({ series }) => {
  const wrapRef = useRef<HTMLDivElement>(null);
  const [width, setWidth] = useState(560);
  const [hover, setHover] = useState<number | null>(null);

  useEffect(() => {
    const el = wrapRef.current;
    if (!el) return;
    const ro = new ResizeObserver(([e]) => setWidth(Math.max(280, Math.round(e.contentRect.width))));
    ro.observe(el);
    return () => ro.disconnect();
  }, []);

  const H = 256;
  const pad = { l: 40, r: 16, t: 20, b: 32 };
  const innerW = width - pad.l - pad.r;
  const innerH = H - pad.t - pad.b;
  const axis = niceAxis(Math.max(...series.map((d) => d.count), 1));
  const maxV = axis.top;
  const x = (i: number) => pad.l + (series.length > 1 ? (i / (series.length - 1)) * innerW : innerW / 2);
  const y = (v: number) => pad.t + innerH - (v / maxV) * innerH;
  const ticks = Array.from({ length: axis.intervals + 1 }, (_, k) => k * axis.step);
  const line = series.map((d, i) => `${i ? 'L' : 'M'}${x(i).toFixed(1)},${y(d.count).toFixed(1)}`).join(' ');
  const area = `${line} L${x(series.length - 1).toFixed(1)},${y(0)} L${x(0).toFixed(1)},${y(0)} Z`;
  const step = Math.max(1, Math.ceil(series.length / Math.max(2, Math.floor(innerW / 64))));
  const labelIdx = useMemo(() => {
    const idx: number[] = [];
    for (let i = 0; i < series.length; i += step) idx.push(i);
    if (idx[idx.length - 1] !== series.length - 1) {
      if (series.length - 1 - idx[idx.length - 1] < step / 2) idx.pop();
      idx.push(series.length - 1);
    }
    return idx;
  }, [series.length, step]);

  const onMove = (e: React.MouseEvent<SVGSVGElement>) => {
    const r = e.currentTarget.getBoundingClientRect();
    const px = e.clientX - r.left - pad.l;
    const i = Math.round((px / innerW) * (series.length - 1));
    setHover(Math.min(series.length - 1, Math.max(0, i)));
  };
  const onKey = (e: React.KeyboardEvent) => {
    if (e.key !== 'ArrowLeft' && e.key !== 'ArrowRight') return;
    e.preventDefault();
    setHover((h) => {
      const cur = h ?? series.length - 1;
      return Math.min(series.length - 1, Math.max(0, cur + (e.key === 'ArrowRight' ? 1 : -1)));
    });
  };
  const h = hover != null ? series[hover] : null;

  return (
    <div ref={wrapRef} className="relative rounded-lg border border-law-chip">
      <svg
        width={width}
        height={H}
        role="img"
        aria-label={`Biểu đồ số câu hỏi theo ngày, cao nhất ${Math.max(...series.map((d) => d.count))} câu`}
        tabIndex={0}
        onMouseMove={onMove}
        onMouseLeave={() => setHover(null)}
        onKeyDown={onKey}
        onBlur={() => setHover(null)}
        className="block focus:outline-none focus-visible:ring-2 focus-visible:ring-law-blue/40"
      >
        {ticks.map((t) => (
          <g key={t}>
            <line x1={pad.l} x2={width - pad.r} y1={y(t)} y2={y(t)} stroke="#e4effd" strokeWidth={1} />
            <text x={pad.l - 8} y={y(t)} textAnchor="end" dominantBaseline="middle" className="fill-law-subtle text-[11px] tabular-nums">
              {t.toLocaleString('vi-VN')}
            </text>
          </g>
        ))}
        <path d={area} fill="#00366b" fillOpacity={0.08} />
        <path d={line} fill="none" stroke="#00366b" strokeWidth={2} strokeLinejoin="round" strokeLinecap="round" />
        {labelIdx.map((i) => (
          <text key={i} x={x(i)} y={H - 10} textAnchor={i === 0 ? 'start' : i === series.length - 1 ? 'end' : 'middle'} className="fill-law-subtle text-[11px] tabular-nums">
            {ddmm(series[i].date)}
          </text>
        ))}
        {h && hover != null && (
          <g pointerEvents="none">
            <line x1={x(hover)} x2={x(hover)} y1={pad.t} y2={y(0)} stroke="#737781" strokeWidth={1} strokeDasharray="3 3" />
            <circle cx={x(hover)} cy={y(h.count)} r={4.5} fill="#00366b" stroke="#fff" strokeWidth={2} />
          </g>
        )}
      </svg>
      {h && hover != null && (
        <div
          className="pointer-events-none absolute top-2 z-10 whitespace-nowrap rounded bg-law-ink px-2.5 py-1.5 text-xs text-white shadow-law-card"
          style={{ left: Math.min(Math.max(x(hover) - 60, 4), width - 124) }}
          role="status"
        >
          <span className="font-semibold">{ddmm(h.date)}</span> · {weekday(h.date)}
          <br />
          {fmtInt(h.count)} câu hỏi
        </div>
      )}
      {/* Bảng số liệu cho trình đọc màn hình */}
      <table className="sr-only">
        <caption>Số câu hỏi theo ngày</caption>
        <thead>
          <tr>
            <th>Ngày</th>
            <th>Số câu hỏi</th>
          </tr>
        </thead>
        <tbody>
          {series.map((d) => (
            <tr key={d.date}>
              <td>{ddmm(d.date)}</td>
              <td>{d.count}</td>
            </tr>
          ))}
        </tbody>
      </table>
    </div>
  );
};
