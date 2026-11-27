import React, { useState } from 'react';
import iconBotScaleWhite from '../assets/figma/icon-bot-scale-white.svg';
import iconArrowNavy from '../assets/figma/icon-arrow-navy.svg';
import iconInfo from '../assets/figma/icon-info.svg';
import iconCopySm from '../assets/figma/icon-copy-sm.svg';
import iconFlagSm from '../assets/figma/icon-flag-sm.svg';
import iconServer from '../assets/figma/icon-server.svg';
import iconReload from '../assets/figma/icon-reload.svg';
import iconCopyQuestion from '../assets/figma/icon-copy-question.svg';
import iconTerminal from '../assets/figma/icon-terminal.svg';
import iconRagQuery from '../assets/figma/icon-rag-query.svg';
import iconClock from '../assets/figma/icon-clock.svg';
import iconAlertTriangle from '../assets/figma/icon-alert-triangle.svg';

const useCopied = () => {
  const [copied, setCopied] = useState(false);
  const copy = (text: string) => {
    navigator.clipboard.writeText(text);
    setCopied(true);
    window.setTimeout(() => setCopied(false), 2000);
  };
  return { copied, copy };
};

/* ---------- Ngoài phạm vi dữ liệu (Figma node 99:5913) ---------- */
const SUPPORTED_SAMPLES = [
  // Chỉ dùng câu đã chấm "Đúng, trích dẫn đúng, không ảo giác" trong benchmark (TTHC_DD_01, TTHC_LD_01, TTHC_HT_01)
  { tag: 'Đất đai', q: 'Thủ tục cấp đổi Giấy chứng nhận quyền sử dụng đất, quyền sở hữu tài sản gắn liền với đất gồm những giấy tờ gì?' },
  { tag: 'Lao động', q: 'Trong thời hạn bao lâu kể từ khi chấm dứt hợp đồng lao động thì phải nộp hồ sơ hưởng trợ cấp thất nghiệp?' },
  { tag: 'Hộ tịch', q: 'Thủ tục đăng ký kết hôn tại Ủy ban nhân dân cấp xã có mất lệ phí không?' },
];

