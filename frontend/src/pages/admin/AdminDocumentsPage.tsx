import React, { useCallback, useEffect, useMemo, useState } from 'react';
import { useLocation, useNavigate } from 'react-router-dom';
import { AdminAuthError, type AdminDocument, deleteAdminDocument, fetchAdminDocuments } from '../../services/adminApi';
import { searchPhraseFirst } from '../../utils/procedures';
import { DocumentFormModal } from './DocumentFormModal';
import iconUploadBtn from '../../assets/figma/icon-upload-btn.svg';
import metricDocs from '../../assets/figma/metric-docs.svg';
import metricChunks from '../../assets/figma/metric-chunks.svg';
import metricCheck from '../../assets/figma/metric-check.svg';
import iconSearchSm from '../../assets/figma/icon-search-sm.svg';
import iconPagePrev from '../../assets/figma/icon-page-prev.svg';
import iconPageNext from '../../assets/figma/icon-page-next.svg';
import iconProvenance from '../../assets/figma/icon-provenance.svg';
import iconExternalSm from '../../assets/figma/icon-external-sm.svg';

// Quản lý văn bản pháp quy (Figma 58:948): API 22 danh sách, 15 tải lên, 23 sửa, 24 xóa
const PAGE_SIZE = 10;
const DOMAINS = ['Đất đai', 'Lao động', 'Hộ tịch', 'Khác'];
const STATUS_DOT: Record<string, string> = { active: 'bg-[#325f9c]', partially_expired: 'bg-[#b45309]', expired: 'bg-red-700' };

