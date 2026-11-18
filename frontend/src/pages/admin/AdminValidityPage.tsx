import React, { useCallback, useEffect, useMemo, useRef, useState } from 'react';
import { useNavigate } from 'react-router-dom';
import {
  AdminAuthError,
  DOCUMENT_STATUSES,
  type AdminDocument,
  fetchAdminDocuments,
  updateDocumentValidity,
} from '../../services/adminApi';
import { fold } from '../../utils/procedures';
import iconSearchSm from '../../assets/figma/icon-search-sm.svg';
import iconDownload from '../../assets/figma/icon-download.svg';
import iconPagePrev from '../../assets/figma/icon-page-prev.svg';
import iconPageNext from '../../assets/figma/icon-page-next.svg';
import iconProvenance from '../../assets/figma/icon-provenance.svg';
import iconClose from '../../assets/figma/icon-close.svg';
import iconExternalSm from '../../assets/figma/icon-external-sm.svg';

// Rà soát & cập nhật hiệu lực (Figma 58:3052): API 22 danh sách, API 16 cập nhật trạng thái / ngày rà soát / văn bản thay thế
const PAGE_SIZE = 10;
const REVIEW_DAYS = 90; // BR-05
const DOMAINS = ['Đất đai', 'Lao động', 'Hộ tịch', 'Khác'];
const STATUS_STYLE: Record<string, { chip: string; dot: string; note: string }> = {
  active: { chip: 'bg-law-chip text-law-navy', dot: 'bg-[#325f9c]', note: 'Áp dụng toàn văn' },
  partially_expired: { chip: 'bg-[rgba(255,222,166,0.5)] text-[#5d4200]', dot: 'bg-[#b45309]', note: 'Một số điều hết hiệu lực' },
  expired: { chip: 'bg-[#dfe9f7] text-law-muted', dot: 'bg-red-700', note: 'Không dùng làm căn cứ' },
};

const todayIso = () => {
  const d = new Date();
  return `${d.getFullYear()}-${String(d.getMonth() + 1).padStart(2, '0')}-${String(d.getDate()).padStart(2, '0')}`;
};
const daysSince = (iso: string | null) => (iso ? Math.floor((Date.parse(todayIso()) - Date.parse(iso)) / 86_400_000) : null);
const ago = (n: number | null) => (n == null ? 'Chưa rà soát' : n <= 0 ? 'Hôm nay' : n === 1 ? 'Hôm qua' : `${n} ngày trước`);
const ddmmyyyy = (iso: string | null) => (iso ? iso.split('-').reverse().join('/') : '—');

