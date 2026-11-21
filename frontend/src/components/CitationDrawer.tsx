import React, { useEffect, useMemo, useRef, useState } from 'react';
import type { ChunkDetail } from '../types';
import { fetchChunkDetail } from '../services/api';
import { cleanLegalContent } from '../utils/formatters';
import iconExternalSm from '../assets/figma/icon-external-sm.svg';
import iconClose from '../assets/figma/icon-close.svg';
import iconBookmark from '../assets/figma/icon-bookmark.svg';
import iconCopyDrawer from '../assets/figma/icon-copy-drawer.svg';

// Ngăn kéo đọc văn bản gốc (Figma Screen 8, node 24:4271): mở từ bên phải, Esc để đóng
interface CitationDrawerProps {
  chunkId: number | null;
  onClose: () => void;
}

const STATUS_BADGE: Record<string, { label: string; cls: string }> = {
  active: { label: 'Còn hiệu lực', cls: 'bg-[#e7efe9] text-[#2e5939]' },
  partially_expired: { label: 'Hết hiệu lực một phần', cls: 'bg-[#fef3c7] text-[#715000]' },
  expired: { label: 'Hết hiệu lực', cls: 'bg-red-100 text-red-800' },
};

// "Bộ Luật lao động số 45/2019/QH14" -> "Bộ Luật lao động"
const shortTitle = (title: string) => title.replace(/\s*(số\s*)?\d+\/\d{4}\/[A-ZĐa-zđ0-9-]+/u, '').trim() || title;

interface Block { kind: 'khoan' | 'line'; num?: string; lines: string[] }

// Tách nội dung điều khoản: bỏ dòng nhãn [..], lấy tiêu đề "Điều X. ...", gom các khoản "1.", "2." thành khối
function parseArticle(content: string) {
  const lines = cleanLegalContent(content).split('\n').map((l) => l.trim()).filter(Boolean)
    .filter((l, i) => !(i === 0 && /^\[.*\]$/.test(l)));
  let heading = '';
  if (lines[0] && /^Điều\s+\d+/i.test(lines[0])) heading = lines.shift() as string;
  const blocks: Block[] = [];
  for (const line of lines) {
    const m = line.match(/^(\d+)\.\s*(.*)$/);
    if (m) blocks.push({ kind: 'khoan', num: m[1], lines: m[2] ? [m[2]] : [] });
    else if (blocks.length && blocks[blocks.length - 1].kind === 'khoan') blocks[blocks.length - 1].lines.push(line);
    else blocks.push({ kind: 'line', lines: [line] });
  }
  return { heading, blocks };
}

