import React from 'react';
import type { CitationSource } from '../types';
import iconWarnCircle from '../assets/figma/icon-warn-circle.svg';
import iconCompare from '../assets/figma/icon-compare.svg';
import iconGavelSm from '../assets/figma/icon-gavel-sm.svg';
import iconExternal from '../assets/figma/icon-external.svg';
import iconAmended from '../assets/figma/icon-amended.svg';
import iconDiff from '../assets/figma/icon-diff.svg';
import iconDocument from '../assets/figma/icon-document.svg';

// Thẻ căn cứ theo Figma (Screen 4, node 6:1393), 3 biến thể:
//  - amended: điều khoản đã sửa đổi, bổ sung (vàng)
//  - partial: văn bản hết hiệu lực một phần nhưng điều khoản vẫn áp dụng (cam)
//  - active : điều khoản còn hiệu lực (trắng)
// Nhãn ghi rõ cấp áp dụng (văn bản hay điều khoản) để không nhầm hiệu lực văn bản với hiệu lực điều khoản.

type Variant = 'amended' | 'partial' | 'active';

function variantOf(src: CitationSource): Variant {
  if (src.validity_status === 'amended') return 'amended';
  const doc = (src.document_status_raw || src.document_status || '').toLowerCase();
  if (doc === 'partially_expired' || doc.includes('một phần')) return 'partial';
  return 'active';
}

const STYLE: Record<Variant, {
  card: string; iconBox: string; pill: string; dot: string; pillText: string; footText: string; link: string;
}> = {
  amended: {
    card: 'bg-[#fffdf5] shadow-[0_4px_16px_rgba(123,88,0,0.05),inset_0_0_0_1px_#fef08a]',
    iconBox: 'bg-[#fef3c7]', pill: 'bg-[#fef3c7]', dot: 'bg-[#d97706]', pillText: 'text-[#715000]',
    footText: 'text-[#a16207]', link: 'text-law-amber',
  },
  partial: {
    card: 'bg-[#fff7f5] shadow-[0_4px_16px_rgba(194,65,12,0.05),inset_0_0_0_1px_#fed7aa]',
    iconBox: 'bg-[#ffedd5]', pill: 'bg-[#ffedd5]', dot: 'bg-[#ea580c]', pillText: 'text-[#c2410c]',
    footText: 'text-[#c2410c]', link: 'text-[#c2410c]',
  },
  active: {
    card: 'bg-white drop-shadow-[0_4px_8px_rgba(0,54,107,0.06)]',
    iconBox: 'bg-law-surface', pill: 'bg-law-chip', dot: 'bg-[#16a34a]', pillText: 'text-law-muted',
    footText: 'text-law-subtle', link: 'text-law-navy',
  },
};

interface CitationCardProps {
  source: CitationSource;
  onClick: (chunkId: number) => void;
}

export const CitationCard: React.FC<CitationCardProps> = ({ source, onClick }) => {
  const isProcedure = source.source_type === 'procedure';
  const variant = isProcedure ? 'active' : variantOf(source);
  const st = STYLE[variant];
  const score = typeof source.score === 'number' ? ` · ${source.score.toFixed(3)}` : '';

  const label = isProcedure
    ? 'Thủ tục hành chính'
    : variant === 'amended'
      ? 'Đã sửa đổi (amended)'
      : variant === 'partial'
        ? 'Văn bản hết hiệu lực một phần'
        : 'Điều khoản còn hiệu lực';

  const leadIcon = isProcedure
    ? { src: iconDocument, w: 12.75, h: 12.75 }
    : variant === 'amended'
      ? { src: iconAmended, w: 12.75, h: 11.3333 }
      : variant === 'partial'
        ? { src: iconWarnCircle, w: 14.1667, h: 14.1667 }
        : { src: iconGavelSm, w: 12.75, h: 13.4583 };
  const cornerIcon = variant === 'amended'
    ? { src: iconDiff, w: 14.625, h: 12 }
    : variant === 'partial'
      ? { src: iconCompare, w: 15, h: 12 }
      : { src: iconExternal, w: 13.5, h: 13.5 };

  const docLine = isProcedure
    ? source.source_title
    : [source.source_title, source.source_number && !source.source_title.includes(source.source_number) ? `(${source.source_number})` : '']
        .filter(Boolean)
        .join(' ');

  return (
    <button
      type="button"
      onClick={() => onClick(source.id)}
      className={`group flex min-w-0 flex-col justify-between rounded-lg p-4 text-left transition-transform hover:-translate-y-0.5 focus:outline-none focus-visible:ring-2 focus-visible:ring-law-blue/40 ${st.card}`}
      title={`Xem toàn văn ${source.reference}`}
    >
      <div className="flex w-full flex-col gap-2">
        <div className="flex w-full items-start justify-between gap-2">
          <div className="flex min-w-0 items-center gap-1">
            <span className={`flex size-7 shrink-0 items-center justify-center rounded ${st.iconBox}`}>
              <img src={leadIcon.src} alt="" width={leadIcon.w} height={leadIcon.h} />
            </span>
            <span className={`flex min-w-0 items-center gap-1 rounded-xl px-2 py-0.5 ${st.pill}`}>
              <span className={`size-1.5 shrink-0 rounded-xl ${st.dot}`} aria-hidden="true" />
              <span className={`text-[10px] font-medium leading-[14px] tracking-[0.4px] ${st.pillText}`}>
                {label}{score}
              </span>
            </span>
          </div>
          <img src={cornerIcon.src} alt="" width={cornerIcon.w} height={cornerIcon.h} className="mt-1 shrink-0 opacity-70 group-hover:opacity-100" />
        </div>

        <div className="flex flex-col gap-0.5">
          <span className="text-base font-bold leading-6 tracking-[-0.4px] text-law-navy">{source.reference}</span>
          <span className="line-clamp-2 text-[10px] font-semibold leading-[14px] tracking-[0.4px] text-law-subtle">{docLine}</span>
          {variant === 'amended' && source.amended_by ? (
            <span className="mt-0.5 line-clamp-3 rounded-lg bg-[#fef3c7] px-1 py-0.5 text-xs leading-[19.5px] text-law-muted">
              Sửa đổi, bổ sung bởi {source.amended_by}
            </span>
          ) : (
            <span className="line-clamp-3 pt-0.5 text-xs leading-[19.5px] text-law-muted">
              {variant === 'partial' ? 'Điều khoản này còn áp dụng: ' : ''}
              {source.snippet.replace(/^\[[^\]]*\]\s*/, '')}
            </span>
          )}
        </div>
      </div>

      <div className="flex w-full items-center justify-between pt-4">
        <span className={`text-[10px] font-semibold leading-[14px] tracking-[0.4px] ${st.footText}`}>
          {source.is_cross_reference ? 'Điều khoản dẫn chiếu' : isProcedure ? source.category : source.document_status || 'Văn bản pháp luật'}
        </span>
        <span className={`text-[10px] font-medium leading-[14px] tracking-[0.4px] ${st.link}`}>Xem văn bản →</span>
      </div>
    </button>
  );
};
