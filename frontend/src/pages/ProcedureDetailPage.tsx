import React, { useEffect, useMemo, useState } from 'react';
import { Link, useLocation, useNavigate, useParams } from 'react-router-dom';
import type { ProcedureDetailItem } from '../types';
import { fetchProcedureDetail } from '../services/api';
import {
  type DocGroup,
  displayName,
  hasMultipleDurations,
  levelTags,
  parseDocGroups,
  parseSteps,
  shortDescription,
  shortDuration,
  shortFee,
  splitPlace,
} from '../utils/procedures';
import iconBack from '../assets/figma/icon-back.svg';
import iconSparkle from '../assets/figma/icon-sparkle.svg';
import iconAgency from '../assets/figma/icon-agency.svg';
import iconInbox from '../assets/figma/icon-inbox.svg';
import iconFee from '../assets/figma/icon-fee.svg';
import iconDeadline from '../assets/figma/icon-deadline.svg';
import iconScopeInfo from '../assets/figma/icon-scope-info.svg';
import iconNote from '../assets/figma/icon-note.svg';
import iconCtaBadge from '../assets/figma/icon-cta-badge.svg';
import iconArrowCta from '../assets/figma/icon-arrow-cta.svg';
import iconArrowNavy from '../assets/figma/icon-arrow-navy.svg';
import iconExternalSm from '../assets/figma/icon-external-sm.svg';

// Trang chi tiết thủ tục (Figma 58:357; bản địa phương 230:2)
const GROUP_COLORS = ['bg-law-blue', 'bg-[#325f9c]', 'bg-[#773e00]', 'bg-law-navy'];
const STEP_COLORS = ['bg-law-navy', 'bg-law-blue', 'bg-[#325f9c]', 'bg-[#773e00]'];
const ITEMS_PREVIEW = 6;
const pad2 = (n: number) => String(n).padStart(2, '0');

