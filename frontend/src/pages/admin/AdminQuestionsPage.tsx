import React, { useCallback, useEffect, useMemo, useState } from 'react';
import { useNavigate } from 'react-router-dom';
import { AdminAuthError, type UnansweredItem, fetchAllUnanswered, notifyUnansweredChanged, setUnansweredResolved } from '../../services/adminApi';
import { searchPhraseFirst } from '../../utils/procedures';
import iconSearchSm from '../../assets/figma/icon-search-sm.svg';
import iconDownload from '../../assets/figma/icon-download.svg';
import iconPagePrev from '../../assets/figma/icon-page-prev.svg';
import iconPageNext from '../../assets/figma/icon-page-next.svg';
import iconProvenance from '../../assets/figma/icon-provenance.svg';

// Câu hỏi chưa trả lời được (Figma 58:1939), API 20: câu bị từ chối vì điểm tin cậy < ngưỡng (BR-02)
// hoặc Gemini không phản hồi. Quản trị viên bổ sung dữ liệu rồi đánh dấu đã xử lý.
const PAGE_SIZE = 10;
const THRESHOLD = 0.2;
const REASON: Record<UnansweredItem['reason'], { label: string; note: string; cls: string }> = {
  low_confidence: { label: 'Dưới ngưỡng tin cậy', note: 'Chưa tìm thấy căn cứ phù hợp', cls: 'bg-[rgba(255,222,166,0.5)] text-law-amber' },
  llm_error: { label: 'Gemini không phản hồi', note: 'Có căn cứ, lỗi tạo câu trả lời', cls: 'bg-red-50 text-red-800' },
  disliked: { label: 'Đánh giá chưa chính xác', note: 'Người dùng bấm Dislike', cls: 'bg-[#fff1f2] text-[#9f1239]' },
};

// "dd/mm/YYYY HH:MM" -> Date
const parseVn = (s: string) => {
  const m = s.match(/^(\d{2})\/(\d{2})\/(\d{4}) (\d{2}):(\d{2})$/);
  return m ? new Date(+m[3], +m[2] - 1, +m[1], +m[4], +m[5]) : null;
};
const relTime = (d: Date | null, now: number) => {
  if (!d) return '';
  const min = Math.round((now - d.getTime()) / 60000);
  if (min < 1) return 'Vừa xong';
  if (min < 60) return `${min} phút trước`;
  if (min < 60 * 24) return `${Math.round(min / 60)} giờ trước`;
  return `${Math.round(min / 1440)} ngày trước`;
};
const fmtScore = (v: number | null) => (v == null ? '—' : v.toLocaleString('vi-VN', { minimumFractionDigits: 2, maximumFractionDigits: 2 }));

