import React, { useState } from 'react';
import type { ChatSession } from '../types';
import iconPlus from '../assets/figma/icon-plus.svg';
import iconPanelToggle from '../assets/figma/icon-panel-toggle.svg';
import iconHistory from '../assets/figma/icon-history.svg';
import iconHelp from '../assets/figma/icon-help.svg';
import iconFeedback from '../assets/figma/icon-feedback.svg';

// Sidebar trái theo Figma (Screen 1, node 1:7): tạo phiên mới, lịch sử tra cứu, chủ đề thường gặp, nút gửi góp ý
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
  onOpenFeedback?: () => void;
  onRenameSession?: (sessionId: string, title: string) => void;
}

const COMMON_TOPICS = [
  'Nghỉ việc chốt sổ BHXH thế nào?',
  'Quy trình chuyển nhượng quyền sử dụng đất cho con cái năm 2025?',
  'Trách nhiệm chốt sổ BHXH khi nghỉ việc?',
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
  onOpenFeedback,
  onRenameSession,
}) => {
  // Đổi tên phiên: nhấp đúp vào tên, Enter để lưu, Esc để hủy
  const [editingId, setEditingId] = useState<string | null>(null);
  const [editTitle, setEditTitle] = useState('');
  const finishEdit = (save: boolean) => {
    if (save && editingId && onRenameSession && editTitle.trim()) onRenameSession(editingId, editTitle);
    setEditingId(null);
  };

  return (
    <aside
      aria-label="Lịch sử và chủ đề tra cứu"
      // min-w-0 + overflow-hidden ở mọi trạng thái: nếu chỉ thêm khi thu gọn thì lúc mở lại min-width quay về
      // độ rộng nội dung (280px) ngay lập tức và sidebar nhảy thẳng ra, không trượt
      // Điện thoại (< md): ngăn kéo cố định đè lên cả header, có nền mờ phía sau (App.tsx)
      className={`fixed inset-y-0 left-0 z-50 flex min-w-0 shrink-0 flex-col overflow-hidden bg-law-surface shadow-[inset_-1px_0_0_rgba(18,28,38,0.06)] md:relative md:z-20 md:h-full ${isOpen ? 'max-md:shadow-law-aside' : ''} transition-[width] duration-300 ease-in-out motion-reduce:transition-none ${
        isOpen ? 'w-[280px]' : 'w-0'
      }`}
    >
      {/* inert khi thu gọn: các nút bên trong không nhận chuột và không nhận Tab */}
      <div
        className={`flex h-full w-[280px] shrink-0 flex-col px-4 pb-4 pt-4 transition-opacity duration-200 ease-out motion-reduce:transition-none ${
          isOpen ? 'opacity-100 delay-100' : 'opacity-0'
        }`}
        inert={!isOpen}
      >
        {/* Tạo phiên mới + thu gọn */}
        <div className="flex h-[42px] items-center gap-1">
          <button
            type="button"
            onClick={onNewSession}
            className="flex flex-1 items-center justify-center gap-1 rounded-lg bg-white px-3.5 py-2.5 text-sm font-medium leading-[22px] text-law-ink drop-shadow-[0_1px_1px_rgba(0,0,0,0.03)] hover:bg-law-bg transition-colors"
          >
            <img src={iconPlus} alt="" width={10.5} height={10.5} />
            Cuộc trò chuyện mới
          </button>
          <button
            type="button"
            data-sidebar-collapse
            onClick={onToggle}
            className="rounded p-2 hover:bg-law-hover transition-colors"
            aria-label="Thu gọn thanh bên"
            title="Thu gọn thanh bên"
          >
            <img src={iconPanelToggle} alt="" width={15} height={15} />
          </button>
        </div>

        <div className="mt-4 flex min-h-0 flex-1 flex-col gap-6 overflow-y-auto">
          {/* Lịch sử tra cứu */}
          <section aria-label="Lịch sử tra cứu" className="pt-1">
            <div className="flex items-center justify-between px-1 pb-1">
              <h2 className="text-xs font-medium leading-4 tracking-[0.3px] text-law-muted">Lịch sử tra cứu</h2>
              {onClearAllSessions && sessions.length > 0 ? (
                <button
                  type="button"
                  onClick={onClearAllSessions}
                  className="text-[10px] font-semibold leading-[14px] tracking-[0.4px] text-law-subtle hover:text-red-700"
                  title="Xóa toàn bộ lịch sử tra cứu"
                >
                  Xóa tất cả
                </button>
              ) : (
                <span className="text-[10px] font-semibold leading-[14px] tracking-[0.4px] text-law-subtle">Gần đây</span>
              )}
            </div>
            {sessions.length === 0 ? (
              <p className="px-2.5 py-2 text-xs leading-[18px] text-law-subtle">Chưa có lịch sử tra cứu.</p>
            ) : (
              <ul className="mt-1 flex flex-col gap-0.5">
                {sessions.map((sess) => {
                  const isActive = sess.session_id === activeSessionId;
                  if (editingId === sess.session_id) {
                    return (
                      <li key={sess.session_id}>
                        <input
                          autoFocus
                          value={editTitle}
                          maxLength={200}
                          onChange={(e) => setEditTitle(e.target.value)}
                          onBlur={() => finishEdit(true)}
                          onKeyDown={(e) => {
                            if (e.key === 'Enter') finishEdit(true);
                            if (e.key === 'Escape') finishEdit(false);
                          }}
                          aria-label="Tên phiên mới"
                          className="w-full rounded border border-law-border bg-white px-2.5 py-1.5 text-xs leading-[18px] text-law-ink focus:outline-none focus:ring-1 focus:ring-law-blue/40"
                        />
                      </li>
                    );
                  }
                  return (
                    <li key={sess.session_id} className="group relative">
                      <button
                        onDoubleClick={() => {
                          if (!onRenameSession) return;
                          setEditingId(sess.session_id);
                          setEditTitle(sess.title || '');
                        }}
                        type="button"
                        onClick={() => onSelectSession(sess.session_id)}
                        aria-current={isActive ? 'true' : undefined}
                        className={`flex w-full items-center gap-2 overflow-hidden rounded px-2.5 py-2 pr-7 text-left transition-colors ${
                          isActive ? 'bg-law-hover' : 'hover:bg-law-hover/60'
                        }`}
                        title={`${sess.title || 'Cuộc trò chuyện mới'}${onRenameSession ? ' (nhấp đúp để đổi tên)' : ''}`}
                      >
                        <img src={iconHistory} alt="" width={13.3333} height={13.3333} className="shrink-0" />
                        <span className={`truncate text-xs leading-[18px] text-law-ink ${isActive ? 'font-medium' : ''}`}>
                          {sess.title || 'Cuộc trò chuyện mới'}
                        </span>
                      </button>
                      <button
                        type="button"
                        onClick={(e) => onDeleteSession(sess.session_id, e)}
                        className="absolute right-1 top-1/2 -translate-y-1/2 rounded px-1.5 py-0.5 text-xs text-law-subtle opacity-0 hover:bg-white hover:text-red-700 focus:opacity-100 group-hover:opacity-100"
                        aria-label={`Xóa phiên ${sess.title || 'Cuộc trò chuyện mới'}`}
                        title="Xóa phiên này"
                      >
                        ✕
                      </button>
                    </li>
                  );
                })}
              </ul>
            )}
          </section>

          {/* Chủ đề thường gặp */}
          <section aria-label="Chủ đề thường gặp" className="pt-2">
            {/* Chấm vàng thẳng cột với biểu tượng ?, chữ tiêu đề thẳng cột với chữ câu hỏi */}
            <div className="flex items-center gap-3 pb-1 pl-[13px]">
              <span className="size-1.5 shrink-0 rounded-xl bg-law-amber" aria-hidden="true" />
              <h2 className="text-xs font-medium leading-4 tracking-[0.3px] text-law-muted">Chủ đề thường gặp</h2>
            </div>
            <ul className="flex flex-col gap-1">
              {COMMON_TOPICS.map((q) => (
                <li key={q}>
                  <button
                    type="button"
                    onClick={() => onSelectSuggestion(q)}
                    className="flex w-full items-start gap-2 rounded px-2.5 py-2 text-left hover:bg-law-hover/60 transition-colors"
                  >
                    {/* mt-px: biểu tượng cao 14,5px, dòng chữ 16,5px; đẩy xuống 1px cho giữa dòng đầu */}
                    <img src={iconHelp} alt="" width={12.5} height={14.5} className="mt-px shrink-0" />
                    <span className="text-xs leading-[16.5px] text-law-muted">{q}</span>
                  </button>
                </li>
              ))}
            </ul>
          </section>
        </div>

        {/* Gửi góp ý */}
        <button
          type="button"
          onClick={onOpenFeedback}
          className="mt-4 flex w-full items-center justify-between rounded-sm bg-law-hover p-2 hover:bg-law-active/60 transition-colors"
        >
          <span className="flex items-center gap-2">
            <img src={iconFeedback} alt="" width={15} height={15} />
            <span className="text-base font-semibold leading-6 text-law-navy">Gửi góp ý</span>
          </span>
          <span className="size-1.5 rounded-xl bg-law-navy" aria-hidden="true" />
        </button>
      </div>
    </aside>
  );
};