export function ProcedureDetailPage() {
  const { procedureId } = useParams();
  const location = useLocation();
  const navigate = useNavigate();
  // Kết quả gắn với id đã tải: đổi id thì tự về trạng thái đang tải, không cần setState trong effect
  const [loaded, setLoaded] = useState<{ id: string; proc: ProcedureDetailItem | null } | null>(null);
  const proc = loaded && loaded.id === procedureId ? loaded.proc : null;
  const state: 'loading' | 'ok' | 'missing' = loaded?.id !== procedureId ? 'loading' : proc ? 'ok' : 'missing';
  // Quay lại đúng bộ lọc đang dùng ở trang danh sách
  const backTo = (location.state as { from?: string } | null)?.from || '/thu-tuc';

  useEffect(() => {
    let alive = true;
    const id = procedureId || '';
    fetchProcedureDetail(Number(id))
      .then((p) => alive && setLoaded({ id, proc: p }))
      .catch(() => alive && setLoaded({ id, proc: null }));
    return () => {
      alive = false;
    };
  }, [procedureId]);

  if (state !== 'ok' || !proc) {
    return (
      <div className="h-full overflow-y-auto">
        <main className="mx-auto max-w-[1200px] px-4 py-10 sm:px-10">
          <Link to={backTo} className="flex items-center gap-1 text-xs font-medium text-law-navy hover:underline">
            <img src={iconBack} alt="" width={10.667} height={10.667} />
            Quay lại danh sách thủ tục
          </Link>
          <p className="mt-6 text-sm text-law-muted" role="status">
            {state === 'loading' ? 'Đang tải thủ tục…' : 'Không tìm thấy thủ tục này hoặc không tải được dữ liệu.'}
          </p>
        </main>
      </div>
    );
  }

  const name = displayName(proc.name, proc.issuing_authority);
  // Tên thủ tục trên Cổng DVC có thể dài vài trăm ký tự: rút gọn khi đưa vào câu hỏi
  const shortName = name.length > 90 ? `${name.slice(0, 88).replace(/\s+\S*$/, '')}…` : name;
  const subject = /^thủ tục/i.test(shortName) ? shortName : `Thủ tục ${shortName.charAt(0).toLowerCase()}${shortName.slice(1)}`;
  const askAssistant = (question?: string) =>
    navigate('/', { state: { draft: question || `${subject} (mã ${proc.procedure_code}) cần những giấy tờ gì và nộp ở đâu?` } });

  return (
    <div className="h-full overflow-y-auto">
      <main className="mx-auto flex w-full max-w-[1280px] flex-col gap-8 px-4 pb-12 pt-6 text-justify sm:px-10">
        {/* Điều hướng */}
        <div className="flex flex-wrap items-center justify-between gap-2">
          <nav aria-label="Đường dẫn" className="flex min-w-0 flex-wrap items-center gap-1.5 text-xs font-medium leading-4">
            <Link to={backTo} className="flex items-center gap-1 text-law-navy hover:underline">
              <img src={iconBack} alt="" width={10.667} height={10.667} />
              Quay lại danh sách thủ tục
            </Link>
            <span className="text-law-subtle">/</span>
            <span className="text-law-muted">Thủ tục hành chính</span>
            <span className="text-law-subtle">/</span>
            <span className="text-law-muted">{proc.category}</span>
          </nav>
          <div className="flex items-center gap-2">
            {proc.source_url && (
              <a href={proc.source_url} target="_blank" rel="noreferrer" className="flex items-center gap-1 text-xs font-medium text-law-navy hover:underline">
                Xem trên Cổng DVC
                <img src={iconExternalSm} alt="" width={10.5} height={10.5} />
              </a>
            )}
            <span className="rounded-xl bg-law-chip px-2.5 py-0.5 text-[10px] font-semibold uppercase leading-[14px] tracking-[0.5px] text-law-muted">
              Mã TTHC: {proc.procedure_code}
            </span>
          </div>
        </div>

        <HeaderCard proc={proc} name={name} onAsk={() => askAssistant()} />
        <SummaryStrip proc={proc} />

        <SectionDivider />
        <DocumentsSection proc={proc} />

        <SectionDivider />
        <StepsSection proc={proc} />

        {!!proc.legal_documents.length && (
          <>
            <SectionDivider />
            <LegalSection proc={proc} />
          </>
        )}

        <SectionDivider />
        <AskBanner subject={subject} onAsk={askAssistant} />
      </main>
    </div>
  );
}

