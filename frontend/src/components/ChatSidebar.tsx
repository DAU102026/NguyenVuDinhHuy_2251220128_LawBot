import { Plus, MessageSquare, Trash2, Sparkles, Cpu, Layers } from 'lucide-react';
import type { ChatSession } from '../types';

interface ChatSidebarProps {
  sessions: ChatSession[];
  activeSessionId: string | null;
  onSelectSession: (sessionId: string) => void;
  onNewSession: () => void;
  onDeleteSession: (sessionId: string, e: React.MouseEvent) => void;
  onSelectSuggestion: (question: string) => void;
}

const QUICK_SUGGESTIONS = [
  'Nghỉ việc cần làm gì để chốt sổ BHXH?',
  'Mức phạt nồng độ cồn xe máy theo luật mới?',
  'Thủ tục đăng ký kết hôn có yếu tố nước ngoài?',
  'Điều kiện cấp sổ đỏ lần đầu Luật Đất đai 2024?',
];

export const ChatSidebar: React.FC<ChatSidebarProps> = ({
  sessions,
  activeSessionId,
  onSelectSession,
  onNewSession,
  onDeleteSession,
  onSelectSuggestion,
}) => {
  return (
    <aside className="w-72 sm:w-80 flex-shrink-0 bg-navy-900 border-r border-surface-border flex flex-col h-[calc(100vh-4rem)]">
      
      {/* Top action: New Chat Button */}
      <div className="p-4 border-b border-surface-border">
        <button
          onClick={onNewSession}
          className="w-full flex items-center justify-center gap-2 py-2.5 px-4 rounded-xl bg-gradient-to-r from-navy-500 to-navy-600 hover:from-navy-400 hover:to-navy-500 text-white font-semibold text-sm shadow-glow-navy transition-all border border-navy-400/30"
        >
          <Plus className="w-4 h-4 text-gold-400" />
          <span>Cuộc Trò Chuyện Mới</span>
        </button>
      </div>

      {/* Middle: Sessions History */}
      <div className="flex-1 overflow-y-auto p-3 space-y-1">
        <div className="px-2 py-1 text-xs font-bold uppercase tracking-wider text-slate-400">
          Lịch sử trò chuyện ({sessions.length})
        </div>

        {sessions.length === 0 ? (
          <div className="text-center py-8 text-xs text-slate-500 px-4">
            Chưa có lịch sử hội thoại. Bắt đầu bằng cách hỏi một câu hỏi pháp lý!
          </div>
        ) : (
          sessions.map((sess) => {
            const isActive = sess.session_id === activeSessionId;
            return (
              <div
                key={sess.session_id}
                onClick={() => onSelectSession(sess.session_id)}
                className={`group flex items-center justify-between gap-2 px-3 py-2.5 rounded-xl cursor-pointer text-xs transition-all ${
                  isActive
                    ? 'bg-navy-750 text-white border border-gold-600/40 font-medium'
                    : 'text-slate-300 hover:bg-navy-800/80 hover:text-white border border-transparent'
                }`}
              >
                <div className="flex items-center gap-2.5 truncate">
                  <MessageSquare className={`w-3.5 h-3.5 flex-shrink-0 ${isActive ? 'text-gold-400' : 'text-slate-500 group-hover:text-slate-400'}`} />
                  <span className="truncate">{sess.title || 'Cuộc trò chuyện mới'}</span>
                </div>

                <button
                  onClick={(e) => onDeleteSession(sess.session_id, e)}
                  className="opacity-0 group-hover:opacity-100 p-1 rounded hover:bg-rose-950/60 hover:text-rose-400 text-slate-500 transition"
                  title="Xóa phiên này"
                >
                  <Trash2 className="w-3.5 h-3.5" />
                </button>
              </div>
            );
          })
        )}
      </div>

      {/* Quick Suggestions Box */}
      <div className="p-3 border-t border-surface-border bg-navy-950/50">
        <div className="flex items-center gap-1.5 px-1 mb-2 text-xs font-semibold text-gold-400">
          <Sparkles className="w-3.5 h-3.5" />
          <span>Gợi ý câu hỏi thực tế</span>
        </div>
        <div className="space-y-1.5">
          {QUICK_SUGGESTIONS.map((q, idx) => (
            <button
              key={idx}
              onClick={() => onSelectSuggestion(q)}
              className="w-full text-left px-2.5 py-1.5 rounded-lg bg-navy-800/60 hover:bg-navy-750 text-slate-300 hover:text-gold-300 text-[11px] truncate border border-surface-border transition"
              title={q}
            >
              {q}
            </button>
          ))}
        </div>
      </div>

      {/* Bottom status badge */}
      <div className="p-3 border-t border-surface-border text-[11px] text-slate-400 flex items-center justify-between bg-navy-950">
        <div className="flex items-center gap-1.5">
          <Layers className="w-3.5 h-3.5 text-navy-400" />
          <span>BGE-M3 + Reranker v2</span>
        </div>
        <div className="flex items-center gap-1 text-gold-400 font-mono">
          <Cpu className="w-3.5 h-3.5" />
          <span>Gemini 2.5</span>
        </div>
      </div>

    </aside>
  );
};
