import React, { useCallback, useEffect, useMemo, useState } from 'react';
import { useNavigate } from 'react-router-dom';
import { fetchProcedures } from '../../services/api';
import { PROCEDURE_CATEGORIES } from '../../services/adminApi';
import { parseServerDate } from '../../utils/formatters';
import { type ProcedureListItem, displayName, fold, levelTags, searchPhraseFirst, shortDuration } from '../../utils/procedures';
import { ProcedureEditor } from './ProcedureEditor';
import iconSearchSm from '../../assets/figma/icon-search-sm.svg';
import iconDownload from '../../assets/figma/icon-download.svg';
import iconPagePrev from '../../assets/figma/icon-page-prev.svg';
import iconPageNext from '../../assets/figma/icon-page-next.svg';

// Quản lý thủ tục hành chính (Figma 167:4518): bảng bên trái, khung sửa bên phải (73:5268).
// Danh sách lấy từ API 11 (công khai); thêm / sửa qua API 18 / 19.
const PAGE_SIZE = 10;
const REVIEW_DAYS = 90;

// Lệ phí rút gọn cho bảng
const feeLabel = (fee: string) => {
  const f = (fee || '').trim();
  if (!f) return 'Chưa cập nhật';
  if (/miễn (lệ )?phí|không (thu|mất) (phí|lệ phí)/i.test(f.slice(0, 120))) return 'Miễn lệ phí';
  const money = f.match(/(\d{1,3}(?:[.,]\d{3})+|\d+)\s*(đồng|VNĐ)/i);
  if (money) return `${money[1]} ${money[2]}`;
  return /theo (quy định|luật)/i.test(f.slice(0, 80)) ? 'Theo quy định' : f.length > 24 ? `${f.slice(0, 22)}…` : f;
};

