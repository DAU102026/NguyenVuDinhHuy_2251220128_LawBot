import React, { useEffect, useMemo, useRef, useState } from 'react';
import { Link, useLocation, useSearchParams } from 'react-router-dom';
import { fetchProcedures } from '../services/api';
import { parseServerDate } from '../utils/formatters';
import {
  type ProcedureListItem,
  displayName,
  durationDays,
  fold,
  hasMultipleDurations,
  levelTags,
  shortAgency,
  shortDescription,
  shortDuration,
} from '../utils/procedures';
import iconDatabase from '../assets/figma/icon-database.svg';
import iconFilter from '../assets/figma/icon-filter.svg';
import iconSearch from '../assets/figma/icon-search.svg';
import iconChevron from '../assets/figma/icon-chevron-down.svg';
import iconSortDown from '../assets/figma/icon-sort-down.svg';
import iconArrowNavy from '../assets/figma/icon-arrow-navy.svg';
import iconInfoSm from '../assets/figma/icon-info-sm.svg';

// Trang tra cứu thủ tục hành chính (Figma node 58:2)
const CATEGORIES = [
  { value: 'Hộ tịch', label: 'Hộ tịch' },
  { value: 'Đất đai', label: 'Đất đai' },
  { value: 'Lao động', label: 'Lao động - BHXH' },
];
const LEVELS = [
  { value: '', label: 'Tất cả các cấp' },
  { value: 'tỉnh', label: 'Cấp tỉnh' },
  { value: 'xã', label: 'Cấp xã' },
];
// Gợi ý tra cứu: nhãn hiển thị -> từ khóa tìm (khớp tên thủ tục thật trong dữ liệu)
const QUICK_TAGS = [
  { label: 'Đăng ký kết hôn', q: 'kết hôn' },
  { label: 'Cấp sổ đỏ lần đầu', q: 'lần đầu' },
  { label: 'Đăng ký khai sinh', q: 'khai sinh' },
  { label: 'Đăng ký biến động đất đai', q: 'biến động' },
];
const PAGE_SIZE = 10;

