import React, { useEffect, useState } from 'react';

// Màn chờ khi admin lưu thủ tục / văn bản: máy chủ cắt đoạn và sinh vector BGE-M3 trên CPU trong cùng một
// request nên mất vài giây tới vài chục giây. Không có tiến độ thật từ máy chủ, vì vậy chỉ liệt kê các bước
// đang làm và số giây đã chờ (không vẽ thanh phần trăm giả).
export const SavingProgress: React.FC<{ title: string; steps: string[]; className?: string }> = ({ title, steps, className = '' }) => {
  const [started] = useState(() => Date.now());
  const [now, setNow] = useState(() => Date.now());
  useEffect(() => {
    const t = window.setInterval(() => setNow(Date.now()), 1000);
    return () => window.clearInterval(t);
  }, []);
  const seconds = Math.max(0, Math.floor((now - started) / 1000));

  return (
    <div className={`flex flex-col gap-2 rounded-lg bg-white px-4 py-3 ring-1 ring-law-border/50 ${className}`} role="status" aria-live="polite">
      <div className="flex items-center gap-2">
        <span className="size-3.5 shrink-0 animate-spin rounded-full border-2 border-law-chip border-t-law-navy" aria-hidden="true" />
        <span className="flex-1 text-xs font-semibold text-law-navy">{title}</span>
        <span className="shrink-0 text-[11px] tabular-nums text-law-muted">{seconds} giây</span>
      </div>
      <ol className="flex flex-col gap-1 pl-[22px] text-[11px] leading-4 text-law-muted">
        {steps.map((s, i) => (
          <li key={s} className="list-decimal">
            <span className="sr-only">Bước {i + 1}: </span>
            {s}
          </li>
        ))}
      </ol>
      <p className="text-[10px] leading-[14px] text-law-subtle">
        Thường mất vài giây; văn bản dài có thể lâu hơn vì mô hình chạy trên CPU. Vui lòng không đóng trang.
      </p>
    </div>
  );
};