/* ---------- Phần đầu ---------- */
const HeaderCard: React.FC<{ proc: ProcedureDetailItem; name: string; onAsk: () => void }> = ({ proc, name, onAsk }) => {
  const desc = shortDescription(proc.description);
  // Ghi chú khi cấp thực hiện khác Cổng DVC (vd. Cổng ghi cấp ban hành quyết định thay vì cấp giải quyết)
  const levelNote = (proc.description || '').match(/^Cấp thực hiện:\s*([^\n]+)/m)?.[1];
  return (
    <section className="flex flex-col gap-6 rounded-lg bg-white p-6 drop-shadow-[0_1px_1px_rgba(0,0,0,0.05)] sm:p-10 lg:flex-row lg:items-center">
      <div className="flex min-w-0 flex-1 flex-col gap-3">
        <div className="flex flex-wrap items-center gap-1.5">
          {levelTags(proc.level).map((l) => (
            <span key={l} className="rounded-sm bg-[#d5e3ff] px-2 py-0.5 text-[10px] font-semibold uppercase leading-[14px] tracking-[0.5px] text-[#001b3c]">{l}</span>
          ))}
          <span className="rounded-sm bg-law-chip px-2 py-0.5 text-[10px] font-semibold uppercase leading-[14px] tracking-[0.5px] text-law-muted">{proc.category}</span>
          {proc.is_local ? (
            <span className="flex items-center gap-1 rounded-sm bg-[#fffbeb] px-2 py-0.5 text-[10px] font-semibold leading-[14px] text-[#92400e]">
              <span className="size-1.5 rounded-full bg-[#b45309]" aria-hidden="true" />
              Bản địa phương
            </span>
          ) : (
            <span className="flex items-center gap-1 rounded-sm bg-[#dfe9f7] px-2 py-0.5 text-[10px] font-semibold leading-[14px] text-law-ink">
              <span className="size-1.5 rounded-full bg-[#325f9c]" aria-hidden="true" />
              Áp dụng toàn quốc
            </span>
          )}
        </div>
        <h1 className="text-left font-serif text-[26px] font-semibold leading-[36px] text-law-navy sm:text-[32px] sm:leading-[42px]">{name}</h1>
        {desc && <p className="max-w-[720px] text-sm leading-[22px] text-law-muted">{desc}</p>}
        {proc.issuing_authority && (
          <p className={`text-xs leading-[18px] ${proc.is_local ? 'text-[#b45309]' : 'text-law-navy'}`}>
            {proc.is_local
              ? `Bản do ${proc.issuing_authority} công bố · thời hạn, lệ phí có thể khác ở địa phương của bạn`
              : `Cơ quan công bố: ${proc.issuing_authority} · áp dụng thống nhất toàn quốc`}
          </p>
        )}
        {levelNote && <p className="max-w-[720px] text-xs leading-[18px] text-law-subtle">{levelNote}</p>}
      </div>
      <button
        type="button"
        onClick={onAsk}
        className="flex shrink-0 items-center justify-center gap-2 self-start rounded bg-law-blue px-6 py-3 text-sm font-medium text-white drop-shadow-[0_1px_1px_rgba(0,0,0,0.05)] hover:bg-law-navy lg:self-center"
      >
        <img src={iconSparkle} alt="" width={18.333} height={18.333} />
        Hỏi trợ lý về thủ tục này
      </button>
    </section>
  );
};

/* ---------- Dải tóm tắt 4 cột ---------- */
const SummaryStrip: React.FC<{ proc: ProcedureDetailItem }> = ({ proc }) => {
  const place = splitPlace(proc.submission_place);
  const cards = [
    proc.is_local
      ? { icon: iconAgency, w: 16.667, h: 16.667, label: 'Cơ quan công bố', value: proc.issuing_authority || 'Địa phương', detail: 'Thủ tục riêng của tỉnh/thành trên Cổng DVC' }
      : { icon: iconAgency, w: 16.667, h: 16.667, label: 'Cơ quan thực hiện', value: place.agency || 'Chưa cập nhật', detail: '' },
    {
      icon: iconInbox, w: 16.667, h: 16.667, label: 'Nơi nộp hồ sơ',
      value: place.channels.length ? `${place.channels.length} hình thức nộp` : 'Tại cơ quan thực hiện',
      detail: place.channels.length ? place.channels.join(' · ') : 'Cổng DVC không ghi riêng nơi tiếp nhận cho thủ tục này',
    },
    { icon: iconFee, w: 18.333, h: 13.333, label: 'Lệ phí giải quyết', value: shortFee(proc.fee), detail: proc.fee },
    {
      icon: iconDeadline, w: 16.667, h: 16.667, label: 'Thời hạn giải quyết', value: shortDuration(proc.processing_time),
      detail: hasMultipleDurations(proc.processing_time) ? 'Thời hạn khác nhau tùy trường hợp, xem chi tiết bên dưới' : '',
    },
  ];
  return (
    <section aria-label="Tóm tắt thủ tục" className="grid grid-cols-1 gap-4 sm:grid-cols-2 lg:grid-cols-4">
      {cards.map((c) => (
        <div key={c.label} className="flex flex-col gap-2 rounded bg-law-surface p-5">
          <span className="flex items-center gap-1.5 text-[10px] font-semibold uppercase leading-[14px] tracking-[0.5px] text-law-muted">
            <span className="flex size-[18px] shrink-0 items-center justify-center">
              <img src={c.icon} alt="" width={c.w} height={c.h} style={{ width: c.w, height: c.h }} />
            </span>
            {c.label}
          </span>
          <span className="text-base font-semibold leading-6 text-law-ink">{c.value}</span>
          {c.detail && <ExpandableText text={c.detail} className="text-xs leading-[18px] text-law-muted" limit={150} />}
        </div>
      ))}
    </section>
  );
};

