import React, { useEffect, useMemo, useState } from 'react';
import ReactMarkdown from 'react-markdown';
import remarkGfm from 'remark-gfm';
import type { Components } from 'react-markdown';
import type { CitationSource, Message } from '../types';
import { CitationCard } from './CitationCard';
import { CitationChip } from './CitationChip';
import { FeedbackReportForm } from './FeedbackReportForm';
import { LocalScopeNotice, OutOfScopeNotice, SystemErrorNotice, UnderstoodQueryNotice, UnresolvedCitationNotice } from './MessageNotices';
import { submitMessageFeedback } from '../services/api';
import { cleanLegalContent, parseServerDate } from '../utils/formatters';
import { buildMarkerResolver } from '../utils/citations';
import iconSentCheck from '../assets/figma/icon-sent-check.svg';
import iconBotScale from '../assets/figma/icon-bot-scale.svg';
import iconStepDone from '../assets/figma/icon-step-done.svg';
import iconGavel from '../assets/figma/icon-gavel.svg';
import iconDocument from '../assets/figma/icon-document.svg';
import iconShield from '../assets/figma/icon-shield.svg';
import iconThumbUp from '../assets/figma/icon-thumb-up.svg';
import iconThumbDown from '../assets/figma/icon-thumb-down.svg';
import iconCopy from '../assets/figma/icon-copy.svg';
import iconExport from '../assets/figma/icon-export.svg';
import iconTimer from '../assets/figma/icon-timer.svg';
import iconThanks from '../assets/figma/icon-thanks.svg';

interface ChatMessageProps {
  message: Message;
  onSelectChunk: (chunkId: number) => void;
  sessionToken?: string;
  // Gửi một câu hỏi (gợi ý "Hỏi câu này", nút "Thử lại")
  onSend?: (query: string) => void;
  // Câu hỏi người dùng ngay trước tin nhắn này (để thử lại / sao chép)
  question?: string;
}

const seconds = (ms: number) => `${(ms / 1000).toFixed(1).replace('.', ',')} giây`;

function timeOf(createdAt?: string): string {
  if (!createdAt) return '';
  if (/^\d{1,2}:\d{2}$/.test(createdAt)) return createdAt;
  const d = parseServerDate(createdAt);
  return d ? d.toLocaleTimeString('vi-VN', { hour: '2-digit', minute: '2-digit' }) : '';
}

/* ---------- Tin nhắn người dùng (Figma node 6:593) ---------- */
const UserMessage: React.FC<{ message: Message }> = ({ message }) => (
  <div className="flex w-full flex-col items-end">
    <div className="flex max-w-[560px] flex-col items-end gap-1">
      <div className="rounded-lg rounded-tr-sm bg-law-navy px-4 py-3">
        <p className="whitespace-pre-wrap text-sm leading-[22.75px] text-white selectable-text">{message.content}</p>
      </div>
      <div className="flex items-center gap-1.5 px-1">
        <span className="text-[10px] font-semibold leading-[14px] tracking-[0.4px] text-law-subtle">
          {[timeOf(message.created_at), 'Đã gửi'].filter(Boolean).join(' • ')}
        </span>
        <img src={iconSentCheck} alt="" width={11.8625} height={6.51354} />
      </div>
    </div>
  </div>
);

/* ---------- Tiến trình xử lý (Figma node 6:615) ---------- */
const STEPS: { key: NonNullable<Message['stage']>; label: string }[] = [
  { key: 'retrieve', label: 'Tìm căn cứ trong văn bản pháp luật' },
  { key: 'rerank', label: 'Xếp hạng lại các điều khoản liên quan' },
  { key: 'answer', label: 'Soạn câu trả lời có trích dẫn' },
];

const ElapsedChip: React.FC<{ since?: number }> = ({ since }) => {
  const [now, setNow] = useState(() => Date.now());
  useEffect(() => {
    const t = window.setInterval(() => setNow(Date.now()), 200);
    return () => window.clearInterval(t);
  }, []);
  if (!since) return null;
  return (
    <span className="ml-1 rounded-sm bg-law-chip/60 px-1.5 py-0.5 text-[13px] leading-[22px] text-law-subtle tabular-nums">
      {seconds(Math.max(0, now - since))}
    </span>
  );
};