export function ProcedureListPage() {
  const [params, setParams] = useSearchParams();
  const [items, setItems] = useState<ProcedureListItem[] | null>(null);
  const [error, setError] = useState('');
  const [sort, setSort] = useState<'category' | 'duration'>('category');
  // Màn hẹp (< lg): bộ lọc thu thành một nút để danh sách hiện ngay ở đầu trang
  const [filtersOpen, setFiltersOpen] = useState(false);
  const searchRef = useRef<HTMLInputElement>(null);
  // Ô tìm kiếm giữ giá trị riêng: ghi thẳng lên URL ở mỗi phím làm bộ gõ tiếng Việt (Telex/VNI của Windows)
  // bị React ghi đè giữa lúc đang ghép dấu, sinh chữ lặp. URL chỉ cập nhật sau khi gõ xong.
  const [text, setText] = useState(() => params.get('q') || '');
  const composingRef = useRef(false);
  const syncTimer = useRef<number | undefined>(undefined);

  // Bộ lọc nằm trên URL để nút Quay lại ở trang chi tiết giữ nguyên kết quả
  const q = params.get('q') || '';
  const cats = (params.get('linh-vuc') || '').split(',').filter(Boolean);
  const level = params.get('cap') || '';
  const page = Math.max(1, Number(params.get('trang')) || 1);

  const update = (patch: Record<string, string>) => {
    setParams(
      (prev) => {
        const next = new URLSearchParams(prev);
        Object.entries(patch).forEach(([k, v]) => (v ? next.set(k, v) : next.delete(k)));
        if (!('trang' in patch)) next.delete('trang');
        return next;
      },
      { replace: true },
    );
  };

  // Đồng bộ khi URL đổi từ nơi khác (nút gợi ý, Đặt lại, Quay lại)
  useEffect(() => {
    if (!composingRef.current && document.activeElement !== searchRef.current) setText(q);
  }, [q]);

  const pushQuery = (value: string) => {
    window.clearTimeout(syncTimer.current);
    syncTimer.current = window.setTimeout(() => update({ q: value.trim() }), 300);
  };

  useEffect(() => {
    // 50 thủ tục: tải một lần rồi lọc/sắp xếp tại trình duyệt (tìm không dấu, đếm theo lĩnh vực)
    fetchProcedures({ pageSize: 100 })
      .then((d) => setItems(d.procedures as ProcedureListItem[]))
      .catch(() => setError('Không tải được danh sách thủ tục. Vui lòng thử lại sau.'));
  }, []);

  // Ctrl + K: chuyển con trỏ vào ô tìm kiếm
  useEffect(() => {
    const onKey = (e: KeyboardEvent) => {
      if ((e.ctrlKey || e.metaKey) && e.key.toLowerCase() === 'k') {
        e.preventDefault();
        searchRef.current?.focus();
      }
    };
    window.addEventListener('keydown', onKey);
    return () => window.removeEventListener('keydown', onKey);
  }, []);

  const all = useMemo(() => items || [], [items]);
  const counts = useMemo(() => {
    const c: Record<string, number> = {};
    all.forEach((p) => (c[p.category] = (c[p.category] || 0) + 1));
    return c;
  }, [all]);

  const filtered = useMemo(() => {
    // Tìm không dấu: ưu tiên khớp nguyên cụm; không có kết quả mới tìm theo từng từ (không cần đúng thứ tự)
    const phrase = fold(text).replace(/\s+/g, ' ').trim();
    const words = phrase.split(' ').filter(Boolean);
    const base = all.filter(
      (p) => (!cats.length || cats.includes(p.category)) && (!level || fold(p.level).includes(fold(level))),
    );
    const hay = (p: ProcedureListItem) => fold(`${p.name} ${p.procedure_code} ${p.submission_place}`).replace(/\s+/g, ' ');
    let list = base;
    if (phrase) {
      const exact = base.filter((p) => hay(p).includes(phrase));
      list = exact.length ? exact : base.filter((p) => words.every((w) => hay(p).includes(w)));
    }
    if (sort === 'duration') return [...list].sort((a, b) => durationDays(a.processing_time) - durationDays(b.processing_time));
    return list;
  }, [all, text, cats, level, sort]);

  const pages = Math.max(1, Math.ceil(filtered.length / PAGE_SIZE));
  const current = Math.min(page, pages);
  const shown = filtered.slice((current - 1) * PAGE_SIZE, current * PAGE_SIZE);
  const lastUpdate = useMemo(() => {
    const ds = all.map((p) => parseServerDate(p.updated_at)).filter((d): d is Date => !!d);
    if (!ds.length) return '';
    const d = new Date(Math.max(...ds.map((x) => x.getTime())));
    return `${String(d.getMonth() + 1).padStart(2, '0')}/${d.getFullYear()}`;
  }, [all]);

  const toggleCat = (c: string) => update({ 'linh-vuc': (cats.includes(c) ? cats.filter((x) => x !== c) : [...cats, c]).join(',') });
  const hasFilter = Boolean(text || cats.length || level);
  const activeFilters = cats.length + (level ? 1 : 0);

  return (
    <div className="h-full overflow-y-auto">
      <main className="mx-auto w-full max-w-[1280px] px-4 pt-4 sm:px-10">
        {/* Phần đầu trang */}
        <header className="flex flex-wrap items-end justify-between gap-4 pb-6 pt-4">
          <div className="flex max-w-[768px] flex-col gap-1">
            <nav aria-label="Đường dẫn" className="flex gap-1 text-[10px] font-semibold uppercase leading-[14px] tracking-[0.5px] text-law-muted">
              <span>Tra cứu công vụ</span>
              <span className="text-law-subtle">/</span>
              <span>Dịch vụ công trực tuyến</span>
            </nav>
            <h1 className="font-serif text-2xl font-semibold leading-[34px] tracking-[-0.6px] text-law-navy">Thủ tục hành chính &amp; Dịch vụ công</h1>
            <p className="text-sm leading-[22px] text-law-muted">
              Tra cứu trình tự thực hiện, thẩm quyền giải quyết và thời hạn căn cứ theo văn bản pháp luật hiện hành
            </p>
          </div>
          {items && (
            <p className="flex items-center gap-1 rounded bg-law-surface px-4 py-1.5 text-xs leading-4 tracking-[0.24px] text-law-muted drop-shadow-[0_1px_1px_rgba(0,0,0,0.05)]">
              <img src={iconDatabase} alt="" width={12} height={12} />
              Cơ sở dữ liệu: {all.length} thủ tục chuẩn hóa (Cấp tỉnh &amp; Cấp xã){lastUpdate && ` · Cập nhật ${lastUpdate}`}
            </p>
          )}
        </header>

        <div className="grid grid-cols-1 gap-6 pb-10 lg:grid-cols-12 lg:gap-10">
          {/* Bộ lọc */}
          <aside className="lg:col-span-3">
            <div className={`flex flex-col gap-6 rounded-lg bg-white drop-shadow-[0_1px_1px_rgba(0,0,0,0.05)] lg:sticky lg:top-4 lg:p-6 ${filtersOpen ? 'p-6' : 'px-4 py-3'}`}>
              <div className={`flex items-center justify-between lg:pb-2 ${filtersOpen ? 'pb-2' : ''}`}>
                <h2 className="text-base font-semibold leading-6 text-law-ink">
                  <button
                    type="button"
                    onClick={() => setFiltersOpen((v) => !v)}
                    aria-expanded={filtersOpen}
                    aria-controls="procedure-filters"
                    className="flex items-center gap-1 lg:pointer-events-none"
                  >
                    <img src={iconFilter} alt="" width={13.5} height={13.5} />
                    Bộ lọc tìm kiếm
                    {activeFilters > 0 && (
                      <span className="ml-1 rounded-xl bg-law-navy px-1.5 text-[10px] font-semibold leading-4 text-white lg:hidden">{activeFilters}</span>
                    )}
                    <img src={iconChevron} alt="" width={8} height={4.933} className={`ml-1 transition-transform lg:hidden ${filtersOpen ? 'rotate-180' : ''}`} />
                  </button>
                </h2>
                <button
                  type="button"
                  onClick={() => {
                    window.clearTimeout(syncTimer.current);
                    setText('');
                    setParams(new URLSearchParams(), { replace: true });
                  }}
                  disabled={!hasFilter}
                  className="text-xs font-medium leading-4 tracking-[0.24px] text-law-navy hover:underline disabled:opacity-40 disabled:no-underline"
                >
                  Đặt lại
                </button>
              </div>

              <div id="procedure-filters" className={`flex-col gap-6 lg:flex ${filtersOpen ? 'flex' : 'hidden'}`}>
              <fieldset className="flex flex-col gap-2">
                <legend className="pb-3 text-[10px] font-semibold uppercase leading-[14px] tracking-[0.5px] text-law-muted">Lĩnh vực</legend>
                <FilterRow checked={!cats.length} onChange={() => update({ 'linh-vuc': '' })} label="Tất cả lĩnh vực" count={all.length} />
                {CATEGORIES.map((c) => (
                  <FilterRow key={c.value} checked={cats.includes(c.value)} onChange={() => toggleCat(c.value)} label={c.label} count={counts[c.value] || 0} />
                ))}
              </fieldset>

              <fieldset className="flex flex-col gap-2">
                <legend className="pb-3 text-[10px] font-semibold uppercase leading-[14px] tracking-[0.5px] text-law-muted">Cấp thực hiện</legend>
                {LEVELS.map((l) => (
                  <label key={l.value || 'all'} className="flex cursor-pointer items-center gap-2">
                    <input
                      type="radio"
                      name="cap"
                      checked={level === l.value}
                      onChange={() => update({ cap: l.value })}
                      className="size-4 accent-law-navy"
                    />
                    <span className={`text-sm leading-[22px] ${level === l.value ? 'text-law-ink' : 'text-law-muted'}`}>{l.label}</span>
                  </label>
                ))}
              </fieldset>
              </div>
            </div>
          </aside>

          {/* Danh sách */}
          <section className="flex min-w-0 flex-col gap-6 lg:col-span-9" aria-label="Danh sách thủ tục">
            <div className="flex flex-col gap-4 rounded-lg bg-white p-4 drop-shadow-[0_1px_1px_rgba(0,0,0,0.05)] sm:p-6">
              <label className="flex items-center rounded bg-law-surface px-4 py-2.5 focus-within:ring-1 focus-within:ring-law-blue/40">
                <img src={iconSearch} alt="" width={24.5} height={16.5} />
                <span className="sr-only">Tìm thủ tục</span>
                <input
                  ref={searchRef}
                  type="search"
                  value={text}
                  onChange={(e) => {
                    setText(e.target.value);
                    if (!composingRef.current) pushQuery(e.target.value);
                  }}
                  onCompositionStart={() => (composingRef.current = true)}
                  onCompositionEnd={(e) => {
                    composingRef.current = false;
                    setText(e.currentTarget.value);
                    pushQuery(e.currentTarget.value);
                  }}
                  placeholder="Tìm kiếm tên thủ tục, mã thủ tục hoặc cơ quan tiếp nhận..."
                  className="min-w-0 flex-1 bg-transparent py-0.5 text-sm text-law-ink placeholder:text-law-subtle focus:outline-none"
                />
                <kbd className="ml-2 hidden rounded-sm bg-law-hover px-2 py-0.5 font-sans text-[10px] font-semibold leading-[14px] tracking-[0.4px] text-law-muted sm:inline">Ctrl + K</kbd>
              </label>
              <div className="flex flex-wrap items-center gap-1">
                <span className="pr-1 text-[10px] font-semibold leading-[14px] tracking-[0.4px] text-law-muted">Gợi ý tra cứu:</span>
                {QUICK_TAGS.map((t) => (
                  <button
                    key={t.label}
                    type="button"
                    onClick={() => {
                      setText(t.q);
                      update({ q: t.q });
                    }}
                    aria-pressed={q === t.q}
                    className={`rounded-sm px-2 py-1 text-xs leading-4 tracking-[0.24px] ${q === t.q ? 'bg-law-active/60 text-law-navy' : 'bg-law-surface text-law-muted hover:bg-law-hover'}`}
                  >
                    {t.label}
                  </button>
                ))}
              </div>
            </div>

            <div className="flex flex-wrap items-center justify-between gap-2 px-1">
              <p className="text-lg leading-[26px] text-law-ink" role="status">
                {items ? (
                  <>
                    Hiển thị <span className="font-semibold text-law-navy">{filtered.length} thủ tục</span> phù hợp
                  </>
                ) : error ? '' : 'Đang tải danh sách…'}
              </p>
              <div className="flex items-center gap-1 text-xs leading-4 tracking-[0.24px]">
                <span className="text-law-subtle">Sắp xếp:</span>
                <SortButton active={sort === 'category'} onClick={() => setSort('category')}>Theo lĩnh vực</SortButton>
                <span className="text-law-border" aria-hidden="true">|</span>
                <SortButton active={sort === 'duration'} onClick={() => setSort('duration')}>Thời gian giải quyết</SortButton>
              </div>
            </div>

            {error && <p className="rounded bg-red-50 px-4 py-3 text-sm text-red-800">{error}</p>}

            <ul className="flex flex-col gap-2">
              {shown.map((p) => (
                <li key={p.id}>
                  <ProcedureRow p={p} />
                </li>
              ))}
            </ul>
            {items && !filtered.length && (
              <p className="rounded-lg bg-white p-6 text-sm text-law-muted">
                Không có thủ tục nào khớp bộ lọc. Thử từ khóa khác hoặc bấm “Đặt lại”.
              </p>
            )}

            {pages > 1 && (
              <nav aria-label="Phân trang" className="flex items-center justify-center gap-1">
                <PageButton disabled={current === 1} onClick={() => update({ trang: String(current - 1) })}>{'< Trước'}</PageButton>
                {Array.from({ length: pages }, (_, i) => i + 1).map((n) => (
                  <PageButton key={n} active={n === current} onClick={() => update({ trang: String(n) })}>{n}</PageButton>
                ))}
                <PageButton disabled={current === pages} onClick={() => update({ trang: String(current + 1) })}>{'Tiếp >'}</PageButton>
              </nav>
            )}

            <p className="flex items-center gap-2 px-1 text-xs leading-[18px] text-law-subtle">
              <img src={iconInfoSm} alt="" width={13.333} height={13.333} className="h-[13.333px] w-[13.333px] shrink-0" />
              Dữ liệu thủ tục thu thập từ dichvucong.gov.vn. Vui lòng đối chiếu biểu mẫu hồ sơ tại địa phương.
            </p>
          </section>
        </div>
      </main>
    </div>
  );
}