export function AdminValidityPage() {
  const navigate = useNavigate();
  const [docs, setDocs] = useState<AdminDocument[] | null>(null);
  const [error, setError] = useState('');
  const [q, setQ] = useState('');
  const [status, setStatus] = useState('');
  const [timeline, setTimeline] = useState<'' | 'overdue' | 'recent'>('');
  const [domain, setDomain] = useState('');
  const [page, setPage] = useState(1);
  const [editing, setEditing] = useState<AdminDocument | null>(null);
  const [busyId, setBusyId] = useState<number | null>(null);
  const [toast, setToast] = useState('');
  const tableRef = useRef<HTMLElement>(null);

  const toLogin = useCallback(
    () => navigate('/quan-tri/dang-nhap', { replace: true, state: { from: '/quan-tri/hieu-luc', expired: true } }),
    [navigate],
  );
  const load = useCallback(() => {
    fetchAdminDocuments()
      .then((d) => {
        setDocs(d.documents);
        setError('');
      })
      .catch((e) => (e instanceof AdminAuthError ? toLogin() : setError(e.message || 'Không tải được danh sách văn bản.')));
  }, [toLogin]);
  useEffect(() => {
    load();
  }, [load]);
  useEffect(() => {
    if (!toast) return;
    const t = window.setTimeout(() => setToast(''), 8000);
    return () => window.clearTimeout(t);
  }, [toast]);

  const all = useMemo(() => docs || [], [docs]);
  const isOverdue = (d: AdminDocument) => {
    const n = daysSince(d.last_checked_iso);
    return n == null || n > REVIEW_DAYS;
  };
  const filtered = useMemo(() => {
    const words = fold(q).split(/\s+/).filter(Boolean);
    return all
      .filter((d) => {
        if (status && d.status !== status) return false;
        if (domain && d.domain !== domain) return false;
        if (timeline === 'overdue' && !isOverdue(d)) return false;
        if (timeline === 'recent' && isOverdue(d)) return false;
        if (!words.length) return true;
        const hay = fold(`${d.title} ${d.document_number} ${d.document_type}`);
        return words.every((w) => hay.includes(w));
      })
      // Văn bản rà soát lâu nhất lên đầu
      .sort((a, b) => (daysSince(b.last_checked_iso) ?? 1e9) - (daysSince(a.last_checked_iso) ?? 1e9));
  }, [all, q, status, domain, timeline]);
  const pages = Math.max(1, Math.ceil(filtered.length / PAGE_SIZE));
  const cur = Math.min(page, pages);
  const shown = filtered.slice((cur - 1) * PAGE_SIZE, cur * PAGE_SIZE);

  const count = (s: string) => all.filter((d) => d.status === s).length;
  const overdueCount = all.filter(isOverdue).length;
  const totalChunks = all.reduce((s, d) => s + d.chunk_count, 0);
  const pct = (n: number) => (all.length ? `${((n / all.length) * 100).toLocaleString('vi-VN', { maximumFractionDigits: 1 })}%` : '—');

  const markReviewed = async (d: AdminDocument) => {
    setBusyId(d.id);
    try {
      await updateDocumentValidity(d.id, {});
      setToast(`Đã ghi nhận rà soát ${d.document_number} hôm nay (trạng thái giữ nguyên: ${d.status_display}).`);
      load();
    } catch (e) {
      if (e instanceof AdminAuthError) toLogin();
      else setToast((e as Error).message || 'Không cập nhật được.');
    } finally {
      setBusyId(null);
    }
  };

  const exportCsv = () => {
    const rows = [
      ['Số hiệu', 'Tên văn bản', 'Loại', 'Lĩnh vực', 'Trạng thái hiệu lực', 'Văn bản thay thế', 'Rà soát gần nhất', 'Số ngày', 'Cần rà soát'],
      ...filtered.map((d) => {
        const n = daysSince(d.last_checked_iso);
        return [d.document_number, d.title, d.document_type, d.domain, d.status_display, d.replaced_by_number || '', ddmmyyyy(d.last_checked_iso), n ?? '', isOverdue(d) ? 'Có' : 'Không'];
      }),
    ];
    const csv = rows.map((r) => r.map((c) => `"${String(c).replace(/"/g, '""')}"`).join(',')).join('\r\n');
    const url = URL.createObjectURL(new Blob(['﻿', csv], { type: 'text/csv;charset=utf-8' }));
    const a = document.createElement('a');
    a.href = url;
    a.download = `lawbot-ra-soat-hieu-luc-${todayIso()}.csv`;
    a.click();
    URL.revokeObjectURL(url);
  };

  const showOverdue = () => {
    setTimeline('overdue');
    setPage(1);
    tableRef.current?.scrollIntoView({ behavior: 'smooth', block: 'start' });
  };

  const selectCls = 'rounded bg-white ring-1 ring-law-border/50 px-3 py-2 text-xs font-medium text-law-ink focus:outline-none focus:ring-1 focus:ring-law-blue/40';

  return (
    <div className="flex flex-col gap-6 px-4 py-6 sm:px-10">
      <div className="flex flex-wrap items-end justify-between gap-4 border-b border-law-chip pb-6">
        <div className="flex max-w-[768px] flex-col gap-2">
          <span className="flex w-fit items-center gap-2 rounded bg-[#dfe9f7] px-2 py-1 text-[10px] font-semibold uppercase leading-[14px] tracking-[0.5px] text-law-muted">
            Công cụ rà soát hiệu lực
            <span className="text-law-border">·</span>
            <span className="flex items-center gap-1 normal-case">
              <span className="size-1.5 rounded-full bg-law-navy" aria-hidden="true" />
              Rà soát thủ công (BR-05)
            </span>
          </span>
          <h1 className="font-serif text-[28px] font-semibold leading-10 text-law-ink sm:text-[32px] sm:leading-[44px]">Rà soát &amp; Cập nhật hiệu lực pháp lý</h1>
          <p className="text-sm leading-[22px] text-law-muted">
            Kiểm tra định kỳ hiệu lực của {docs ? all.length : '…'} văn bản trong kho, cập nhật trạng thái (Còn hiệu lực / Hết hiệu lực một phần / Hết hiệu lực) và văn bản thay thế. Văn bản hết hiệu lực không được dùng làm căn cứ khi trả lời.
          </p>
        </div>
        <button type="button" onClick={exportCsv} disabled={!docs} className="flex items-center gap-2 rounded bg-law-blue px-3.5 py-2 text-xs font-medium text-white hover:bg-law-navy disabled:opacity-50">
          <img src={iconDownload} alt="" width={12} height={12} />
          Xuất danh sách (CSV)
        </button>
      </div>

      {error && <p className="rounded bg-red-50 px-4 py-3 text-sm text-red-800" role="alert">{error}</p>}

      {/* Chỉ số */}
      <section className="grid grid-cols-1 gap-3 sm:grid-cols-2 xl:grid-cols-4" aria-label="Tổng quan hiệu lực">
        <Card label="Tổng văn bản theo dõi" value={docs ? all.length : '…'} unit="văn bản" note={docs ? `${totalChunks.toLocaleString('vi-VN')} đoạn đã nhúng` : ''} />
        <Card label="Còn hiệu lực" value={docs ? count('active') : '…'} unit={pct(count('active'))} note="Đang áp dụng chính thức" dot="bg-[#325f9c]" />
        <div className="flex flex-col gap-2 rounded-lg bg-white p-5 shadow-law-panel ring-1 ring-law-border/40">
          <span className="text-xs font-medium text-law-muted">Hết HL một phần / Hết HL</span>
          <div className="flex items-center gap-4">
            <span className="flex items-baseline gap-1.5">
              <span className="text-lg font-bold text-law-ink tabular-nums">{docs ? count('partially_expired') : '…'}</span>
              <span className="text-[10px] font-semibold text-law-muted">một phần</span>
            </span>
            <span className="h-6 w-px bg-law-hover" aria-hidden="true" />
            <span className="flex items-baseline gap-1.5">
              <span className="text-lg font-bold text-law-ink tabular-nums">{docs ? count('expired') : '…'}</span>
              <span className="text-[10px] font-semibold text-law-muted">hết hiệu lực</span>
            </span>
          </div>
          <span className="text-[10px] font-semibold text-law-muted">Gắn nhãn cảnh báo khi trích dẫn</span>
        </div>
        <div className={`flex flex-col gap-2 rounded-lg p-5 ${overdueCount ? 'bg-[rgba(255,222,166,0.3)]' : 'bg-law-surface'}`}>
          <span className={`text-sm font-semibold ${overdueCount ? 'text-[#715000]' : 'text-law-navy'}`}>
            {docs ? (overdueCount ? `${overdueCount} văn bản cần rà soát` : 'Không có văn bản quá hạn rà soát') : '…'}
          </span>
          <span className="text-xs leading-[18px] text-law-muted">Quá {REVIEW_DAYS} ngày kể từ lần rà soát gần nhất</span>
          <span className="mt-auto flex items-center justify-between border-t border-law-amber-border/20 pt-2">
            <span className="text-[10px] font-semibold text-law-muted">Chu kỳ khuyến nghị: 60 – 90 ngày/lần</span>
            {!!overdueCount && (
              <button type="button" onClick={showOverdue} className="text-[10px] font-semibold text-law-amber hover:underline">
                Lọc danh sách
              </button>
            )}
          </span>
        </div>
      </section>

      {/* Bộ lọc */}
      <section className="flex flex-wrap items-center gap-3" aria-label="Lọc văn bản">
        <label className="relative flex min-w-[220px] flex-1 items-center">
          <img src={iconSearchSm} alt="" width={13.5} height={13.5} className="pointer-events-none absolute left-3" />
          <span className="sr-only">Tìm văn bản</span>
          <input
            value={q}
            onChange={(e) => {
              setQ(e.target.value);
              setPage(1);
            }}
            placeholder="Tìm theo tên văn bản, số hiệu..."
            className="w-full rounded bg-white py-2 pl-9 pr-3 text-xs ring-1 ring-law-border/50 text-law-ink placeholder:text-law-muted focus:outline-none focus:ring-1 focus:ring-law-blue/40"
          />
        </label>
        <select value={status} onChange={(e) => { setStatus(e.target.value); setPage(1); }} aria-label="Trạng thái hiệu lực" className={selectCls}>
          <option value="">Tất cả trạng thái hiệu lực</option>
          {DOCUMENT_STATUSES.map((s) => (
            <option key={s.value} value={s.value}>{s.label}</option>
          ))}
        </select>
        <select value={timeline} onChange={(e) => { setTimeline(e.target.value as '' | 'overdue' | 'recent'); setPage(1); }} aria-label="Thời điểm rà soát" className={selectCls}>
          <option value="">Mọi thời điểm rà soát</option>
          <option value="overdue">Cần rà soát (&gt;{REVIEW_DAYS} ngày)</option>
          <option value="recent">Đã rà soát trong {REVIEW_DAYS} ngày</option>
        </select>
        <select value={domain} onChange={(e) => { setDomain(e.target.value); setPage(1); }} aria-label="Lĩnh vực" className={selectCls}>
          <option value="">Tất cả lĩnh vực</option>
          {DOMAINS.map((d) => (
            <option key={d}>{d}</option>
          ))}
        </select>
      </section>

      {/* Bảng */}
      <section ref={tableRef} className="overflow-hidden rounded-lg bg-white shadow-law-panel ring-1 ring-law-border/40">
        <div className="overflow-x-auto">
          <table className="w-full min-w-[900px] table-fixed border-collapse text-left">
            <colgroup>
              <col />
              <col className="w-[110px]" />
              <col className="w-[200px]" />
              <col className="w-[130px]" />
              <col className="w-[180px]" />
            </colgroup>
            <thead className="bg-law-surface">
              <tr className="text-[10px] font-semibold uppercase tracking-[0.5px] text-law-muted">
                <th className="px-6 py-3 font-semibold">Tên văn bản &amp; số hiệu</th>
                <th className="px-4 py-3 font-semibold">Lĩnh vực</th>
                <th className="px-4 py-3 font-semibold">Trạng thái hiệu lực</th>
                <th className="px-4 py-3 font-semibold">Rà soát gần nhất</th>
                <th className="px-4 py-3 font-semibold">Cảnh báo &amp; thao tác</th>
              </tr>
            </thead>
            <tbody>
              {shown.map((d) => {
                const n = daysSince(d.last_checked_iso);
                const overdue = isOverdue(d);
                const st = STATUS_STYLE[d.status] || STATUS_STYLE.active;
                return (
                  <tr key={d.id} className="h-[144px] border-t border-law-chip align-top hover:bg-law-bg/60">
                    <td className="px-6 py-4">
                      <div className="flex flex-col gap-1">
                        <span className="w-fit rounded-sm bg-[#d5e3ff] px-1.5 py-0.5 text-[10px] font-semibold text-[#001b3c]">{d.document_type}</span>
                        <span className="line-clamp-2 min-h-12 font-serif text-base font-semibold leading-6 text-law-ink" title={d.title}>{d.title}</span>
                        <span className="flex min-w-0 items-center gap-1.5 whitespace-nowrap text-xs text-law-muted">
                          <span className="shrink-0 font-medium text-law-navy">{d.document_number}</span>
                          <span>·</span>
                          <span className="truncate">{d.issued_date ? `Ban hành: ${d.issued_date}` : d.effective_date ? `Hiệu lực từ: ${d.effective_date}` : 'Chưa có ngày'}</span>
                          {d.source_url && (
                            <a href={d.source_url} target="_blank" rel="noreferrer" className="ml-0.5" title="Đối chiếu trên vbpl.vn" aria-label={`Đối chiếu ${d.document_number} trên vbpl.vn`}>
                              <img src={iconExternalSm} alt="" width={10.5} height={10.5} />
                            </a>
                          )}
                        </span>
                      </div>
                    </td>
                    <td className="px-4 py-4">
                      <span className="rounded-sm bg-law-chip px-2 py-1 text-xs font-medium text-law-ink">{d.domain}</span>
                    </td>
                    <td className="px-4 py-4">
                      <span className="flex flex-col gap-1">
                        <span className={`flex w-fit items-center gap-1.5 rounded px-2 py-1 text-[10px] font-semibold ${st.chip}`}>
                          <span className={`size-1.5 rounded-full ${st.dot}`} aria-hidden="true" />
                          {d.status_display}
                        </span>
                        <span className="text-[10px] font-semibold text-law-muted">
                          {d.replaced_by_number ? `Thay thế bởi ${d.replaced_by_number}` : st.note}
                        </span>
                      </span>
                    </td>
                    <td className="px-4 py-4">
                      <span className="flex flex-col">
                        <span className="text-xs font-medium text-law-ink">{ddmmyyyy(d.last_checked_iso)}</span>
                        <span className={`text-[10px] font-medium ${overdue ? 'text-law-amber' : 'text-law-muted'}`}>{ago(n)}</span>
                      </span>
                    </td>
                    <td className="px-4 py-4">
                      <span className="flex flex-col items-start gap-1.5">
                        {overdue ? (
                          <span className="rounded bg-[rgba(255,222,166,0.5)] px-2 py-0.5 text-[10px] font-semibold text-law-amber">Quá {REVIEW_DAYS} ngày chưa rà soát</span>
                        ) : (
                          <span className="rounded bg-[#dfe9f7] px-2 py-0.5 text-[10px] font-medium text-law-navy">Đã rà soát</span>
                        )}
                        <span className="flex flex-col items-start gap-0.5">
                          <button
                            type="button"
                            onClick={() => markReviewed(d)}
                            disabled={busyId === d.id}
                            className="rounded bg-law-chip px-2 py-1 text-[10px] font-medium text-law-navy hover:bg-law-hover disabled:opacity-50"
                            title="Đã đối chiếu, trạng thái không đổi"
                          >
                            {busyId === d.id ? 'Đang lưu…' : 'Đánh dấu đã rà soát'}
                          </button>
                          <button type="button" onClick={() => setEditing(d)} className="rounded px-2 py-1 text-[10px] font-semibold text-law-navy hover:bg-law-hover">
                            Cập nhật
                          </button>
                        </span>
                      </span>
                    </td>
                  </tr>
                );
              })}
              {pages > 1 &&
                Array.from({ length: PAGE_SIZE - shown.length }, (_, i) => (
                  <tr key={`pad-${i}`} className="h-[144px]" aria-hidden="true">
                    <td colSpan={5} />
                  </tr>
                ))}
            </tbody>
          </table>
        </div>
        {docs && !filtered.length && <p className="px-6 py-8 text-center text-sm text-law-muted">Không có văn bản nào khớp bộ lọc.</p>}
        {!docs && !error && <p className="px-6 py-8 text-center text-sm text-law-muted" role="status">Đang tải danh sách…</p>}
        <div className="flex flex-wrap items-center justify-between gap-3 bg-law-surface px-6 py-3 text-xs text-law-muted">
          <span>
            Hiển thị {filtered.length ? `${(cur - 1) * PAGE_SIZE + 1} - ${Math.min(cur * PAGE_SIZE, filtered.length)}` : '0'} của {filtered.length} văn bản · Trang {cur} / {pages}
          </span>
          {pages > 1 && (
            <nav className="flex items-center gap-1" aria-label="Phân trang">
              <PageBtn disabled={cur === 1} onClick={() => setPage(cur - 1)} label="Trang trước"><img src={iconPagePrev} alt="" width={4.933} height={8} /></PageBtn>
              {Array.from({ length: pages }, (_, i) => i + 1).map((n) => (
                <PageBtn key={n} active={n === cur} onClick={() => setPage(n)} label={`Trang ${n}`}>{n}</PageBtn>
              ))}
              <PageBtn disabled={cur === pages} onClick={() => setPage(cur + 1)} label="Trang sau"><img src={iconPageNext} alt="" width={4.933} height={8} /></PageBtn>
            </nav>
          )}
        </div>
      </section>

      <p className="flex items-start gap-2 rounded-lg bg-law-chip p-4 text-xs font-medium leading-[19px] text-law-ink">
        <img src={iconProvenance} alt="" width={12} height={15} className="mt-0.5 h-[15px] w-3 shrink-0" />
        Quy chuẩn rà soát: quản trị viên đối chiếu thủ công với vbpl.vn và Công báo điện tử khi cập nhật. Cảnh báo quá {REVIEW_DAYS} ngày theo BR-05.
      </p>

      {editing && (
        <ValidityModal
          doc={editing}
          docs={all}
          onClose={() => setEditing(null)}
          onAuthError={toLogin}
          onDone={(msg) => {
            setEditing(null);
            setToast(msg);
            load();
          }}
        />
      )}

      {toast && (
        <div className="fixed bottom-6 right-6 z-[60] flex max-w-[420px] items-start gap-3 rounded-lg bg-law-ink px-4 py-3 text-sm text-white shadow-law-card motion-safe:animate-[drawer-in_200ms_ease-out]" role="status">
          <span className="flex-1 leading-5">{toast}</span>
          <button type="button" onClick={() => setToast('')} className="text-white/70 hover:text-white" aria-label="Đóng thông báo">✕</button>
        </div>
      )}
    </div>
  );
}