export const CitationDrawer: React.FC<CitationDrawerProps> = ({ chunkId, onClose }) => {
  const [detail, setDetail] = useState<ChunkDetail | null>(null);
  const [loading, setLoading] = useState(Boolean(chunkId));
  const [copied, setCopied] = useState(false);
  const panelRef = useRef<HTMLDivElement>(null);

  // Đổi sang căn cứ khác (hoặc đóng): bỏ nội dung cũ ngay khi render để không hiện nhầm căn cứ trước
  const [lastChunkId, setLastChunkId] = useState(chunkId);
  if (chunkId !== lastChunkId) {
    setLastChunkId(chunkId);
    setDetail(null);
    setLoading(Boolean(chunkId));
  }

  useEffect(() => {
    if (!chunkId) return;
    let alive = true;
    fetchChunkDetail(chunkId)
      .then((d) => alive && setDetail(d))
      .catch((err) => console.error('Lỗi tải chi tiết căn cứ:', err))
      .finally(() => alive && setLoading(false));
    return () => {
      alive = false;
    };
  }, [chunkId]);

  useEffect(() => {
    if (!chunkId) return;
    const onKey = (e: KeyboardEvent) => e.key === 'Escape' && onClose();
    window.addEventListener('keydown', onKey);
    panelRef.current?.focus();
    return () => window.removeEventListener('keydown', onKey);
  }, [chunkId, onClose]);

  const parsed = useMemo(() => (detail ? parseArticle(detail.content) : null), [detail]);
  if (!chunkId) return null;

  const doc = detail?.document_info;
  const proc = detail?.procedure_info;
  const meta = (detail?.metadata || {}) as Record<string, unknown>;
  const statusKey = doc?.status_raw || (doc ? 'active' : '');
  const badge = doc ? STATUS_BADGE[statusKey] || { label: doc.status, cls: 'bg-law-chip text-law-muted' } : { label: 'Thủ tục hành chính', cls: 'bg-law-chip text-law-navy' };
  // Khoản được viện dẫn: chunk cấp khoản (metadata.clause) hoặc nhãn "Khoản N" trong reference
  const citedClause = String(meta.clause ?? detail?.reference.match(/Khoản\s+(\d+)/i)?.[1] ?? '');
  const amendedBy = meta.validity_status === 'amended' ? String(meta.amended_by || '') : '';
  const sourceUrl = doc?.source_url || proc?.source_url;

  const handleCopy = () => {
    if (!detail) return;
    navigator.clipboard.writeText(cleanLegalContent(detail.content).replace(/^\[[^\]]*\]\s*/, ''));
    setCopied(true);
    window.setTimeout(() => setCopied(false), 2000);
  };

  return (
    <div className="fixed inset-0 z-50 flex justify-end" role="presentation">
      <div className="absolute inset-0 bg-law-ink/20 backdrop-blur-[3px]" onClick={onClose} aria-hidden="true" />
      <div
        ref={panelRef}
        tabIndex={-1}
        role="dialog"
        aria-modal="true"
        aria-label={detail ? `${detail.reference} - ${doc?.title || proc?.name || ''}` : 'Văn bản gốc'}
        className="relative flex h-full w-full max-w-[500px] flex-col border-l border-law-border bg-[#faf9f6] drop-shadow-[-8px_0_15px_rgba(0,54,107,0.12)] focus:outline-none motion-safe:animate-[drawer-in_200ms_ease-out]"
      >
        {/* Đầu ngăn kéo */}
        <div className="border-b border-law-border/60 px-6 pt-5">
          <div className="flex items-start justify-between gap-3">
            {/* Trái: nhãn trạng thái + nguồn (tên nguồn gộp vào liên kết). Màn quá hẹp thì nguồn xuống hàng nguyên cụm.
                Phải: nút đóng luôn ở góc trên. */}
            <div className="flex min-w-0 flex-wrap items-center gap-x-3 gap-y-1">
              <span className={`whitespace-nowrap rounded-sm px-2 py-0.5 text-[11px] font-semibold uppercase leading-[22px] tracking-[0.275px] ${badge.cls}`}>{badge.label}</span>
              {sourceUrl ? (
                <a
                  href={sourceUrl}
                  target="_blank"
                  rel="noreferrer"
                  title={doc ? 'Mở văn bản gốc trên vbpl.vn' : 'Mở thủ tục trên Cổng Dịch vụ công'}
                  className="flex items-center gap-1 whitespace-nowrap text-xs font-medium leading-[22px] text-law-navy hover:underline"
                >
                  {doc ? 'Văn bản gốc' : 'Cổng Dịch vụ công'}
                  <img src={iconExternalSm} alt="" width={10.5} height={10.5} />
                </a>
              ) : (
                <span className="whitespace-nowrap text-xs leading-[22px] text-law-subtle">{doc ? 'Văn bản gốc' : 'Cổng Dịch vụ công'}</span>
              )}
            </div>
            <button type="button" onClick={onClose} className="-mr-1.5 flex shrink-0 items-center gap-1.5 rounded-sm py-1 pl-2 pr-1.5 hover:bg-law-hover" aria-label="Đóng bảng tra cứu (Esc)">
              <span className="rounded-sm border border-law-border px-1 text-[10px] font-semibold uppercase leading-[18px] tracking-[0.5px] text-law-subtle max-sm:hidden">Esc</span>
              <img src={iconClose} alt="" width={11.6667} height={11.6667} />
            </button>
          </div>
          <h2 className="pt-2 font-serif text-[22px] font-semibold leading-[30px] tracking-[-0.55px] text-law-ink">
            {doc ? shortTitle(doc.title) : proc?.name || (loading ? 'Đang tải…' : '')}
          </h2>
          <p className="flex flex-wrap items-center gap-2 pb-3 text-[13px] leading-[22px]">
            {doc && <span className="font-medium text-law-blue">Số: {doc.document_number}</span>}
            {doc?.effective_date && <><span className="text-law-subtle">•</span><span className="text-law-muted">Hiệu lực: {doc.effective_date}</span></>}
            {proc && <span className="font-medium text-law-blue">Mã: {proc.code}</span>}
            {proc?.category && <><span className="text-law-subtle">•</span><span className="text-law-muted">{proc.category}</span></>}
          </p>
          <div className="flex gap-6 border-b border-transparent">
            <span className="border-b-2 border-law-navy pb-3 text-sm font-semibold leading-[22px] text-law-navy">{doc ? 'Điều khoản' : 'Nội dung'}</span>
          </div>
        </div>

        {/* Nội dung */}
        <div className="flex-1 overflow-y-auto px-6 py-6">
          {loading && <p className="text-sm text-law-subtle">Đang tải nội dung…</p>}
          {!loading && !detail && <p className="text-sm text-red-700">Không tải được nội dung căn cứ.</p>}
          {!loading && detail && parsed && (
            <div className="flex flex-col gap-5 selectable-text">
              <div>
                <p className="text-[11px] font-semibold uppercase leading-[18px] tracking-[0.55px] text-law-subtle">{detail.reference}</p>
                {parsed.heading && <h3 className="font-serif text-[17px] font-bold leading-[27.6px] text-law-navy">{parsed.heading}</h3>}
              </div>

              {amendedBy && (
                <p className="rounded border border-law-amber-border/40 bg-law-amber-bg px-3 py-2 text-xs leading-5 text-law-amber-text">
                  Điều khoản này đã được sửa đổi, bổ sung bởi {amendedBy}. Nội dung dưới đây là bản trong kho dữ liệu kèm nhãn hiệu lực.
                </p>
              )}

              <div className="flex flex-col gap-3.5 font-serif text-[14.5px] leading-[23.5px] text-law-muted">
                {parsed.blocks.map((b, i) => {
                  const cited = b.kind === 'khoan' && b.num === citedClause;
                  const body = (
                    <>
                      {b.kind === 'khoan' && <span className="font-semibold text-law-ink">{b.num}. </span>}
                      {b.lines.map((l, j) => (
                        <span key={j} className={`${j > 0 ? 'mt-1.5 block' : ''} ${/^[a-zđ]\)/.test(l) ? 'pl-4' : ''}`}>{l}</span>
                      ))}
                    </>
                  );
                  return cited ? (
                    <div key={i} className="rounded border-l-4 border-law-amber-border bg-law-amber-bg py-4 pl-5 pr-4 text-[#231e14] drop-shadow-[0_1px_1px_rgba(0,0,0,0.05)]">
                      <span className="mb-2 flex items-center gap-1.5 text-[11px] font-bold uppercase tracking-[0.55px] text-law-amber-text">
                        <img src={iconBookmark} alt="" width={8.75} height={11.25} />
                        Đoạn trích dẫn đối chiếu trong câu trả lời
                      </span>
                      <p>{body}</p>
                    </div>
                  ) : (
                    <p key={i}>{body}</p>
                  );
                })}
              </div>

              {!!detail.cross_references?.length && (
                <div className="flex flex-col gap-3 border-t border-law-border/70 pt-4">
                  <div className="flex items-center justify-between">
                    <span className="text-[11px] font-bold uppercase leading-[18px] tracking-[0.55px] text-law-subtle">Điều khoản dẫn chiếu liên quan</span>
                    <span className="text-[11px] leading-[18px] text-law-subtle">{detail.cross_references.length} điều khoản</span>
                  </div>
                  <ul className="flex flex-col gap-2.5">
                    {detail.cross_references.map((ref) => (
                      <li key={ref} className="rounded border border-law-border bg-white p-3 text-[13px] font-semibold leading-[21px] text-law-ink">{ref}</li>
                    ))}
                  </ul>
                </div>
              )}
            </div>
          )}
        </div>

        {/* Chân ngăn kéo */}
        <div className="flex h-[63px] shrink-0 items-center justify-end gap-2 border-t border-law-border/70 bg-[#faf9f6] px-6">
          {copied && <span className="text-xs text-law-subtle" role="status">Đã sao chép</span>}
          <button type="button" onClick={handleCopy} disabled={!detail} className="flex items-center gap-1 rounded-sm px-2.5 py-1 text-xs font-medium leading-[22px] text-law-muted hover:bg-law-hover disabled:opacity-40">
            <img src={iconCopyDrawer} alt="" width={10.625} height={12.5} />
            Sao chép
          </button>
        </div>
      </div>
    </div>
  );
};