export const OutOfScopeNotice: React.FC<{
  time: string;
  text: string;
  onAsk?: (q: string) => void;
  onReport?: () => void;
  // Câu hỏi bị từ chối khi đang lọc một lĩnh vực: tên lĩnh vực và nút gửi lại với phạm vi Toàn bộ
  scopeLabel?: string;
  onRetryAll?: () => void;
}> = ({ time, text, onAsk, onReport, scopeLabel, onRetryAll }) => {
  const { copied, copy } = useCopied();
  return (
    <article className="flex w-full flex-col gap-5">
      <header className="flex items-center gap-2">
        <span className="flex size-6 items-center justify-center rounded-sm bg-law-blue">
          <img src={iconBotScaleWhite} alt="" width={12.5} height={11.875} />
        </span>
        <span className="text-xs font-semibold leading-4 tracking-[0.3px] text-law-navy">LawBot AI</span>
        <span className="rounded-sm bg-law-chip px-2 py-0.5 text-[10px] font-bold uppercase leading-[14px] tracking-[0.5px] text-law-muted">Thông báo hệ thống</span>
        {time && <span className="ml-auto text-[10px] font-bold leading-[14px] tracking-[0.4px] text-law-subtle">{time}</span>}
      </header>

      <div className="relative rounded-b-lg rounded-tr-lg bg-law-surface p-6 drop-shadow-[0_1px_1px_rgba(0,0,0,0.05)]">
        <span className="absolute bottom-5 left-0 top-5 w-0.5 rounded-xl bg-law-navy" aria-hidden="true" />
        <div className="flex flex-col gap-4 pl-2">
          <p className="font-serif text-xl sm:text-justify font-medium leading-[27.5px] text-law-ink">{text}</p>
          {scopeLabel && (
            <div className="flex flex-wrap items-center gap-3 rounded-md bg-amber-50 px-3 py-2 ring-1 ring-amber-200">
              <p className="flex-1 text-xs leading-5 text-amber-900">
                Bạn đang giới hạn tra cứu trong lĩnh vực <strong className="font-semibold">{scopeLabel}</strong>. Câu hỏi có thể thuộc lĩnh vực khác.
              </p>
              {onRetryAll && (
                <button
                  type="button"
                  onClick={onRetryAll}
                  className="shrink-0 rounded-sm bg-law-navy px-3 py-1.5 text-xs font-semibold text-white hover:bg-law-navy-hover"
                >
                  Tìm lại trên toàn bộ văn bản
                </button>
              )}
            </div>
          )}
          <div className="py-1"><div className="h-px bg-law-border/40" /></div>
          <div className="flex flex-col gap-2">
            <p className="pb-0.5 text-[10px] font-semibold uppercase leading-[14px] tracking-[0.5px] text-law-muted">Các nội dung pháp lý phổ biến được bảo trợ:</p>
            {SUPPORTED_SAMPLES.map((s) => (
              <button
                key={s.tag}
                type="button"
                onClick={() => onAsk?.(s.q)}
                disabled={!onAsk}
                className="group flex w-full items-center gap-3 rounded-md bg-white px-4 py-3 text-left ring-1 ring-law-border/30 transition hover:bg-law-bg hover:ring-law-blue/40 disabled:cursor-default max-sm:flex-col max-sm:items-start max-sm:gap-2"
              >
                {/* Nhãn cùng độ rộng để các câu hỏi thẳng cột */}
                <span className="w-[72px] shrink-0 self-start rounded-sm bg-[#dfe9f7] py-0.5 text-center text-[10px] font-semibold leading-[18px] tracking-[0.4px] text-law-muted sm:mt-0.5">
                  {s.tag}
                </span>
                <span className="min-w-0 flex-1 text-[13px] sm:text-justify leading-[22px] text-law-ink">{s.q}</span>
                {onAsk && (
                  <span className="flex shrink-0 items-center gap-1 whitespace-nowrap opacity-85 group-hover:opacity-100 max-sm:self-end">
                    <span className="text-xs font-semibold leading-4 tracking-[0.24px] text-law-navy">Hỏi câu này</span>
                    <img src={iconArrowNavy} alt="" width={10.667} height={10.667} className="transition-transform group-hover:translate-x-0.5" />
                  </span>
                )}
              </button>
            ))}
          </div>
          <div className="flex gap-2 pt-1">
            <img src={iconInfo} alt="" width={13.333} height={15.333} className="h-[15.333px] w-[13.333px] shrink-0 self-start" />
            <p className="text-xs leading-[19.5px] text-law-muted sm:text-justify">
              LawBot AI hiện được tối ưu hóa dữ liệu pháp lý chuyên sâu cho 3 nhóm thủ tục trọng điểm: Hộ tịch &amp; Nhân thân, Đất đai (kể cả cấp Giấy chứng nhận nhà ở), Lao động &amp; BHXH.
            </p>
          </div>
        </div>
      </div>

      <div className="flex items-center gap-4 px-1">
        <button type="button" onClick={() => copy(text)} className="flex items-center gap-1 rounded-sm py-1 hover:underline">
          <img src={iconCopySm} alt="" width={11.333} height={13.333} />
          <span className="text-[10px] font-semibold leading-[14px] tracking-[0.4px] text-law-subtle">{copied ? 'Đã sao chép' : 'Sao chép thông báo'}</span>
        </button>
        {onReport && (
          <>
            <span className="text-sm leading-[22px] text-law-muted" aria-hidden="true">·</span>
            <button type="button" onClick={onReport} className="flex items-center gap-1 rounded-sm py-1 hover:underline">
              <img src={iconFlagSm} alt="" width={10} height={11.333} />
              <span className="text-[10px] font-semibold leading-[14px] tracking-[0.4px] text-law-subtle">Góp ý độ phù hợp</span>
            </button>
          </>
        )}
      </div>
    </article>
  );
};

/* ---------- Lỗi hệ thống / quá tải (Figma node 60:4187) ----------
   Bỏ phần "Mã phản hồi" và "Báo cáo kỹ thuật" của bản mẫu vì backend không trả mã lỗi chi tiết. */
