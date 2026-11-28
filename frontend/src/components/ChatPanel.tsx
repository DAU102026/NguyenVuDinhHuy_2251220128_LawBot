import React, { useState, useRef, useEffect, useLayoutEffect } from 'react';
import type { Message } from '../types';
import { ChatMessageItem } from './ChatMessage';
import { ScopePicker } from './ScopePicker';
import type { Scope } from '../utils/scope';
import { parseServerDate } from '../utils/formatters';
import iconArrowRight from '../assets/figma/icon-arrow-right.svg';
import iconSend from '../assets/figma/icon-send.svg';
import iconBan from '../assets/figma/icon-ban.svg';
import iconListCheck from '../assets/figma/icon-list-check.svg';
import iconLockLg from '../assets/figma/icon-lock-lg.svg';
import iconSendLg from '../assets/figma/icon-send-lg.svg';
import iconShieldAmber from '../assets/figma/icon-shield-amber.svg';
import iconChevron from '../assets/figma/icon-rag-expand.svg';

// BR-04: độ dài câu hỏi tối đa (khớp MAX_QUESTION_LENGTH ở backend chatbot/views.py)
const MAX_QUESTION_LENGTH = 500;
// BR-04: số câu hỏi tối đa mỗi phiên (khớp MAX_QUESTIONS_PER_SESSION ở backend)
const MAX_QUESTIONS_PER_SESSION = 20;

// Nhận diện thông tin định danh trong câu hỏi (Figma node 60:4020): số CCCD 12 chữ số, số điện thoại di động
const CCCD_RE = /(?<!\d)\d{12}(?!\d)/g;
const PHONE_RE = /(?<![\d+])(?:\+84|0)\d{9}(?!\d)/g;
function detectPersonalId(text: string): string | null {
  if (new RegExp(CCCD_RE.source).test(text)) return 'Phát hiện chuỗi 12 chữ số:';
  if (new RegExp(PHONE_RE.source).test(text)) return 'Phát hiện số điện thoại:';
  return null;
}
const scrubIds = (text: string, replacement: string) =>
  text.replace(CCCD_RE, replacement).replace(PHONE_RE, replacement);

interface ChatPanelProps {
  messages: Message[];
  isStreaming: boolean;
  // opts.scope: gửi với phạm vi khác phạm vi đang chọn (nút "Tìm lại trên toàn bộ văn bản")
  onSendMessage: (query: string, opts?: { scope?: Scope }) => void;
  // Phạm vi tra cứu theo lĩnh vực của cuộc trò chuyện đang mở ('' = toàn bộ)
  scope: Scope;
  onScopeChange: (scope: Scope) => void;
  onSelectChunk: (chunkId: number) => void;
  onSelectSuggestion: (question: string) => void;
  sessionToken?: string;
  onStop?: () => void;
  onNewSession?: () => void;
  // Câu hỏi soạn sẵn (vd. từ nút "Hỏi trợ lý về thủ tục này"): điền vào ô nhập, người dùng tự bấm gửi
  draft?: { text: string; key: string } | null;
}

// Dòng phân cách ngày (Figma node 6:588): "HÔM NAY, 24 THÁNG 10, 2026"
function dayLabel(messages: Message[]): string {
  const first = messages.map((m) => parseServerDate(m.created_at)).find(Boolean);
  const d = first || new Date();
  const text = `${d.getDate()} THÁNG ${d.getMonth() + 1}, ${d.getFullYear()}`;
  return d.toDateString() === new Date().toDateString() ? `HÔM NAY, ${text}` : text;
}

// Màn trống theo Figma (Screen 1/2, node 1:91)
const SAMPLE_QUERIES = [
  'Người lao động nghỉ việc thì cần làm gì để chốt sổ bảo hiểm xã hội?',
  'Quy trình chuyển nhượng quyền sử dụng đất cho con cái năm 2025',
  'Thủ tục đăng ký kết hôn tại UBND cấp xã cần những giấy tờ gì và thời hạn bao lâu?',
];
// "Chế độ tra cứu nhanh": chèn tên văn bản vào đầu câu hỏi để thu hẹp căn cứ
const QUICK_SCOPES = ['Bộ luật Lao động 2019', 'Luật Đất đai 2024', 'Luật Hộ tịch 2014', 'Luật BHXH 2024'];