/* ---------- Thành phần hồ sơ ---------- */
const DocumentsSection: React.FC<{ proc: ProcedureDetailItem }> = ({ proc }) => {
  const groups = useMemo(() => parseDocGroups(proc.required_documents, proc.required_docs), [proc]);
  const lists = groups.filter((g) => !g.isNote);
  const notes = groups.filter((g) => g.isNote);
  // Có tiêu đề nhóm dài (xuống 2 dòng) thì mọi khung chừa chỗ 2 dòng để thẳng hàng; toàn tiêu đề ngắn thì gọn 1 dòng
  const twoLine = lists.length > 1 && lists.some((g) => g.title.length > 45);
  return (
    <section className="flex flex-col gap-6" aria-labelledby="ho-so">
      <div className="flex flex-wrap items-end justify-between gap-3">
        <div className="flex flex-col gap-1">
          <h2 id="ho-so" className="font-serif text-2xl font-semibold leading-8 text-law-navy">Thành phần hồ sơ yêu cầu</h2>
          <p className="text-sm leading-[22px] text-law-muted">Đánh dấu các giấy tờ đã chuẩn bị trước khi nộp hồ sơ. Đánh dấu chỉ lưu trên trang này.</p>
        </div>
        <span className="flex items-center gap-1 rounded-xl bg-[#d5e3ff] px-3 py-1 text-[10px] font-medium leading-[14px] text-law-navy">
          <img src={iconScopeInfo} alt="" width={11.667} height={11.667} />
          {proc.is_local ? 'Bản địa phương' : 'Áp dụng toàn quốc'}
        </span>
      </div>
      {lists.length ? (
        // Một nhóm thì trải hết chiều rộng, không để trống nửa phải
        <div className={`grid grid-cols-1 gap-6 ${lists.length > 1 ? 'lg:grid-cols-2' : ''}`}>
          {lists.map((g, i) => (
            // Số nhóm lẻ (3, 5...): nhóm cuối trải 2 cột thay vì để trống nửa phải
            <DocGroupCard key={g.title + i} group={g} index={i} twoLine={twoLine} wide={lists.length > 1 && lists.length % 2 === 1 && i === lists.length - 1} />
          ))}
        </div>
      ) : (
        <p className="rounded-lg bg-white p-6 text-sm text-law-muted">Chưa có dữ liệu thành phần hồ sơ cho thủ tục này.</p>
      )}
      {notes.map((g, i) => (
        <div key={i} className="flex gap-3 rounded-lg bg-law-surface p-5">
          <img src={iconNote} alt="" width={16.5} height={15.75} className="h-[15.75px] w-[16.5px] shrink-0 self-start" />
          <div className="flex flex-col gap-1.5">
            <p className="text-sm font-semibold text-law-navy">{g.title}</p>
            <ul className="flex list-disc flex-col gap-1 pl-4 text-xs leading-[19px] text-law-muted">
              {g.items.map((it, j) => (
                <li key={j}>{it.text}</li>
              ))}
            </ul>
          </div>
        </div>
      ))}
    </section>
  );
};

