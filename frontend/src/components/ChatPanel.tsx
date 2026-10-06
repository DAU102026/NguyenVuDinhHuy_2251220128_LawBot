import React, { useState, useRef, useEffect } from 'react';
import { Send, Scale, ShieldCheck } from 'lucide-react';
import type { Message } from '../types';
import { ChatMessageItem } from './ChatMessage';

interface ChatPanelProps {
  messages: Message[];
  isStreaming: boolean;
  onSendMessage: (query: string) => void;
  onSelectChunk: (chunkId: number) => void;
  useRewrite: boolean;
  setUseRewrite: (val: boolean) => void;
  useRerank: boolean;
  setUseRerank: (val: boolean) => void;
  onSelectSuggestion: (question: string) => void;
}

const WELCOME_SUGGESTIONS = [
  {
    title: 'Bảo hiểm & Lao động',
    question: 'Người lao động nghỉ việc cần làm gì để chốt sổ BHXH?',
    desc: 'Quy định theo Luật BHXH 2024 & Bộ luật Lao động 2019',
  },
  {
    title: 'Giao thông & Mức phạt',
    question: 'Mức phạt nồng độ cồn xe máy và thời hạn tước bằng lái xe?',
    desc: 'Mức phạt vi phạm theo Nghị định 100 & Nghị định 123',
  },
  {
    title: 'Hộ tịch & Gia đình',
    question: 'Thủ tục đăng ký kết hôn có yếu tố nước ngoài cần giấy tờ gì?',
    desc: 'Quy trình liên thông nộp tại UBND cấp huyện / xã',
  },
  {
    title: 'Đất đai & Bất động sản',
    question: 'Điều kiện cấp Giấy chứng nhận quyền sử dụng đất (sổ đỏ) lần đầu?',
    desc: 'Quy định mới nhất theo Luật Đất đai 2024',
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
  useRewrite,
  setUseRewrite,
  useRerank,
  setUseRerank,
  onSelectSuggestion,
}) => {
  const [input, setInput] = useState('');
  const messagesEndRef = useRef<HTMLDivElement>(null);

  useEffect(() => {
    messagesEndRef.current?.scrollIntoView({ behavior: 'smooth' });
  }, [messages, isStreaming]);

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
    <div className="flex-1 flex flex-col h-[calc(100vh-4rem)] bg-navy-950/40 relative overflow-hidden">
      
      {/* Messages Scroll Area */}
      <div className="flex-1 overflow-y-auto p-4 sm:p-6 lg:p-8 space-y-4 max-w-4xl mx-auto w-full">
        {messages.length === 0 ? (
          
          /* Hero Welcome Screen */
          <div className="py-8 sm:py-12 flex flex-col items-center text-center max-w-2xl mx-auto space-y-6 animate-in fade-in duration-500">
            <div className="w-16 h-16 rounded-2xl bg-gradient-to-br from-navy-500 via-navy-600 to-gold-600 flex items-center justify-center shadow-glow-gold text-white">
              <Scale className="w-8 h-8 text-gold-300" />
            </div>

            <div className="space-y-2">
              <h2 className="text-2xl sm:text-3xl font-extrabold text-white tracking-tight">
                Xin chào, Tôi là <span className="text-transparent bg-clip-text bg-gradient-to-r from-gold-400 to-gold-200">LawBot AI</span>
              </h2>
              <p className="text-sm text-slate-300 leading-relaxed max-w-lg">
                Trợ lý pháp lý thông minh hỗ trợ tra cứu quy định pháp luật và thủ tục hành chính công trực tuyến tại Việt Nam. Trả lời chính xác kèm căn cứ pháp lý minh bạch.
              </p>
            </div>

            {/* Welcome suggestion cards */}
            <div className="w-full grid grid-cols-1 sm:grid-cols-2 gap-3 pt-4 text-left">
              {WELCOME_SUGGESTIONS.map((item, idx) => (
                <button
                  key={idx}
                  onClick={() => onSelectSuggestion(item.question)}
                  className="p-3.5 rounded-xl bg-navy-800/80 hover:bg-navy-750 border border-surface-border hover:border-gold-600/40 transition group"
                >
                  <div className="text-xs font-semibold text-gold-400 mb-1">
                    {item.title}
                  </div>
                  <div className="text-xs sm:text-sm font-medium text-slate-100 group-hover:text-gold-200 transition">
                    "{item.question}"
                  </div>
                  <div className="text-[11px] text-slate-400 mt-1 truncate">
                    {item.desc}
                  </div>
                </button>
              ))}
            </div>

            {/* Architecture guarantee pill */}
            <div className="inline-flex items-center gap-2 px-3 py-1.5 rounded-full bg-navy-900 border border-surface-border text-xs text-slate-400">
              <ShieldCheck className="w-4 h-4 text-emerald-400" />
              <span>Two-Stage RAG: BGE-M3 + BGE-Reranker-v2 + Strict Grounding</span>
            </div>
          </div>

        ) : (
          
          /* Messages List */
          <>
            {messages.map((msg, index) => (
              <ChatMessageItem
                key={msg.id || index}
                message={msg}
                onSelectChunk={onSelectChunk}
              />
            ))}

            {/* Follow-up suggestions when not streaming */}
            {!isStreaming && messages.length > 0 && messages[messages.length - 1].sender === 'bot' && (
              <div className="pt-2 pb-1">
                <span className="text-[11px] font-semibold uppercase tracking-wider text-slate-500 mb-2 block">
                  💡 Gợi ý câu hỏi tiếp theo:
                </span>
                <div className="flex flex-wrap gap-2">
                  {FOLLOWUP_PROMPTS.map((p, i) => (
                    <button
                      key={i}
                      onClick={() => onSendMessage(p)}
                      className="px-3 py-1.5 rounded-lg bg-navy-850 hover:bg-navy-750 border border-surface-border hover:border-gold-500/40 text-xs text-slate-300 hover:text-gold-300 transition"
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

      {/* Input Area (Sticky Bottom) */}
      <div className="p-4 sm:p-5 border-t border-surface-border bg-navy-900/90 backdrop-blur-md">
        <div className="max-w-4xl mx-auto space-y-2.5">
          
          {/* Controls Bar: Toggles for Query Rewriter & Reranker */}
          <div className="flex items-center justify-between text-xs text-slate-400 px-1">
            <div className="flex items-center gap-4">
              <label className="flex items-center gap-1.5 cursor-pointer hover:text-slate-200 transition">
                <input
                  type="checkbox"
                  checked={useRewrite}
                  onChange={(e) => setUseRewrite(e.target.checked)}
                  className="w-3.5 h-3.5 rounded text-gold-500 bg-navy-950 border-surface-border"
                />
                <span>Query Rewriter (Gemini)</span>
              </label>

              <label className="flex items-center gap-1.5 cursor-pointer hover:text-slate-200 transition">
                <input
                  type="checkbox"
                  checked={useRerank}
                  onChange={(e) => setUseRerank(e.target.checked)}
                  className="w-3.5 h-3.5 rounded text-gold-500 bg-navy-950 border-surface-border"
                />
                <span>BGE-Reranker v2 (Cross-Encoder)</span>
              </label>
            </div>

            <span className="text-[11px] text-slate-500 hidden sm:inline">
              Nhấn <kbd className="px-1.5 py-0.5 rounded bg-navy-800 border border-surface-border text-slate-300">Enter</kbd> để gửi
            </span>
          </div>

          {/* Text Input Box */}
          <form onSubmit={handleSubmit} className="relative flex items-end gap-2 bg-navy-950 rounded-2xl border border-surface-border focus-within:border-gold-500/60 transition shadow-inner">
            <textarea
              value={input}
              onChange={(e) => setInput(e.target.value)}
              onKeyDown={handleKeyDown}
              rows={1}
              placeholder="Hỏi về quy định pháp luật, thủ tục hành chính, mức xử phạt..."
              className="flex-1 max-h-36 min-h-[48px] py-3 pl-4 pr-2 bg-transparent text-slate-100 placeholder:text-slate-500 text-sm focus:outline-none resize-none leading-relaxed"
            />

            <button
              type="submit"
              disabled={!input.trim() || isStreaming}
              className="m-1.5 p-2.5 rounded-xl bg-gradient-to-r from-navy-500 to-gold-600 hover:from-navy-400 hover:to-gold-500 text-white font-bold transition shadow-glow-navy disabled:opacity-40 disabled:cursor-not-allowed flex-shrink-0"
              title="Gửi câu hỏi"
            >
              <Send className="w-4 h-4 text-gold-200" />
            </button>
          </form>

          <p className="text-[11px] text-center text-slate-500">
            LawBot AI trích xuất từ Cổng Dịch vụ công Quốc gia & Cơ sở dữ liệu VBPL. Mọi câu trả lời đều có trích dẫn điều luật đối chiếu.
          </p>

        </div>
      </div>

    </div>
  );
};