const FilterRow: React.FC<{ checked: boolean; onChange: () => void; label: string; count: number }> = ({ checked, onChange, label, count }) => (
  <label className="flex cursor-pointer items-center gap-2">
    <input type="checkbox" checked={checked} onChange={onChange} className="size-4 accent-law-navy" />
    <span className={`flex-1 text-sm leading-[22px] ${checked ? 'text-law-ink' : 'text-law-muted'}`}>{label}</span>
    <span className="text-[10px] font-semibold leading-[14px] tracking-[0.4px] text-law-subtle tabular-nums">{count}</span>
  </label>
);

const SortButton: React.FC<{ active: boolean; onClick: () => void; children: React.ReactNode }> = ({ active, onClick, children }) => (
  <button type="button" onClick={onClick} aria-pressed={active} className={`flex items-center gap-0.5 ${active ? 'font-semibold text-law-navy' : 'text-law-muted hover:text-law-ink'}`}>
    {children}
    {active && <img src={iconSortDown} alt="" width={10.667} height={10.667} />}
  </button>
);

const PageButton: React.FC<{ active?: boolean; disabled?: boolean; onClick: () => void; children: React.ReactNode }> = ({ active, disabled, onClick, children }) => (
  <button
    type="button"
    onClick={onClick}
    disabled={disabled}
    aria-current={active ? 'page' : undefined}
    className={`min-w-8 rounded px-2.5 py-1 text-xs font-medium leading-5 ${active ? 'bg-law-navy text-white' : 'text-law-muted hover:bg-law-hover'} disabled:opacity-40 disabled:hover:bg-transparent`}
  >
    {children}
  </button>
);

