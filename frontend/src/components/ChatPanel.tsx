import React, { useState, useRef, useEffect } from 'react';
import { Send, ArrowDown } from 'lucide-react';
import type { Message } from '../types';
import { ChatMessageItem } from './ChatMessage';

// BR-04: độ dài câu hỏi tối đa (khớp MAX_QUESTION_LENGTH ở backend chatbot/views.py)
const MAX_QUESTION_LENGTH = 500;

interface ChatPanelProps {
  messages: Message[];
  isStreaming: boolean;
  onSendMessage: (query: string) => void;
  onSelectChunk: (chunkId: number) => void;
  onSelectSuggestion: (question: string) => void;
  sessionToken?: string;
}

const WELCOME_SUGGESTIONS = [
  {
    title: 'Lao động & Bảo hiểm',
    question: 'Người lao động nghỉ việc cần làm gì để chốt sổ BHXH?',
    desc: 'Quy định theo Luật BHXH 2024 & Bộ luật Lao động 2019',
  },
  {
    title: 'Hợp đồng lao động',
    question: 'Thời gian thử việc tối đa và mức lương thử việc theo quy định mới?',
    desc: 'Căn cứ các điều khoản quy định tại Bộ luật Lao động 2019',
  },
  {
    title: 'Hộ tịch & Hôn nhân',
    question: 'Thủ tục đăng ký kết hôn có yếu tố nước ngoài cần giấy tờ gì?',
    desc: 'Thẩm quyền và thành phần hồ sơ theo Luật Hộ tịch 2014',
  },
  {
    title: 'Đất đai & Nhà ở',
    question: 'Điều kiện cấp Giấy chứng nhận quyền sử dụng đất lần đầu?',
    desc: 'Căn cứ các trường hợp quy định tại Luật Đất đai 2024',
  },
];

const FOLLOWUP_PROMPTS = [
  'Thời hạn giải quyết thủ tục này là bao lâu?',
  'Cần chuẩn bị những thành phần hồ sơ nào?',
  'Mức xử phạt vi phạm cụ thể là bao nhiêu?',
  'Nộp hồ sơ trực tuyến tại Cổng Dịch vụ công nào?',
];

