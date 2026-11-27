import { useEffect, useRef, useState } from 'react';
import { createPortal } from 'react-dom';
import iconScopeScale from '../assets/figma/icon-scope-scale.svg';
import { SCOPE_OPTIONS, markScopeTipSeen, scopeLabel, scopeTipSeen, type Scope } from '../utils/scope';

// Nút chọn phạm vi tra cứu trong khung soạn câu hỏi: Toàn bộ / Hộ tịch / Đất đai / Lao động – BHXH.
// Có hướng dẫn ngắn: chọn lĩnh vực giúp câu trả lời sát hơn, nhưng câu hỏi thuộc lĩnh vực khác sẽ không tìm thấy
// căn cứ. Lần đầu dùng có một gợi ý nhỏ, tắt sau khi xem.
//   Máy tính: menu thả lên ngay trên nút (khung soạn nằm cuối trang).
//   Điện thoại: bảng trượt từ đáy màn hình lên, gắn thẳng vào <body> (portal). Không dùng position: fixed bên trong
//   khung soạn vì khung cha có hiệu ứng (blur/transform) làm "fixed" tính theo khung cha, menu bị đẩy lên trời.
const isNarrow = () => !window.matchMedia('(min-width: 768px)').matches;

function ScopeOptions({ value, onChoose }: { value: Scope; onChoose: (s: Scope) => void }) {
  return (
    <>
      <ul role="listbox" aria-label="Phạm vi tra cứu">
        {SCOPE_OPTIONS.map((o) => {
          const selected = o.value === value;
          return (
            <li key={o.label}>
              <button
                type="button"
                role="option"
                aria-selected={selected}
                onClick={() => onChoose(o.value)}
                className={`flex w-full items-start gap-2 rounded-md px-2 py-2 text-left transition-colors ${selected ? 'bg-law-chip' : 'hover:bg-law-hover'}`}
              >
                <span className={`mt-1 flex size-3.5 shrink-0 items-center justify-center rounded-full border ${selected ? 'border-law-navy' : 'border-law-subtle'}`} aria-hidden="true">
                  {selected && <span className="size-1.5 rounded-full bg-law-navy" />}
                </span>
                <span className="flex flex-col">
                  <span className="text-sm font-medium leading-5 text-law-ink">{o.label}</span>
                  <span className="text-[11px] leading-4 text-law-muted">{o.hint}</span>
                  <span className="text-[11px] italic leading-4 text-law-subtle">Ví dụ: {o.examples}</span>
                </span>
              </button>
            </li>
          );
        })}
      </ul>
      {/* Hướng dẫn: khi nào nên chọn lĩnh vực, khi nào để Toàn bộ */}
      <div className="mt-1 rounded-md bg-law-surface px-3 py-2 text-[11px] leading-4 text-law-muted">
        <p>
          <strong className="font-semibold text-law-ink">Mẹo:</strong> chọn đúng lĩnh vực giúp câu trả lời sát hơn, nhất là với câu hỏi ngắn hoặc từ ngữ đời thường.
        </p>
        <p className="mt-1">
          Câu hỏi thuộc lĩnh vực khác sẽ không tìm thấy căn cứ. Chưa chắc thì để <strong className="font-semibold text-law-ink">Toàn bộ</strong>. Phạm vi được nhớ riêng cho từng cuộc trò chuyện.
        </p>
      </div>
    </>
  );
}

