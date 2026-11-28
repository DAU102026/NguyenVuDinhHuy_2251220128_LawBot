import React, { useEffect, useRef, useState } from 'react';
import { submitGeneralFeedback } from '../services/api';
import iconFeedbackTitle from '../assets/figma/icon-feedback-title.svg';
import iconClose from '../assets/figma/icon-close.svg';
import iconShieldNote from '../assets/figma/icon-shield-note.svg';
import iconSendFeedback from '../assets/figma/icon-send-feedback.svg';
import iconThanks from '../assets/figma/icon-thanks.svg';

// Ngăn góp ý hệ thống (Figma node 155:1908): trượt từ trái, gửi qua API 13.
// API chưa có trường phạm vi nên phạm vi được ghi ở đầu nội dung: "[Độ chính xác pháp lý] ...".
const SCOPES = ['Độ chính xác pháp lý', 'Trải nghiệm giao diện', 'Tính năng mới', 'Khác'];
const MAX_LEN = 1000;
const MIN_LEN = 3; // khớp kiểm tra của API 13

export const FeedbackPanel: React.FC<{ open: boolean; onClose: () => void; sessionToken?: string }> = ({ open, onClose, sessionToken }) => {
  const [scope, setScope] = useState(SCOPES[0]);
  const [text, setText] = useState('');
  const [sending, setSending] = useState(false);
  const [error, setError] = useState('');
  const [sent, setSent] = useState(false);
  const panelRef = useRef<HTMLDivElement>(null);

  // Mở lại sau khi đã gửi: về form trống (điều chỉnh khi render, không dùng effect)
  const [wasOpen, setWasOpen] = useState(open);
  if (open !== wasOpen) {
    setWasOpen(open);
    if (open && sent) {
      setSent(false);
      setText('');
      setError('');
    }
  }

  useEffect(() => {
    if (!open) return;
    const onKey = (e: KeyboardEvent) => e.key === 'Escape' && onClose();
    window.addEventListener('keydown', onKey);
    panelRef.current?.querySelector<HTMLTextAreaElement>('textarea')?.focus();
    return () => window.removeEventListener('keydown', onKey);
  }, [open, onClose]);

  if (!open) return null;

  const trimmed = text.trim();
  const submit = async () => {
    if (trimmed.length < MIN_LEN || sending) return;
    setSending(true);
    setError('');
    const res = await submitGeneralFeedback(`[${scope}] ${trimmed}`, sessionToken);
    setSending(false);
    if (res.ok) setSent(true);
    else setError(res.error || 'Không gửi được góp ý.');
  };

  return (
    <div className="fixed inset-0 z-50 flex" role="presentation">
      <div
        ref={panelRef}
        role="dialog"
        aria-modal="true"
        aria-labelledby="feedback-title"
        className="relative flex h-full w-full max-w-[448px] flex-col justify-between border-r border-law-border/30 bg-white shadow-[8px_0_24px_0_rgba(0,54,107,0.08)] motion-safe:animate-[panel-in-left_200ms_ease-out]"
      >
        <div className="flex flex-col gap-4 overflow-y-auto p-6">
          <div className="flex items-start justify-between gap-3">
            <div className="flex flex-col gap-1">
              <h2 id="feedback-title" className="flex items-center gap-2 font-serif text-xl font-semibold leading-7 text-law-ink">
                <img src={iconFeedbackTitle} alt="" width={16.667} height={16.667} />
                Góp ý &amp; Đề xuất
              </h2>
              <p className="pt-1 text-xs leading-[19.5px] text-law-muted">Ý kiến của bạn giúp hoàn thiện độ chính xác và trải nghiệm tra cứu LawBot AI.</p>
            </div>
            <button type="button" onClick={onClose} className="rounded p-1.5 hover:bg-law-hover" aria-label="Đóng ngăn góp ý (Esc)">
              <img src={iconClose} alt="" width={11.667} height={11.667} />
            </button>
          </div>
          <div className="h-px bg-law-chip" />

          {sent ? (
            <div className="flex flex-col items-start gap-3 rounded bg-law-surface p-4" role="status">
              <p className="flex items-center gap-1.5 text-sm font-medium text-law-navy">
                <img src={iconThanks} alt="" width={12.833} height={12.25} />
                Cảm ơn bạn đã đóng góp ý kiến hoàn thiện hệ thống.
              </p>
              <p className="text-xs leading-[19px] text-law-muted">Góp ý đã được ghi nhận với phạm vi “{scope}”.</p>
              <button type="button" onClick={() => { setSent(false); setText(''); }} className="text-xs font-semibold text-law-navy hover:underline">
                Gửi góp ý khác
              </button>
            </div>
          ) : (
            <>
              <fieldset className="flex flex-col gap-1">
                <legend className="pb-1 text-xs font-medium uppercase leading-4 tracking-[0.6px] text-law-ink">Phạm vi góp ý</legend>
                {/* 4 chip vừa một hàng trong ngăn rộng 448px (đệm, khoảng cách, giãn chữ nhỏ hơn); màn hẹp hơn vẫn được xuống dòng */}
                <div className="flex flex-wrap gap-1" role="radiogroup" aria-label="Phạm vi góp ý">
                  {SCOPES.map((s) => (
                    <button
                      key={s}
                      type="button"
                      role="radio"
                      aria-checked={scope === s}
                      onClick={() => setScope(s)}
                      className={`rounded-xl px-2 py-1 text-[10px] leading-[14px] tracking-[0.2px] ${
                        scope === s ? 'bg-law-blue font-medium text-white drop-shadow-[0_1px_1px_rgba(0,0,0,0.05)]' : 'bg-law-chip font-semibold text-law-muted hover:bg-law-hover'
                      }`}
                    >
                      {s}
                    </button>
                  ))}
                </div>
              </fieldset>

              <label className="flex flex-col gap-1.5">
                <span className="text-xs font-medium leading-4 tracking-[0.24px] text-law-ink">Góp ý hoặc đề xuất cho hệ thống</span>
                <textarea
                  value={text}
                  onChange={(e) => setText(e.target.value.slice(0, MAX_LEN))}
                  rows={5}
                  placeholder="Mô tả ý kiến đóng góp, đề xuất tính năng hoặc vấn đề bạn gặp phải..."
                  className="w-full resize-none rounded-lg bg-law-surface px-[9px] py-2 text-sm leading-[22.75px] text-law-ink shadow-[inset_0_1px_2px_1px_rgba(0,0,0,0.02)] placeholder:text-law-subtle focus:outline-none focus:ring-1 focus:ring-law-blue/40"
                />
                <span className="self-end text-[10px] text-law-subtle tabular-nums">{text.length}/{MAX_LEN}</span>
              </label>

              {error && <p className="rounded bg-red-50 px-3 py-2 text-xs text-red-800" role="alert">{error}</p>}

              <p className="flex items-center gap-2 rounded bg-law-surface p-2 text-[10px] font-semibold leading-[16.25px] tracking-[0.4px] text-law-subtle">
                {/* Khiên canh giữa cả khối chữ (2 dòng) */}
                <img src={iconShieldNote} alt="" width={10.667} height={13.333} className="h-[13.333px] w-[10.667px] shrink-0" />
                Ý kiến được tiếp nhận bởi Ban phát triển LawBot AI. Vui lòng không ghi số CCCD, số điện thoại hay thông tin cá nhân.
              </p>
            </>
          )}
        </div>

        <div className="flex items-center justify-end gap-1 border-t border-law-chip bg-law-surface/50 px-6 pb-6 pt-[25px]">
          <button type="button" onClick={onClose} className="rounded px-4 py-2 text-xs font-medium leading-4 tracking-[0.24px] text-law-muted hover:bg-law-hover">
            Đóng
          </button>
          {!sent && (
            <button
              type="button"
              onClick={submit}
              disabled={trimmed.length < MIN_LEN || sending}
              className="flex items-center gap-1.5 rounded bg-law-navy px-5 py-2 text-xs font-semibold leading-4 tracking-[0.24px] text-white drop-shadow-[0_1px_1px_rgba(0,0,0,0.05)] hover:bg-law-navy-hover disabled:opacity-40"
            >
              {sending ? 'Đang gửi…' : 'Gửi góp ý'}
              <img src={iconSendFeedback} alt="" width={12.667} height={10.667} />
            </button>
          )}
        </div>
      </div>
      <div className="flex-1 bg-law-ink/20 backdrop-blur-[2px]" onClick={onClose} aria-hidden="true" />
    </div>
  );
};