export function AdminDocumentsPage() {
  const navigate = useNavigate();
  const [docs, setDocs] = useState<AdminDocument[] | null>(null);
  const [error, setError] = useState('');
  const [q, setQ] = useState('');
  const [domain, setDomain] = useState('');
  const [embed, setEmbed] = useState<'' | 'done' | 'none'>('');
  const [page, setPage] = useState(1);
  const location = useLocation();
  // Mở sẵn form tải lên khi được chuyển tới từ "Bổ sung căn cứ" ở màn Câu hỏi chưa trả lời
  const [modal, setModal] = useState<{ mode: 'upload' | 'edit'; doc?: AdminDocument } | null>(() =>
    (location.state as { upload?: boolean } | null)?.upload ? { mode: 'upload' } : null,
  );
  const [confirmDel, setConfirmDel] = useState<AdminDocument | null>(null);
  const [deleting, setDeleting] = useState(false);
  const [toast, setToast] = useState('');

  const toLogin = useCallback(
    () => navigate('/quan-tri/dang-nhap', { replace: true, state: { from: '/quan-tri/van-ban', expired: true } }),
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
  const filtered = useMemo(() => {
    const base = all.filter(
      (d) => (!domain || d.domain === domain) && (embed !== 'done' || d.chunk_count > 0) && (embed !== 'none' || !d.chunk_count),
    );
    return searchPhraseFirst(base, q, (d) => `${d.title} ${d.document_number} ${d.document_type}`);
  }, [all, q, domain, embed]);
  const pages = Math.max(1, Math.ceil(filtered.length / PAGE_SIZE));
  const cur = Math.min(page, pages);
  const shown = filtered.slice((cur - 1) * PAGE_SIZE, cur * PAGE_SIZE);

  const totalChunks = all.reduce((s, d) => s + d.chunk_count, 0);
  const overdue = all.filter((d) => d.needs_review).length;
  const noChunks = all.filter((d) => !d.chunk_count).length;

  const doDelete = async () => {
    if (!confirmDel) return;
    setDeleting(true);
    try {
      const res = await deleteAdminDocument(confirmDel.id);
      setToast(`Đã xóa văn bản ${confirmDel.document_number} và ${res.deleted_chunks.toLocaleString('vi-VN')} đoạn đã nhúng.`);
      setConfirmDel(null);
      load();
    } catch (e) {
      if (e instanceof AdminAuthError) toLogin();
      else setToast((e as Error).message || 'Không xóa được văn bản.');
    } finally {
      setDeleting(false);
    }
  };

  return (
    <div className="flex flex-col gap-6 px-4 py-6 sm:px-10">
      <div className="flex flex-wrap items-end justify-between gap-4">
        <div className="flex max-w-[768px] flex-col gap-1">
          <span className="text-[10px] font-semibold uppercase leading-[14px] tracking-[0.5px] text-law-navy">Kho văn bản của hệ thống</span>
          <h1 className="font-serif text-[28px] font-semibold leading-10 tracking-[-0.8px] text-law-navy sm:text-[32px] sm:leading-[44px]">Quản lý văn bản pháp quy</h1>
          <p className="text-sm leading-[22.75px] text-law-muted">
            Cơ sở dữ liệu tri thức pháp luật: tải lên văn bản mới, theo dõi số đoạn (chunk) đã nhúng vector và thông tin hiệu lực.
          </p>
        </div>
        <button
          type="button"
          onClick={() => setModal({ mode: 'upload' })}
          className="flex items-center gap-2 rounded bg-law-blue px-4 py-2.5 text-sm font-medium text-white drop-shadow-[0_1px_1px_rgba(0,0,0,0.05)] hover:bg-law-navy"
        >
          <img src={iconUploadBtn} alt="" width={12} height={15} />
          Tải lên văn bản
        </button>
      </div>

      {/* Thông báo nổi cố định góc dưới phải: thấy được dù đang cuộn tới bảng */}
      {toast && (
        <div className="fixed bottom-6 right-6 z-[60] flex max-w-[420px] items-start gap-3 rounded-lg bg-law-ink px-4 py-3 text-sm text-white shadow-law-card motion-safe:animate-[drawer-in_200ms_ease-out]" role="status">
          <span className="flex-1 leading-[20px]">{toast}</span>
          <button type="button" onClick={() => setToast('')} className="text-white/70 hover:text-white" aria-label="Đóng thông báo">✕</button>
        </div>
      )}
      {error && <p className="rounded bg-red-50 px-4 py-3 text-sm text-red-800" role="alert">{error}</p>}

      {/* Dải chỉ số */}
      <section className="grid grid-cols-2 gap-3 lg:grid-cols-4" aria-label="Tổng quan kho văn bản">
        <Metric icon={metricDocs} label="Tổng số văn bản" value={docs ? all.length : '…'} unit="văn bản" note="Luật, Bộ luật, Nghị định, Thông tư" />
        <Metric icon={metricChunks} label="Đã nhúng (vector)" value={docs ? totalChunks.toLocaleString('vi-VN') : '…'} unit="đoạn" note="Chia theo ranh giới Điều/Khoản" />
        <Metric icon={metricCheck} label="Cần rà soát hiệu lực" value={docs ? overdue : '…'} unit="văn bản" note="Quá 90 ngày chưa rà soát (BR-05)" warn={overdue > 0} />
        <Metric icon={metricCheck} label="Chưa có đoạn nhúng" value={docs ? noChunks : '…'} unit="văn bản" note="Không dùng được khi tra cứu" warn={noChunks > 0} />
      </section>

      {/* Thanh lọc */}
      <section className="flex flex-wrap items-center gap-3 rounded-lg bg-white p-3 shadow-law-panel ring-1 ring-law-border/40" aria-label="Lọc văn bản">
        <label className="relative flex min-w-[220px] flex-1 items-center">
          <img src={iconSearchSm} alt="" width={13.5} height={13.5} className="pointer-events-none absolute left-3" />
          <span className="sr-only">Tìm văn bản</span>
          <input
            value={q}
            onChange={(e) => {
              setQ(e.target.value);
              setPage(1);
            }}
            placeholder="Tìm theo tên văn bản, số hiệu hoặc loại..."
            className="w-full rounded bg-law-bg py-2 pl-9 pr-3 text-xs text-law-ink placeholder:text-law-muted focus:outline-none focus:ring-1 focus:ring-law-blue/40"
          />
        </label>
        <select value={domain} onChange={(e) => { setDomain(e.target.value); setPage(1); }} aria-label="Lĩnh vực" className="rounded bg-law-bg px-3 py-2 text-xs text-law-ink focus:outline-none focus:ring-1 focus:ring-law-blue/40">
          <option value="">Tất cả lĩnh vực</option>
          {DOMAINS.map((d) => (
            <option key={d}>{d}</option>
          ))}
        </select>
        <select value={embed} onChange={(e) => { setEmbed(e.target.value as '' | 'done' | 'none'); setPage(1); }} aria-label="Trạng thái nhúng" className="rounded bg-law-bg px-3 py-2 text-xs text-law-ink focus:outline-none focus:ring-1 focus:ring-law-blue/40">
          <option value="">Mọi trạng thái nhúng</option>
          <option value="done">Đã nhúng</option>
          <option value="none">Chưa có đoạn nhúng</option>
        </select>
        <span className="ml-auto border-l border-law-border pl-3 text-[10px] font-bold text-law-muted tabular-nums">
          {docs ? `Hiển thị: ${filtered.length}/${all.length}` : ''}
        </span>
      </section>

      {/* Bảng văn bản */}
      <section className="overflow-hidden rounded-lg bg-white shadow-law-panel ring-1 ring-law-border/40">
        <div className="overflow-x-auto">
          {/* Độ rộng cột cố định: đổi trang không làm bảng xê dịch */}
          <table className="w-full min-w-[920px] table-fixed border-collapse text-left">
            <colgroup>
              <col />
              <col className="w-[150px]" />
              <col className="w-[110px]" />
              <col className="w-[190px]" />
              <col className="w-[110px]" />
              <col className="w-[124px]" />
            </colgroup>
            <thead className="bg-law-surface">
              <tr className="text-xs font-semibold uppercase tracking-[0.3px] text-law-muted">
                <th className="px-6 py-3 font-semibold">Tên văn bản &amp; loại</th>
                <th className="px-4 py-3 font-semibold">Số hiệu</th>
                <th className="px-4 py-3 font-semibold">Lĩnh vực</th>
                <th className="px-4 py-3 font-semibold">Trạng thái embedding</th>
                <th className="px-4 py-3 font-semibold">Cập nhật</th>
                <th className="px-4 py-3 text-right font-semibold">Thao tác</th>
              </tr>
            </thead>
            <tbody>
              {shown.map((d) => (
                <tr key={d.id} className="h-[128px] border-t border-law-chip align-top hover:bg-law-bg/60">
                  <td className="px-6 py-4">
                    <div className="flex flex-col gap-1.5">
                      <span className="flex flex-wrap items-center gap-1.5">
                        <span className="rounded-sm bg-law-blue px-1.5 py-0.5 text-[10px] font-semibold text-white">{d.document_type}</span>
                        <span className="flex items-center gap-1 text-[10px] font-semibold text-law-muted">
                          <span className={`size-1.5 rounded-full ${STATUS_DOT[d.status] || 'bg-law-subtle'}`} aria-hidden="true" />
                          {d.status_display}
                        </span>
                      </span>
                      {/* Luôn chiếm đủ 2 dòng tên + 1 dòng ngày để mọi dòng cao bằng nhau */}
                      <span className="line-clamp-2 min-h-12 font-serif text-base font-semibold leading-6 text-law-ink" title={d.title}>{d.title}</span>
                      <span className="text-xs leading-4 text-law-muted">{d.effective_date ? `Hiệu lực từ ${d.effective_date}` : 'Chưa có ngày hiệu lực'}</span>
                    </div>
                  </td>
                  <td className="px-4 py-4">
                    <span className="inline-block max-w-full truncate rounded-sm bg-law-chip px-2 py-1 text-xs font-bold text-law-navy" title={d.document_number}>{d.document_number}</span>
                  </td>
                  <td className="px-4 py-4">
                    <span className="whitespace-nowrap rounded-sm bg-law-chip px-2 py-1 text-xs font-medium text-law-ink">{d.domain}</span>
                  </td>
                  <td className="px-4 py-4">
                    {d.chunk_count ? (
                      <span className="flex flex-col gap-0.5">
                        <span className="w-fit rounded-sm bg-law-chip px-2 py-1 text-xs font-semibold text-law-navy">Hoàn tất · {d.chunk_count.toLocaleString('vi-VN')} đoạn</span>
                        <span className="text-[10px] font-bold text-law-muted">Sẵn sàng tra cứu</span>
                      </span>
                    ) : (
                      <span className="w-fit rounded-sm bg-law-amber-bg px-2 py-1 text-xs font-semibold text-law-amber-text">Chưa có đoạn nhúng</span>
                    )}
                  </td>
                  <td className="whitespace-nowrap px-4 py-4">
                    <span className="flex flex-col">
                      <span className="text-xs text-law-ink">{d.updated_at.split(' ')[1]}</span>
                      <span className="text-[10px] font-semibold text-law-muted">{d.updated_at.split(' ')[0]}</span>
                    </span>
                  </td>
                  <td className="px-4 py-4">
                    <span className="flex items-center justify-end gap-1">
                      {d.source_url && (
                        <a href={d.source_url} target="_blank" rel="noreferrer" className="rounded p-2 hover:bg-law-hover" title="Mở văn bản gốc" aria-label={`Mở văn bản gốc ${d.document_number}`}>
                          <img src={iconExternalSm} alt="" width={12} height={12} />
                        </a>
                      )}
                      <button type="button" onClick={() => setModal({ mode: 'edit', doc: d })} className="rounded p-2 text-law-muted hover:bg-law-hover hover:text-law-navy" title="Sửa thông tin" aria-label={`Sửa văn bản ${d.document_number}`}>
                        <svg width="14" height="14" viewBox="0 0 24 24" aria-hidden="true"><path fill="currentColor" d="M5 19h1.4l8.6-8.6L13.6 9 5 17.6V19ZM3 21v-4.25L16.2 3.575q.3-.275.663-.425.362-.15.762-.15t.775.15q.375.15.65.45L20.425 5q.3.275.437.65T21 6.4q0 .4-.138.763-.137.362-.437.662L7.25 21H3ZM19 6.4 17.6 5 19 6.4Zm-4.7 3.3-.7-.7L15 10.4l-.7-.7Z" /></svg>
                      </button>
                      <button type="button" onClick={() => setConfirmDel(d)} className="rounded p-2 text-law-muted hover:bg-red-50 hover:text-red-700" title="Xóa văn bản" aria-label={`Xóa văn bản ${d.document_number}`}>
                        <svg width="14" height="14" viewBox="0 0 24 24" aria-hidden="true"><path fill="currentColor" d="M7 21q-.825 0-1.412-.587T5 19V6H4V4h5V3h6v1h5v2h-1v13q0 .825-.587 1.413T17 21H7ZM17 6H7v13h10V6ZM9 17h2V8H9v9Zm4 0h2V8h-2v9ZM7 6v13V6Z" /></svg>
                      </button>
                    </span>
                  </td>
                </tr>
              ))}
              {/* Trang cuối ít dòng: chèn dòng trống để bảng và thanh phân trang không nhảy lên */}
              {pages > 1 &&
                Array.from({ length: PAGE_SIZE - shown.length }, (_, i) => (
                  <tr key={`pad-${i}`} className="h-[128px] border-t border-transparent" aria-hidden="true">
                    <td colSpan={6} />
                  </tr>
                ))}
            </tbody>
          </table>
        </div>
        {docs && !filtered.length && <p className="px-6 py-8 text-center text-sm text-law-muted">Không có văn bản nào khớp bộ lọc.</p>}
        {!docs && !error && <p className="px-6 py-8 text-center text-sm text-law-muted" role="status">Đang tải danh sách văn bản…</p>}
        <div className="flex flex-wrap items-center justify-between gap-3 bg-law-surface px-6 py-3 text-xs text-law-muted">
          <span>
            Hiển thị <strong className="text-law-ink">{filtered.length ? `${(cur - 1) * PAGE_SIZE + 1} - ${Math.min(cur * PAGE_SIZE, filtered.length)}` : '0'}</strong> của{' '}
            <strong className="text-law-ink">{filtered.length}</strong> văn bản pháp quy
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

      {/* Thẻ thông tin */}
      <section className="grid grid-cols-1 gap-4 md:grid-cols-2">
        <div className="flex flex-col gap-2 rounded-lg bg-white p-5 shadow-law-panel ring-1 ring-law-border/40">
          <span className="flex items-center gap-2 text-xs font-semibold text-law-navy">
            <img src={iconProvenance} alt="" width={12} height={15} />
            Nguồn dữ liệu
          </span>
          <p className="text-xs leading-[19px] text-law-muted">
            Văn bản thu thập từ vbpl.vn; quản trị viên đối chiếu thủ công khi cập nhật hiệu lực (BR-05: cảnh báo sau 90 ngày chưa rà soát).
          </p>
          <span className="text-[10px] font-semibold text-law-muted">
            Văn bản quá hạn rà soát: <strong className={overdue ? 'text-law-amber' : 'text-law-ink'}>{docs ? overdue : '…'}</strong>
          </span>
        </div>
        <div className="flex flex-col items-start gap-2 rounded-lg bg-[#dfe9f7]/60 p-5">
          <span className="text-xs font-semibold text-law-ink">Bạn muốn bổ sung văn bản mới?</span>
          <p className="text-xs leading-[19px] text-law-muted">
            Tải lên tệp PDF (kể cả bản scan), HTML hoặc TXT; hệ thống tự tách theo Điều/Khoản và nhúng vector. Số hiệu đã có trong kho thì dùng nút Sửa.
          </p>
          <button type="button" onClick={() => setModal({ mode: 'upload' })} className="rounded bg-law-bg px-3 py-1.5 text-xs font-medium text-law-navy hover:bg-white">
            Tải lên văn bản
          </button>
        </div>
      </section>

      {modal && (
        <DocumentFormModal
          mode={modal.mode}
          doc={modal.doc}
          onClose={() => setModal(null)}
          onAuthError={toLogin}
          onEditExisting={(id) => {
            const existing = all.find((d) => d.id === id);
            if (existing) setModal({ mode: 'edit', doc: existing });
          }}
          onDone={(msg) => {
            setModal(null);
            setToast(msg);
            load();
          }}
        />
      )}

      {confirmDel && (
        <div className="fixed inset-0 z-50 flex items-center justify-center bg-law-ink/40 p-4" role="presentation">
          <div role="alertdialog" aria-modal="true" aria-labelledby="del-title" aria-describedby="del-desc" className="flex w-full max-w-[440px] flex-col gap-4 rounded-lg bg-white p-6 shadow-[0_25px_50px_-12px_rgba(0,0,0,0.25)]">
            <h2 id="del-title" className="font-serif text-lg font-semibold text-law-ink">Xóa văn bản {confirmDel.document_number}?</h2>
            <p id="del-desc" className="text-sm leading-[22px] text-law-muted">
              Văn bản “{confirmDel.title}” và <strong>{confirmDel.chunk_count.toLocaleString('vi-VN')} đoạn đã nhúng</strong> sẽ bị xóa vĩnh viễn, không khôi phục được. Các câu trả lời cũ vẫn giữ trích dẫn nhưng không mở được nội dung gốc.
            </p>
            <div className="flex justify-end gap-2">
              <button type="button" autoFocus onClick={() => setConfirmDel(null)} disabled={deleting} className="rounded border border-[#e2e8f0] px-4 py-2 text-xs font-medium text-law-muted hover:bg-law-hover">
                Hủy
              </button>
              <button type="button" onClick={doDelete} disabled={deleting} className="rounded bg-red-700 px-4 py-2 text-xs font-semibold text-white hover:bg-red-800 disabled:opacity-50">
                {deleting ? 'Đang xóa…' : 'Xóa vĩnh viễn'}
              </button>
            </div>
          </div>
        </div>
      )}
    </div>
  );
}

const Metric: React.FC<{ icon: string; label: string; value: React.ReactNode; unit: string; note: string; warn?: boolean }> = ({ icon, label, value, unit, note, warn }) => (
  <div className="flex flex-col gap-1 rounded-lg bg-white p-4 shadow-law-panel ring-1 ring-law-border/40">
    <span className="flex items-center justify-between gap-2 text-[10px] font-semibold uppercase leading-[14px] tracking-[0.5px] text-law-muted">
      {label}
      <img src={icon} alt="" width={15} height={15} className="shrink-0" />
    </span>
    <p className="flex items-baseline gap-1.5">
      <span className={`text-2xl font-bold tabular-nums ${warn ? 'text-law-amber' : 'text-law-ink'}`}>{value}</span>
      <span className="text-[10px] font-semibold text-law-muted">{unit}</span>
    </p>
    <span className="text-[10px] font-semibold leading-[14px] text-law-muted">{note}</span>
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
