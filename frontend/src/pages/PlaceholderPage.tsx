import { Link } from 'react-router-dom';

// Trang tạm cho các màn hình chưa làm lại theo Figma (xóa dần theo từng giai đoạn)
export function PlaceholderPage({ title, stage }: { title: string; stage: string }) {
  return (
    <div className="flex h-full items-center justify-center p-6">
      <div className="max-w-md rounded-lg bg-white p-8 text-center shadow-law-card">
        <span className="inline-block rounded-sm bg-law-chip px-2 py-0.5 text-[10px] font-medium tracking-[0.25px] text-law-amber">
          {stage}
        </span>
        <h1 className="mt-3 font-serif text-2xl font-medium tracking-[-0.6px] text-law-ink">{title}</h1>
        <p className="mt-2 text-sm text-law-muted">Màn hình này đang được làm lại theo thiết kế Figma.</p>
        <Link to="/" className="mt-6 inline-block rounded bg-law-navy px-4 py-2 text-xs text-white hover:bg-law-navy-hover">
          Về trang tư vấn
        </Link>
      </div>
    </div>
  );
}