export function AdminProceduresPage() {
  const navigate = useNavigate();
  const [items, setItems] = useState<ProcedureListItem[] | null>(null);
  const [error, setError] = useState('');
  const [q, setQ] = useState('');
  const [cat, setCat] = useState('');
  const [level, setLevel] = useState('');
  const [page, setPage] = useState(1);
  const [editing, setEditing] = useState<{ id: number | null } | null>(null);
  const [dirty, setDirty] = useState(false);
  // Phóng to khung sửa phủ gần hết màn hình
  const [expanded, setExpanded] = useState(false);
  const [toast, setToast] = useState('');

  const load = useCallback(() => {
    fetchProcedures({ pageSize: 100 })
      .then((d) => {
        setItems(d.procedures as ProcedureListItem[]);
        setError('');
      })
      .catch(() => setError('Không tải được danh sách thủ tục.'));
  }, []);
  useEffect(() => {
    load();
  }, [load]);
  useEffect(() => {
    if (!toast) return;
    const t = window.setTimeout(() => setToast(''), 8000);
    return () => window.clearTimeout(t);
  }, [toast]);

  const toLogin = useCallback(
    () => navigate('/quan-tri/dang-nhap', { replace: true, state: { from: '/quan-tri/thu-tuc', expired: true } }),
    [navigate],
  );

  // Đổi thủ tục / đóng khung khi còn thay đổi chưa lưu thì hỏi lại
  const open = (id: number | null) => {
    if (dirty && !window.confirm('Thủ tục đang sửa còn thay đổi chưa lưu. Bỏ các thay đổi đó?')) return;
    setDirty(false);
    setEditing({ id });
  };
  const close = () => {
    if (dirty && !window.confirm('Bỏ các thay đổi chưa lưu?')) return;
    setDirty(false);
    setEditing(null);
  };

  const all = useMemo(() => items || [], [items]);
  const filtered = useMemo(() => {
    const base = all.filter((p) => (!cat || p.category === cat) && (!level || fold(p.level).includes(fold(level))));
    return searchPhraseFirst(base, q, (p) => `${p.name} ${p.procedure_code} ${p.submission_place}`);
  }, [all, q, cat, level]);
  const pages = Math.max(1, Math.ceil(filtered.length / PAGE_SIZE));
  const cur = Math.min(page, pages);
  const shown = filtered.slice((cur - 1) * PAGE_SIZE, cur * PAGE_SIZE);

  const levelCount = (s: string) => all.filter((p) => fold(p.level).includes(fold(s))).length;
  const withSteps = all.filter((p) => p.steps_count > 0).length;
  // Mốc "hôm nay" lấy một lần khi mở trang (không gọi Date.now trong lúc render)
  const [now] = useState(() => Date.now());
  const stale = useMemo(
    () =>
      all.filter((p) => {
        const d = parseServerDate(p.updated_at);
        return d && (now - d.getTime()) / 86_400_000 > REVIEW_DAYS;
      }).length,
    [all, now],
  );
  const localCount = all.filter((p) => p.is_local).length;

  const exportCsv = () => {
    const rows = [
      ['Mã TTHC', 'Tên thủ tục', 'Lĩnh vực', 'Cấp thực hiện', 'Lệ phí', 'Thời hạn', 'Bản địa phương', 'Cập nhật'],
      ...filtered.map((p) => [p.procedure_code, p.name, p.category, p.level, feeLabel(p.fee), shortDuration(p.processing_time), p.is_local ? p.issuing_authority : '', p.updated_at]),
    ];
    const csv = rows.map((r) => r.map((c) => `"${String(c).replace(/"/g, '""')}"`).join(',')).join('\r\n');
    const url = URL.createObjectURL(new Blob(['﻿', csv], { type: 'text/csv;charset=utf-8' }));
    const a = document.createElement('a');
    a.href = url;
    a.download = 'lawbot-thu-tuc.csv';
    a.click();
    URL.revokeObjectURL(url);
  };

  const selectCls = 'rounded bg-white px-3 py-2 text-xs font-medium text-law-ink ring-1 ring-law-border/50 focus:outline-none focus:ring-law-blue/50';

  return (
    <div className="flex flex-col gap-6 px-4 py-6 sm:px-10">
      <div className="flex flex-wrap items-end justify-between gap-4">
        <div className="flex max-w-[768px] flex-col gap-1">
          <span className="text-[10px] font-semibold uppercase leading-[14px] tracking-[0.5px] text-law-navy">Cổng quản trị tri thức hành chính</span>
          <h1 className="font-serif text-[28px] font-semibold leading-10 text-law-navy sm:text-[32px] sm:leading-[44px]">Quản lý thủ tục hành chính</h1>
          <p className="text-sm leading-[22px] text-law-muted">Cập nhật quy trình, thành phần hồ sơ, lệ phí và thời hạn theo dữ liệu thu thập từ dichvucong.gov.vn.</p>
        </div>
        <div className="flex gap-2">
          <button type="button" onClick={exportCsv} disabled={!items} className="flex items-center gap-2 rounded bg-law-blue px-3.5 py-2 text-xs font-medium text-white hover:bg-law-navy disabled:opacity-50">
            <img src={iconDownload} alt="" width={12} height={12} />
            Xuất dữ liệu (CSV)
          </button>
          <button type="button" onClick={() => open(null)} className="rounded bg-law-navy px-3.5 py-2 text-xs font-medium text-white hover:bg-law-navy-hover">
            + Thêm thủ tục
          </button>
        </div>
      </div>

      {error && <p className="rounded bg-red-50 px-4 py-3 text-sm text-red-800" role="alert">{error}</p>}

      <section className="grid grid-cols-1 gap-3 sm:grid-cols-3" aria-label="Tổng quan thủ tục">
        <Kpi label="Tổng số thủ tục" value={items ? all.length : '…'} note={items ? `Cấp xã (${levelCount('xã')}) · Cấp tỉnh (${levelCount('tỉnh')}) · ${localCount} bản địa phương` : ''} />
        <Kpi label="Đã số hóa quy trình" value={items ? withSteps : '…'} unit={items && all.length ? `${Math.round((withSteps / all.length) * 100)}%` : ''} note="Có các bước thực hiện" />
        <Kpi label="Chờ rà soát cập nhật" value={items ? stale : '…'} note={`Quá ${REVIEW_DAYS} ngày chưa cập nhật`} warn={stale > 0} />
      </section>

      <section className="flex flex-wrap items-center gap-3" aria-label="Lọc thủ tục">
        <label className="relative flex min-w-[220px] flex-1 items-center">
          <img src={iconSearchSm} alt="" width={13.5} height={13.5} className="pointer-events-none absolute left-3" />
          <span className="sr-only">Tìm thủ tục</span>
          <input
            value={q}
            onChange={(e) => {
              setQ(e.target.value);
              setPage(1);
            }}
            placeholder="Tìm tên thủ tục, mã TTHC hoặc cơ quan tiếp nhận..."
            className="w-full rounded bg-white py-2 pl-9 pr-3 text-xs text-law-ink ring-1 ring-law-border/50 placeholder:text-law-muted focus:outline-none focus:ring-law-blue/50"
          />
        </label>
        <select value={cat} onChange={(e) => { setCat(e.target.value); setPage(1); }} aria-label="Lĩnh vực" className={selectCls}>
          <option value="">Tất cả lĩnh vực</option>
          {PROCEDURE_CATEGORIES.map((c) => <option key={c}>{c}</option>)}
        </select>
        <select value={level} onChange={(e) => { setLevel(e.target.value); setPage(1); }} aria-label="Cấp thực hiện" className={selectCls}>
          <option value="">Tất cả cấp thực hiện</option>
          <option value="xã">Cấp xã</option>
          <option value="tỉnh">Cấp tỉnh</option>
        </select>
      </section>

      <div className={`grid grid-cols-1 gap-6 ${editing ? 'xl:grid-cols-[minmax(0,62fr)_minmax(360px,38fr)]' : ''}`}>
        <section className="overflow-hidden rounded-lg bg-white shadow-law-panel ring-1 ring-law-border/40">
          <div className="overflow-x-auto">
            <table className="w-full min-w-[720px] table-fixed border-collapse text-left">
              <colgroup>
                <col />
                <col className="w-[96px]" />
                <col className="w-[92px]" />
                <col className="w-[112px]" />
                <col className="w-[120px]" />
                <col className="w-[96px]" />
              </colgroup>
              <thead className="bg-law-surface">
                <tr className="text-[10px] font-semibold uppercase tracking-[0.5px] text-law-muted">
                  <th className="px-5 py-3 font-semibold">Tên thủ tục &amp; mã TTHC</th>
                  <th className="px-3 py-3 font-semibold">Lĩnh vực</th>
                  <th className="px-3 py-3 font-semibold">Cấp</th>
                  <th className="px-3 py-3 font-semibold">Lệ phí</th>
                  <th className="px-3 py-3 font-semibold">Thời hạn</th>
                  <th className="px-3 py-3 text-right font-semibold">Thao tác</th>
                </tr>
              </thead>
              <tbody>
                {shown.map((p) => {
                  const active = editing?.id === p.id;
                  return (
                    <tr key={p.id} className={`h-[96px] border-t border-law-chip align-top ${active ? 'bg-law-chip/60' : 'hover:bg-law-bg/60'}`}>
                      <td className="px-5 py-3">
                        <span className="flex flex-col gap-1">
                          <span className="line-clamp-2 min-h-10 text-[13px] font-semibold leading-5 text-law-ink" title={p.name}>{displayName(p.name, p.issuing_authority)}</span>
                          <span className="flex min-w-0 items-center gap-1.5 whitespace-nowrap text-[11px] text-law-muted">
                            <span className="shrink-0 font-mono font-medium text-law-navy">{p.procedure_code}</span>
                            {p.is_local && <span className="truncate rounded-sm bg-[#fffbeb] px-1.5 text-[10px] text-[#92400e]">{p.issuing_authority}</span>}
                          </span>
                        </span>
                      </td>
                      <td className="px-3 py-3"><span className="rounded-sm bg-law-chip px-2 py-0.5 text-[11px] font-medium text-law-ink">{p.category}</span></td>
                      <td className="px-3 py-3 text-[11px] leading-4 text-law-muted">{levelTags(p.level).join(', ') || '—'}</td>
                      <td className="px-3 py-3 text-[11px] leading-4 text-law-ink">{feeLabel(p.fee)}</td>
                      <td className="px-3 py-3 text-[11px] leading-4 text-law-ink">{shortDuration(p.processing_time)}</td>
                      <td className="px-3 py-3">
                        {/* Hai nút icon cùng cỡ, đứng cạnh nhau */}
                        <span className="flex items-center justify-end gap-1">
                          <button
                            type="button"
                            onClick={() => open(p.id)}
                            title="Sửa thủ tục"
                            aria-label={`Sửa thủ tục ${p.procedure_code}`}
                            aria-pressed={active}
                            className={`flex size-8 shrink-0 items-center justify-center rounded ${active ? 'bg-law-navy text-white' : 'text-law-muted hover:bg-law-hover hover:text-law-navy'}`}
                          >
                            <svg width="14" height="14" viewBox="0 0 24 24" aria-hidden="true"><path fill="currentColor" d="M5 19h1.4l8.6-8.6L13.6 9 5 17.6V19ZM3 21v-4.25L16.2 3.575q.3-.275.663-.425.362-.15.762-.15t.775.15q.375.15.65.45L20.425 5q.3.275.437.65T21 6.4q0 .4-.138.763-.137.362-.437.662L7.25 21H3ZM19 6.4 17.6 5 19 6.4Zm-4.7 3.3-.7-.7L15 10.4l-.7-.7Z" /></svg>
                          </button>
                          <a
                            href={`/thu-tuc/${p.id}`}
                            target="_blank"
                            rel="noreferrer"
                            title="Xem trang công dân"
                            aria-label={`Xem trang công dân của ${p.procedure_code}`}
                            className="flex size-8 shrink-0 items-center justify-center rounded text-law-muted hover:bg-law-hover hover:text-law-navy"
                          >
                            <svg width="14" height="14" viewBox="0 0 24 24" aria-hidden="true"><path fill="currentColor" d="M5 21q-.825 0-1.412-.587T3 19V5q0-.825.588-1.412T5 3h7v2H5v14h14v-7h2v7q0 .825-.587 1.413T19 21H5Zm4.7-5.3-1.4-1.4L17.6 5H14V3h7v7h-2V6.4l-9.3 9.3Z" /></svg>
                          </a>
                        </span>
                      </td>
                    </tr>
                  );
                })}
                {pages > 1 &&
                  Array.from({ length: PAGE_SIZE - shown.length }, (_, i) => (
                    <tr key={`pad-${i}`} className="h-[96px]" aria-hidden="true"><td colSpan={6} /></tr>
                  ))}
              </tbody>
            </table>
          </div>
          {items && !filtered.length && <p className="px-6 py-8 text-center text-sm text-law-muted">Không có thủ tục nào khớp bộ lọc.</p>}
          {!items && !error && <p className="px-6 py-8 text-center text-sm text-law-muted" role="status">Đang tải danh sách…</p>}
          <div className="flex flex-wrap items-center justify-between gap-3 bg-law-surface px-5 py-3 text-xs text-law-muted">
            <span>Hiển thị {filtered.length ? `${(cur - 1) * PAGE_SIZE + 1} - ${Math.min(cur * PAGE_SIZE, filtered.length)}` : '0'} của {filtered.length} thủ tục</span>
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

        {editing && (
          <div className={expanded ? 'fixed inset-0 z-50 flex justify-center bg-law-ink/40 p-4 sm:p-8' : 'xl:sticky xl:top-0 xl:h-[calc(100vh-64px-48px)]'}>
            <div className={expanded ? 'h-full w-full max-w-[1100px]' : 'h-full'}>
            <ProcedureEditor
              procedureId={editing.id}
              expanded={expanded}
              onToggleExpand={() => setExpanded((v) => !v)}
              onClose={() => {
                close();
                setExpanded(false);
              }}
              onDirtyChange={setDirty}
              onAuthError={toLogin}
              onSaved={(msg, id) => {
                setToast(msg);
                setDirty(false);
                setEditing({ id });
                load();
              }}
            />
            </div>
          </div>
        )}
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

const Kpi: React.FC<{ label: string; value: React.ReactNode; unit?: string; note: string; warn?: boolean }> = ({ label, value, unit, note, warn }) => (
  <div className="flex flex-col gap-1.5 rounded-lg bg-white p-5 shadow-law-panel ring-1 ring-law-border/40">
    <span className="text-[10px] font-semibold uppercase tracking-[0.5px] text-law-muted">{label}</span>
    <p className="flex items-baseline gap-1.5">
      <span className={`font-serif text-2xl font-bold tabular-nums ${warn ? 'text-law-amber' : 'text-law-navy'}`}>{value}</span>
      {unit && <span className="text-xs font-semibold text-law-muted">{unit}</span>}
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
