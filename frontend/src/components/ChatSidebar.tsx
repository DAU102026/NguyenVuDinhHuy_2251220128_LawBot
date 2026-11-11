import React from 'react';
import { Plus, MessageSquare, Trash2, PanelLeftClose, Scale } from 'lucide-react';
import type { ChatSession } from '../types';

interface ChatSidebarProps {
  isOpen: boolean;
  onToggle: () => void;
  sessions: ChatSession[];
  activeSessionId: string | null;
  onSelectSession: (sessionId: string) => void;
  onNewSession: () => void;
  onDeleteSession: (sessionId: string, e: React.MouseEvent) => void;
  onClearAllSessions?: () => void;
  onSelectSuggestion: (question: string) => void;
}

const QUICK_SUGGESTIONS = [
  'Nghỉ việc cần làm gì để chốt sổ BHXH?',
  'Mức phạt nồng độ cồn xe máy theo luật mới?',
  'Thủ tục đăng ký kết hôn có yếu tố nước ngoài?',
  'Điều kiện cấp sổ đỏ lần đầu Luật Đất đai 2024?',
];

export const ChatSidebar: React.FC<ChatSidebarProps> = ({
  isOpen,
  onToggle,
  sessions,
  activeSessionId,
  onSelectSession,
  onNewSession,
  onDeleteSession,
  onClearAllSessions,
  onSelectSuggestion,
}) => {
  return (
    <aside
      className={`transition-all duration-300 ease-in-out flex-shrink-0 bg-paper-subtle border-r border-paper-border flex flex-col h-screen select-none z-30 ${
        isOpen ? 'w-72 sm:w-80 opacity-100' : 'w-0 opacity-0 overflow-hidden border-r-0 pointer-events-none'
      }`}
    >
      <div className="w-72 sm:w-80 h-full flex flex-col">
        {/* Sidebar Brand Header with Collapse Toggle */}
        <div className="h-14 min-h-[56px] px-4 border-b border-[#205CA5]/20 flex items-center justify-between gap-2">
          <div className="flex items-center gap-2.5 truncate">
            <div className="w-6 h-6 rounded-md bg-navy/80 flex items-center justify-center flex-shrink-0">
              <Scale className="w-3.5 h-3.5 text-gold" />
            </div>
            <div className="flex items-center gap-1.5 truncate">
              <span className="font-sans font-bold text-sm text-ink tracking-tight">LawBot</span>
              <span className="text-[10px] font-normal tracking-wide px-1.5 py-0.2 rounded-full bg-white/[0.03] text-ink-subtle border border-white/[0.07]">
                Pháp luật VN
              </span>
            </div>
          </div>

          <button
            type="button"
            onClick={onToggle}
            className="p-1.5 rounded-md text-ink-subtle hover:text-white hover:bg-white/[0.06] transition-colors"
            title="Thu gọn thanh bên"
          >
            <PanelLeftClose className="w-4.5 h-4.5" strokeWidth={1.75} />
          </button>
        </div>

        {/* Action: New Chat Button */}
        <div className="p-3 border-b border-paper-border/70">
          <button
            onClick={onNewSession}
            className="w-full flex items-center justify-center gap-2 py-2 px-3.5 rounded-lg bg-navy hover:bg-navy-hover text-white font-medium text-xs transition shadow-subtle"
          >
            <Plus className="w-4 h-4 text-white" />
            <span>Hội thoại mới</span>
          </button>
        </div>

      {/* Middle: Sessions History */}
      <div className="flex-1 overflow-y-auto p-3 space-y-1">
        <div className="flex items-center justify-between px-2 py-1 text-xs font-semibold text-ink-muted">
          <span>Lịch sử trò chuyện ({sessions.length})</span>
          {onClearAllSessions && sessions.length > 0 && (
            <button
              type="button"
              onClick={onClearAllSessions}
              className="text-[11px] font-normal text-ink-subtle hover:text-rose-400 transition cursor-pointer"
              title="Xóa toàn bộ lịch sử trò chuyện"
            >
              Xóa tất cả
            </button>
          )}
        </div>

        {sessions.length === 0 ? (
          <div className="text-left py-6 text-xs text-ink-muted px-3 leading-relaxed">
            Chưa có lịch sử. Bạn có thể đặt câu hỏi về luật lao động, đất đai, hôn nhân hoặc mức xử phạt.
          </div>
        ) : (
          sessions.map((sess) => {
            const isActive = sess.session_id === activeSessionId;
            return (
              <div
                key={sess.session_id}
                onClick={() => onSelectSession(sess.session_id)}
                className={`group flex items-center justify-between gap-2 px-3 py-2 rounded-lg cursor-pointer text-xs transition-all ${
                  isActive
                    ? 'bg-paper-pure text-ink font-semibold shadow-subtle border border-navy/50'
                    : 'text-ink-muted hover:text-ink hover:bg-paper-pure/60'
                }`}
              >
                <div className="flex items-center gap-2 truncate">
                  <MessageSquare className={`w-3.5 h-3.5 flex-shrink-0 ${isActive ? 'text-gold' : 'text-ink-subtle'}`} />
                  <span className="truncate">{sess.title || 'Cuộc trò chuyện mới'}</span>
                </div>

                <button
                  onClick={(e) => onDeleteSession(sess.session_id, e)}
                  className="opacity-0 group-hover:opacity-100 p-1 rounded hover:bg-rose-950/40 text-ink-subtle hover:text-rose-400 transition"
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
      <div className="p-3.5 border-t border-paper-border bg-paper-subtle/80">
        <div className="text-xs font-semibold text-ink-muted mb-2 px-1">
          Chủ đề thường gặp
        </div>
        <div className="space-y-1">
          {QUICK_SUGGESTIONS.map((q, idx) => (
            <button
              key={idx}
              onClick={() => onSelectSuggestion(q)}
              className="w-full text-left px-2.5 py-1.5 rounded-lg bg-paper-pure/40 hover:bg-paper-pure text-ink-muted hover:text-ink text-xs truncate transition border border-paper-border/60"
              title={q}
            >
              {q}
            </button>
          ))}
        </div>
      </div>
      </div>
    </aside>
  );
};