export const ChatPanel: React.FC<ChatPanelProps> = ({
  messages,
  isStreaming,
  onSendMessage,
  onSelectChunk,
  onSelectSuggestion,
  sessionToken,
  onStop,
  onNewSession,
  draft,
  scope,
  onScopeChange,
}) => {
  const [input, setInput] = useState('');
  // Nhận câu soạn sẵn một lần cho mỗi lượt điều hướng (điều chỉnh state ngay khi render, không qua effect)
  const [draftKey, setDraftKey] = useState<string | null>(null);
  if (draft && draft.key !== draftKey) {
    setDraftKey(draft.key);
    setInput(draft.text.slice(0, MAX_QUESTION_LENGTH));
  }
  useEffect(() => {
    if (draftKey) inputRef.current?.focus();
  }, [draftKey]);
  const [showScrollBottom, setShowScrollBottom] = useState(false);
  const scrollContainerRef = useRef<HTMLDivElement>(null);
  const messagesEndRef = useRef<HTMLDivElement>(null);
  const inputRef = useRef<HTMLTextAreaElement>(null);

  // Bám đáy: người đọc đang ở gần cuối thì khung tự cuộn theo nội dung (kể cả khi chữ đang chạy dần, lúc đó
  // không có tin nhắn mới nên effect theo messages không chạy). Người đọc tự cuộn lên thì thôi bám, không kéo họ xuống;
  // cuộn lại gần đáy, bấm nút cuộn xuống hoặc gửi câu hỏi mới thì bám lại.
  const stickToBottom = useRef(true);
  const lastScrollTop = useRef(0);
  const contentRef = useRef<HTMLDivElement>(null);
  const prevCount = useRef(messages.length);
  const isEmptyRef = useRef(messages.length === 0);

  // Về màn chào (phiên mới) thì đưa khung về đầu. Layout effect: cập nhật ref trước khi ResizeObserver chạy
  // ở lần vẽ đầu có tin nhắn, để câu hỏi đầu tiên vẫn được bám đáy
  useLayoutEffect(() => {
    isEmptyRef.current = messages.length === 0;
    if (isEmptyRef.current && scrollContainerRef.current) scrollContainerRef.current.scrollTop = 0;
  }, [messages.length]);

  useEffect(() => {
    if (messages.length > prevCount.current) stickToBottom.current = true; // vừa gửi câu hỏi mới
    prevCount.current = messages.length;
    if (stickToBottom.current) messagesEndRef.current?.scrollIntoView({ behavior: 'smooth' });
  }, [messages, isStreaming]);

  // Nút cuộn xuống: cuộn theo đường cong tăng tốc rồi hãm dần (như tay kéo trang xuống) thay vì cuộn đều.
  // Vị trí tính theo thời gian thực đã trôi qua nên tab bị giảm nhịp khung hình vẫn tới đích đúng lúc.
  const [pulling, setPulling] = useState(false);
  const pullAnim = useRef<number | null>(null);
  useEffect(() => () => {
    if (pullAnim.current) cancelAnimationFrame(pullAnim.current);
  }, []);
  const pullToBottom = () => {
    const el = scrollContainerRef.current;
    if (!el) return;
    if (pullAnim.current) cancelAnimationFrame(pullAnim.current);
    const start = el.scrollTop;
    const distance = el.scrollHeight - el.clientHeight - start;
    if (distance <= 0) return;
    const duration = Math.min(900, Math.max(400, distance * 0.5));
    const easeInOutCubic = (t: number) => (t < 0.5 ? 4 * t * t * t : 1 - Math.pow(-2 * t + 2, 3) / 2);
    const t0 = performance.now();
    setPulling(true);
    const step = (now: number) => {
      const t = Math.min(1, (now - t0) / duration);
      // Đích tính lại mỗi khung: câu trả lời đang chạy chữ làm trang dài thêm
      el.scrollTop = start + (el.scrollHeight - el.clientHeight - start) * easeInOutCubic(t);
      if (t < 1) {
        pullAnim.current = requestAnimationFrame(step);
      } else {
        pullAnim.current = null;
        setPulling(false);
      }
    };
    pullAnim.current = requestAnimationFrame(step);
  };

  // Nội dung cao thêm (chữ đang chạy, khung chờ, căn cứ hiện ra) mà người đọc đang bám đáy thì cuộn theo ngay
  useEffect(() => {
    const el = scrollContainerRef.current;
    const content = contentRef.current;
    if (!el || !content || typeof ResizeObserver === 'undefined') return;
    const ro = new ResizeObserver(() => {
      // Màn chào (chưa có tin nhắn) luôn đứng ở đầu: font nạp xong làm màn chào cao thêm, nếu bám đáy thì
      // trên điện thoại sẽ cuộn mất nhãn đầu trang dưới header
      if (isEmptyRef.current) return;
      // Đang chạy hoạt ảnh nút cuộn xuống thì để hoạt ảnh tự tới đích
      if (stickToBottom.current && !pullAnim.current) el.scrollTop = el.scrollHeight;
    });
    ro.observe(content);
    return () => ro.disconnect();
  }, []);

  const handleScroll = () => {
    if (!scrollContainerRef.current) return;
    const { scrollTop, scrollHeight, clientHeight } = scrollContainerRef.current;
    const distance = scrollHeight - scrollTop - clientHeight;
    setShowScrollBottom(distance >= 150);
    // Chỉ cuộn lên mới là người đọc tự cuộn: trang tự cuộn luôn đi xuống, nội dung dài thêm không đổi scrollTop
    if (distance < 120) stickToBottom.current = true;
    else if (scrollTop < lastScrollTop.current - 2) stickToBottom.current = false;
    lastScrollTop.current = scrollTop;
  };

  const userCount = messages.filter((m) => m.sender === 'user').length;
  const isLocked =
    userCount >= MAX_QUESTIONS_PER_SESSION || messages.some((m) => m.errorCode === 'SESSION_LIMIT_EXCEEDED');
  const idWarning = detectPersonalId(input);

  const handleSubmit = (e?: React.FormEvent) => {
    e?.preventDefault();
    // Không cho gửi khi câu hỏi còn số CCCD / số điện thoại
    if (isLocked || idWarning) return;
    if (!input.trim() || isStreaming) return;
    onSendMessage(input.trim());
    setInput('');
  };

  const handleKeyDown = (e: React.KeyboardEvent<HTMLTextAreaElement>) => {
    if (e.key === 'Enter' && !e.shiftKey) {
      e.preventDefault();
      handleSubmit();
    }
  };

  const applyQuickScope = (scope: string) => {
    setInput((prev) => `Theo ${scope}, ${prev.replace(/^Theo [^,]+, /, '')}`);
    inputRef.current?.focus();
  };

  const isEmpty = messages.length === 0;

  return (
    <div className="relative flex h-full min-w-0 flex-1 flex-col bg-law-bg">
      {/* overflow-x-hidden: overflow-y-auto làm khung cũng cuộn ngang được nếu có phần tử thò ra; khung chat chỉ cuộn dọc */}
      <div ref={scrollContainerRef} onScroll={handleScroll} className="min-h-0 flex-1 overflow-y-auto overflow-x-hidden">
        <div ref={contentRef} className="mx-auto w-full max-w-[720px] px-4 pb-4 pt-8 sm:px-0">
          {isEmpty ? (
            <div className="pb-4">
              <span className="inline-block rounded-sm bg-law-chip px-2 py-0.5 text-[10px] font-medium leading-[14px] tracking-[0.25px] text-law-amber">
                Trợ lý Cố vấn Pháp luật
              </span>
              <h1 className="mt-3 font-serif text-2xl font-medium leading-[34px] tracking-[-0.6px] text-law-ink">
                Bạn cần tra cứu quy định nào?
              </h1>
              <p className="mt-3 text-sm leading-[22.75px] text-law-muted">
                LawBot AI trả lời kèm Điều, Khoản trích từ 29 văn bản pháp luật đã nạp (Hộ tịch, Đất đai, Lao động).
                <br />
                Thông tin tham khảo, không thay thế tư vấn pháp lý.
              </p>

              <div className="mt-10">
                <h2 className="pb-2 text-xs font-medium leading-4 tracking-[0.6px] text-law-subtle">Gợi ý truy vấn mẫu</h2>
                <ul>
                  {SAMPLE_QUERIES.map((q) => (
                    <li key={q}>
                      <button
                        type="button"
                        onClick={() => onSelectSuggestion(q)}
                        className="group flex w-full max-w-[626px] items-center justify-between gap-4 py-3.5 text-left shadow-[inset_0_-1px_0_rgba(18,28,38,0.06)]"
                      >
                        <span className="flex items-center gap-3 pr-4">
                          <span className="size-1.5 shrink-0 rounded-xl bg-law-subtle" aria-hidden="true" />
                          <span className="text-sm leading-[22px] text-law-ink group-hover:text-law-navy">{q}</span>
                        </span>
                        <img src={iconArrowRight} alt="" width={12} height={12} className="shrink-0 transition-transform group-hover:translate-x-0.5" />
                      </button>
                    </li>
                  ))}
                </ul>
              </div>

              <div className="mt-8 flex flex-col items-start gap-2">
                <span className="text-[10px] font-semibold leading-[14px] tracking-[0.4px] text-law-subtle">Chế độ tra cứu nhanh:</span>
                <div className="flex flex-wrap gap-2">
                {QUICK_SCOPES.map((scope) => (
                  <button
                    key={scope}
                    type="button"
                    onClick={() => applyQuickScope(scope)}
                    className="flex items-center gap-1 rounded-sm bg-law-chip px-2.5 py-1 hover:bg-law-hover transition-colors"
                    title={`Chèn "Theo ${scope}" vào câu hỏi`}
                  >
                    <span className="size-1 rounded-xl bg-law-amber" aria-hidden="true" />
                    <span className="text-xs font-medium leading-4 tracking-[0.24px] text-law-muted">{scope}</span>
                  </button>
                ))}
                </div>
              </div>
            </div>
          ) : (
            <div className="flex flex-col gap-10">
              <div className="flex items-center justify-center gap-4 py-1" aria-hidden="true">
                <span className="h-px w-12 bg-law-border/40" />
                <span className="text-[10px] font-semibold uppercase leading-[14px] tracking-[0.5px] text-law-subtle">{dayLabel(messages)}</span>
                <span className="h-px w-12 bg-law-border/40" />
              </div>
              {messages.map((msg, index) => (
                <ChatMessageItem
                  key={msg.clientKey ?? (msg.id || index)}
                  message={msg}
                  onSelectChunk={onSelectChunk}
                  sessionToken={sessionToken}
                  onSend={isStreaming || isLocked ? undefined : onSendMessage}
                  onSendAll={isStreaming || isLocked ? undefined : (q: string) => onSendMessage(q, { scope: '' })}
                  question={msg.sender === 'bot' ? messages.slice(0, index).reverse().find((m) => m.sender === 'user')?.content : undefined}
                />
              ))}
              <div ref={messagesEndRef} />
            </div>
          )}
        </div>
      </div>

      {!isEmpty && (
        <button
          type="button"
          onClick={(e) => {
            // Cuộn tới đáy thì nút ẩn (aria-hidden): chuyển focus đi trước để không giữ focus trong phần tử bị ẩn.
            // Bàn phím: sang ô nhập để gõ tiếp; chuột/chạm: chỉ bỏ focus (không bật bàn phím ảo trên điện thoại)
            if (e.currentTarget.matches(':focus-visible')) inputRef.current?.focus({ preventScroll: true });
            else e.currentTarget.blur();
            pullToBottom();
          }}
          tabIndex={showScrollBottom ? 0 : -1}
          aria-hidden={!showScrollBottom}
          // Mép phải khung chat, ngay trên ô nhập. Lớp z-10 thấp hơn khung soạn câu hỏi (z-20) để menu chọn phạm vi
          // trên điện thoại luôn nằm trên nút này. Hiện/ẩn bằng trượt + mờ dần thay vì bật tắt đột ngột.
          className={`scroll-pull-btn absolute bottom-28 right-4 z-10 flex size-9 items-center justify-center rounded-full bg-white text-law-navy shadow-law-card ring-1 ring-law-border/40 transition-[opacity,transform,background-color] duration-200 hover:bg-law-surface sm:right-6 md:bottom-48 ${
            showScrollBottom ? 'translate-y-0 opacity-100' : 'pointer-events-none translate-y-2 opacity-0'
          }`}
          aria-label="Cuộn xuống tin nhắn mới nhất"
          title="Cuộn xuống tin nhắn mới nhất"
        >
          <span
            aria-hidden="true"
            className={`inline-block bg-current ${pulling ? 'scroll-pull-arrow-active' : 'scroll-pull-arrow'}`}
            style={{ width: 12, height: 7.4, WebkitMask: `url("${iconChevron}") center / contain no-repeat`, mask: `url("${iconChevron}") center / contain no-repeat` }}
          />
        </button>
      )}

      {/* Ô nhập câu hỏi theo Figma (node 1:147). z-20: menu chọn phạm vi mở lên trên nằm đè nút cuộn xuống */}
      <div className="relative z-20 px-4 sm:px-0">
        <div className="mx-auto w-full max-w-[720px] pb-3 pt-4">
          {isLocked ? (
            // Trạng thái khóa khi đủ 20 câu hỏi (Figma node 60:3759)
            <div className="flex flex-col gap-[5px]">
              <div className="flex flex-wrap items-center justify-between gap-2 px-1">
                <p className="flex items-center gap-1 text-xs font-medium leading-4 tracking-[0.24px] text-law-muted">
                  <img src={iconBan} alt="" width={12.5} height={12.5} />
                  Cổng truy vấn đã khóa
                  <span className="text-law-subtle" aria-hidden="true">•</span>
                  Đã đạt hạn mức truy xuất của phiên
                </p>
                <span className="flex items-center gap-1.5 rounded-xl bg-law-chip px-2.5 py-0.5">
                  <img src={iconListCheck} alt="" width={11.667} height={8.794} />
                  <span className="text-xs font-bold leading-4 tracking-[0.24px] text-law-navy tabular-nums">
                    {MAX_QUESTIONS_PER_SESSION} / {MAX_QUESTIONS_PER_SESSION} câu hỏi
                  </span>
                </span>
              </div>
              <div className="flex h-[122px] items-center rounded-lg bg-[rgba(236,230,218,0.6)] p-1 shadow-[inset_0_1px_2px_0_rgba(0,0,0,0.04)]" aria-disabled="true">
                <span className="flex items-center pl-4 pr-2">
                  <img src={iconLockLg} alt="" width={13.333} height={17.5} />
                </span>
                <p className="flex-1 px-1 py-3.5 text-sm text-law-subtle">Phiên đã đạt giới hạn {MAX_QUESTIONS_PER_SESSION} câu hỏi</p>
                <span className="pr-1">
                  <span className="flex size-10 items-center justify-center rounded bg-law-navy/40 opacity-50" aria-hidden="true">
                    <img src={iconSendLg} alt="" width={15.833} height={13.333} />
                  </span>
                </span>
              </div>
              <p className="py-0.5 text-center text-[10px] font-semibold leading-[14px] tracking-[0.4px] text-law-subtle">
                Nhấn{' '}
                <button type="button" onClick={onNewSession} className="font-medium text-law-navy hover:underline">
                  Bắt đầu cuộc trò chuyện mới
                </button>{' '}
                để mở phiên tư vấn mới.
              </p>
            </div>
          ) : (
            <form
              onSubmit={handleSubmit}
              // Điện thoại (Figma 24:3427): một hàng gồm ô nhập tự giãn và nút gửi dạng icon
              className="flex items-end gap-1.5 rounded-lg bg-white p-1.5 drop-shadow-[0_2px_6px_rgba(18,28,38,0.04)] focus-within:ring-1 focus-within:ring-law-blue/40 md:flex-col md:items-stretch md:gap-2.5 md:p-3"
            >
              <label htmlFor="chat-input" className="sr-only">Câu hỏi pháp lý</label>
              <textarea
                id="chat-input"
                ref={inputRef}
                value={input}
                onChange={(e) => setInput(e.target.value)}
                onKeyDown={handleKeyDown}
                rows={3}
                maxLength={MAX_QUESTION_LENGTH}
                placeholder={messages.length ? "Đặt câu hỏi pháp lý tiếp theo..." : "Nhập câu hỏi pháp lý hoặc tình huống thực tế của bạn..."}
                className="max-h-40 w-full resize-none bg-transparent text-sm leading-[22.75px] text-law-ink placeholder:text-law-subtle/70 focus:outline-none max-md:max-h-32 max-md:min-h-9 max-md:px-1 max-md:py-[6.6px] max-md:[field-sizing:content] md:min-h-[68px]"
              />
              {/* gap-2.5: trên điện thoại hàng này co lại, nút phạm vi (có chấm vàng ở góc) không dính vào nút gửi */}
              <div className="flex shrink-0 items-center justify-between gap-2.5 md:pt-2 md:shadow-[inset_0_1px_0_rgba(18,28,38,0.04)]">
                <ScopePicker value={scope} onChange={onScopeChange} disabled={isLocked} />
                <div className="flex items-center gap-2 md:gap-3">
                  {input.length > MAX_QUESTION_LENGTH - 100 && (
                    <span className={`text-[11px] ${input.length >= MAX_QUESTION_LENGTH ? 'font-medium text-red-700' : 'text-law-subtle'}`}>
                      {input.length}/{MAX_QUESTION_LENGTH}
                    </span>
                  )}
                  {isStreaming ? (
                    <button
                      type="button"
                      onClick={onStop}
                      className="flex items-center justify-center gap-1.5 rounded border border-red-300 bg-white px-4 py-2 text-xs font-medium leading-[18px] text-red-700 hover:bg-red-50 max-md:size-9 max-md:px-0"
                      aria-label="Dừng tạo câu trả lời"
                    >
                      <span className="size-2.5 rounded-[1px] bg-red-700" aria-hidden="true" />
                      <span className="max-md:sr-only">Dừng</span>
                    </button>
                  ) : (
                    <button
                      type="submit"
                      disabled={!input.trim() || Boolean(idWarning)}
                      title={idWarning ? 'Hãy ẩn hoặc xóa số định danh trước khi gửi' : undefined}
                      className="flex items-center justify-center gap-1.5 rounded bg-law-navy px-4 py-2 text-xs leading-[18px] text-white drop-shadow-[0_1px_1px_rgba(0,0,0,0.05)] hover:bg-law-navy-hover disabled:cursor-not-allowed disabled:opacity-40 max-md:size-9 max-md:rounded-sm max-md:px-0"
                    >
                      <span className="max-md:sr-only">Tra cứu</span>
                      <img src={iconSend} alt="" width={12.6667} height={10.6667} />
                    </button>
                  )}
                </div>
              </div>
            </form>
          )}
          {idWarning && !isLocked && (
            // Cảnh báo thông tin định danh (Figma node 60:4020)
            <div className="mx-1 mt-2 flex flex-col gap-2 rounded border border-[rgba(247,189,72,0.4)] bg-[rgba(255,222,166,0.25)] px-[13px] py-[7px]" role="alert">
              <p className="flex flex-wrap items-center gap-x-1.5 text-xs">
                <img src={iconShieldAmber} alt="" width={10.667} height={13.333} />
                <span className="font-medium leading-4 tracking-[0.24px] text-law-amber">{idWarning}</span>
                <span className="leading-[18px] text-law-muted">Vui lòng không nhập số CCCD, số điện thoại hoặc thông tin cá nhân nhạy cảm.</span>
                <span className="leading-[18px] text-law-muted">Câu hỏi chỉ gửi được sau khi ẩn hoặc xóa số này.</span>
              </p>
              <div className="flex items-center justify-end gap-2">
                <button
                  type="button"
                  onClick={() => setInput((v) => scrubIds(v, '[số đã ẩn]'))}
                  className="rounded-sm px-1.5 py-0.5 text-[10px] font-medium leading-[14px] tracking-[0.4px] text-law-amber hover:bg-[rgba(255,222,166,0.4)]"
                >
                  [Tự động ẩn số]
                </button>
                <span className="text-xs leading-[22px] text-law-subtle" aria-hidden="true">|</span>
                <button
                  type="button"
                  onClick={() => setInput((v) => scrubIds(v, '').replace(/[ 	]{2,}/g, ' ').trim())}
                  className="rounded-sm px-1.5 py-0.5 text-[10px] font-medium leading-[14px] tracking-[0.4px] text-law-subtle hover:bg-[rgba(255,222,166,0.4)]"
                >
                  [Xóa thông tin định danh]
                </button>
              </div>
            </div>
          )}
          <p className="mt-2 text-center text-[10px] font-semibold leading-[14px] tracking-[0.4px] text-law-subtle md:text-xs md:font-normal md:leading-[16.5px] md:tracking-normal md:text-law-subtle/80">
            Thông tin tham khảo, không thay thế tư vấn pháp lý.
          </p>
        </div>
      </div>
    </div>
  );
};