const DocGroupCard: React.FC<{ group: DocGroup; index: number; twoLine: boolean; wide?: boolean }> = ({ group, index, twoLine, wide }) => {
  const [checked, setChecked] = useState<Set<number>>(new Set());
  const [open, setOpen] = useState(false);
  const shown = open ? group.items : group.items.slice(0, ITEMS_PREVIEW);
  const toggle = (i: number) =>
    setChecked((s) => {
      const n = new Set(s);
      if (n.has(i)) n.delete(i);
      else n.add(i);
      return n;
    });
  return (
    <div className={`flex h-full flex-col rounded-lg bg-white drop-shadow-[0_1px_1px_rgba(0,0,0,0.05)] ${wide ? 'lg:col-span-2' : ''}`}>
      {/* Phần đầu cố định cao 2 dòng để các khung cùng hàng thẳng nhau; tên đầy đủ hiện khi rê chuột */}
      <div className={`flex items-center gap-3 border-b border-law-hover px-6 py-4 ${twoLine ? 'min-h-[81px]' : ''}`}>
        <span className={`flex size-6 shrink-0 items-center justify-center rounded-sm text-xs font-semibold text-white ${GROUP_COLORS[index % GROUP_COLORS.length]}`}>
          {String.fromCharCode(65 + index)}
        </span>
        <h3 className="line-clamp-2 min-w-0 flex-1 text-left text-base font-semibold leading-6 text-law-ink first-letter:uppercase" title={group.title}>
          {group.title}
        </h3>
        <span className="shrink-0 whitespace-nowrap rounded-sm bg-law-chip px-2 py-1 text-[10px] font-semibold leading-[14px] text-law-muted tabular-nums">
          {checked.size ? `${checked.size}/` : ''}{pad2(group.items.length)} mục
        </span>
      </div>
      <ul className="flex flex-1 flex-col gap-4 px-6 py-5">
        {shown.map((it, i) => (
          <li key={i}>
            <label className="flex cursor-pointer gap-3">
              <input type="checkbox" checked={checked.has(i)} onChange={() => toggle(i)} className="mt-[3px] size-4 shrink-0 accent-law-navy" />
              <span className="flex min-w-0 flex-col gap-1">
                <span className={`text-sm leading-[21px] ${checked.has(i) ? 'text-law-subtle line-through' : 'text-law-ink'}`}>{it.text}</span>
                {it.qty && <span className="w-fit rounded-sm bg-law-chip px-2 py-0.5 text-[11px] leading-4 text-law-muted">{it.qty}</span>}
              </span>
            </label>
          </li>
        ))}
      </ul>
      {group.items.length > ITEMS_PREVIEW && (
        <button type="button" onClick={() => setOpen((o) => !o)} className="border-t border-law-hover px-6 py-3 text-left text-xs font-semibold text-law-navy hover:bg-law-bg">
          {open ? 'Thu gọn' : `Xem thêm ${group.items.length - ITEMS_PREVIEW} mục`}
        </button>
      )}
    </div>
  );
};

/* ---------- Trình tự thực hiện ---------- */
const StepsSection: React.FC<{ proc: ProcedureDetailItem }> = ({ proc }) => {
  const steps = useMemo(() => parseSteps(proc.steps_text, proc.steps), [proc]);
  if (!steps.length) return null;
  return (
    <section className="flex flex-col gap-6" aria-labelledby="quy-trinh">
      <div className="flex flex-col gap-1">
        <h2 id="quy-trinh" className="font-serif text-2xl font-semibold leading-8 text-law-navy">Quy trình {pad2(steps.length)} bước thực hiện</h2>
        <p className="text-sm leading-[22px] text-law-muted">Trình tự giải quyết theo dữ liệu công bố trên Cổng Dịch vụ công</p>
      </div>
      <ol className="relative flex flex-col gap-6">
        <span className="absolute bottom-6 left-[19px] top-6 w-0.5 bg-law-hover" aria-hidden="true" />
        {steps.map((s, i) => (
          <li key={i} className="relative flex gap-4 sm:gap-6">
            <span className={`z-10 flex size-10 shrink-0 items-center justify-center rounded-full text-base font-semibold text-white drop-shadow-[0_1px_1px_rgba(0,0,0,0.05)] ${STEP_COLORS[i % STEP_COLORS.length]}`}>
              {i + 1}
            </span>
            <div className="flex min-w-0 flex-1 flex-col gap-2 rounded-lg bg-white p-5 drop-shadow-[0_1px_1px_rgba(0,0,0,0.05)] sm:p-6">
              <h3 className="text-base font-semibold leading-6 text-law-ink sm:text-lg">
                Bước {i + 1}
                {s.heading && (
                  <>
                    : <span className="first-letter:uppercase">{s.heading}</span>
                  </>
                )}
              </h3>
              {!!s.lines.length && <StepBody lines={s.lines} />}
            </div>
          </li>
        ))}
      </ol>
    </section>
  );
};