const ProcedureRow: React.FC<{ p: ProcedureListItem }> = ({ p }) => {
  const location = useLocation();
  const desc = shortDescription(p.description);
  const agency = shortAgency(p.submission_place);
  return (
    <Link
      to={`/thu-tuc/${p.id}`}
      state={{ from: `${location.pathname}${location.search}` }}
      className="group flex flex-col gap-4 rounded-lg bg-white p-6 drop-shadow-[0_1px_1px_rgba(0,0,0,0.05)] hover:ring-1 hover:ring-law-blue/30 sm:flex-row sm:items-center"
    >
      <div className="flex min-w-0 flex-1 flex-col gap-1.5">
        <div className="flex flex-wrap items-center gap-1">
          {levelTags(p.level).map((l) => (
            <span key={l} className="rounded-sm bg-[#dfe9f7] px-2 py-0.5 text-[10px] font-semibold leading-[14px] tracking-[0.4px] text-law-muted">{l}</span>
          ))}
          <span className="rounded-sm bg-law-surface px-2 py-0.5 text-[10px] font-semibold leading-[14px] tracking-[0.4px] text-law-navy">{p.category}</span>
          {p.is_local && (
            <span className="rounded-sm border border-[#fde68a] bg-[#fffbeb] px-2 py-0.5 text-[10px] font-medium leading-[14px] tracking-[0.4px] text-[#92400e]">
              Bản do {p.issuing_authority || 'địa phương'} công bố · thời hạn, lệ phí có thể khác ở địa phương
            </span>
          )}
        </div>
        <h2 className="line-clamp-2 font-serif text-xl font-medium leading-[27.5px] text-law-ink group-hover:text-law-navy" title={p.name}>
          {displayName(p.name, p.issuing_authority)}
        </h2>
        {desc && <p className="line-clamp-2 text-justify text-sm leading-[22.75px] text-law-muted">{desc}</p>}
      </div>
      <div className="flex shrink-0 flex-col items-start gap-1 sm:max-w-[220px] sm:items-end sm:text-right">
        <span className="text-base font-semibold leading-6 text-law-ink">{shortDuration(p.processing_time)}</span>
        {hasMultipleDurations(p.processing_time) && <span className="text-xs leading-[18px] text-law-muted">Thời hạn khác nhau tùy trường hợp</span>}
        {agency && <span className="text-xs leading-[18px] text-law-muted">Cơ quan: {agency}</span>}
        <span className="flex items-center gap-1 text-xs font-semibold leading-4 tracking-[0.24px] text-law-navy">
          Chi tiết
          <img src={iconArrowNavy} alt="" width={10.667} height={10.667} />
        </span>
      </div>
    </Link>
  );
};