export function AdminQuestionsPage() {
  const navigate = useNavigate();
  const [items, setItems] = useState<UnansweredItem[] | null>(null);
  const [error, setError] = useState('');
  const [q, setQ] = useState('');
  const [status, setStatus] = useState<'open' | 'done' | 'all'>('open');
  const [reason, setReason] = useState<'' | UnansweredItem['reason']>('');
  const [period, setPeriod] = useState<'' | '1' | '7' | '30'>('');
  const [page, setPage] = useState(1);
  const [selected, setSelected] = useState<Set<number>>(new Set());
  const [busy, setBusy] = useState(false);
  const [toast, setToast] = useState('');
  const [now] = useState(() => Date.now());

  const toLogin = useCallback(
    () => navigate('/quan-tri/dang-nhap', { replace: true, state: { from: '/quan-tri/cau-hoi', expired: true } }),
    [navigate],
  );
  const load = useCallback(() => {
    fetchAllUnanswered()
      .then((d) => {
        setItems(d);
        setError('');
        notifyUnansweredChanged(d.filter((i) => !i.is_resolved).length);
      })
      .catch((e) => (e instanceof AdminAuthError ? toLogin() : setError(e.message || 'Không tải được danh sách câu hỏi.')));
  }, [toLogin]);
  useEffect(() => {
    load();
  }, [load]);
  useEffect(() => {
    if (!toast) return;
    const t = window.setTimeout(() => setToast(''), 8000);
    return () => window.clearTimeout(t);
  }, [toast]);

  const all = useMemo(() => items || [], [items]);
  const open = all.filter((i) => !i.is_resolved);
  const filtered = useMemo(() => {
    const base = all.filter((i) => {
      if (status === 'open' && i.is_resolved) return false;
      if (status === 'done' && !i.is_resolved) return false;
      // Lọc "Bị đánh giá chưa chính xác" lấy mọi câu bị Dislike (kể cả câu đồng thời dưới ngưỡng), khớp số trên thẻ
      if (reason && (reason === 'disliked' ? !i.is_disliked : i.reason !== reason)) return false;
      if (period) {
        const d = parseVn(i.created_at);
        if (!d || now - d.getTime() > Number(period) * 86_400_000) return false;
      }
      return true;
    });
    return searchPhraseFirst(base, q, (i) => `${i.query} ${i.rewritten_query} ${i.session_id}`);
  }, [all, status, reason, period, q, now]);
  const pages = Math.max(1, Math.ceil(filtered.length / PAGE_SIZE));
  const cur = Math.min(page, pages);
  const shown = filtered.slice((cur - 1) * PAGE_SIZE, cur * PAGE_SIZE);

  const lowOpen = open.filter((i) => i.reason === 'low_confidence');
  const errOpen = open.filter((i) => i.reason === 'llm_error');
  const dislikedOpen = open.filter((i) => i.is_disliked);
  const new24h = open.filter((i) => {
    const d = parseVn(i.created_at);
    return d && now - d.getTime() <= 86_400_000;
  }).length;
  const scores = lowOpen.map((i) => i.confidence_score).filter((v): v is number => typeof v === 'number');
  const meanScore = scores.length ? scores.reduce((a, b) => a + b, 0) / scores.length : null;
  const pct = (n: number) => (open.length ? `${((n / open.length) * 100).toLocaleString('vi-VN', { maximumFractionDigits: 1 })}%` : '—');

  const reset = () => setPage(1);
  const toggle = (id: number) =>
    setSelected((s) => {
      const n = new Set(s);
      if (n.has(id)) n.delete(id);
      else n.add(id);
      return n;
    });
  const pageIds = shown.map((i) => i.id);
  const allOnPage = pageIds.length > 0 && pageIds.every((id) => selected.has(id));

  const resolve = async (ids: number[], value: boolean) => {
    if (!ids.length) return;
    setBusy(true);
    let ok = 0;
    try {
      for (const id of ids) {
        await setUnansweredResolved(id, value);
        ok++;
      }
      setToast(value ? `Đã đánh dấu ${ok} câu hỏi là đã xử lý.` : `Đã mở lại ${ok} câu hỏi.`);
      setSelected(new Set());
      load();
    } catch (e) {
      if (e instanceof AdminAuthError) toLogin();
      else setToast(`${ok ? `Đã cập nhật ${ok}/${ids.length} câu. ` : ''}${(e as Error).message || 'Không cập nhật được.'}`);
      load();
    } finally {
      setBusy(false);
    }
  };

  const exportCsv = () => {
    const rows = [
      ['Thời gian', 'Câu hỏi', 'Câu đã viết lại', 'Điểm tin cậy', 'Lý do', 'Ý kiến người dùng', 'Trạng thái', 'Mã phiên'],
      ...filtered.map((i) => [
        i.created_at, i.query, i.rewritten_query, i.confidence_score ?? '',
        REASON[i.reason].label + (i.is_disliked && i.reason !== 'disliked' ? ' + bị Dislike' : ''),
        i.feedback_comment, i.is_resolved ? 'Đã xử lý' : 'Chờ xử lý', i.session_id,
      ]),
    ];
    const csv = rows.map((r) => r.map((c) => `"${String(c).replace(/"/g, '""')}"`).join(',')).join('\r\n');
    const url = URL.createObjectURL(new Blob(['﻿', csv], { type: 'text/csv;charset=utf-8' }));
    const a = document.createElement('a');
    a.href = url;
    a.download = 'lawbot-cau-hoi-chua-tra-loi.csv';
    a.click();
    URL.revokeObjectURL(url);
  };

  const selectCls = 'rounded bg-white px-3 py-2 text-xs font-medium text-law-ink ring-1 ring-law-border/50 focus:outline-none focus:ring-law-blue/50';

  return (
    <div className="flex flex-col gap-6 px-4 py-6 sm:px-10">
      <div className="flex flex-wrap items-end justify-between gap-4">
        <div className="flex max-w-[768px] flex-col gap-1">
          <span className="flex items-center gap-2 text-[10px] font-semibold uppercase tracking-[0.5px] text-law-muted">
            <span className="text-law-navy">Trung tâm kiểm định RAG</span>
            <span className="text-law-border">·</span>
            Hàng đợi xử lý tri thức
          </span>
          <h1 className="font-serif text-[28px] font-semibold leading-10 text-law-navy sm:text-[32px] sm:leading-[44px]">Câu hỏi chưa trả lời được</h1>
          <p className="text-sm leading-[22px] text-law-muted">
            Xử lý các câu hỏi bị từ chối vì điểm tin cậy &lt; {THRESHOLD.toLocaleString('vi-VN')} (BR-02), Gemini không phản hồi, hoặc câu trả lời bị người dùng đánh giá chưa chính xác (FR-11), để bổ sung dữ liệu cho kho văn bản.
          </p>
        </div>
        <div className="flex gap-2">
          <button type="button" onClick={exportCsv} disabled={!items} className="flex items-center gap-2 rounded bg-law-blue px-3.5 py-2 text-xs font-medium text-white hover:bg-law-navy disabled:opacity-50">
            <img src={iconDownload} alt="" width={12} height={12} />
            Xuất danh sách (CSV)
          </button>
          <button type="button" onClick={() => navigate('/quan-tri/van-ban', { state: { upload: true } })} className="rounded bg-law-navy px-3.5 py-2 text-xs font-medium text-white hover:bg-law-navy-hover">
            + Bổ sung văn bản
          </button>
        </div>
      </div>

      {error && <p className="rounded bg-red-50 px-4 py-3 text-sm text-red-800" role="alert">{error}</p>}

      <section className="grid grid-cols-1 gap-3 sm:grid-cols-2 xl:grid-cols-4" aria-label="Tổng quan câu hỏi chưa trả lời">
        <Card label="Chờ xử lý" value={items ? open.length : '…'} unit="câu hỏi" note={items ? `${new24h} câu mới trong 24 giờ` : ''} warn={open.length > 0} />
        <Card
          label="Dưới ngưỡng tin cậy"
          value={items ? lowOpen.length : '…'}
          unit="câu hỏi"
          note={items ? `Điểm TB ${meanScore == null ? '—' : fmtScore(meanScore)} · ngưỡng từ chối < ${THRESHOLD.toLocaleString('vi-VN')}` : ''}
        />
        <Card label="Gemini không phản hồi" value={items ? errOpen.length : '…'} unit="câu hỏi" note={items ? `${pct(errOpen.length)} số câu chờ · nên hỏi lại` : ''} />
        <Card label="Đánh giá chưa chính xác" value={items ? dislikedOpen.length : '…'} unit="câu hỏi" note={items ? `${pct(dislikedOpen.length)} số câu chờ · người dùng bấm Dislike` : ''} />
      </section>

      <section className="flex flex-wrap items-center gap-3" aria-label="Lọc câu hỏi">
        <label className="relative flex min-w-[220px] flex-1 items-center">
          <img src={iconSearchSm} alt="" width={13.5} height={13.5} className="pointer-events-none absolute left-3" />
          <span className="sr-only">Tìm câu hỏi</span>
          <input
            value={q}
            onChange={(e) => {
              setQ(e.target.value);
              reset();
            }}
            placeholder="Tìm nội dung câu hỏi, từ khóa hoặc mã phiên..."
            className="w-full rounded bg-white py-2 pl-9 pr-3 text-xs text-law-ink ring-1 ring-law-border/50 placeholder:text-law-muted focus:outline-none focus:ring-law-blue/50"
          />
        </label>
        <select value={status} onChange={(e) => { setStatus(e.target.value as 'open' | 'done' | 'all'); reset(); }} aria-label="Trạng thái" className={selectCls}>
          <option value="open">Chờ xử lý ({open.length})</option>
          <option value="done">Đã xử lý ({all.length - open.length})</option>
          <option value="all">Tất cả ({all.length})</option>
        </select>
        <select value={reason} onChange={(e) => { setReason(e.target.value as '' | UnansweredItem['reason']); reset(); }} aria-label="Lý do" className={selectCls}>
          <option value="">Tất cả lý do</option>
          <option value="low_confidence">{REASON.low_confidence.label}</option>
          <option value="llm_error">{REASON.llm_error.label}</option>
          <option value="disliked">{REASON.disliked.label}</option>
        </select>
        <select value={period} onChange={(e) => { setPeriod(e.target.value as '' | '1' | '7' | '30'); reset(); }} aria-label="Thời gian" className={selectCls}>
          <option value="">Mọi thời điểm</option>
          <option value="1">24 giờ qua</option>
          <option value="7">7 ngày qua</option>
          <option value="30">30 ngày qua</option>
        </select>
      </section>

      {selected.size > 0 && (
        <div className="flex flex-wrap items-center justify-between gap-3 rounded-lg bg-law-chip px-4 py-2.5 text-xs text-law-navy ring-1 ring-law-border/50" role="status">
          <span>
            Đã chọn <strong>{selected.size}</strong> câu hỏi
          </span>
          <span className="flex gap-2">
            <button type="button" onClick={() => setSelected(new Set())} className="rounded px-3 py-1.5 font-medium text-law-muted hover:bg-white">Bỏ chọn</button>
            <button type="button" disabled={busy} onClick={() => resolve([...selected], true)} className="rounded bg-law-navy px-3 py-1.5 font-semibold text-white hover:bg-law-navy-hover disabled:opacity-50">
              {busy ? 'Đang cập nhật…' : 'Đánh dấu đã xử lý'}
            </button>
          </span>
        </div>
      )}

      <section className="overflow-hidden rounded-lg bg-white shadow-law-panel ring-1 ring-law-border/40">
        <div className="overflow-x-auto">
          <table className="w-full min-w-[880px] table-fixed border-collapse text-left">
            <colgroup>
              <col className="w-[44px]" />
              <col />
              <col className="w-[130px]" />
              <col className="w-[110px]" />
              <col className="w-[170px]" />
              <col className="w-[170px]" />
            </colgroup>
            <thead className="bg-law-surface">
              <tr className="text-[10px] font-semibold uppercase tracking-[0.5px] text-law-muted">
                <th className="px-4 py-3">
                  <input
                    type="checkbox"
                    checked={allOnPage}
                    onChange={() => setSelected((s) => { const n = new Set(s); pageIds.forEach((id) => (allOnPage ? n.delete(id) : n.add(id))); return n; })}
                    aria-label="Chọn tất cả câu trên trang"
                    className="size-4 accent-law-navy"
                  />
                </th>
                <th className="px-3 py-3 font-semibold">Nội dung câu hỏi &amp; phiên</th>
                <th className="px-3 py-3 font-semibold">Thời gian</th>
                <th className="px-3 py-3 font-semibold">Điểm tin cậy</th>
                <th className="px-3 py-3 font-semibold">Lý do</th>
                <th className="px-3 py-3 font-semibold">Thao tác</th>
              </tr>
            </thead>
            <tbody>
              {shown.map((i) => {
                const d = parseVn(i.created_at);
                const rs = REASON[i.reason];
                const sel = selected.has(i.id);
                return (
                  <tr key={i.id} className={`h-[124px] border-t border-law-chip align-top ${sel ? 'bg-law-chip/50' : 'hover:bg-law-bg/60'} ${i.is_resolved ? 'opacity-70' : ''}`}>
                    <td className="px-4 py-4">
                      <input type="checkbox" checked={sel} onChange={() => toggle(i.id)} aria-label={`Chọn câu hỏi ${i.query.slice(0, 40)}`} className="size-4 accent-law-navy" />
                    </td>
                    <td className="px-3 py-4">
                      <span className="flex flex-col gap-1">
                        <span className="line-clamp-2 min-h-10 font-serif text-sm font-medium leading-5 text-law-ink" title={i.query}>“{i.query || '(không lấy được câu hỏi gốc)'}”</span>
                        <span className="flex min-w-0 items-center gap-2 whitespace-nowrap text-[10px] font-semibold text-law-muted">
                          <span className="shrink-0 font-mono" title={i.session_id}>#{i.session_id.slice(0, 8)}</span>
                          {i.rewritten_query && i.rewritten_query !== i.query && <span className="truncate font-normal text-law-subtle" title={i.rewritten_query}>Đã viết lại: {i.rewritten_query}</span>}
                        </span>
                        {i.feedback_comment && (
                          <span className="truncate text-[11px] leading-4 text-[#9f1239]" title={i.feedback_comment}>
                            Ý kiến người dùng: “{i.feedback_comment}”
                          </span>
                        )}
                      </span>
                    </td>
                    <td className="px-3 py-4">
                      <span className="flex flex-col text-xs">
                        <span className="font-medium text-law-ink">{relTime(d, now)}</span>
                        <span className="text-[10px] text-law-muted">{i.created_at}</span>
                      </span>
                    </td>
                    <td className="px-3 py-4">
                      <span className={`rounded px-2 py-0.5 text-sm font-bold tabular-nums ${i.reason === 'low_confidence' ? 'bg-law-amber-bg text-law-amber' : 'bg-law-chip text-law-navy'}`}>{fmtScore(i.confidence_score)}</span>
                    </td>
                    <td className="px-3 py-4">
                      <span className="flex flex-col gap-1">
                        <span className={`w-fit whitespace-nowrap rounded px-2 py-0.5 text-[10px] font-semibold ${rs.cls}`}>{rs.label}</span>
                        {i.is_disliked && i.reason !== 'disliked' && (
                          <span className="w-fit rounded bg-[#fff1f2] px-2 py-0.5 text-[10px] font-semibold text-[#9f1239]">· Bị Dislike</span>
                        )}
                        <span className="text-[10px] text-law-muted">{i.is_resolved ? 'Đã xử lý' : rs.note}</span>
                      </span>
                    </td>
                    <td className="px-3 py-4">
                      <span className="flex flex-col items-start gap-1">
                        {i.is_resolved ? (
                          <button type="button" disabled={busy} onClick={() => resolve([i.id], false)} className="rounded px-2 py-1 text-[11px] font-medium text-law-muted hover:bg-law-hover disabled:opacity-50">Mở lại</button>
                        ) : (
                          <>
                            {(i.reason === 'low_confidence' || i.reason === 'disliked') && (
                              <button type="button" onClick={() => navigate('/quan-tri/van-ban', { state: { upload: true } })} className="rounded bg-law-chip px-2 py-1 text-[11px] font-semibold text-law-navy hover:bg-law-hover">
                                Bổ sung căn cứ
                              </button>
                            )}
                            <button type="button" disabled={busy} onClick={() => resolve([i.id], true)} className="rounded px-2 py-1 text-[11px] font-medium text-law-navy hover:bg-law-hover disabled:opacity-50">
                              Đánh dấu đã xử lý
                            </button>
                          </>
                        )}
                        {i.query && (
                          <a href="/" onClick={(e) => { e.preventDefault(); navigate('/', { state: { draft: i.query } }); }} className="rounded px-2 py-1 text-[11px] text-law-muted hover:bg-law-hover hover:text-law-navy" title="Mở trang chat với câu hỏi này soạn sẵn để thử lại">
                            Hỏi lại trên chat ↗
                          </a>
                        )}
                      </span>
                    </td>
                  </tr>
                );
              })}
              {pages > 1 &&
                Array.from({ length: PAGE_SIZE - shown.length }, (_, k) => (
                  <tr key={`pad-${k}`} className="h-[124px]" aria-hidden="true"><td colSpan={6} /></tr>
                ))}
            </tbody>
          </table>
        </div>
        {items && !filtered.length && (
          <p className="px-6 py-8 text-center text-sm text-law-muted">{status === 'open' && !q && !reason && !period ? 'Không còn câu hỏi nào chờ xử lý.' : 'Không có câu hỏi nào khớp bộ lọc.'}</p>
        )}
        {!items && !error && <p className="px-6 py-8 text-center text-sm text-law-muted" role="status">Đang tải danh sách…</p>}
        <div className="flex flex-wrap items-center justify-between gap-3 bg-law-surface px-5 py-3 text-xs text-law-muted">
          <span>Hiển thị {filtered.length ? `${(cur - 1) * PAGE_SIZE + 1} - ${Math.min(cur * PAGE_SIZE, filtered.length)}` : '0'} của {filtered.length} câu hỏi</span>
          {pages > 1 && (
            <nav className="flex items-center gap-1" aria-label="Phân trang">
              <PageBtn disabled={cur === 1} onClick={() => setPage(cur - 1)} label="Trang trước"><img src={iconPagePrev} alt="" width={4.933} height={8} /></PageBtn>
              {Array.from({ length: pages }, (_, k) => k + 1).map((n) => (
                <PageBtn key={n} active={n === cur} onClick={() => setPage(n)} label={`Trang ${n}`}>{n}</PageBtn>
              ))}
              <PageBtn disabled={cur === pages} onClick={() => setPage(cur + 1)} label="Trang sau"><img src={iconPageNext} alt="" width={4.933} height={8} /></PageBtn>
            </nav>
          )}
        </div>
      </section>

      <div className="flex items-start gap-3 rounded-lg bg-white p-4 shadow-law-panel ring-1 ring-law-border/40">
        <img src={iconProvenance} alt="" width={12} height={15} className="mt-0.5 h-[15px] w-3 shrink-0" />
        <div className="flex flex-col gap-1 text-xs leading-[19px] text-law-muted">
          <span className="font-semibold text-law-ink">Cơ chế phân loại tự động</span>
          Câu hỏi có điểm tin cậy sau xếp hạng lại &lt; {THRESHOLD.toLocaleString('vi-VN')} bị từ chối và được đưa vào danh sách này; câu Gemini không phản hồi và câu trả lời bị người dùng bấm Dislike (kèm ý kiến nếu có) cũng được đưa vào. Sau khi bổ sung văn bản, hãy hỏi lại trên chat để kiểm tra rồi đánh dấu đã xử lý.
        </div>
      </div>

      {toast && (
        <div className="fixed bottom-6 right-6 z-[60] flex max-w-[420px] items-start gap-3 rounded-lg bg-law-ink px-4 py-3 text-sm text-white shadow-law-card motion-safe:animate-[drawer-in_200ms_ease-out]" role="status">
          <span className="flex-1 leading-5">{toast}</span>
          <button type="button" onClick={() => setToast('')} className="text-white/70 hover:text-white" aria-label="Đóng thông báo">✕</button>
        </div>
      )}
    </div>
  );
}