// Hiện đầy đủ nội dung bước; các ý con (i), (ii), +, a) thụt vào
const StepBody: React.FC<{ lines: string[] }> = ({ lines }) => (
  <div className="flex flex-col gap-1.5 text-sm leading-[22.75px] text-law-muted">
    {lines.map((l, i) => (
      <p key={i} className={/^(\([ivx]+\)|\+|[a-zđ]\))/i.test(l) ? 'pl-4' : ''}>{l}</p>
    ))}
  </div>
);

/* ---------- Căn cứ pháp lý ---------- */
const STATUS_STYLE: Record<string, string> = {
  active: 'bg-[#325f9c]',
  partially_expired: 'bg-[#b45309]',
  expired: 'bg-red-700',
};

// Số cột theo số văn bản (kho có 0–6 văn bản mỗi thủ tục) để không lẻ một ô: 1 văn bản trải hết chiều rộng;
// 2 và 4 văn bản 2 cột; 3, 5, 6 văn bản 3 cột trên màn rộng (máy tính bảng vẫn 2 cột)
function legalGridCols(n: number): string {
  if (n <= 1) return '';
  if (n === 2 || n === 4) return 'md:grid-cols-2';
  return 'md:grid-cols-2 lg:grid-cols-3';
}

const LegalSection: React.FC<{ proc: ProcedureDetailItem }> = ({ proc }) => (
  <section className="flex flex-col gap-6" aria-labelledby="can-cu">
    <div className="flex flex-wrap items-end justify-between gap-3">
      <div className="flex flex-col gap-1">
        <h2 id="can-cu" className="font-serif text-2xl font-semibold leading-8 text-law-navy">Căn cứ pháp lý</h2>
        <p className="text-sm leading-[22px] text-law-muted">Văn bản quy phạm pháp luật điều chỉnh thủ tục, đối chiếu với kho văn bản của hệ thống</p>
      </div>
      <span className="text-[10px] font-semibold uppercase leading-[14px] tracking-[0.5px] text-law-muted">{pad2(proc.legal_documents.length)} văn bản</span>
    </div>
    <ul className={`grid grid-cols-1 gap-4 ${legalGridCols(proc.legal_documents.length)}`}>
      {proc.legal_documents.map((d) => (
        <li key={d.id} className="flex flex-col rounded-lg bg-white drop-shadow-[0_1px_1px_rgba(0,0,0,0.05)]">
          <div className="flex flex-1 flex-col gap-2 p-5">
            <div className="flex flex-wrap items-center gap-1.5">
              {d.document_type && (
                <span className="rounded-sm bg-law-chip px-2 py-0.5 text-[10px] font-semibold uppercase leading-[14px] tracking-[0.5px] text-law-ink">{d.document_type}</span>
              )}
              <span className="flex items-center gap-1 rounded-sm bg-[#dfe9f7] px-2 py-0.5 text-[10px] font-semibold leading-[14px] text-law-ink">
                <span className={`size-1.5 rounded-full ${STATUS_STYLE[d.status_raw || ''] || 'bg-law-subtle'}`} aria-hidden="true" />
                {d.status}
              </span>
            </div>
            <h3 className="text-base font-semibold leading-6 text-law-navy">{d.document_number}</h3>
            <p className="line-clamp-3 text-xs leading-[19px] text-law-muted">{d.title}</p>
          </div>
          <div className="flex items-center justify-between gap-2 border-t border-law-hover px-5 py-3">
            <span className="text-[10px] font-semibold leading-[14px] text-law-muted">
              {d.effective_date ? `Hiệu lực: ${d.effective_date}` : d.issued_date ? `Ban hành: ${d.issued_date}` : d.note}
            </span>
            {d.source_url && (
              <a href={d.source_url} target="_blank" rel="noreferrer" className="flex shrink-0 items-center gap-1 text-xs font-semibold text-law-navy hover:underline">
                Xem văn bản
                <img src={iconArrowNavy} alt="" width={10.667} height={10.667} />
              </a>
            )}
          </div>
        </li>
      ))}
    </ul>
  </section>
);