const ProcessingSteps: React.FC<{ message: Message }> = ({ message }) => {
  const current = STEPS.findIndex((s) => s.key === (message.stage || 'retrieve'));
  return (
    <ol className="flex flex-col gap-2.5 pl-9" aria-label="Tiến trình xử lý câu hỏi">
      {STEPS.map((step, i) => {
        const state = i < current ? 'done' : i === current ? 'current' : 'waiting';
        return (
          <li key={step.key} className="flex items-center gap-2" aria-current={state === 'current' ? 'step' : undefined}>
            <span className="flex size-4 shrink-0 items-center justify-center" aria-hidden="true">
              {state === 'done' && <img src={iconStepDone} alt="" width={10.7527} height={8.0897} />}
              {state === 'current' && <span className="size-2 rounded-xl bg-law-navy motion-safe:animate-pulse" />}
              {state === 'waiting' && <span className="size-2 rounded-xl border border-law-subtle/40" />}
            </span>
            <span className={`text-sm leading-[22px] ${state === 'waiting' ? 'text-law-subtle' : 'text-law-ink'} ${state === 'current' ? 'font-medium' : ''}`}>
              {step.label}
            </span>
            {state === 'current' && <ElapsedChip since={message.stageStartedAt} />}
          </li>
        );
      })}
    </ol>
  );
};

/* Khung chờ tĩnh (Figma node 6:641): không hiệu ứng nhấp nháy */
const AnswerSkeleton: React.FC = () => (
  <div className="flex flex-col gap-4 pl-9 pt-2" aria-hidden="true">
    <div className="flex max-w-[640px] flex-col gap-2.5">
      <span className="h-3.5 w-[92%] rounded-sm bg-law-chip/80" />
      <span className="h-3.5 w-[78%] rounded-sm bg-law-chip/80" />
      <span className="h-3.5 w-[62%] rounded-sm bg-law-chip/80" />
    </div>
    <div className="flex max-w-[640px] gap-2 pt-1">
      {[iconGavel, iconDocument].map((icon, i) => (
        <span key={i} className="flex h-14 flex-1 items-center gap-2 rounded-sm border border-law-border/60 bg-law-surface/40 p-2">
          <span className="flex size-8 items-center justify-center rounded-sm bg-law-chip">
            <img src={icon} alt="" width={12.75} height={i === 0 ? 13.4583 : 12.75} />
          </span>
          <span className="flex flex-1 flex-col gap-1.5">
            <span className="h-2.5 w-3/4 rounded-sm bg-law-chip" />
            <span className="h-2 w-1/2 rounded-sm bg-law-chip" />
          </span>
        </span>
      ))}
    </div>
  </div>
);

/* ---------- Thân câu trả lời (Figma node 6:1353) ---------- */
interface Section { title: string | null; body: string }

// Tách câu trả lời theo các dòng "**Tiêu đề**: ..." do LEGAL_SYSTEM_PROMPT quy định
function splitSections(text: string): Section[] {
  const sections: Section[] = [];
  let cur: Section = { title: null, body: '' };
  for (const line of text.split('\n')) {
    const m = line.match(/^\s*\*\*([^*\n]{2,80}?)\*\*\s*:?\s*(.*)$/);
    if (m) {
      if (cur.title || cur.body.trim()) sections.push(cur);
      cur = { title: m[1].trim().replace(/:$/, ''), body: m[2] ? `${m[2]}\n` : '' };
    } else {
      cur.body += `${line}\n`;
    }
  }
  if (cur.title || cur.body.trim()) sections.push(cur);
  return sections;
}