const Card: React.FC<{ label: string; value: React.ReactNode; unit: string; note: string; warn?: boolean }> = ({ label, value, unit, note, warn }) => (
  <div className={`flex flex-col gap-1.5 rounded-lg p-5 shadow-law-panel ring-1 ${warn ? 'bg-[rgba(255,222,166,0.25)] ring-law-amber-border/30' : 'bg-white ring-law-border/40'}`}>
    <span className="text-[10px] font-semibold uppercase tracking-[0.5px] text-law-muted">{label}</span>
    <p className="flex items-baseline gap-1.5">
      <span className={`font-serif text-2xl font-bold tabular-nums ${warn ? 'text-law-amber' : 'text-law-navy'}`}>{value}</span>
      <span className="text-[10px] font-semibold text-law-muted">{unit}</span>
    </p>
    <span className="text-[10px] font-semibold text-law-muted">{note}</span>
  </div>
);

const PageBtn: React.FC<{ active?: boolean; disabled?: boolean; onClick: () => void; label: string; children: React.ReactNode }> = ({ active, disabled, onClick, label, children }) => (
  <button
    type="button"
    onClick={onClick}
    disabled={disabled}
    aria-label={label}
    aria-current={active ? 'page' : undefined}
    className={`flex size-7 items-center justify-center rounded text-xs ${active ? 'bg-law-navy text-white' : 'bg-law-bg text-law-ink hover:bg-law-hover'} disabled:opacity-40`}
  >
    {children}
  </button>
);
