import React, { useEffect, useRef, useState } from 'react';
import { AdminApiError, AdminAuthError, DOCUMENT_TYPES, type AdminDocument, updateAdminDocument, uploadAdminDocument } from '../../services/adminApi';
import iconModalUpload from '../../assets/figma/icon-modal-upload.svg';
import iconClose from '../../assets/figma/icon-close.svg';
import iconCloud from '../../assets/figma/icon-cloud.svg';
import iconFileOk from '../../assets/figma/icon-file-ok.svg';
import iconSave from '../../assets/figma/icon-save.svg';
import { SavingProgress } from './SavingProgress';

// Tải lên văn bản mới (API 15, Figma 162:3437) hoặc sửa thông tin văn bản (API 23)
const ACCEPT = '.pdf,.html,.htm,.txt'; // định dạng API 15 đọc được
const MAX_MB = 50;

interface Props {
  mode: 'upload' | 'edit';
  doc?: AdminDocument;
  onClose: () => void;
  onDone: (message: string) => void;
  onAuthError: () => void;
  // Trùng số hiệu khi tải lên: mở form sửa văn bản đã có
  onEditExisting?: (documentId: number) => void;
}

export const DocumentFormModal: React.FC<Props> = ({ mode, doc, onClose, onDone, onAuthError, onEditExisting }) => {
  const [file, setFile] = useState<File | null>(null);
  const [dragOver, setDragOver] = useState(false);
  const [title, setTitle] = useState(doc?.title || '');
  const [number, setNumber] = useState(doc?.document_number || '');
  // Giữ đúng loại hiện có, kể cả loại cũ nằm ngoài danh sách API cho phép chọn
  const [type, setType] = useState(doc?.document_type || 'Luật');
  const typeOptions = doc && !DOCUMENT_TYPES.includes(doc.document_type) ? [doc.document_type, ...DOCUMENT_TYPES] : DOCUMENT_TYPES;
  const [issued, setIssued] = useState(doc?.issued_date_iso || '');
  const [effective, setEffective] = useState(doc?.effective_date_iso || '');
  const [source, setSource] = useState(doc?.source_url || '');
  // Lĩnh vực cho bộ lọc phạm vi tra cứu ở trang Tư vấn; để trống thì văn bản được tìm ở mọi phạm vi
  const [category, setCategory] = useState(doc?.category || '');
  const [busy, setBusy] = useState(false);
  const [error, setError] = useState('');
  const [existingId, setExistingId] = useState<number | null>(null);
  const fileRef = useRef<HTMLInputElement>(null);
  const boxRef = useRef<HTMLDivElement>(null);

  useEffect(() => {
    const onKey = (e: KeyboardEvent) => e.key === 'Escape' && !busy && onClose();
    window.addEventListener('keydown', onKey);
    boxRef.current?.querySelector<HTMLInputElement>('input:not([type=file])')?.focus();
    return () => window.removeEventListener('keydown', onKey);
  }, [busy, onClose]);

  const pick = (f: File | undefined | null) => {
    if (!f) return;
    if (!/\.(pdf|html?|txt)$/i.test(f.name)) {
      setError('Chỉ hỗ trợ tệp PDF, HTML hoặc TXT.');
      return;
    }
    if (f.size > MAX_MB * 1024 * 1024) {
      setError(`Tệp lớn hơn ${MAX_MB} MB.`);
      return;
    }
    setError('');
    setFile(f);
    // Gợi ý tiêu đề từ tên tệp nếu chưa nhập
    if (!title.trim()) setTitle(f.name.replace(/\.[^.]+$/, '').replace(/[_-]+/g, ' ').trim());
  };

  const canSubmit = title.trim() && number.trim() && (mode === 'edit' || file) && !busy;

  const submit = async (e: React.FormEvent) => {
    e.preventDefault();
    if (!canSubmit) return;
    setBusy(true);
    setError('');
    setExistingId(null);
    try {
      if (mode === 'upload') {
        const form = new FormData();
        form.append('file', file as File);
        form.append('title', title.trim());
        form.append('number', number.trim());
        form.append('doc_type', type);
        if (issued) form.append('issued_date', issued);
        if (effective) form.append('effective_date', effective);
        if (source.trim()) form.append('source_url', source.trim());
        if (category) form.append('category', category);
        const res = await uploadAdminDocument(form);
        const ocr = res.extraction?.method === 'ocr' ? ' (đọc bằng OCR, nên rà lại nội dung)' : '';
        onDone(`${res.message}${ocr}`);
      } else if (doc) {
        await updateAdminDocument(doc.id, {
          title: title.trim(),
          document_number: number.trim(),
          // Chỉ gửi loại khi người dùng đổi: API 23 không nhận loại ngoài danh sách DOCUMENT_TYPES
          ...(type !== doc.document_type ? { document_type: type } : {}),
          issued_date: issued,
          effective_date: effective,
          source_url: source.trim(),
          category,
        });
        onDone(`Đã cập nhật thông tin văn bản ${number.trim()}.`);
      }
    } catch (err) {
      if (err instanceof AdminAuthError) {
        onAuthError();
        return;
      }
      setError((err as Error).message || 'Không lưu được văn bản.');
      const id = err instanceof AdminApiError && err.status === 409 ? Number(err.body?.document_id) : NaN;
      setExistingId(Number.isFinite(id) ? id : null);
      setBusy(false);
    }
  };

  const field = 'w-full rounded border border-law-border bg-law-bg px-[15px] py-[9px] text-xs leading-[18px] text-law-ink focus:border-law-blue focus:outline-none';
  const label = 'text-xs font-semibold leading-4 tracking-[0.24px] text-law-ink';
  const req = <span className="text-[#ba1a1a]">*</span>;

  return (
    <div className="fixed inset-0 z-50 flex items-center justify-center bg-law-ink/40 p-4" role="presentation" onMouseDown={(e) => e.target === e.currentTarget && !busy && onClose()}>
      <div
        ref={boxRef}
        role="dialog"
        aria-modal="true"
        aria-labelledby="doc-form-title"
        className="flex max-h-full w-full max-w-[672px] flex-col gap-5 overflow-y-auto rounded-lg border border-law-border/60 bg-white p-[25px] shadow-[0_25px_50px_-12px_rgba(0,0,0,0.25)]"
      >
        <div className="flex items-start justify-between gap-3 border-b border-law-border/40 pb-[13px]">
          <div className="flex flex-col gap-1">
            <h2 id="doc-form-title" className="flex items-center gap-2 font-serif text-xl font-semibold leading-7 tracking-[-0.5px] text-law-ink">
              <span className="flex size-8 items-center justify-center rounded bg-law-blue">
                <img src={iconModalUpload} alt="" width={13.333} height={16.667} />
              </span>
              {mode === 'upload' ? 'Tải lên văn bản pháp quy mới' : 'Sửa thông tin văn bản'}
            </h2>
            <p className="text-xs leading-[18px] text-law-muted">
              {mode === 'upload'
                ? 'Bổ sung văn bản quy phạm vào kho tri thức vector & cơ sở dữ liệu RAG.'
                : 'Sửa tiêu đề, số hiệu, loại, ngày và nguồn. Nội dung và các đoạn đã nhúng giữ nguyên.'}
            </p>
          </div>
          <button type="button" onClick={onClose} disabled={busy} className="rounded p-1.5 hover:bg-law-hover disabled:opacity-40" aria-label="Đóng (Esc)">
            <img src={iconClose} alt="" width={11.667} height={11.667} />
          </button>
        </div>

        <form onSubmit={submit} className="flex flex-col gap-4" noValidate>
          {mode === 'upload' && (
            <div
              onDragOver={(e) => {
                e.preventDefault();
                setDragOver(true);
              }}
              onDragLeave={() => setDragOver(false)}
              onDrop={(e) => {
                e.preventDefault();
                setDragOver(false);
                pick(e.dataTransfer.files?.[0]);
              }}
              className={`flex flex-col items-center gap-2 rounded border border-dashed p-[17px] text-center ${dragOver ? 'border-law-blue bg-law-chip' : 'border-law-subtle bg-law-surface/70'}`}
            >
              <span className="flex size-10 items-center justify-center rounded-xl bg-[#dfe9f7]">
                <img src={iconCloud} alt="" width={20.167} height={14.667} />
              </span>
              <p className="text-sm font-semibold leading-5 text-law-ink">
                Kéo thả hoặc{' '}
                <button type="button" onClick={() => fileRef.current?.click()} className="text-law-navy underline underline-offset-2">
                  chọn tệp
                </button>{' '}
                PDF / HTML / TXT
              </p>
              <p className="text-xs leading-[18px] text-law-muted">Tối đa {MAX_MB} MB. Hệ thống tự tách theo Điều/Khoản; PDF dạng ảnh scan được đọc bằng OCR.</p>
              <input ref={fileRef} type="file" accept={ACCEPT} className="sr-only" onChange={(e) => pick(e.target.files?.[0])} aria-label="Chọn tệp văn bản" />
              {file && (
                <span className="mt-1 flex items-center gap-2 rounded-sm border border-law-border/50 bg-[#dfe9f7] px-[13px] py-[5px] font-mono text-[10px] font-bold leading-[14px] tracking-[0.4px] text-law-navy">
                  <img src={iconFileOk} alt="" width={14.667} height={14} />
                  {file.name} ({(file.size / 1024 / 1024).toLocaleString('vi-VN', { maximumFractionDigits: 1 })} MB)
                </span>
              )}
            </div>
          )}

          <label className="flex flex-col gap-1.5">
            <span className={label}>Tiêu đề văn bản {req}</span>
            <input value={title} onChange={(e) => setTitle(e.target.value)} required className={field} placeholder="Luật Đất đai" />
          </label>
          <div className="grid grid-cols-1 gap-4 sm:grid-cols-2">
            <label className="flex flex-col gap-1.5">
              <span className={label}>Số hiệu văn bản {req}</span>
              <input value={number} onChange={(e) => setNumber(e.target.value)} required className={`${field} font-mono`} placeholder="31/2024/QH15" />
            </label>
            <label className="flex flex-col gap-1.5">
              <span className={label}>Loại văn bản {req}</span>
              <select value={type} onChange={(e) => setType(e.target.value)} className={field}>
                {typeOptions.map((t) => (
                  <option key={t}>{t}</option>
                ))}
              </select>
            </label>
            <label className="flex flex-col gap-1.5 sm:col-span-2">
              <span className={label}>Lĩnh vực</span>
              <select value={category} onChange={(e) => setCategory(e.target.value)} className={field}>
                <option value="">Chưa phân loại (tìm ở mọi phạm vi)</option>
                <option value="Hộ tịch">Hộ tịch</option>
                <option value="Đất đai">Đất đai</option>
                <option value="Lao động">Lao động – BHXH</option>
              </select>
              <span className="text-[11px] leading-4 text-law-subtle">Dùng cho bộ lọc phạm vi tra cứu ở trang Tư vấn.</span>
            </label>
            <label className="flex flex-col gap-1.5">
              <span className={label}>Ngày ban hành</span>
              <input type="date" value={issued} onChange={(e) => setIssued(e.target.value)} className={field} />
            </label>
            <label className="flex flex-col gap-1.5">
              <span className={label}>Ngày có hiệu lực</span>
              <input type="date" value={effective} onChange={(e) => setEffective(e.target.value)} className={field} />
            </label>
          </div>
          <label className="flex flex-col gap-1.5">
            <span className={label}>Liên kết nguồn (vbpl.vn)</span>
            <input type="url" value={source} onChange={(e) => setSource(e.target.value)} className={field} placeholder="https://vbpl.vn/..." />
          </label>

          {mode === 'upload' && (
            <p className="rounded bg-law-surface p-3 text-xs font-semibold leading-[18px] text-law-navy">
              Sau khi tải lên, hệ thống tách theo Điều/Khoản và tạo vector embedding ngay (mô hình BAAI/bge-m3). Văn bản dài có thể mất vài phút; nếu tạo vector lỗi, văn bản không được lưu.
            </p>
          )}

          {error && (
            <div className="flex flex-wrap items-center justify-between gap-2 rounded bg-red-50 px-3 py-2 text-xs text-red-800" role="alert">
              <span>{error}</span>
              {existingId != null && onEditExisting && (
                <button type="button" onClick={() => onEditExisting(existingId)} className="rounded bg-white px-2.5 py-1 font-semibold text-law-navy hover:bg-law-hover">
                  Sửa văn bản đã có
                </button>
              )}
            </div>
          )}

          {busy && mode === 'upload' && (
            <SavingProgress
              title="Đang tải lên và xử lý văn bản…"
              steps={[
                'Đọc nội dung tệp (PDF/HTML; PDF ảnh scan được đọc bằng OCR)',
                'Cắt văn bản theo từng Điều/Khoản',
                'Sinh vector BGE-M3 cho từng đoạn',
                'Lưu vào kho tra cứu (pgvector) để trợ lý dùng ngay',
              ]}
            />
          )}

          <div className="flex items-center justify-end gap-3 border-t border-law-border/40 pt-5">
            <button type="button" onClick={onClose} disabled={busy} className="rounded border border-[#e2e8f0] px-4 py-2 text-xs font-medium leading-4 tracking-[0.24px] text-law-muted hover:bg-law-hover disabled:opacity-40">
              Hủy
            </button>
            <button type="submit" disabled={!canSubmit} className="flex items-center gap-2 rounded-sm bg-law-navy px-4 py-2 text-sm font-medium leading-5 text-white drop-shadow-[0_1px_1px_rgba(0,0,0,0.05)] hover:bg-law-navy-hover disabled:opacity-50">
              <img src={iconSave} alt="" width={13.5} height={13.5} />
              {busy ? (mode === 'upload' ? 'Đang trích xuất & nhúng vector…' : 'Đang lưu…') : mode === 'upload' ? 'Bắt đầu tải lên & Xử lý' : 'Lưu thay đổi'}
            </button>
          </div>
        </form>
      </div>
    </div>
  );
};
