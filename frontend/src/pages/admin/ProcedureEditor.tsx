import React, { useEffect, useLayoutEffect, useMemo, useRef, useState } from 'react';
import type { ProcedureDetailItem } from '../../types';
import { fetchProcedureDetail } from '../../services/api';
import {
  AdminApiError,
  AdminAuthError,
  PROCEDURE_CATEGORIES,
  PROCEDURE_LEVELS,
  type ProcedurePayload,
  type ProcedureStepInput,
  createAdminProcedure,
  updateAdminProcedure,
} from '../../services/adminApi';
import { DocsGroupEditor } from './DocsGroupEditor';
import { parseDocGroups } from '../../utils/procedures';
import iconClose from '../../assets/figma/icon-close.svg';
import iconSave from '../../assets/figma/icon-save.svg';
import { SavingProgress } from './SavingProgress';

// Cột phải: sửa / thêm thủ tục (Figma 73:5268). API 19 sửa, API 18 thêm; chỉ gửi trường đã đổi để
// không ghi đè dữ liệu Cổng DVC (văn bản hồ sơ có tiêu đề nhóm, các bước nhiều dòng).
type TextKey = 'name' | 'procedure_code' | 'category' | 'level' | 'submission_place' | 'processing_time' | 'fee' | 'description' | 'legal_basis' | 'required_documents';
type Form = Record<TextKey, string> & { steps: ProcedureStepInput[] };

type SectionKey = 'basic' | 'docs' | 'steps' | 'legal';
const SECTION_ORDER: SectionKey[] = ['basic', 'docs', 'steps', 'legal'];
const SECTION_LABEL: Record<SectionKey, string> = { basic: 'Thông tin cơ bản', docs: 'Thành phần hồ sơ', steps: 'Trình tự giải quyết', legal: 'Căn cứ pháp lý' };
const SECTION_FIELDS: Record<SectionKey, (TextKey | 'steps')[]> = {
  basic: ['name', 'procedure_code', 'category', 'level', 'submission_place', 'processing_time', 'fee', 'description'],
  docs: ['required_documents'],
  steps: ['steps'],
  legal: ['legal_basis'],
};

// Tách bước: theo "Bước N:" trong nội dung, hoặc theo từng đoạn "- " khi Cổng DVC dồn cả trình tự vào một bước.
// Nội dung mỗi bước giữ nguyên văn; tiêu đề lấy mệnh đề đầu (tối đa 80 ký tự như server).
const stepTitle = (text: string) => {
  const t = text.replace(/^[-+•]\s*/, '').replace(/^\d{1,2}[.)]\s+/, '').replace(/\s+/g, ' ').trim();
  const cut = t.search(/[.;:](\s|$)/);
  const head = cut > 0 ? t.slice(0, cut) : t;
  return head.length > 80 ? `${head.slice(0, 79).replace(/\s+\S*$/, '')}…` : head;
};
function splitSteps(steps: ProcedureStepInput[]): ProcedureStepInput[] {
  const out: ProcedureStepInput[] = [];
  for (const st of steps) {
    const text = (st.description || st.title || '').trim();
    let parts = text.split(/(?:^|\n)\s*Bước\s*\d+\s*[:.]\s*/i).map((x) => x.trim()).filter(Boolean);
    if (parts.length <= 1) {
      const paras: string[] = [];
      for (const line of text.split('\n')) {
        if (/^-\s/.test(line.trim()) || !paras.length) paras.push(line.trim());
        else paras[paras.length - 1] += `\n${line.trim()}`;
      }
      parts = paras.map((x) => x.replace(/^-\s*/, '').trim()).filter(Boolean);
    }
    if (parts.length <= 1) out.push(st);
    else parts.forEach((part) => out.push({ title: stepTitle(part), description: part, note: '' }));
  }
  return out;
}

const EMPTY: Form = {
  name: '', procedure_code: '', category: 'Hộ tịch', level: 'Cấp Xã', submission_place: '', processing_time: '', fee: '',
  description: '', legal_basis: '', required_documents: '', steps: [],
};

const fromDetail = (p: ProcedureDetailItem): Form => ({
  name: p.name || '',
  procedure_code: p.procedure_code || '',
  category: p.category || 'Khác',
  level: p.level || '',
  submission_place: p.submission_place || '',
  processing_time: p.processing_time || '',
  fee: p.fee || '',
  description: p.description || '',
  legal_basis: p.legal_basis_text || '',
  required_documents: p.required_documents || '',
  steps: (p.steps || []).map((s) => ({ title: s.title || '', description: s.description || '', note: s.note || '' })),
});

