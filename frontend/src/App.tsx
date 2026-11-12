import React, { useState, useEffect, useCallback, useRef } from 'react';
import { Navbar } from './components/Navbar';
import { ChatSidebar } from './components/ChatSidebar';
import { ChatPanel } from './components/ChatPanel';
import { CitationDrawer } from './components/CitationDrawer';
import type { ChatSession, Message } from './types';
import { fetchSessions, createNewSession, fetchSessionMessages, deleteSession, streamChat, updateSessionTitle, ChatRequestError } from './services/api';

// Trình duyệt chỉ biết các phiên do chính nó tạo: lưu {session_id, session_token} trong LocalStorage
const SESSIONS_STORAGE_KEY = 'lawbot_sessions';

function loadStoredSessions(): ChatSession[] {
  try {
    const parsed = JSON.parse(localStorage.getItem(SESSIONS_STORAGE_KEY) || '[]');
    return Array.isArray(parsed) ? parsed.filter((s) => s?.session_id && s?.session_token) : [];
  } catch {
    return [];
  }
}

export function App() {
  const [isSidebarOpen, setIsSidebarOpen] = useState(true);
  const [sessions, setSessions] = useState<ChatSession[]>(loadStoredSessions);
  // Phiên vừa được server tạo ngay trong luồng SSE: chưa có lịch sử để nạp lại
  const streamCreatedSessionRef = useRef<string | null>(null);

  const tokenOf = (sessionId: string | null): string | undefined =>
    sessions.find((s) => s.session_id === sessionId)?.session_token;

  useEffect(() => {
    localStorage.setItem(SESSIONS_STORAGE_KEY, JSON.stringify(sessions));
  }, [sessions]);
  const [activeSessionId, setActiveSessionId] = useState<string | null>(null);
  const [messages, setMessages] = useState<Message[]>([]);
  const [isStreaming, setIsStreaming] = useState(false);
  // Thông báo ngắn cho các thao tác bị từ chối (đang trả lời, vượt giới hạn BR-04...)
  const [notice, setNotice] = useState<string | null>(null);
  const noticeTimerRef = useRef<number | null>(null);
  const showNotice = (text: string) => {
    setNotice(text);
    if (noticeTimerRef.current) window.clearTimeout(noticeTimerRef.current);
    noticeTimerRef.current = window.setTimeout(() => setNotice(null), 6000);
  };
  const BUSY_NOTICE = 'Hệ thống đang trả lời câu hỏi trước. Vui lòng đợi câu trả lời hoàn tất rồi thao tác tiếp.';
  const [selectedChunkId, setSelectedChunkId] = useState<number | null>(null);
  // Load initial sessions
  const loadSessions = useCallback(async () => {
    try {
      const stored = loadStoredSessions();
      const data = await fetchSessions(stored.map((s) => s.session_token as string));
      setSessions(data);
      if (data.length > 0 && !activeSessionId) {
        setActiveSessionId(data[0].session_id);
      }
    } catch (err) {
      console.error('Lỗi khi nạp danh sách phiên chat:', err);
    }
  }, [activeSessionId]);

  useEffect(() => {
    loadSessions();
  }, []);

  // Load messages whenever activeSessionId changes
  useEffect(() => {
    if (!activeSessionId) {
      setMessages([]);
      return;
    }

    if (streamCreatedSessionRef.current === activeSessionId) {
      streamCreatedSessionRef.current = null;
      return;
    }

    let isMounted = true;
    fetchSessionMessages(activeSessionId, tokenOf(activeSessionId))
      .then(({ messages: msgs }) => {
        if (isMounted) setMessages(msgs);
      })
      .catch((err) => {
        console.error('Lỗi khi nạp tin nhắn phiên:', err);
        if (isMounted) setMessages([]);
      });

    return () => {
      isMounted = false;
    };
  }, [activeSessionId]);

  // Handle switching to a session
  const handleSelectSession = (sessionId: string) => {
    if (isStreaming) {
      if (sessionId !== activeSessionId) showNotice(BUSY_NOTICE);
      return;
    }
    setActiveSessionId(sessionId);
  };

  // Handle creating a new session
  const handleNewSession = async () => {
    if (isStreaming) {
      showNotice(BUSY_NOTICE);
      return;
    }
    try {
      const newSess = await createNewSession('Cuộc trò chuyện mới');
      setSessions((prev) => [
        {
          session_id: newSess.session_id,
          session_token: newSess.session_token,
          title: newSess.title,
          created_at: 'Vừa xong',
        },
        ...prev,
      ]);
      setActiveSessionId(newSess.session_id);
      setMessages([]);
    } catch (err: any) {
      console.error('Lỗi tạo phiên mới:', err);
      showNotice(err?.message || 'Không thể tạo phiên trò chuyện mới.');
    }
  };

  // Handle deleting a session
  const handleDeleteSession = async (sessionId: string, e: React.MouseEvent) => {
    e.stopPropagation();
    if (isStreaming) {
      showNotice(BUSY_NOTICE);
      return;
    }
    try {
      const token = tokenOf(sessionId);
      const ok = token ? await deleteSession(sessionId, token) : false;
      if (ok) {
        setSessions((prev) => prev.filter((s) => s.session_id !== sessionId));
        if (activeSessionId === sessionId) {
          const remaining = sessions.filter((s) => s.session_id !== sessionId);
          if (remaining.length > 0) {
            setActiveSessionId(remaining[0].session_id);
          } else {
            setActiveSessionId(null);
            setMessages([]);
          }
        }
      }
    } catch (err) {
      console.error('Lỗi xóa phiên chat:', err);
    }
  };

  // Handle clearing all sessions
  const handleClearAllSessions = async () => {
    if (isStreaming) {
      showNotice(BUSY_NOTICE);
      return;
    }
    if (sessions.length === 0) return;
    if (!window.confirm('Bạn có chắc chắn muốn xóa toàn bộ lịch sử trò chuyện?')) return;
    try {
      await Promise.all(
        sessions.map((s) => (s.session_token ? deleteSession(s.session_id, s.session_token) : false))
      );
      setSessions([]);
      setActiveSessionId(null);
      setMessages([]);
    } catch (err) {
      console.error('Lỗi xóa toàn bộ lịch sử:', err);
    }
  };

  // Find active session title
  const activeSession = sessions.find((s) => s.session_id === activeSessionId);
  const activeTitle = activeSession?.title || 'Cuộc trò chuyện mới';

  // Handle renaming active session
  const handleRenameSession = async (newTitle: string) => {
    if (!activeSessionId || !newTitle.trim()) return;
    const trimmed = newTitle.trim();
    setSessions((prev) =>
      prev.map((s) => (s.session_id === activeSessionId ? { ...s, title: trimmed } : s))
    );
    try {
      const token = tokenOf(activeSessionId);
      if (token) await updateSessionTitle(activeSessionId, trimmed, token);
    } catch (err) {
      console.error('Lỗi đổi tên phiên chat:', err);
    }
  };

  // Handle sending a chat message with SSE streaming
  const handleSendMessage = async (queryText: string) => {
    if (!queryText.trim() || isStreaming) return;

    const userMsg: Message = {
      id: Date.now(),
      sender: 'user',
      content: queryText,
      created_at: new Date().toLocaleTimeString([], { hour: '2-digit', minute: '2-digit' }),
    };

    const tempBotId = Date.now() + 1;
    const initialBotMsg: Message = {
      id: tempBotId,
      sender: 'bot',
      content: '',
      isStreaming: true,
      created_at: new Date().toLocaleTimeString([], { hour: '2-digit', minute: '2-digit' }),
    };

    setMessages((prev) => [...prev, userMsg, initialBotMsg]);
    setIsStreaming(true);

    try {
      await streamChat(
        {
          session_id: activeSessionId || undefined,
          sessionToken: tokenOf(activeSessionId),
          q: queryText,
          use_rewrite: true,
          use_rerank: true,
          top_k: 5,
        },
        {
          onSession: (data) => {
            if (data.is_new || !activeSessionId) {
              if (data.is_new) streamCreatedSessionRef.current = data.session_id;
              setActiveSessionId(data.session_id);
              setSessions((prev) => {
                const exists = prev.some((s) => s.session_id === data.session_id);
                if (exists) {
                  return prev.map((s) => (s.session_id === data.session_id ? { ...s, title: data.title } : s));
                }
                return [
                  { session_id: data.session_id, session_token: data.session_token, title: data.title, created_at: 'Vừa xong' },
                  ...prev,
                ];
              });
            }
          },
          onRewrite: (data) => {
            setMessages((prev) =>
              prev.map((m) =>
                m.id === tempBotId ? { ...m, rewritten_query: data.rewritten } : m
              )
            );
          },
          onSources: (data) => {
            setMessages((prev) =>
              prev.map((m) =>
                m.id === tempBotId ? { ...m, sources: data.sources } : m
              )
            );
          },
          onToken: (token) => {
            setMessages((prev) =>
              prev.map((m) =>
                m.id === tempBotId ? { ...m, content: (m.content || '') + token } : m
              )
            );
          },
          onDone: (data) => {
            setMessages((prev) =>
              prev.map((m) => {
                if (m.id !== tempBotId) return m;
                if (data.llm_error) {
                  // Gemini lỗi: bỏ phần chữ đã stream dở, chỉ hiện thông báo chuẩn và không gắn căn cứ
                  return {
                    ...m,
                    id: data.message_id || m.id,
                    isStreaming: false,
                    content: data.answer || m.content,
                    sources: [],
                    used_sources: [],
                    is_unanswered: true,
                    intent: data.intent,
                    timing: { ...data.timing, llm_error: true },
                  };
                }
                let finalSources = data.sources !== undefined ? data.sources : m.sources;
                if (data.used_sources && Array.isArray(data.used_sources)) {
                  finalSources = (finalSources || []).filter((src, idx) =>
                    data.used_sources!.includes(idx + 1) || data.used_sources!.includes(src.id)
                  );
                }
                return {
                  ...m,
                  id: data.message_id || m.id,
                  isStreaming: false,
                  sources: finalSources,
                  used_sources: data.used_sources,
                  is_unanswered: data.is_refused ? true : m.is_unanswered,
                  intent: data.intent,
                  timing: data.timing,
                  grounding: data.grounding,
                };
              })
            );
            setIsStreaming(false);
          },
          onError: (err) => {
            setMessages((prev) =>
              prev.map((m) =>
                m.id === tempBotId
                  ? {
                      ...m,
                      isStreaming: false,
                      content: (m.content || '') + `\n\n⚠️ Lỗi kết nối: ${err.message}`,
                    }
                  : m
              )
            );
            setIsStreaming(false);
          },
        }
      );
    } catch (err: any) {
      console.error('Lỗi khi gọi streamChat:', err);
      // Server từ chối trước khi mở luồng (429/400): thay bong bóng đang tải bằng thông báo của server
      if (err instanceof ChatRequestError) {
        setMessages((prev) =>
          prev.map((m) =>
            m.id === tempBotId && m.isStreaming
              ? { ...m, isStreaming: false, content: `⚠️ ${err.message}`, sources: [], is_unanswered: true }
              : m
          )
        );
      }
      setIsStreaming(false);
    }
  };

  return (
    <div className="h-screen w-screen overflow-hidden flex bg-paper text-ink font-sans relative">

      {notice && (
        <div
          role="status"
          aria-live="polite"
          className="fixed top-4 left-1/2 -translate-x-1/2 z-50 max-w-[calc(100vw-32px)] sm:max-w-md flex items-start gap-2 px-4 py-2.5 rounded-lg bg-amber-50 text-amber-900 border border-amber-300 shadow-lg text-sm"
        >
          <span aria-hidden="true">⚠️</span>
          <span className="flex-1">{notice}</span>
          <button onClick={() => setNotice(null)} className="ml-2 text-amber-700 hover:text-amber-900" aria-label="Đóng thông báo">✕</button>
        </div>
      )}
      
      {/* Background Dong Son Legal Watermark */}
      <svg
        className="fixed right-[-100px] top-[18%] w-[560px] h-[560px] pointer-events-none opacity-[0.035] z-0 select-none text-gold"
        viewBox="0 0 200 200"
        fill="none"
        xmlns="http://www.w3.org/2000/svg"
        aria-hidden="true"
      >
        <circle cx="100" cy="100" r="95" stroke="currentColor" strokeWidth="1" strokeDasharray="3 3" />
        <circle cx="100" cy="100" r="85" stroke="currentColor" strokeWidth="1.2" />
        <circle cx="100" cy="100" r="72" stroke="currentColor" strokeWidth="0.8" strokeDasharray="2 2" />
        <circle cx="100" cy="100" r="60" stroke="currentColor" strokeWidth="1" />
        <circle cx="100" cy="100" r="45" stroke="currentColor" strokeWidth="0.8" />
        <circle cx="100" cy="100" r="28" stroke="currentColor" strokeWidth="1" />
        <circle cx="100" cy="100" r="14" stroke="currentColor" strokeWidth="1.2" />
        {[0, 30, 60, 90, 120, 150, 180, 210, 240, 270, 300, 330].map((deg) => (
          <path
            key={deg}
            d="M100 86 L104 100 L100 114 L96 100 Z"
            stroke="currentColor"
            strokeWidth="0.8"
            transform={`rotate(${deg} 100 100)`}
          />
        ))}
      </svg>

      {/* Collapsible Left Sidebar (Claude / ChatGPT style) */}
      <ChatSidebar
        isOpen={isSidebarOpen}
        onToggle={() => setIsSidebarOpen((prev) => !prev)}
        sessions={sessions}
        activeSessionId={activeSessionId}
        onSelectSession={handleSelectSession}
        onNewSession={handleNewSession}
        onDeleteSession={handleDeleteSession}
        onClearAllSessions={handleClearAllSessions}
        onSelectSuggestion={handleSendMessage}
      />

      {/* Main Content Area */}
      <div className="flex-1 flex flex-col h-full min-w-0 overflow-hidden relative">
        {/* Minimalist Top Action Bar */}
        <Navbar
          isSidebarOpen={isSidebarOpen}
          onToggleSidebar={() => setIsSidebarOpen((prev) => !prev)}
          sessionTitle={activeTitle}
          onRenameSession={handleRenameSession}
        />

        {/* Workspace Body: Pure Citizen Chat Panel */}
        <main className="flex-1 flex overflow-hidden relative z-10">
          <ChatPanel
            messages={messages}
            isStreaming={isStreaming}
            onSendMessage={handleSendMessage}
            onSelectChunk={setSelectedChunkId}
            sessionToken={tokenOf(activeSessionId)}
            onSelectSuggestion={handleSendMessage}
          />
        </main>
      </div>

      {/* Centered Modal Citation Popup */}
      <CitationDrawer
        chunkId={selectedChunkId}
        onClose={() => setSelectedChunkId(null)}
      />

    </div>
  );
}

export default App;