/* ---------- Hộp thoại cập nhật hiệu lực (API 16) ---------- */
const ValidityModal: React.FC<{
  doc: AdminDocument;
  docs: AdminDocument[];
  onClose: () => void;
  onDone: (msg: string) => void;
  onAuthError: () => void;
}> = ({ doc, docs, onClose, onDone, onAuthError }) => {
  const [status, setStatus] = useState(doc.status);
  const [replacedBy, setReplacedBy] = useState<string>(doc.replaced_by_id ? String(doc.replaced_by_id) : '');
  const [checked, setChecked] = useState(todayIso());
  const [busy, setBusy] = useState(false);
  const [error, setError] = useState('');

  useEffect(() => {
    const onKey = (e: KeyboardEvent) => e.key === 'Escape' && !busy && onClose();
    window.addEventListener('keydown', onKey);
    return () => window.removeEventListener('keydown', onKey);
  }, [busy, onClose]);

  const others = docs.filter((d) => d.id !== doc.id).sort((a, b) => a.document_number.localeCompare(b.document_number));
  const submit = async (e: React.FormEvent) => {
    e.preventDefault();
    setBusy(true);
    setError('');
    try {
      const res = await updateDocumentValidity(doc.id, {
        status,
        replaced_by_id: replacedBy ? Number(replacedBy) : null,
        last_checked_at: checked,
      });
      onDone(`Đã cập nhật ${doc.document_number}: ${res.status_display}, rà soát ngày ${res.last_checked_at.split(' ')[0]}.`);
    } catch (err) {
      if (err instanceof AdminAuthError) {
        onAuthError();
        return;
      }
      setError((err as Error).message || 'Không cập nhật được.');
      setBusy(false);
    }
  };

  const field = 'w-full rounded border border-law-border bg-law-bg px-3 py-2 text-xs text-law-ink focus:border-law-blue focus:outline-none';
  return (
    <div className="fixed inset-0 z-50 flex items-center justify-center bg-law-ink/40 p-4" role="presentation" onMouseDown={(e) => e.target === e.currentTarget && !busy && onClose()}>
      <form onSubmit={submit} role="dialog" aria-modal="true" aria-labelledby="val-title" className="flex w-full max-w-[520px] flex-col gap-4 rounded-lg bg-white p-6 shadow-[0_25px_50px_-12px_rgba(0,0,0,0.25)]">
        <div className="flex items-start justify-between gap-3 border-b border-law-border/40 pb-3">
          <div>
            <h2 id="val-title" className="font-serif text-lg font-semibold text-law-ink">Cập nhật hiệu lực</h2>
            <p className="text-xs text-law-muted">{doc.document_number} · {doc.title}</p>
          </div>
          <button type="button" onClick={onClose} disabled={busy} className="rounded p-1.5 hover:bg-law-hover" aria-label="Đóng (Esc)">
            <img src={iconClose} alt="" width={11.667} height={11.667} />
          </button>
        </div>
        <fieldset className="flex flex-col gap-2">
          <legend className="pb-1 text-xs font-semibold text-law-ink">Trạng thái hiệu lực</legend>
          {DOCUMENT_STATUSES.map((s) => (
            <label key={s.value} className="flex cursor-pointer items-center gap-2 text-sm text-law-ink">
              <input type="radio" name="status" value={s.value} checked={status === s.value} onChange={() => setStatus(s.value)} className="accent-law-navy" />
              {s.label}
              <span className="text-[11px] text-law-subtle">· {STATUS_STYLE[s.value].note}</span>
            </label>
          ))}
        </fieldset>
        <label className="flex flex-col gap-1.5">
          <span className="text-xs font-semibold text-law-ink">Văn bản sửa đổi / thay thế</span>
          <select value={replacedBy} onChange={(e) => setReplacedBy(e.target.value)} className={field}>
            <option value="">Không có</option>
            {others.map((d) => (
              <option key={d.id} value={d.id}>{d.document_number} · {d.title.slice(0, 70)}</option>
            ))}
          </select>
        </label>
        <label className="flex flex-col gap-1.5">
          <span className="text-xs font-semibold text-law-ink">Ngày rà soát</span>
          <input type="date" value={checked} max={todayIso()} onChange={(e) => setChecked(e.target.value)} required className={field} />
        </label>
        {status === 'expired' && (
          <p className="rounded bg-law-amber-bg px-3 py-2 text-xs text-law-amber-text">
            Văn bản hết hiệu lực sẽ bị loại khỏi kết quả tra cứu: chatbot không dùng các đoạn của văn bản này làm căn cứ.
          </p>
        )}
        {error && <p className="rounded bg-red-50 px-3 py-2 text-xs text-red-800" role="alert">{error}</p>}
        <div className="flex justify-end gap-2 border-t border-law-border/40 pt-4">
          <button type="button" onClick={onClose} disabled={busy} className="rounded border border-[#e2e8f0] px-4 py-2 text-xs font-medium text-law-muted hover:bg-law-hover">Hủy</button>
          <button type="submit" disabled={busy || !checked} className="rounded bg-law-navy px-4 py-2 text-xs font-semibold text-white hover:bg-law-navy-hover disabled:opacity-50">
            {busy ? 'Đang lưu…' : 'Lưu cập nhật'}
          </button>
        </div>
      </form>
    </div>
  );
};

const Card: React.FC<{ label: string; value: React.ReactNode; unit: string; note: string; dot?: string }> = ({ label, value, unit, note, dot }) => (
  <div className="flex flex-col gap-2 rounded-lg bg-white p-5 shadow-law-panel ring-1 ring-law-border/40">
    <span className="flex items-center justify-between text-xs font-medium text-law-muted">
      {label}
      {dot && <span className={`size-2 rounded-full ${dot}`} aria-hidden="true" />}
    </span>
    <p className="flex items-baseline gap-1.5">
      <span className="font-serif text-2xl font-bold text-law-navy tabular-nums">{value}</span>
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
