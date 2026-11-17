import React, { useState, useRef, useEffect } from 'react';
import type { Message } from '../types';
import { ChatMessageItem } from './ChatMessage';
import iconArrowRight from '../assets/figma/icon-arrow-right.svg';
import iconScopeScale from '../assets/figma/icon-scope-scale.svg';
import iconSend from '../assets/figma/icon-send.svg';

// BR-04: độ dài câu hỏi tối đa (khớp MAX_QUESTION_LENGTH ở backend chatbot/views.py)
const MAX_QUESTION_LENGTH = 500;

interface ChatPanelProps {
  messages: Message[];
  isStreaming: boolean;
  onSendMessage: (query: string) => void;
  onSelectChunk: (chunkId: number) => void;
  onSelectSuggestion: (question: string) => void;
  sessionToken?: string;
  onStop?: () => void;
}

// Dòng phân cách ngày (Figma node 6:588): "HÔM NAY, 24 THÁNG 10, 2026"
function dayLabel(messages: Message[]): string {
  const first = messages.find((m) => m.created_at && !Number.isNaN(Date.parse(m.created_at)));
  const d = first ? new Date(first.created_at as string) : new Date();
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
}) => {
  const [input, setInput] = useState('');
  const [showScrollBottom, setShowScrollBottom] = useState(false);
  const scrollContainerRef = useRef<HTMLDivElement>(null);
  const messagesEndRef = useRef<HTMLDivElement>(null);
  const inputRef = useRef<HTMLTextAreaElement>(null);

  useEffect(() => {
    messagesEndRef.current?.scrollIntoView({ behavior: 'smooth' });
  }, [messages, isStreaming]);

  const handleScroll = () => {
    if (!scrollContainerRef.current) return;
    const { scrollTop, scrollHeight, clientHeight } = scrollContainerRef.current;
    setShowScrollBottom(scrollHeight - scrollTop - clientHeight >= 150);
  };

  const handleSubmit = (e?: React.FormEvent) => {
    if (e) e.preventDefault();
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
      <div ref={scrollContainerRef} onScroll={handleScroll} className="min-h-0 flex-1 overflow-y-auto">
        <div className="mx-auto w-full max-w-[720px] px-4 pb-4 pt-8 sm:px-0">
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

              <div className="mt-8 flex flex-wrap items-center gap-2">
                <span className="text-[10px] font-semibold leading-[14px] tracking-[0.4px] text-law-subtle">Chế độ tra cứu nhanh:</span>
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
          ) : (
            <div className="flex flex-col gap-10">
              <div className="flex items-center justify-center gap-4 py-1" aria-hidden="true">
                <span className="h-px w-12 bg-law-border/40" />
                <span className="text-[10px] font-semibold uppercase leading-[14px] tracking-[0.5px] text-law-subtle">{dayLabel(messages)}</span>
                <span className="h-px w-12 bg-law-border/40" />
              </div>
              {messages.map((msg, index) => (
                <ChatMessageItem key={msg.id || index} message={msg} onSelectChunk={onSelectChunk} sessionToken={sessionToken} />
              ))}
              <div ref={messagesEndRef} />
            </div>
          )}
        </div>
      </div>

      {showScrollBottom && !isEmpty && (
        <button
          type="button"
          onClick={() => messagesEndRef.current?.scrollIntoView({ behavior: 'smooth' })}
          className="absolute bottom-40 right-6 z-20 rounded-full bg-white p-2.5 text-law-navy shadow-law-card hover:bg-law-surface"
          aria-label="Cuộn xuống tin nhắn mới nhất"
          title="Cuộn xuống tin nhắn mới nhất"
        >
          ↓
        </button>
      )}

      {/* Ô nhập câu hỏi theo Figma (node 1:147) */}
      <div className="px-4 sm:px-0">
        <div className="mx-auto w-full max-w-[720px] pb-3 pt-4">
          <form
            onSubmit={handleSubmit}
            className="flex flex-col gap-2.5 rounded-lg bg-white p-3 drop-shadow-[0_2px_6px_rgba(18,28,38,0.04)] focus-within:ring-1 focus-within:ring-law-blue/40"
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
              placeholder="Nhập câu hỏi pháp lý hoặc tình huống thực tế của bạn..."
              className="max-h-40 min-h-[68px] w-full resize-none bg-transparent text-sm leading-[22.75px] text-law-ink placeholder:text-law-subtle/70 focus:outline-none"
            />
            <div className="flex items-center justify-between pt-2 shadow-[inset_0_1px_0_rgba(18,28,38,0.04)]">
              <span
                className="flex items-center gap-1 rounded-sm px-2.5 py-1 text-xs font-medium leading-4 tracking-[0.24px] text-law-muted"
                title="Hệ thống tra cứu trên toàn bộ 29 văn bản và 50 thủ tục đã nạp"
              >
                <img src={iconScopeScale} alt="" width={13.3333} height={12.6667} />
                Toàn bộ hệ thống văn bản
              </span>
              <div className="flex items-center gap-3">
                {input.length > MAX_QUESTION_LENGTH - 100 && (
                  <span className={`text-[11px] ${input.length >= MAX_QUESTION_LENGTH ? 'font-medium text-red-700' : 'text-law-subtle'}`}>
                    {input.length}/{MAX_QUESTION_LENGTH}
                  </span>
                )}
                {isStreaming ? (
                  <button
                    type="button"
                    onClick={onStop}
                    className="flex items-center justify-center gap-1.5 rounded border border-red-300 bg-white px-4 py-2 text-xs font-medium leading-[18px] text-red-700 hover:bg-red-50"
                  >
                    <span className="size-2.5 rounded-[1px] bg-red-700" aria-hidden="true" />
                    Dừng
                  </button>
                ) : (
                  <button
                    type="submit"
                    disabled={!input.trim()}
                    className="flex items-center justify-center gap-1.5 rounded bg-law-navy px-4 py-2 text-xs leading-[18px] text-white drop-shadow-[0_1px_1px_rgba(0,0,0,0.05)] hover:bg-law-navy-hover disabled:cursor-not-allowed disabled:opacity-40"
                  >
                    Tra cứu
                    <img src={iconSend} alt="" width={12.6667} height={10.6667} />
                  </button>
                )}
              </div>
            </div>
          </form>
          <p className="mt-2 text-center text-xs leading-[16.5px] text-law-subtle/80">
            Thông tin tham khảo, không thay thế tư vấn pháp lý.
          </p>
        </div>
      </div>
    </div>
  );
};