export const ChatPanel: React.FC<ChatPanelProps> = ({
  messages,
  isStreaming,
  onSendMessage,
  onSelectChunk,
  onSelectSuggestion,
  sessionToken,
}) => {
  const [input, setInput] = useState('');
  const [showScrollBottom, setShowScrollBottom] = useState(false);

  const scrollContainerRef = useRef<HTMLDivElement>(null);
  const messagesEndRef = useRef<HTMLDivElement>(null);

  // Auto scroll to bottom during streaming or new messages
  useEffect(() => {
    messagesEndRef.current?.scrollIntoView({ behavior: 'smooth' });
  }, [messages, isStreaming]);

  // Check if user is scrolled up away from bottom
  const handleScroll = () => {
    if (!scrollContainerRef.current) return;
    const { scrollTop, scrollHeight, clientHeight } = scrollContainerRef.current;
    const isNearBottom = scrollHeight - scrollTop - clientHeight < 150;
    setShowScrollBottom(!isNearBottom);
  };

  const scrollToBottom = () => {
    messagesEndRef.current?.scrollIntoView({ behavior: 'smooth' });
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

  return (
    <div className="flex-1 flex flex-col h-full bg-paper relative overflow-hidden">

      {/* Main Full-Width Scrollable Container (scrollbar pinned to the far right edge of the window) */}
      <div
        ref={scrollContainerRef}
        onScroll={handleScroll}
        className="flex-1 overflow-y-auto w-full relative"
      >
        {/* Centered Editorial Reading Width Container */}
        <div className="max-w-3xl mx-auto px-4 sm:px-8 py-6 space-y-5">
          {messages.length === 0 ? (

            /* Hero Welcome Screen */
            <div className="py-6 sm:py-10 max-w-2xl text-left space-y-6">
              <div className="space-y-2">
                <div className="inline-flex items-center gap-2 px-2.5 py-1 rounded bg-paper-subtle text-ink-muted text-xs border border-paper-border">
                  <span className="w-1.5 h-1.5 rounded-full bg-navy" />
                  <span>Cơ sở dữ liệu Văn bản quy phạm pháp luật & TTHC Quốc gia</span>
                </div>
                <h1 className="font-sans font-bold text-2xl sm:text-3xl text-ink tracking-tight pt-1">
                  Trợ lý Tư vấn Pháp luật
                </h1>
                <p className="text-sm text-ink-muted leading-relaxed max-w-xl">
                  Hỗ trợ tra cứu quy định pháp luật và thủ tục hành chính công tại Việt Nam. Mọi câu trả lời được đối chiếu và trích dẫn theo Điều, Khoản văn bản gốc.
                </p>
              </div>

              {/* Welcome suggestions */}
              <div className="space-y-2.5 pt-2">
                <span className="text-xs font-semibold text-ink-muted block">
                  Tình huống pháp lý điển hình:
                </span>
                <div className="grid grid-cols-1 sm:grid-cols-2 gap-2.5">
                  {WELCOME_SUGGESTIONS.map((item, idx) => (
                    <button
                      key={idx}
                      onClick={() => onSelectSuggestion(item.question)}
                      className="p-3.5 rounded-xl bg-paper-pure hover:bg-paper-pure/80 text-left transition-all border border-paper-border hover:border-gold/40 shadow-subtle group"
                    >
                      <div className="text-xs font-semibold text-gold mb-1">
                        {item.title}
                      </div>
                      <div className="text-xs sm:text-[13px] font-medium text-ink group-hover:text-white transition-colors line-clamp-2">
                        "{item.question}"
                      </div>
                      <div className="text-xs text-ink-muted mt-1.5 truncate">
                        {item.desc}
                      </div>
                    </button>
                  ))}
                </div>
              </div>
            </div>

          ) : (

            /* Messages List - Clean, Seamless Natural Flow */
            <>
              {messages.map((msg, index) => (
                <ChatMessageItem
                  key={msg.id || index}
                  message={msg}
                  onSelectChunk={onSelectChunk}
                  sessionToken={sessionToken}
                />
              ))}

              {/* Follow-up suggestions */}
              {!isStreaming && messages.length > 0 && messages[messages.length - 1].sender === 'bot' && (
                <div className="pt-2 pb-1 space-y-2 text-left">
                  <span className="text-xs font-semibold text-ink-muted block">
                    Câu hỏi tiếp theo có thể bạn quan tâm:
                  </span>
                  <div className="flex flex-wrap gap-2">
                    {FOLLOWUP_PROMPTS.map((p, i) => (
                      <button
                        key={i}
                        onClick={() => onSendMessage(p)}
                        className="px-3 py-1.5 rounded-lg bg-paper-pure hover:bg-paper-pure/80 border border-paper-border text-xs text-ink-muted hover:text-white transition"
                      >
                        {p}
                      </button>
                    ))}
                  </div>
                </div>
              )}

              <div ref={messagesEndRef} />
            </>
          )}
        </div>
      </div>

      {/* Floating Scroll to Bottom Button */}
      {showScrollBottom && (
        <button
          onClick={scrollToBottom}
          className="absolute right-6 bottom-32 z-20 p-2.5 rounded-full bg-paper-pure/90 hover:bg-paper-pure text-white border border-paper-border shadow-lift backdrop-blur-md transition-all hover:scale-105 active:scale-95"
          title="Cuộn xuống tin nhắn mới nhất"
        >
          <ArrowDown className="w-4 h-4 text-gold" />
        </button>
      )}

      {/* Input Area (Sticky Bottom) */}
      <div className="p-4 sm:p-5 border-t border-paper-border bg-paper/95 backdrop-blur-sm z-10">
        <div className="max-w-3xl mx-auto space-y-2">
          {/* Privacy & Scope Banner (BR-06) */}
          <div className="flex items-center justify-between text-[11px] text-ink-subtle px-1">
            <span>🛡️ Vui lòng không cung cấp số CCCD, họ tên đầy đủ hoặc thông tin định danh cá nhân nhạy cảm.</span>
            <span className="hidden sm:inline text-gold/80 font-medium">3 lĩnh vực: Hộ tịch • Đất đai • Lao động</span>
          </div>

          {/* Text Input Box */}
          <form
            onSubmit={handleSubmit}
            className="relative flex items-end gap-2 bg-paper-pure rounded-xl border border-paper-border focus-within:border-navy focus-within:ring-1 focus-within:ring-navy/40 transition shadow-subtle p-1.5"
          >
            <textarea
              value={input}
              onChange={(e) => setInput(e.target.value)}
              onKeyDown={handleKeyDown}
              rows={1}
              maxLength={MAX_QUESTION_LENGTH}
              placeholder="Nhập câu hỏi pháp lý hoặc thủ tục (Hộ tịch, Đất đai, Lao động)..."
              className="flex-1 max-h-36 min-h-[44px] py-2.5 px-3 bg-transparent text-ink placeholder:text-ink-subtle text-sm focus:outline-none resize-none leading-relaxed select-text"
            />

            <button
              type="submit"
              disabled={!input.trim() || isStreaming}
              className="p-3.5 rounded-lg bg-navy hover:bg-navy-hover text-white transition shadow-subtle disabled:opacity-30 disabled:cursor-not-allowed flex-shrink-0"
              title="Gửi câu hỏi"
            >
              <Send className="w-4 h-4 text-white" />
            </button>
          </form>

          {input.length > MAX_QUESTION_LENGTH - 100 && (
            <div className={`text-right text-[11px] px-1 ${input.length >= MAX_QUESTION_LENGTH ? 'text-rose-500 font-medium' : 'text-ink-subtle'}`}>
              {input.length}/{MAX_QUESTION_LENGTH} ký tự
            </div>
          )}

          <div className="flex flex-col sm:flex-row sm:items-center justify-between text-[11px] text-ink-muted px-1 gap-1">
            <span>Đối chiếu từ CSDL Văn bản QPPL & Cổng Dịch vụ công Quốc gia</span>
            <span className="text-ink-subtle">⚖️ Thông tin có giá trị tham khảo. Không thay thế tư vấn pháp lý trực tiếp của luật sư.</span>
          </div>

        </div>
      </div>

    </div>
  );
};
