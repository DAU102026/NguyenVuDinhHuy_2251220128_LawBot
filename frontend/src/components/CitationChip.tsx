import React from 'react';
import type { CitationSource } from '../types';
import iconDocExcerpt from '../assets/figma/icon-doc-excerpt.svg';

// Chip [n] trong câu trả lời. Rê chuột hoặc focus để xem trích lược (Figma Screen 7, node 99:5637), bấm để mở toàn văn.
export const CitationChip: React.FC<{
  n: string;
  source?: CitationSource;
  onOpen: (chunkId: number) => void;
}> = ({ n, source, onOpen }) => {
  const base = 'mx-0.5 inline-flex h-4 min-w-4 items-center justify-center rounded-sm bg-law-chip px-1 align-[2px] text-[10px] font-semibold leading-none text-law-navy';
  if (!source) return <span className={base}>{n}</span>;

  const excerpt = source.snippet.replace(/^\[[^\]]*\]\s*/, '').replace(/\s+/g, ' ').trim();
  return (
    <span className="group/cite relative inline-block">
      <button
        type="button"
        onClick={() => onOpen(source.id)}
        className={`${base} hover:bg-law-active focus:outline-none focus-visible:ring-2 focus-visible:ring-law-blue/40`}
        aria-label={`Căn cứ ${n}: ${source.reference}, ${source.source_title}`}
        aria-describedby={`cite-tip-${source.id}-${n}`}
      >
        {n}
      </button>
      <span
        role="tooltip"
        id={`cite-tip-${source.id}-${n}`}
        // max-md:hidden: điện thoại không rê chuột được (chạm [n] đã mở toàn văn); khung ẩn kiểu invisible vẫn chiếm chỗ,
        // [n] gần mép phải làm khung chat rộng hơn màn hình và kéo ngang được
        className="pointer-events-none invisible absolute bottom-full left-1/2 z-30 max-md:hidden mb-2 w-[min(340px,80vw)] -translate-x-[40px] rounded-lg bg-[#fcfaf5] p-3 text-left opacity-0 drop-shadow-[0_4px_10px_rgba(0,54,107,0.07)] transition-opacity duration-150 group-hover/cite:visible group-hover/cite:opacity-100 group-focus-within/cite:visible group-focus-within/cite:opacity-100"
      >
        <span className="flex items-center gap-1 pb-1">
          <img src={iconDocExcerpt} alt="" width={10.2917} height={10.8333} />
          <span className="text-[10px] font-semibold uppercase leading-[14px] tracking-[0.5px] text-law-navy">Trích lược văn bản</span>
        </span>
        <span className="line-clamp-4 block font-serif text-[13px] italic leading-[21px] text-law-ink">"{excerpt}"</span>
        <span className="flex items-center justify-between gap-2 pt-3">
          <span className="text-[10px] font-medium leading-[14px] tracking-[0.4px] text-law-navy">Bấm để xem toàn văn →</span>
          <span className="truncate text-[11px] font-semibold leading-[14px] tracking-[0.4px] text-law-subtle">{source.reference}</span>
        </span>
        <span className="absolute -bottom-1.5 left-[46px] size-3 rotate-45 bg-[#fcfaf5]" aria-hidden="true" />
      </span>
    </span>
  );
};