/* ---------- Khung mời hỏi trợ lý ---------- */
const AskBanner: React.FC<{ subject: string; onAsk: (q?: string) => void }> = ({ subject, onAsk }) => {
  const samples = [
    `${subject} cần chuẩn bị những giấy tờ gì?`,
    `Thời hạn giải quyết và lệ phí của ${subject.charAt(0).toLowerCase()}${subject.slice(1)} là bao nhiêu?`,
  ];
  return (
    <section className="relative overflow-hidden rounded-lg bg-law-navy p-6 text-white drop-shadow-[0_1px_1px_rgba(0,0,0,0.05)] sm:p-10">
      <span className="pointer-events-none absolute -right-20 -top-20 size-72 rounded-full bg-law-blue/40" aria-hidden="true" />
      <div className="relative flex flex-col gap-4 lg:flex-row lg:items-center lg:justify-between lg:gap-10">
        <div className="flex max-w-[720px] flex-col gap-3">
          <span className="flex w-fit items-center gap-1.5 rounded-sm bg-law-blue/80 px-2.5 py-1 text-[11px] font-medium">
            <img src={iconCtaBadge} alt="" width={13.333} height={12.667} />
            Trợ lý trả lời kèm căn cứ Điều, Khoản
          </span>
          <h2 className="font-serif text-xl font-semibold leading-8 sm:text-2xl">Hỏi trợ lý về thủ tục này</h2>
          <p className="text-sm leading-[22px] text-white/80">Bạn có thắc mắc cụ thể về trường hợp của mình? Chọn một câu gợi ý hoặc tự đặt câu hỏi.</p>
          <div className="flex flex-col gap-2">
            {samples.map((q) => (
              <button key={q} type="button" onClick={() => onAsk(q)} className="rounded bg-white/10 px-4 py-2 text-left text-xs leading-[19px] hover:bg-white/20">
                {/* line-clamp ở thẻ chữ, không ở nút: đặt trên nút thì phần đệm đáy lộ nửa dòng thứ 3 */}
                <span className="line-clamp-2">“{q}”</span>
              </button>
            ))}
          </div>
        </div>
        <button
          type="button"
          onClick={() => onAsk()}
          className="flex shrink-0 items-center justify-center gap-2 self-start rounded bg-law-bg px-6 py-3 text-sm font-semibold text-law-navy hover:bg-white lg:self-center"
        >
          Bắt đầu hỏi trợ lý
          <img src={iconArrowCta} alt="" width={16.667} height={16.667} />
        </button>
      </div>
    </section>
  );
};

/* ---------- Tiện ích ---------- */
const SectionDivider: React.FC = () => (
  <div className="flex items-center gap-4 py-2" aria-hidden="true">
    <span className="h-px flex-1 bg-law-border/60" />
    <span className="text-[10px] font-semibold text-law-subtle">§</span>
    <span className="h-px flex-1 bg-law-border/60" />
  </div>
);

const ExpandableText: React.FC<{ text: string; className?: string; limit: number }> = ({ text, className, limit }) => {
  const [open, setOpen] = useState(false);
  const clean = text.replace(/\s*\n\s*/g, ' ').trim();
  if (clean.length <= limit) return <p className={className}>{clean}</p>;
  return (
    <p className={className}>
      {open ? clean : `${clean.slice(0, limit - 1)}…`}{' '}
      <button type="button" onClick={() => setOpen((o) => !o)} className="font-semibold text-law-navy hover:underline">
        {open ? 'Thu gọn' : 'Xem thêm'}
      </button>
    </p>
  );
};
