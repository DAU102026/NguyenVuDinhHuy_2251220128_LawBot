import React, { useState } from 'react';
import iconLock from '../assets/figma/icon-lock.svg';
import iconChipCheck from '../assets/figma/icon-chip-check.svg';

// Form góp ý khi bấm "Chưa chính xác" (Figma node 150:1474)
const REASONS = ['Sai căn cứ pháp lý', 'Thiếu thông tin', 'Khó hiểu', 'Khác'];

export const FeedbackReportForm: React.FC<{
  onSubmit: (comment: string) => void;
  onCancel: () => void;
}> = ({ onSubmit, onCancel }) => {
  const [picked, setPicked] = useState<string[]>([]);
  const [note, setNote] = useState('');

  const toggle = (r: string) => setPicked((p) => (p.includes(r) ? p.filter((x) => x !== r) : [...p, r]));
  const submit = () => {
    const tags = picked.length ? `[${picked.join(', ')}]` : '';
    onSubmit([tags, note.trim()].filter(Boolean).join(' '));
  };

  return (
    <div className="flex w-full max-w-[640px] flex-col gap-2 rounded-lg border border-law-border/30 bg-law-surface p-[17px]">
      <div className="flex flex-wrap items-center justify-between gap-2">
        <p className="text-sm font-medium leading-[22px] text-law-blue">Câu trả lời chưa đúng ở điểm nào?</p>
        <span className="flex items-center gap-1">
          <img src={iconLock} alt="" width={10.833} height={10.833} />
          <span className="text-[10px] font-semibold leading-[14px] tracking-[0.4px] text-law-subtle">Phản hồi riêng tư</span>
        </span>
      </div>
      <div className="flex flex-wrap gap-1" role="group" aria-label="Lý do">
        {REASONS.map((r) => {
          const on = picked.includes(r);
          return (
            <button
              key={r}
              type="button"
              aria-pressed={on}
              onClick={() => toggle(r)}
              className={`flex items-center gap-1 rounded-xl border px-[11px] py-[5px] text-xs leading-4 tracking-[0.24px] ${
                on ? 'border-law-blue/30 bg-law-blue/15 font-semibold text-law-blue' : 'border-law-border/20 bg-white font-medium text-law-muted hover:bg-law-bg'
              }`}
            >
              {on && <img src={iconChipCheck} alt="" width={9.508} height={7.015} />}
              {r}
            </button>
          );
        })}
      </div>
      <textarea
        value={note}
        onChange={(e) => setNote(e.target.value.slice(0, 500))}
        rows={2}
        placeholder="Ý kiến bổ sung (không bắt buộc)..."
        aria-label="Ý kiến bổ sung"
        className="w-full resize-none rounded border border-law-border/40 bg-white px-[13px] py-2 text-xs text-law-ink placeholder:text-law-subtle focus:border-law-blue/50 focus:outline-none"
      />
      <div className="flex items-center gap-1 pt-0.5">
        <button
          type="button"
          onClick={submit}
          disabled={!picked.length && !note.trim()}
          className="rounded bg-law-blue px-4 py-1.5 text-[13px] font-medium leading-[22px] text-white drop-shadow-[0_1px_1px_rgba(0,0,0,0.05)] hover:bg-law-navy disabled:opacity-50"
        >
          Gửi
        </button>
        <button type="button" onClick={onCancel} className="rounded px-2.5 py-1.5 text-[13px] leading-[22px] text-law-subtle hover:bg-law-hover">
          Hủy
        </button>
      </div>
    </div>
  );
};
