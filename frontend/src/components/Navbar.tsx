import React, { useState, useRef, useEffect } from 'react';
import { MessageSquare, Microscope, ExternalLink, PanelLeft, Pencil, Check, X } from 'lucide-react';

interface NavbarProps {
  isSidebarOpen: boolean;
  onToggleSidebar: () => void;
  currentTab: 'chat' | 'inspector';
  onTabChange: (tab: 'chat' | 'inspector') => void;
  sessionTitle?: string;
  onRenameSession?: (newTitle: string) => void;
}

export const Navbar: React.FC<NavbarProps> = ({
  isSidebarOpen,
  onToggleSidebar,
  currentTab,
  onTabChange,
  sessionTitle = 'Cuộc trò chuyện mới',
  onRenameSession,
}) => {
  const [isEditing, setIsEditing] = useState(false);
  const [editTitle, setEditTitle] = useState(sessionTitle);
  const inputRef = useRef<HTMLInputElement>(null);

  // Sync title when session changes
  useEffect(() => {
    setEditTitle(sessionTitle);
    setIsEditing(false);
  }, [sessionTitle]);

  // Focus & select text when entering edit mode
  useEffect(() => {
    if (isEditing) {
      inputRef.current?.focus();
      inputRef.current?.select();
    }
  }, [isEditing]);

  const handleSave = (e?: React.FormEvent) => {
    if (e) e.preventDefault();
    const trimmed = editTitle.trim();
    if (trimmed && onRenameSession && trimmed !== sessionTitle) {
      onRenameSession(trimmed);
    } else {
      setEditTitle(sessionTitle);
    }
    setIsEditing(false);
  };

  const handleCancel = () => {
    setEditTitle(sessionTitle);
    setIsEditing(false);
  };

  return (
    <header className="h-14 min-h-[56px] flex-shrink-0 bg-[#11161F] border-b border-[#205CA5]/20 px-4 sm:px-6 flex items-center justify-between gap-4 z-20 select-none relative">

      {/* 1. Left: Sidebar Toggle & Editable Chat Title */}
      <div className="h-full flex items-center gap-2.5 min-w-0 max-w-[45%] sm:max-w-[40%]">
        {/* Open Sidebar Button - only shown when sidebar is collapsed */}
        {!isSidebarOpen && (
          <button
            type="button"
            onClick={onToggleSidebar}
            className="p-1.5 rounded-md text-ink-subtle hover:text-white hover:bg-white/[0.06] transition-colors flex items-center justify-center cursor-pointer flex-shrink-0"
            title="Mở thanh bên"
          >
            <PanelLeft className="w-4.5 h-4.5" strokeWidth={1.75} />
          </button>
        )}

        {/* Dynamic Title Area: Session Title (with inline rename) or Tab Title */}
        {currentTab === 'chat' ? (
          isEditing ? (
            /* Inline Edit Mode */
            <form onSubmit={handleSave} className="flex items-center gap-1 min-w-0">
              <input
                ref={inputRef}
                type="text"
                value={editTitle}
                onChange={(e) => setEditTitle(e.target.value)}
                onKeyDown={(e) => {
                  if (e.key === 'Escape') handleCancel();
                }}
                onBlur={handleSave}
                className="bg-[#18202C] border border-[#205CA5]/70 rounded-md px-2 py-1 text-xs sm:text-sm text-white focus:outline-none focus:ring-1 focus:ring-navy w-40 sm:w-64 max-w-full"
                maxLength={120}
              />
              <button
                type="submit"
                className="p-1 rounded hover:bg-white/[0.08] text-emerald-400 hover:text-emerald-300 transition-colors flex-shrink-0"
                title="Lưu tên"
              >
                <Check className="w-3.5 h-3.5" />
              </button>
              <button
                type="button"
                onClick={handleCancel}
                className="p-1 rounded hover:bg-white/[0.08] text-ink-subtle hover:text-white transition-colors flex-shrink-0"
                title="Hủy"
              >
                <X className="w-3.5 h-3.5" />
              </button>
            </form>
          ) : (
            /* Display Mode with Hover-to-Rename */
            <div className="flex items-center gap-1.5 group min-w-0 truncate">
              <span
                onClick={() => setIsEditing(true)}
                className="font-sans font-medium text-xs sm:text-sm text-ink hover:text-white truncate cursor-pointer transition-colors"
                title="Nhấp để đổi tên đoạn chat"
              >
                {sessionTitle}
              </span>
              <button
                type="button"
                onClick={() => setIsEditing(true)}
                className="opacity-0 group-hover:opacity-100 p-1 rounded hover:bg-white/[0.06] text-ink-subtle hover:text-white transition-opacity flex-shrink-0 cursor-pointer"
                title="Đổi tên đoạn chat"
              >
                <Pencil className="w-3.5 h-3.5" />
              </button>
            </div>
          )
        ) : (
          /* Inspector Tab Title */
          <div className="truncate">
            <span className="font-sans font-bold text-sm sm:text-base text-ink tracking-tight">
              Soi Luồng RAG & Kiểm Thử Kỹ Thuật
            </span>
          </div>
        )}
      </div>

      {/* 2. Center: Seamless Pill Tab Container (Visual Focal Point) */}
      <div className="sm:absolute sm:left-1/2 sm:-translate-x-1/2 flex items-center bg-white/[0.04] p-0.5 rounded-lg border border-white/[0.06]">
        <button
          type="button"
          onClick={() => onTabChange('chat')}
          className={`flex items-center gap-1.5 px-3 py-1 rounded-md text-xs transition-all ${currentTab === 'chat'
            ? 'bg-navy text-white font-medium shadow-xs'
            : 'text-ink-muted hover:text-white bg-transparent font-normal'
            }`}
        >
          <MessageSquare className="w-3.5 h-3.5" />
          <span>Tư vấn</span>
        </button>

        <button
          type="button"
          onClick={() => onTabChange('inspector')}
          className={`flex items-center gap-1.5 px-3 py-1 rounded-md text-xs transition-all ${currentTab === 'inspector'
            ? 'bg-navy text-white font-medium shadow-xs'
            : 'text-ink-muted hover:text-white bg-transparent font-normal'
            }`}
        >
          <Microscope className={`w-3.5 h-3.5 ${currentTab === 'inspector' ? 'text-gold' : 'text-ink-subtle'}`} />
          <span className="hidden sm:inline">Soi Luồng RAG</span>
          <span className="sm:hidden">Soi RAG</span>
        </button>
      </div>

      {/* 3. Right: Subordinate Status & Admin Shortcut (No borders / frames) */}
      <div className="flex items-center gap-3 sm:gap-4 flex-shrink-0">
        {/* Status Dot + Text (No border) */}
        <div className="hidden md:flex items-center gap-1.5 text-xs text-ink-muted font-normal select-none">
          <span className="w-1.5 h-1.5 rounded-full bg-emerald-400" />
          <span>Trực tuyến</span>
        </div>

        {/* Django Admin Shortcut (Borderless, subtle hover only) */}
        <a
          href="/admin/"
          target="_blank"
          rel="noreferrer"
          className="flex items-center gap-1 text-xs text-ink-muted hover:text-white hover:bg-white/[0.06] px-1.5 py-1 rounded transition-colors"
          title="Đến trang quản trị dữ liệu Django"
        >
          <span>Quản trị</span>
          <ExternalLink className="w-3 h-3 text-ink-subtle" />
        </a>
      </div>

    </header>
  );
};