export function ScopePicker({ value, onChange, disabled }: { value: Scope; onChange: (s: Scope) => void; disabled?: boolean }) {
  const [open, setOpen] = useState(false);
  // Kiểu hiển thị chốt lúc mở: 'sheet' (điện thoại) hoặc 'menu' (máy tính)
  const [mode, setMode] = useState<'menu' | 'sheet'>('menu');
  const [showTip, setShowTip] = useState(() => !scopeTipSeen());
  const boxRef = useRef<HTMLDivElement>(null);
  const sheetRef = useRef<HTMLDivElement>(null);
  const filtered = value !== '';

  const dismissTip = () => {
    setShowTip(false);
    markScopeTipSeen();
  };

  const toggle = () => {
    setMode(isNarrow() ? 'sheet' : 'menu');
    setOpen((o) => !o);
    if (showTip) dismissTip();
  };

  useEffect(() => {
    if (!open) return;
    // Bấm ra ngoài thì đóng; bảng trượt nằm ngoài boxRef (portal) nên kiểm tra cả hai
    const onDown = (e: MouseEvent) => {
      const t = e.target as Node;
      if (boxRef.current?.contains(t) || sheetRef.current?.contains(t)) return;
      setOpen(false);
    };
    const onKey = (e: KeyboardEvent) => e.key === 'Escape' && setOpen(false);
    document.addEventListener('mousedown', onDown);
    document.addEventListener('keydown', onKey);
    return () => {
      document.removeEventListener('mousedown', onDown);
      document.removeEventListener('keydown', onKey);
    };
  }, [open]);

  const choose = (s: Scope) => {
    onChange(s);
    setOpen(false);
  };

  return (
    <div ref={boxRef} className="relative">
      <button
        type="button"
        disabled={disabled}
        onClick={toggle}
        aria-haspopup="listbox"
        aria-expanded={open}
        aria-label={`Phạm vi tra cứu: ${scopeLabel(value)}`}
        title="Chọn lĩnh vực để giới hạn phạm vi tra cứu"
        className={`relative flex items-center gap-1 rounded-sm px-2.5 py-1 text-xs font-medium leading-4 tracking-[0.24px] transition-colors disabled:opacity-50 max-md:px-1.5 max-md:py-1.5 ${
          filtered ? 'bg-amber-50 text-amber-800 ring-1 ring-amber-300 hover:bg-amber-100' : 'text-law-muted hover:bg-law-hover'
        }`}
      >
        <img src={iconScopeScale} alt="" width={13.3333} height={12.6667} />
        {/* Điện thoại: chỉ biểu tượng (ô nhập câu hỏi đã hẹp); chấm vàng báo đang lọc một lĩnh vực */}
        {filtered && <span className="absolute -right-0.5 -top-0.5 size-2 rounded-full bg-law-amber md:hidden" aria-hidden="true" />}
        <span className="max-md:hidden">
          {filtered ? (
            <>
              Lĩnh vực: <strong className="font-semibold">{scopeLabel(value)}</strong>
            </>
          ) : (
            'Toàn bộ hệ thống văn bản'
          )}
        </span>
        <svg width="8" height="5" viewBox="0 0 8 5" aria-hidden="true" className={`ml-0.5 transition-transform ${open ? 'rotate-180' : ''}`}>
          <path d="M1 1l3 3 3-3" stroke="currentColor" strokeWidth="1.3" fill="none" strokeLinecap="round" />
        </svg>
      </button>

      {/* Gợi ý lần đầu: giới thiệu tính năng chọn lĩnh vực */}
      {showTip && !open && (
        // Máy tính: bên phải nút, mép dưới neo theo đáy nút (không thò xuống khỏi khung soạn câu hỏi, màn laptop
        // thấp 720–768px không bị cắt); nút "Đã hiểu" cùng hàng với chữ cho bong bóng thấp, không che chữ gợi ý ô nhập
        <div role="note" className="absolute bottom-full z-30 mb-2 w-64 rounded-lg bg-law-navy p-3 text-xs leading-5 text-white shadow-lg max-md:right-0 md:bottom-0 md:left-full md:mb-0 md:ml-3 md:flex md:w-[22rem] md:items-end md:gap-3">
          <p className="md:flex-1">
            <span className="mr-1 rounded-sm bg-law-amber px-1.5 py-0.5 text-[10px] font-bold uppercase tracking-[0.4px] text-law-ink">Mới</span>
            Bấm vào đây để chọn lĩnh vực (Hộ tịch, Đất đai, Lao động – BHXH). Câu trả lời sẽ chỉ dựa trên văn bản của lĩnh vực đó.
          </p>
          <div className="mt-2 text-right md:mt-0 md:shrink-0">
            <button type="button" onClick={dismissTip} className="rounded-sm bg-white/15 px-2 py-0.5 font-medium hover:bg-white/25">
              Đã hiểu
            </button>
          </div>
          <span className="absolute size-2 rotate-45 bg-law-navy max-md:-bottom-1 max-md:right-3 md:-left-1 md:bottom-2" aria-hidden="true" />
        </div>
      )}

      {/* Máy tính: menu thả lên ngay trên nút */}
      {open && mode === 'menu' && (
        <div className="absolute bottom-full left-0 z-30 mb-2 w-[22rem] rounded-lg bg-white p-2 shadow-lg ring-1 ring-law-border/40">
          <p className="px-2 pb-1 pt-1 text-xs font-semibold text-law-ink">Phạm vi tra cứu</p>
          <ScopeOptions value={value} onChoose={choose} />
        </div>
      )}

      {/* Điện thoại: bảng trượt từ đáy màn hình, có lớp nền mờ; bấm nền hoặc nút Đóng để đóng */}
      {open &&
        mode === 'sheet' &&
        createPortal(
          <>
            <div className="sheet-fade fixed inset-0 z-[60] bg-law-ink/30" aria-hidden="true" onClick={() => setOpen(false)} />
            <div
              ref={sheetRef}
              role="dialog"
              aria-modal="true"
              aria-label="Phạm vi tra cứu"
              className="sheet-up fixed inset-x-0 bottom-0 z-[61] max-h-[85dvh] overflow-y-auto rounded-t-2xl bg-white px-3 pt-2 shadow-[0_-8px_24px_rgba(0,0,0,0.12)]"
              style={{ paddingBottom: 'max(12px, env(safe-area-inset-bottom))' }}
            >
              <div className="mx-auto mb-2 h-1 w-10 rounded-full bg-law-border" aria-hidden="true" />
              <div className="flex items-center justify-between px-2 pb-1">
                <p className="text-sm font-semibold text-law-ink">Phạm vi tra cứu</p>
                <button type="button" onClick={() => setOpen(false)} className="rounded-sm px-2 py-1 text-xs font-medium text-law-navy hover:bg-law-hover">
                  Đóng
                </button>
              </div>
              <ScopeOptions value={value} onChoose={choose} />
            </div>
          </>,
          document.body,
        )}
    </div>
  );
}
