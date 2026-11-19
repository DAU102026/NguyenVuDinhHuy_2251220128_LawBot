import React, { useState, useEffect, useCallback, useRef } from 'react';
import { ChatSidebar } from './components/ChatSidebar';
import { ChatPanel } from './components/ChatPanel';
import { CitationDrawer } from './components/CitationDrawer';
import { FeedbackPanel } from './components/FeedbackPanel';
import { useLocation, useNavigate } from 'react-router-dom';
import iconPanelToggle from './assets/figma/icon-panel-toggle.svg';
import { OPEN_HISTORY_EVENT } from './utils/events';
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

// Màn hẹp hơn md (768px): thanh lịch sử là ngăn kéo đè lên trang, mặc định đóng
const isNarrow = () => typeof window !== 'undefined' && !window.matchMedia('(min-width: 768px)').matches;

export function App() {
  const [isSidebarOpen, setIsSidebarOpen] = useState(() => !isNarrow());
  // Trên điện thoại: chọn xong một mục trong ngăn lịch sử thì đóng ngăn để thấy cuộc trò chuyện
  const closeDrawerOnNarrow = () => {
    if (isNarrow()) setIsSidebarOpen(false);
  };
  useEffect(() => {
    const open = () => setIsSidebarOpen(true);
    window.addEventListener(OPEN_HISTORY_EVENT, open);
    // Thu cửa sổ xuống cỡ điện thoại (hoặc xoay máy): đóng ngăn để không đè lên cuộc trò chuyện
    const mq = window.matchMedia('(min-width: 768px)');
    const onChange = (e: MediaQueryListEvent) => {
      if (!e.matches) setIsSidebarOpen(false);
    };
    mq.addEventListener('change', onChange);
    return () => {
      window.removeEventListener(OPEN_HISTORY_EVENT, open);
      mq.removeEventListener('change', onChange);
    };
  }, []);
  const [feedbackOpen, setFeedbackOpen] = useState(false);
  const closeFeedback = useCallback(() => setFeedbackOpen(false), []);
  // Câu hỏi soạn sẵn từ trang thủ tục: nhận một lần rồi xóa khỏi lịch sử để F5 không điền lại
  const location = useLocation();
  const navigate = useNavigate();
  const draftText = (location.state as { draft?: string } | null)?.draft;
  const draft = draftText ? { text: draftText, key: location.key } : null;
  useEffect(() => {
    if (draftText) navigate(location.pathname, { replace: true, state: null });
  }, [draftText, navigate, location.pathname]);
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
  const abortRef = useRef<{ controller: AbortController; botId: number } | null>(null);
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

  // Đổi tên phiên (API 7): nhấp đúp vào tên phiên ở sidebar
  const handleRenameSession = async (sessionId: string, newTitle: string) => {
    const trimmed = newTitle.trim();
    if (!sessionId || !trimmed) return;
    setSessions((prev) =>
      prev.map((s) => (s.session_id === sessionId ? { ...s, title: trimmed } : s))
    );
    try {
      const token = tokenOf(sessionId);
      if (token) await updateSessionTitle(sessionId, trimmed, token);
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
      created_at: new Date().toISOString(),
    };

    const tempBotId = Date.now() + 1;
    const initialBotMsg: Message = {
      id: tempBotId,
      sender: 'bot',
      content: '',
      isStreaming: true,
      stage: 'retrieve',
      stageStartedAt: Date.now(),
      sentAt: Date.now(),
      created_at: new Date().toISOString(),
    };

    setMessages((prev) => [...prev, userMsg, initialBotMsg]);
    setIsStreaming(true);
    const controller = new AbortController();
    abortRef.current = { controller, botId: tempBotId };

    try {
      await streamChat(
        {
          session_id: activeSessionId || undefined,
          sessionToken: tokenOf(activeSessionId),
          q: queryText,
          use_rewrite: true,
          use_rerank: true,
          top_k: 5,
          signal: controller.signal,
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
          onProgress: (data) => {
            setMessages((prev) =>
              prev.map((m) =>
                m.id === tempBotId
                  ? { ...m, stage: 'rerank', stageStartedAt: Date.now(), retrieverMs: data.retriever_ms }
                  : m
              )
            );
          },
          onSources: (data) => {
            setMessages((prev) =>
              prev.map((m) =>
                m.id === tempBotId
                  ? {
                      ...m,
                      sources: data.sources,
                      all_sources: data.sources,
                      stage: 'answer',
                      stageStartedAt: Date.now(),
                      retrieverMs: data.timing?.retriever_ms ?? m.retrieverMs,
                      rerankerMs: data.timing?.reranker_ms,
                    }
                  : m
              )
            );
          },
          onToken: (token) => {
            setMessages((prev) =>
              prev.map((m) =>
                m.id === tempBotId
                  ? {
                      ...m,
                      content: (m.content || '') + token,
                      firstTokenMs: m.firstTokenMs ?? (m.sentAt ? Date.now() - m.sentAt : undefined),
                    }
                  : m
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
                    // Phần chữ đã stream bị bỏ nên "Token đầu" không còn ý nghĩa
                    firstTokenMs: undefined,
                    doneMs: m.sentAt ? Date.now() - m.sentAt : undefined,
                    sources: [],
                    all_sources: [],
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
                  doneMs: m.sentAt ? Date.now() - m.sentAt : undefined,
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
            if (controller.signal.aborted) return;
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
      if (controller.signal.aborted) return;
      console.error('Lỗi khi gọi streamChat:', err);
      // Server từ chối trước khi mở luồng (429/400): thay bong bóng đang tải bằng thông báo của server
      if (err instanceof ChatRequestError) {
        setMessages((prev) =>
          prev.map((m) =>
            m.id === tempBotId && m.isStreaming
              ? { ...m, isStreaming: false, content: `⚠️ ${err.message}`, sources: [], is_unanswered: true, errorCode: err.code || `HTTP_${err.status}` }
              : m
          )
        );
      }
      setIsStreaming(false);
    } finally {
      if (abortRef.current?.controller === controller) abortRef.current = null;
    }
  };

  // Nút "Dừng" (Figma Screen 2): hủy luồng, giữ phần đã nhận và đánh dấu câu trả lời bị dừng
  const handleStop = () => {
    const current = abortRef.current;
    if (!current) return;
    current.controller.abort();
    setMessages((prev) =>
      prev.map((m) => (m.id === current.botId ? { ...m, isStreaming: false, stopped: true } : m))
    );
    setIsStreaming(false);
  };

  return (
    <div className="relative flex h-full w-full overflow-hidden bg-law-bg text-law-ink font-sans">
      {notice && (
        <div
          role="status"
          aria-live="polite"
          className="fixed left-1/2 top-20 z-50 flex max-w-[calc(100vw-32px)] -translate-x-1/2 items-start gap-2 rounded-lg border border-law-amber-border/40 bg-law-amber-bg px-4 py-2.5 text-sm text-law-amber-text shadow-law-card sm:max-w-md"
        >
          <span className="flex-1">{notice}</span>
          <button onClick={() => setNotice(null)} className="ml-2 text-law-amber-text hover:text-law-ink" aria-label="Đóng thông báo">✕</button>
        </div>
      )}

      <ChatSidebar
        isOpen={isSidebarOpen}
        onToggle={() => setIsSidebarOpen((prev) => !prev)}
        sessions={sessions}
        activeSessionId={activeSessionId}
        onSelectSession={(id) => {
          closeDrawerOnNarrow();
          handleSelectSession(id);
        }}
        onNewSession={() => {
          closeDrawerOnNarrow();
          handleNewSession();
        }}
        onDeleteSession={handleDeleteSession}
        onClearAllSessions={handleClearAllSessions}
        onSelectSuggestion={(q) => {
          closeDrawerOnNarrow();
          handleSendMessage(q);
        }}
        onRenameSession={handleRenameSession}
        onOpenFeedback={() => {
          closeDrawerOnNarrow();
          setFeedbackOpen(true);
        }}
      />
      {/* Nền mờ phía sau ngăn lịch sử trên điện thoại: chạm để đóng */}
      {isSidebarOpen && (
        <button type="button" onClick={() => setIsSidebarOpen(false)} className="fixed inset-0 z-40 bg-law-ink/20 md:hidden" aria-label="Đóng lịch sử tra cứu" />
      )}

      <main className="relative flex min-w-0 flex-1">
        {/* Nút mở lại: luôn gắn sẵn để hiện dần sau khi sidebar thu xong, ẩn tức thì khi mở */}
        <button
          type="button"
          onClick={() => setIsSidebarOpen(true)}
          tabIndex={isSidebarOpen ? -1 : 0}
          aria-hidden={isSidebarOpen}
          className={`absolute left-4 top-4 z-10 rounded p-2 hover:bg-law-hover transition-opacity max-md:hidden ease-out motion-reduce:transition-none ${
            isSidebarOpen ? 'pointer-events-none opacity-0 duration-75' : 'opacity-100 duration-200 delay-200'
          }`}
          aria-label="Mở thanh bên"
          title="Mở thanh bên"
        >
          <img src={iconPanelToggle} alt="" width={15} height={15} />
        </button>
        <ChatPanel
          messages={messages}
          isStreaming={isStreaming}
          onSendMessage={handleSendMessage}
          onSelectChunk={setSelectedChunkId}
          sessionToken={tokenOf(activeSessionId)}
          onSelectSuggestion={handleSendMessage}
          onStop={handleStop}
          onNewSession={handleNewSession}
          draft={draft}
        />
      </main>

      <CitationDrawer chunkId={selectedChunkId} onClose={() => setSelectedChunkId(null)} />
      <FeedbackPanel open={feedbackOpen} onClose={closeFeedback} sessionToken={tokenOf(activeSessionId)} />
    </div>
  );
}

export default App;