// [1], [2, 3] -> liên kết #cite-n để hiển thị chip trích dẫn
const linkMarkers = (md: string) =>
  md.replace(/\[(\d+(?:\s*,\s*\d+)*)\](?!\()/g, (_, nums: string) =>
    nums.split(',').map((n) => `[${n.trim()}](#cite-${n.trim()})`).join(''),
  );

function markdownComponents(resolve: (n: number) => CitationSource | undefined, onSelectChunk: (id: number) => void): Components {
  return {
    a: ({ href, children }) => {
      const m = href?.match(/^#cite-(\d+)$/);
      if (!m) return <a href={href} target="_blank" rel="noreferrer" className="text-law-blue underline">{children}</a>;
      return <CitationChip n={m[1]} source={resolve(Number(m[1]))} onOpen={onSelectChunk} />;
    },
    strong: ({ children }) => <strong className="font-medium text-law-ink">{children}</strong>,
    ul: ({ children }) => <ul className="flex flex-col gap-1">{children}</ul>,
    ol: ({ children }) => <ol className="flex list-decimal flex-col gap-1 pl-5">{children}</ol>,
    li: ({ children }) => <li className="relative pl-3 before:absolute before:left-0 before:top-[10px] before:size-1 before:rounded-full before:bg-law-subtle">{children}</li>,
    p: ({ children }) => <p className="mb-2 last:mb-0">{children}</p>,
  };
}

const AnswerBody: React.FC<{ message: Message; onSelectChunk: (id: number) => void }> = ({ message, onSelectChunk }) => {
  const sections = useMemo(() => splitSections(cleanLegalContent(message.content || '')), [message.content]);
  const resolve = useMemo(() => buildMarkerResolver(message), [message]);
  const components = useMemo(() => markdownComponents(resolve, onSelectChunk), [resolve, onSelectChunk]);
  return (
    <div className="flex flex-col gap-4 pl-1 selectable-text text-justify">
      {sections.map((sec, i) => {
        const isSummary = sec.title ? /tóm tắt/i.test(sec.title) : i === 0;
        const isLast = i === sections.length - 1;
        if (isSummary) {
          // Đoạn tóm tắt đầu tiên cỡ 20px (Figma node 6:1354). Dùng chung font Be Vietnam Pro thay vì Noto Serif theo yêu cầu; các đoạn sau dùng cỡ chữ thường
          const body = sec.body.trim();
          const cut = body.search(/\n\s*\n/);
          const lead = cut > 0 ? body.slice(0, cut) : body;
          const rest = cut > 0 ? body.slice(cut).trim() : '';
          return (
            <div key={i} className="flex flex-col gap-3">
              <div className="text-xl leading-[32.5px] text-law-ink [&_strong]:font-semibold [&_strong]:text-law-navy">
                <ReactMarkdown remarkPlugins={[remarkGfm]} components={components}>{linkMarkers(lead)}</ReactMarkdown>
                {message.isStreaming && isLast && !rest && <span className="cursor-blink" />}
              </div>
              {rest && (
                <div className="text-sm leading-[22.75px] text-law-muted">
                  <ReactMarkdown remarkPlugins={[remarkGfm]} components={components}>{linkMarkers(rest)}</ReactMarkdown>
                  {message.isStreaming && isLast && <span className="cursor-blink" />}
                </div>
              )}
            </div>
          );
        }
        return (
          <section key={i} className="flex flex-col gap-1">
            {sec.title && (
              <h3 className="flex items-center gap-1 text-base font-semibold uppercase leading-6 tracking-[0.4px] text-law-navy">
                <span className="size-1.5 shrink-0 rounded-xl bg-law-navy" aria-hidden="true" />
                {sec.title}
              </h3>
            )}
            <div className="pl-4 text-sm leading-[22.75px] text-law-muted">
              <ReactMarkdown remarkPlugins={[remarkGfm]} components={components}>{linkMarkers(sec.body.trim())}</ReactMarkdown>
              {message.isStreaming && isLast && <span className="cursor-blink" />}
            </div>
          </section>
        );
      })}
    </div>
  );
};

/* ---------- Tin nhắn của LawBot ---------- */
const BotMessage: React.FC<ChatMessageProps> = ({ message, onSelectChunk, sessionToken, onSend, question }) => {
  const [copied, setCopied] = useState(false);
  const [reportOpen, setReportOpen] = useState(false);
  const [reportSent, setReportSent] = useState(false);
  const [feedback, setFeedback] = useState<'like' | 'dislike' | null>(
    message.rating === 1 ? 'like' : message.rating === -1 ? 'dislike' : null,
  );
  const hasContent = Boolean(message.content);
  const waiting = Boolean(message.isStreaming && !hasContent);

  const isNotFoundAnswer = /chưa tìm thấy quy định|hệ thống chưa tìm thấy|chưa tìm thấy thông tin|không tìm thấy thông tin|không tìm thấy quy định|chưa có thông tin về vấn đề này trong tài liệu/i.test(
    message.content || '',
  );
  // Lịch sử phiên (API 6) trả intent = 'legal' cho câu pháp lý, nên chỉ intent khác 'legal' mới là xã giao
  const isSmalltalk = Boolean(message.intent && message.intent !== 'legal');
  const hasValidSources = Boolean(!isSmalltalk && !isNotFoundAnswer && message.sources && message.sources.length > 0);
  // Câu pháp lý đã được trả lời nhưng không đối chiếu được căn cứ nào (mục 3.6)
  const done = !message.isStreaming && !message.stopped;
  // Gemini không phản hồi (llm_error) hoặc mất kết nối giữa luồng
  const isSystemError = Boolean(done && (message.timing?.llm_error || /⚠️ Lỗi kết nối/.test(message.content || '')));
  // Câu hỏi bị từ chối vì không tìm thấy căn cứ (nhánh refusal của API 7)
  const isOutOfScope = Boolean(
    done && !isSystemError && !message.errorCode && !hasValidSources &&
      (message.is_unanswered || /chưa tìm thấy căn cứ pháp luật phù hợp/i.test(message.content || '')),
  );
  const isCitationUnresolved = Boolean(
    !message.isStreaming && !message.stopped && !isSmalltalk && !isNotFoundAnswer && !message.is_unanswered &&
      !message.timing?.llm_error && hasContent && !hasValidSources,
  );

  const status = message.stopped
    ? 'Đã dừng theo yêu cầu'
    : waiting
      ? 'Đang xử lý căn cứ pháp lý...'
      : message.isStreaming
        ? 'Đang phản hồi trực tiếp...'
        : '';

  const canRate = Boolean(message.id) && !message.stopped;
  // Mỗi câu trả lời chỉ đánh giá một lần (server cũng chặn, trả 409 ALREADY_RATED)
  const rated = feedback !== null;
  const handleRating = (type: 'like' | 'dislike') => {
    if (rated || !canRate) return;
    // "Chưa chính xác": mở form hỏi lý do, chỉ ghi đánh giá khi người dùng bấm Gửi
    if (type === 'dislike') {
      setReportOpen((o) => !o);
      return;
    }
    setFeedback('like');
    setReportOpen(false);
    submitMessageFeedback(message.id!, 1, '', sessionToken);
  };

  const handleReport = (comment: string) => {
    if (rated) return;
    setFeedback('dislike');
    setReportOpen(false);
    setReportSent(true);
    if (canRate) submitMessageFeedback(message.id!, -1, comment, sessionToken);
  };

  const handleCopy = () => {
    if (!message.content) return;
    navigator.clipboard.writeText(cleanLegalContent(message.content));
    setCopied(true);
    window.setTimeout(() => setCopied(false), 2000);
  };

  // "Xuất văn bản": tải câu trả lời kèm danh sách căn cứ dưới dạng .txt
  const handleExport = () => {
    const lines = [
      'LawBot AI - Trích lục câu trả lời (thông tin tham khảo, không thay thế tư vấn pháp lý)',
      '',
      cleanLegalContent(message.content || ''),
    ];
    if (hasValidSources) {
      lines.push('', 'Căn cứ trích dẫn:');
      message.sources!.forEach((s, i) => lines.push(`${i + 1}. ${s.reference} - ${s.source_title}${s.source_number ? ` (${s.source_number})` : ''}`));
    }
    const url = URL.createObjectURL(new Blob([lines.join('\n')], { type: 'text/plain;charset=utf-8' }));
    const a = document.createElement('a');
    a.href = url;
    a.download = `lawbot-tra-loi-${message.id ?? 'moi'}.txt`;
    a.click();
    URL.revokeObjectURL(url);
  };

  const timingText = [
    message.firstTokenMs != null ? `Token đầu ${seconds(message.firstTokenMs)}` : '',
    message.doneMs != null ? `Hoàn tất ${seconds(message.doneMs)}` : '',
  ].filter(Boolean).join(' · ');

  const time = timeOf(message.created_at) || (message.sentAt ? timeOf(new Date(message.sentAt).toISOString()) : '');

  // Thông báo từ chối: khung riêng (Figma node 99:5913), không có thanh đánh giá
  if (isOutOfScope) {
    return (
      <div className="flex w-full flex-col gap-3">
        <OutOfScopeNotice
          time={time}
          text={cleanLegalContent(message.content || '').replace(/^⚠️\s*/, '')}
          onAsk={onSend}
          onReport={canRate && !rated ? () => setReportOpen(true) : undefined}
        />
        {reportOpen && <FeedbackReportForm onSubmit={handleReport} onCancel={() => setReportOpen(false)} />}
        {reportSent && <ReportThanks />}
      </div>
    );
  }

  const ratingButtons = (
    <>
      <button
        type="button"
        onClick={() => handleRating('like')}
        aria-pressed={feedback === 'like'}
        disabled={rated}
        className={`rounded p-1.5 transition-colors disabled:cursor-default ${feedback === 'like' ? 'bg-law-active/60' : rated ? 'opacity-40' : 'hover:bg-law-hover'}`}
        title={rated ? 'Bạn đã đánh giá câu trả lời này' : 'Hữu ích'}
        aria-label="Hữu ích"
      >
        <img src={iconThumbUp} alt="" width={15.75} height={15} />
      </button>
      <button
        type="button"
        onClick={() => handleRating('dislike')}
        aria-pressed={feedback === 'dislike'}
        aria-expanded={rated ? undefined : reportOpen}
        disabled={rated}
        className={`rounded p-1.5 transition-colors disabled:cursor-default ${feedback === 'dislike' || reportOpen ? 'bg-red-100' : rated ? 'opacity-40' : 'hover:bg-law-hover'}`}
        title={rated ? 'Bạn đã đánh giá câu trả lời này' : 'Chưa chính xác'}
        aria-label="Chưa chính xác"
      >
        <img src={iconThumbDown} alt="" width={15.75} height={15} />
      </button>
    </>
  );

  const copyButton = (
    <>
      <button
        type="button"
        onClick={handleCopy}
        className="rounded p-1.5 hover:bg-law-hover transition-colors"
        title={copied ? 'Đã sao chép' : 'Sao chép câu trả lời'}
        aria-label="Sao chép câu trả lời"
      >
        <img src={iconCopy} alt="" width={12.75} height={15} />
      </button>
      {copied && <span className="text-[11px] text-law-subtle" role="status">Đã sao chép</span>}
    </>
  );

  return (
    <article className="flex w-full flex-col gap-4" aria-busy={message.isStreaming || undefined}>
      {/* Phần đầu (Figma node 6:604); câu xã giao không có phần đầu */}
      {!isSmalltalk && (
        <header className="flex flex-wrap items-center gap-2">
          <span className="flex size-7 items-center justify-center rounded-sm bg-law-chip">
            <img src={iconBotScale} alt="" width={15} height={14.25} />
          </span>
          <span className="flex items-baseline gap-1 font-semibold">
            <span className="text-base leading-6 text-law-ink">LawBot AI</span>
            <span className="text-[10px] leading-[14px] text-law-subtle">Pháp chế tự động</span>
          </span>
          {status && (
            <>
              <span className="px-1 text-sm leading-[22px] text-law-border" aria-hidden="true">•</span>
              <span role="status" className={`text-xs font-medium leading-4 tracking-[0.3px] ${message.stopped ? 'text-law-subtle' : 'text-law-amber'}`}>
                {status}
              </span>
            </>
          )}
        </header>
      )}

      {!isSmalltalk && message.rewritten_query && message.rewritten_query.trim().length > 3 && (
        <UnderstoodQueryNotice text={message.rewritten_query.trim()} />
      )}

      {waiting ? (
        <>
          <ProcessingSteps message={message} />
          <AnswerSkeleton />
        </>
      ) : isSystemError ? (
        <SystemErrorNotice
          detail={
            message.timing?.llm_error
              ? 'Mô hình ngôn ngữ (Gemini API) không trả lời được câu hỏi này'
              : (message.content || '').split('⚠️').pop()!.trim() || 'Mất kết nối tới máy chủ'
          }
          question={question}
          onRetry={onSend && question ? () => onSend(question) : undefined}
        />
      ) : (
        hasContent && <AnswerBody message={message} onSelectChunk={onSelectChunk} />
      )}

      {/* Nhãn phạm vi khi câu trả lời dẫn thủ tục bản địa phương */}
      {!message.isStreaming && hasValidSources && message.sources!.some((s) => s.is_local) && (
        <div className="pt-4">
          <LocalScopeNotice
            authorities={[...new Set(message.sources!.filter((s) => s.is_local && s.issuing_authority).map((s) => s.issuing_authority!))]}
          />
        </div>
      )}

      {/* Căn cứ trích dẫn (Figma node 6:1382) */}
      {!message.isStreaming && hasValidSources && (
        <section aria-label="Căn cứ trích dẫn" className="flex flex-col gap-2 pt-4">
          <div className="flex flex-wrap items-center justify-between gap-2 pb-1">
            <div className="flex items-center gap-1">
              <img src={iconShield} alt="" width={10.6667} height={13.3333} />
              <h4 className="text-xs font-semibold uppercase leading-4 tracking-[0.3px] text-law-ink">Căn cứ trích dẫn</h4>
              <span className="text-[10px] font-semibold leading-[14px] tracking-[0.4px] text-law-subtle">• Đã lọc văn bản hết hiệu lực</span>
            </div>
            <span className="text-[10px] font-semibold uppercase leading-[14px] tracking-[0.5px] text-law-subtle">
              {message.sources!.length} căn cứ được viện dẫn
            </span>
          </div>
          <div className="grid grid-cols-1 gap-2 sm:grid-cols-2 lg:grid-cols-3">
            {message.sources!.map((src) => (
              <CitationCard key={`${src.id}-${src.rank ?? 'x'}`} source={src} onClick={onSelectChunk} />
            ))}
          </div>
        </section>
      )}

      {isCitationUnresolved && !isSystemError && !message.errorCode && <UnresolvedCitationNotice />}

      {/* Thanh thao tác (Figma node 6:1440). Câu xã giao chỉ có nút sao chép; thông báo lỗi không có thanh này */}
      {!message.isStreaming && hasContent && !isSystemError && !message.errorCode && (
        isSmalltalk ? (
          <div className="flex items-center gap-1">{copyButton}</div>
        ) : (
          <div className="flex flex-wrap items-center justify-between gap-2 pt-1">
            <div className="flex items-center gap-1">
              {canRate && ratingButtons}
              {copyButton}
              <span className="mx-1 h-3 w-px bg-law-border" aria-hidden="true" />
              <button
                type="button"
                onClick={handleExport}
                className="flex items-center gap-1 rounded-sm px-2 py-1 text-xs font-medium leading-4 tracking-[0.24px] text-law-subtle hover:bg-law-hover transition-colors"
              >
                <img src={iconExport} alt="" width={10.6667} height={10.6667} />
                Xuất văn bản
              </button>
            </div>
            {timingText && (
              <div className="flex items-center gap-1">
                <img src={iconTimer} alt="" width={9.33333} height={11.6667} />
                <span className="text-[10px] font-semibold leading-[14px] tracking-[0.4px] text-law-subtle">{timingText}</span>
              </div>
            )}
          </div>
        )
      )}

      {reportOpen && <FeedbackReportForm onSubmit={handleReport} onCancel={() => setReportOpen(false)} />}
      {reportSent && <ReportThanks />}
    </article>
  );
};

const ReportThanks: React.FC = () => (
  <p className="flex items-center gap-1 text-xs leading-[22px] text-law-subtle" role="status">
    <img src={iconThanks} alt="" width={12.833} height={12.25} />
    Cảm ơn bạn đã góp ý hoàn thiện LawBot
  </p>
);

export const ChatMessageItem: React.FC<ChatMessageProps> = (props) =>
  props.message.sender === 'user' ? <UserMessage message={props.message} /> : <BotMessage {...props} />;