interface Props {
  procedureId: number | null; // null = thêm mới
  onClose: () => void;
  onSaved: (message: string, id: number) => void;
  onDirtyChange: (dirty: boolean) => void;
  onAuthError: () => void;
  expanded?: boolean;
  onToggleExpand?: () => void;
}

export const ProcedureEditor: React.FC<Props> = ({ procedureId, onClose, onSaved, onDirtyChange, onAuthError, expanded, onToggleExpand }) => {
  const isNew = procedureId == null;
  const [initial, setInitial] = useState<Form | null>(isNew ? EMPTY : null);
  const [form, setForm] = useState<Form>(EMPTY);
  const [loadError, setLoadError] = useState('');
  const [busy, setBusy] = useState(false);
  const [error, setError] = useState('');
  const [warning, setWarning] = useState('');

  // Đổi thủ tục đang sửa: tải lại dữ liệu (điều chỉnh khi render để không gọi setState trong effect)
  const [loadedFor, setLoadedFor] = useState<number | null | undefined>(undefined);
  if (loadedFor !== procedureId) {
    setLoadedFor(procedureId);
    setError('');
    setWarning('');
    setLoadError('');
    if (isNew) {
      setInitial(EMPTY);
      setForm(EMPTY);
    } else {
      setInitial(null);
    }
  }

  useEffect(() => {
    if (procedureId == null) return;
    let alive = true;
    fetchProcedureDetail(procedureId)
      .then((p) => {
        if (!alive) return;
        if (!p) {
          setLoadError('Không tải được thủ tục.');
          return;
        }
        const f = fromDetail(p);
        setInitial(f);
        setForm(f);
      })
      .catch(() => alive && setLoadError('Không tải được thủ tục.'));
    return () => {
      alive = false;
    };
  }, [procedureId]);

  // Các trường đã đổi so với lúc tải
  const changed = useMemo(() => {
    if (!initial) return [] as (TextKey | 'steps')[];
    const keys = (Object.keys(EMPTY) as (TextKey | 'steps')[]).filter((k) =>
      k === 'steps' ? JSON.stringify(form.steps) !== JSON.stringify(initial.steps) : form[k as TextKey] !== initial[k as TextKey],
    );
    return keys;
  }, [form, initial]);
  const dirty = changed.length > 0;
  useEffect(() => onDirtyChange(dirty), [dirty, onDirtyChange]);

  const splitCandidate = useMemo(() => splitSteps(form.steps), [form.steps]);

  // Mục đang xem khi phóng to
  const [section, setSection] = useState<SectionKey>('basic');
  const scrollRef = useRef<HTMLDivElement>(null);
  const goSection = (k: SectionKey) => {
    setSection(k);
    scrollRef.current?.scrollTo({ top: 0 });
  };
  const sectionDirty = (k: SectionKey) => SECTION_FIELDS[k].some((f) => changed.includes(f));
  const sectionSummary = (k: SectionKey) => {
    if (k === 'basic') return [form.category, form.level].filter(Boolean).join(' · ') || 'Tên, lĩnh vực, lệ phí, thời hạn';
    if (k === 'docs') {
      const g = parseDocGroups(form.required_documents);
      return g.length ? `${g.filter((x) => !x.isNote).length} nhóm · ${g.reduce((n, x) => n + (x.isNote ? 0 : x.items.length), 0)} giấy tờ` : 'Chưa có giấy tờ';
    }
    if (k === 'steps') return form.steps.length ? `${form.steps.length} bước` : 'Chưa có bước';
    return form.legal_basis.trim() ? `${form.legal_basis.split('\n').filter(Boolean).length} dòng` : 'Chưa ghi';
  };

  // Esc thu nhỏ khi đang phóng to
  useEffect(() => {
    if (!expanded || !onToggleExpand) return;
    const onKey = (e: KeyboardEvent) => e.key === 'Escape' && onToggleExpand();
    window.addEventListener('keydown', onKey);
    return () => window.removeEventListener('keydown', onKey);
  }, [expanded, onToggleExpand]);

  const set = (k: TextKey) => (e: React.ChangeEvent<HTMLInputElement | HTMLTextAreaElement | HTMLSelectElement>) => setForm((f) => ({ ...f, [k]: e.target.value }));
  const setStep = (i: number, patch: Partial<ProcedureStepInput>) =>
    setForm((f) => ({ ...f, steps: f.steps.map((s, j) => (j === i ? { ...s, ...patch } : s)) }));
  const moveStep = (i: number, d: -1 | 1) =>
    setForm((f) => {
      const steps = [...f.steps];
      const j = i + d;
      if (j < 0 || j >= steps.length) return f;
      [steps[i], steps[j]] = [steps[j], steps[i]];
      return { ...f, steps };
    });

  const save = async () => {
    if (!form.name.trim() || (isNew && !form.procedure_code.trim())) {
      setError(isNew ? 'Cần nhập tên thủ tục và mã TTHC.' : 'Tên thủ tục không được để trống.');
      return;
    }
    if (form.steps.some((s) => !s.title.trim() && !s.description.trim())) {
      setError('Có bước đang trống. Nhập nội dung hoặc xóa bước đó.');
      return;
    }
    setBusy(true);
    setError('');
    setWarning('');
    const payload: ProcedurePayload = {};
    for (const k of isNew ? (Object.keys(EMPTY) as (TextKey | 'steps')[]) : changed) {
      if (k === 'steps') {
        if (!isNew || form.steps.length) payload.steps = form.steps.map((s) => ({ title: s.title.trim(), description: s.description.trim(), note: s.note?.trim() || '' }));
      } else if (k !== 'procedure_code' || isNew) {
        payload[k] = form[k].trim();
      }
    }
    try {
      const res = isNew ? await createAdminProcedure(payload) : await updateAdminProcedure(procedureId as number, payload);
      const id = isNew ? (res as { id: number }).id : (procedureId as number);
      if (res.index_status === 'embedding_failed') setWarning(res.index_error || 'Đã lưu nhưng chưa cập nhật được dữ liệu tra cứu. Vui lòng lưu lại sau.');
      setInitial(form);
      setBusy(false);
      onSaved(
        `${isNew ? 'Đã thêm' : 'Đã lưu'} thủ tục ${form.procedure_code || ''}${res.index_status === 'embedded_success' ? ` · ${res.total_chunks} đoạn tra cứu đã cập nhật` : ''}.`,
        id,
      );
    } catch (e) {
      setBusy(false);
      if (e instanceof AdminAuthError) onAuthError();
      else setError(e instanceof AdminApiError || e instanceof Error ? e.message : 'Không lưu được thủ tục.');
    }
  };

  const label = 'text-[10px] font-semibold uppercase leading-[14px] tracking-[0.4px] text-law-muted';
  const input = 'w-full rounded-sm bg-law-surface px-3 py-2 text-xs leading-[18px] text-law-ink focus:outline-none focus:ring-1 focus:ring-law-blue/50';
  const levels = form.level && !PROCEDURE_LEVELS.includes(form.level) ? [form.level, ...PROCEDURE_LEVELS] : PROCEDURE_LEVELS;
  const cats = form.category && !PROCEDURE_CATEGORIES.includes(form.category) ? [form.category, ...PROCEDURE_CATEGORIES] : PROCEDURE_CATEGORIES;

  return (
    <aside className="flex h-full min-h-0 flex-col overflow-hidden rounded-lg bg-white shadow-law-panel ring-1 ring-law-border/40" aria-label={isNew ? 'Thêm thủ tục' : 'Sửa thủ tục'}>
      <div className="flex items-start justify-between gap-3 bg-law-surface/70 p-5">
        <div className="flex min-w-0 flex-col gap-1">
          <span className="flex items-center gap-2">
            <span className={`rounded-sm px-2 py-0.5 text-[10px] font-medium tracking-[0.4px] ${dirty ? 'bg-[#ffdea6] text-[#271900]' : 'bg-law-chip text-law-navy'}`}>
              {busy ? 'Đang lưu…' : dirty ? 'Có thay đổi chưa lưu' : isNew ? 'Thủ tục mới' : 'Đã đồng bộ'}
            </span>
            {!isNew && <span className="text-[10px] font-bold tracking-[0.4px] text-law-muted">{form.procedure_code}</span>}
          </span>
          <h2 className="line-clamp-2 font-serif text-lg font-medium leading-7 text-law-ink" title={form.name}>
            {isNew ? 'Thêm thủ tục mới' : `Chỉnh sửa thủ tục: ${initial?.name || '…'}`}
          </h2>
        </div>
        <span className="flex shrink-0 items-center gap-1">
          {onToggleExpand && (
            <button
              type="button"
              onClick={onToggleExpand}
              className="flex size-8 items-center justify-center rounded text-law-muted hover:bg-law-hover hover:text-law-navy"
              title={expanded ? 'Thu nhỏ (Esc)' : 'Phóng to khung sửa'}
              aria-label={expanded ? 'Thu nhỏ khung sửa' : 'Phóng to khung sửa'}
              aria-pressed={expanded}
            >
              {expanded ? (
                <svg width="15" height="15" viewBox="0 0 24 24" aria-hidden="true"><path fill="currentColor" d="M8 19v-3H5v-2h5v5H8Zm6 0v-5h5v2h-3v3h-2ZM5 10V8h3V5h2v5H5Zm9 0V5h2v3h3v2h-5Z" /></svg>
              ) : (
                <svg width="15" height="15" viewBox="0 0 24 24" aria-hidden="true"><path fill="currentColor" d="M5 19v-5h2v3h3v2H5Zm0-9V5h5v2H7v3H5Zm9 9v-2h3v-3h2v5h-5Zm3-9V7h-3V5h5v5h-2Z" /></svg>
              )}
            </button>
          )}
          <button type="button" onClick={onClose} className="flex size-8 items-center justify-center rounded hover:bg-law-hover" aria-label="Đóng khung sửa">
            <img src={iconClose} alt="" width={11.667} height={11.667} />
          </button>
        </span>
      </div>

      <div ref={scrollRef} className="min-h-0 flex-1 overflow-y-auto p-5">
        {loadError && <p className="rounded bg-red-50 px-3 py-2 text-xs text-red-800">{loadError}</p>}
        {!initial && !loadError && <p className="text-sm text-law-muted" role="status">Đang tải thủ tục…</p>}
        {initial && (() => {
          const blocks: Record<SectionKey, React.ReactNode> = {
            basic: (
            <section className="flex flex-col gap-3.5">
              <h3 className="text-base font-semibold text-law-ink">Thông tin cơ bản</h3>
              <label className="flex flex-col gap-1">
                <span className={label}>Tên thủ tục chính thức</span>
                <Area grow={!!expanded} value={form.name} onChange={set('name')} rows={2} className={`${input} resize-y`} />
              </label>
              {isNew && (
                <label className="flex flex-col gap-1">
                  <span className={label}>Mã TTHC (bắt buộc, không đổi được sau khi tạo)</span>
                  <input value={form.procedure_code} onChange={set('procedure_code')} placeholder="1.000894" className={`${input} font-mono`} />
                </label>
              )}
              <div className="grid grid-cols-2 gap-3">
                <label className="flex flex-col gap-1">
                  <span className={label}>Lĩnh vực</span>
                  <select value={form.category} onChange={set('category')} className={input}>
                    {cats.map((c) => <option key={c}>{c}</option>)}
                  </select>
                </label>
                <label className="flex flex-col gap-1">
                  <span className={label}>Cấp thực hiện</span>
                  <select value={form.level} onChange={set('level')} className={input}>
                    {!form.level && <option value="">Chưa ghi</option>}
                    {levels.map((l) => <option key={l}>{l}</option>)}
                  </select>
                </label>
              </div>
              <label className="flex flex-col gap-1">
                <span className={label}>Cơ quan thực hiện / nơi tiếp nhận hồ sơ</span>
                <Area grow={!!expanded} value={form.submission_place} onChange={set('submission_place')} rows={3} className={`${input} resize-y`} />
              </label>
              <div className="grid grid-cols-1 gap-3 sm:grid-cols-2">
                <label className="flex flex-col gap-1">
                  <span className={label}>Thời hạn giải quyết</span>
                  <Area grow={!!expanded} value={form.processing_time} onChange={set('processing_time')} rows={3} className={`${input} resize-y`} />
                </label>
                <label className="flex flex-col gap-1">
                  <span className={label}>Lệ phí giải quyết</span>
                  <Area grow={!!expanded} value={form.fee} onChange={set('fee')} rows={3} className={`${input} resize-y`} />
                </label>
              </div>
              <label className="flex flex-col gap-1">
                <span className={label}>Mô tả (đối tượng, kết quả thực hiện)</span>
                <Area grow={!!expanded} value={form.description} onChange={set('description')} rows={3} className={`${input} resize-y`} />
              </label>
            </section>
            ),
            docs: (
            <DocsGroupEditor
              key={loadedFor ?? 'new'}
              value={form.required_documents}
              onChange={(text) => setForm((f) => ({ ...f, required_documents: text }))}
              expanded={!!expanded}
            />
            ),
            steps: (
            <section className="flex flex-col gap-3">
              <div className="flex items-center justify-between">
                <h3 className="text-base font-semibold text-law-ink">Trình tự giải quyết</h3>
                <button
                  type="button"
                  onClick={() => setForm((f) => ({ ...f, steps: [...f.steps, { title: '', description: '', note: '' }] }))}
                  className="rounded-sm bg-law-chip px-2.5 py-1 text-[10px] font-semibold tracking-[0.4px] text-law-navy hover:bg-law-hover"
                >
                  + Thêm bước mới
                </button>
              </div>
              {!form.steps.length && <p className="text-xs text-law-subtle">Chưa có bước nào.</p>}
              {splitCandidate.length > form.steps.length && (
                <div className="flex flex-wrap items-center justify-between gap-2 rounded bg-law-amber-bg px-3 py-2 text-xs text-law-amber-text">
                  <span>Nội dung đang dồn {form.steps.length} bước, có thể tách thành {splitCandidate.length} bước như trang công dân hiển thị.</span>
                  <button type="button" onClick={() => setForm((f) => ({ ...f, steps: splitSteps(f.steps) }))} className="rounded bg-white px-2.5 py-1 font-semibold text-law-navy hover:bg-law-hover">
                    Tách thành các bước
                  </button>
                </div>
              )}
              <ol className="relative flex flex-col gap-3">
                {form.steps.map((s, i) => (
                  <li key={i} className="flex gap-3">
                    <span className="flex size-7 shrink-0 items-center justify-center rounded-xl bg-law-navy text-[10px] font-semibold text-white">{i + 1}</span>
                    <div className="flex min-w-0 flex-1 flex-col gap-1.5 rounded-sm bg-law-surface p-2.5">
                      <input value={s.title} onChange={(e) => setStep(i, { title: e.target.value })} placeholder="Tiêu đề bước" className="w-full rounded-sm bg-white px-2 py-1 text-[13px] font-semibold text-law-ink focus:outline-none focus:ring-1 focus:ring-law-blue/50" />
                      <Area grow={!!expanded} value={s.description} onChange={(e) => setStep(i, { description: e.target.value })} rows={3} placeholder="Nội dung chi tiết" className="w-full resize-y rounded-sm bg-white px-2 py-1 text-xs leading-[18px] text-law-muted focus:outline-none focus:ring-1 focus:ring-law-blue/50" />
                      <span className="flex justify-end gap-1 text-[10px] font-semibold">
                        <button type="button" onClick={() => moveStep(i, -1)} disabled={i === 0} className="rounded px-1.5 py-0.5 text-law-muted hover:bg-white disabled:opacity-30" aria-label={`Đưa bước ${i + 1} lên`}>↑</button>
                        <button type="button" onClick={() => moveStep(i, 1)} disabled={i === form.steps.length - 1} className="rounded px-1.5 py-0.5 text-law-muted hover:bg-white disabled:opacity-30" aria-label={`Đưa bước ${i + 1} xuống`}>↓</button>
                        <button type="button" onClick={() => setForm((f) => ({ ...f, steps: f.steps.filter((_, j) => j !== i) }))} className="rounded px-1.5 py-0.5 text-red-700 hover:bg-red-50">Xóa bước</button>
                      </span>
                    </div>
                  </li>
                ))}
              </ol>
            </section>
            ),
            legal: (
            <section className="flex flex-col gap-3.5">
              <h3 className="text-base font-semibold text-law-ink">Căn cứ pháp lý</h3>
            <label className="flex flex-col gap-1">
              <span className={label}>Căn cứ pháp lý (văn bản)</span>
              <Area grow={!!expanded} value={form.legal_basis} onChange={set('legal_basis')} rows={3} className={`${input} resize-y`} />
            </label>
            </section>
            ),
          };
          if (!expanded) return <div className="flex flex-col gap-6">{SECTION_ORDER.map((k) => <React.Fragment key={k}>{blocks[k]}</React.Fragment>)}</div>;
          // Phóng to: mục lục bên trái (đứng yên), chỉ hiện một mục bên phải để không có khoảng trống lệch giữa các cột
          return (
            <div className="grid grid-cols-1 gap-6 md:grid-cols-[220px_minmax(0,1fr)]">
              <nav aria-label="Các phần của thủ tục" className="flex flex-col gap-1 self-start md:sticky md:top-0">
                {SECTION_ORDER.map((k) => (
                  <button
                    key={k}
                    type="button"
                    onClick={() => goSection(k)}
                    aria-current={section === k ? 'true' : undefined}
                    className={`flex flex-col items-start gap-0.5 rounded px-3 py-2.5 text-left ${section === k ? 'bg-law-chip text-law-navy ring-1 ring-law-border/50' : 'text-law-muted hover:bg-law-bg'}`}
                  >
                    <span className="flex w-full items-center justify-between gap-2 text-[13px] font-semibold">
                      {SECTION_LABEL[k]}
                      {sectionDirty(k) && <span className="size-2 shrink-0 rounded-full bg-law-amber" title="Có thay đổi chưa lưu" aria-label="có thay đổi chưa lưu" />}
                    </span>
                    <span className="text-[10px] font-medium text-law-subtle">{sectionSummary(k)}</span>
                  </button>
                ))}
              </nav>
              <div className="min-w-0 max-w-[860px]">{blocks[section]}</div>
            </div>
          );
        })()}
      </div>

      <div className="flex flex-col gap-2 bg-law-surface p-4">
        {error && <p className="rounded bg-red-50 px-3 py-2 text-xs text-red-800" role="alert">{error}</p>}
        {warning && <p className="rounded bg-law-amber-bg px-3 py-2 text-xs text-law-amber-text" role="status">{warning}</p>}
        <div className="flex items-center gap-3">
          <button type="button" onClick={() => initial && setForm(initial)} disabled={!dirty || busy} className="rounded-sm bg-law-chip px-3.5 py-2 text-sm font-medium text-law-ink hover:bg-law-hover disabled:opacity-40">
            Hủy thay đổi
          </button>
          <button type="button" onClick={save} disabled={busy || !initial || (!isNew && !dirty)} className="flex flex-1 items-center justify-center gap-2 rounded-sm bg-law-navy px-4 py-2 text-sm font-medium text-white hover:bg-law-navy-hover disabled:opacity-50">
            <img src={iconSave} alt="" width={13.5} height={13.5} />
            {busy ? 'Đang lưu…' : isNew ? 'Thêm thủ tục' : 'Lưu thay đổi'}
          </button>
        </div>
        {busy ? (
          <SavingProgress
            title={isNew ? 'Đang thêm thủ tục và cập nhật dữ liệu tra cứu…' : 'Đang lưu và cập nhật dữ liệu tra cứu…'}
            steps={[
              'Lưu thông tin thủ tục, các bước thực hiện và thành phần hồ sơ',
              'Cắt lại thành các đoạn tra cứu (trình tự, hồ sơ, lệ phí, thời hạn, cơ quan…)',
              'Sinh vector BGE-M3 cho từng đoạn',
              'Thay các đoạn cũ trong kho tra cứu để trợ lý trả lời theo nội dung mới',
            ]}
          />
        ) : (
          <p className="text-center text-[10px] font-semibold tracking-[0.4px] text-law-muted">
            Sau khi lưu, hệ thống dựng lại các đoạn tra cứu (chunk) để trợ lý trả lời theo nội dung mới.
          </p>
        )}
      </div>
    </aside>
  );
};

// Ô văn bản: khi khung sửa phóng to thì tự giãn theo nội dung (hiện hết chữ, không cuộn trong ô);
// khi thu nhỏ giữ số dòng cố định và cho kéo giãn tay.
const Area: React.FC<React.TextareaHTMLAttributes<HTMLTextAreaElement> & { grow: boolean }> = ({ grow, className = '', ...rest }) => {
  const ref = useRef<HTMLTextAreaElement>(null);
  useLayoutEffect(() => {
    const el = ref.current;
    if (!el) return;
    if (!grow) {
      el.style.height = '';
      return;
    }
    el.style.height = 'auto';
    el.style.height = `${el.scrollHeight + 2}px`;
  }, [grow, rest.value]);
  return <textarea ref={ref} {...rest} className={grow ? `${className.replace(/resize-y/g, '')} resize-none overflow-hidden` : className} />;
};