export const SystemErrorNotice: React.FC<{
  detail: string;
  question?: string;
  onRetry?: () => void;
}> = ({ detail, question, onRetry }) => {
  const { copied, copy } = useCopied();
  return (
    <div className="w-full overflow-hidden rounded bg-[#dfe9f7] p-6 shadow-[0_1px_2px_0_rgba(0,0,0,0.05)]" role="alert">
      <div className="flex flex-col gap-4 pl-2">
        <div className="flex items-center gap-1.5 border-b border-law-border/30 pb-[5px]">
          <img src={iconServer} alt="" width={12} height={12.667} />
          <p className="text-xs font-medium leading-4 tracking-[0.24px] text-law-muted">
            Trạng thái dịch vụ AI: <span className="text-law-ink">tạm thời không phản hồi</span>
          </p>
        </div>
        <div className="flex flex-col gap-2 py-1">
          <h3 className="font-serif text-xl font-medium leading-[27.5px] text-law-ink">
            Hệ thống đang quá tải hoặc đã hết hạn mức xử lý. Vui lòng thử lại sau ít phút.
          </h3>
          <p className="text-sm leading-[22.75px] text-law-muted">
            Phiên làm việc của bạn vẫn được bảo lưu, vui lòng không gửi lại câu hỏi liên tục.
          </p>
        </div>
        <div className="flex flex-wrap items-center gap-2 pt-2">
          {onRetry && (
            <button type="button" onClick={onRetry} className="flex items-center gap-2 rounded-sm bg-law-blue px-4 py-2 text-base font-semibold leading-6 text-white drop-shadow-[0_1px_1px_rgba(0,0,0,0.05)] hover:bg-law-navy">
              <img src={iconReload} alt="" width={12} height={12} />
              Thử lại
            </button>
          )}
          {question && (
            <button type="button" onClick={() => copy(question)} className="flex items-center gap-1.5 rounded-sm bg-law-chip px-4 py-2 text-sm leading-[22px] text-law-muted hover:bg-law-hover">
              <img src={iconCopyQuestion} alt="" width={11.333} height={13.333} />
              {copied ? 'Đã sao chép câu hỏi' : 'Sao chép nội dung câu hỏi'}
            </button>
          )}
        </div>
        <div className="flex flex-wrap items-center justify-between gap-2 border-t border-law-border/30 pt-[9px]">
          <span className="flex min-w-0 items-center gap-1">
            <img src={iconTerminal} alt="" width={11.667} height={9.333} />
            <span className="truncate text-[10px] font-bold leading-[14px] tracking-[-0.25px] text-law-subtle">{detail}</span>
          </span>
          <span className="flex items-center gap-1">
            <img src={iconClock} alt="" width={10.833} height={10.833} />
            <span className="text-[10px] font-semibold leading-[14px] tracking-[0.4px] text-law-subtle">Khuyến nghị thử lại sau vài giây</span>
          </span>
        </div>
      </div>
    </div>
  );
};

/* ---------- Nhãn phạm vi địa phương (đề cương mục 6.1.2) ---------- */
// Câu trả lời dẫn thủ tục do UBND một tỉnh/thành công bố: thời hạn, lệ phí, nơi nộp có thể khác nơi khác.
// Cùng màu với nhãn "Bản địa phương" ở trang chi tiết thủ tục.
export const LocalScopeNotice: React.FC<{ authorities: string[] }> = ({ authorities }) => (
  <p className="flex w-full items-start gap-2 rounded-lg bg-[#fffbeb] px-3 py-2 text-xs leading-[18px] text-[#92400e]" role="note">
    <span className="mt-[5px] size-1.5 shrink-0 rounded-full bg-[#b45309]" aria-hidden="true" />
    <span>
      <span className="font-semibold">Phạm vi địa phương · </span>
      Câu trả lời dẫn thủ tục do {authorities.length ? authorities.join(', ') : 'một tỉnh/thành'} công bố. Thời hạn, lệ phí và nơi nộp có thể khác ở
      tỉnh/thành của bạn, hãy kiểm tra lại trên Cổng Dịch vụ công của địa phương mình.
    </span>
  </p>
);

/* ---------- Chuẩn hóa câu hỏi (Figma node 6:1346 "Query Normalization Bar") ---------- */
// Câu hệ thống dùng để tra cứu khi khác câu người dùng gõ: sau khi mở rộng viết tắt / thêm dấu (core/query_prep.py)
// hoặc viết lại theo ngữ cảnh hội thoại (Query Rewriter, lượt 2+). Người dùng thấy bot hiểu gì để tự sửa nếu sai.
export const UnderstoodQueryNotice: React.FC<{ text: string }> = ({ text }) => (
  <p className="flex w-fit max-w-full items-start gap-1 rounded bg-[#e4effd] px-2 py-1" role="note">
    <img src={iconRagQuery} alt="" width={14} height={11} className="mt-[3px] shrink-0" />
    <span className="shrink-0 text-xs font-medium leading-4 text-[#121c26]">Chuẩn hóa câu hỏi:</span>
    <span className="min-w-0 text-xs leading-[18px] text-[#424750] [overflow-wrap:anywhere]">{text}</span>
  </p>
);

/* ---------- Chưa xác định căn cứ (Figma node 222:204) ---------- */
export const UnresolvedCitationNotice: React.FC = () => (
  <div className="flex w-full items-start gap-3 rounded-xl border border-[#fcd34d] bg-[#fffbeb] px-4 py-3.5">
    <img src={iconAlertTriangle} alt="" width={20} height={20} className="shrink-0" />
    <div className="flex flex-col gap-1">
      <p className="text-sm font-semibold text-[#78350f]">Chưa xác định được căn cứ cho câu trả lời này</p>
      <p className="text-xs text-[#92400e]">
        Câu trả lời không viện dẫn Điều/Khoản nào khớp với các đoạn luật đã truy xuất, nên hệ thống không gán căn cứ. Bạn nên đặt lại câu hỏi cụ thể hơn hoặc tra cứu tại mục Thủ tục hành chính.
      </p>
    </div>
  </div>
);
