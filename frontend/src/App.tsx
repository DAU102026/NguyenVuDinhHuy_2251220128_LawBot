import React, { useState, useEffect, useCallback } from 'react';
import { Navbar } from './components/Navbar';
import { ChatSidebar } from './components/ChatSidebar';
import { ChatPanel } from './components/ChatPanel';
import { InspectorPanel } from './components/InspectorPanel';
import { CitationDrawer } from './components/CitationDrawer';
import type { ChatSession, Message } from './types';
import { fetchSessions, createNewSession, fetchSessionMessages, deleteSession, streamChat, updateSessionTitle } from './services/api';

export function App() {
  const [currentTab, setCurrentTab] = useState<'chat' | 'inspector'>('chat');
  const [isSidebarOpen, setIsSidebarOpen] = useState(true);
  const [sessions, setSessions] = useState<ChatSession[]>([]);
  const [activeSessionId, setActiveSessionId] = useState<string | null>(null);
  const [messages, setMessages] = useState<Message[]>([]);
  const [isStreaming, setIsStreaming] = useState(false);
  const [selectedChunkId, setSelectedChunkId] = useState<number | null>(null);
  // Load initial sessions
  const loadSessions = useCallback(async () => {
    try {
      const data = await fetchSessions();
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

    let isMounted = true;
    fetchSessionMessages(activeSessionId)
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
    if (isStreaming) return;
    setActiveSessionId(sessionId);
  };

  // Handle creating a new session
  const handleNewSession = async () => {
    if (isStreaming) return;
    try {
      const newSess = await createNewSession('Cuộc trò chuyện mới');
      setSessions((prev) => [
        {
          session_id: newSess.session_id,
          title: newSess.title,
          created_at: 'Vừa xong',
        },
        ...prev,
      ]);
      setActiveSessionId(newSess.session_id);
      setMessages([]);
    } catch (err) {
      console.error('Lỗi tạo phiên mới:', err);
    }
  };

  // Handle deleting a session
  const handleDeleteSession = async (sessionId: string, e: React.MouseEvent) => {
    e.stopPropagation();
    if (isStreaming) return;
    try {
      const ok = await deleteSession(sessionId);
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
      await updateSessionTitle(activeSessionId, trimmed);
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
          q: queryText,
          use_rewrite: true,
          use_rerank: true,
          top_k: 5,
        },
        {
          onSession: (data) => {
            if (data.is_new || !activeSessionId) {
              setActiveSessionId(data.session_id);
              setSessions((prev) => {
                const exists = prev.some((s) => s.session_id === data.session_id);
                if (exists) {
                  return prev.map((s) => (s.session_id === data.session_id ? { ...s, title: data.title } : s));
                }
                return [{ session_id: data.session_id, title: data.title, created_at: 'Vừa xong' }, ...prev];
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
              prev.map((m) =>
                m.id === tempBotId
                  ? {
                      ...m,
                      id: data.message_id || m.id,
                      isStreaming: false,
                      sources: data.sources !== undefined ? data.sources : m.sources,
                      timing: data.timing,
                      grounding: data.grounding,
                    }
                  : m
              )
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
      setIsStreaming(false);
    }
  };

  return (
    <div className="h-screen w-screen overflow-hidden flex bg-paper text-ink font-sans relative">
      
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
        onSelectSuggestion={handleSendMessage}
      />

      {/* Main Content Area */}
      <div className="flex-1 flex flex-col h-full min-w-0 overflow-hidden relative">
        {/* Minimalist Top Action Bar */}
        <Navbar
          isSidebarOpen={isSidebarOpen}
          onToggleSidebar={() => setIsSidebarOpen((prev) => !prev)}
          currentTab={currentTab}
          onTabChange={setCurrentTab}
          sessionTitle={activeTitle}
          onRenameSession={handleRenameSession}
        />

        {/* Workspace Body - Keep both panels mounted to preserve analysis results & scroll state */}
        <main className="flex-1 flex overflow-hidden relative z-10">
          <div className={`flex-1 flex overflow-hidden ${currentTab === 'chat' ? '' : 'hidden'}`}>
            <ChatPanel
              messages={messages}
              isStreaming={isStreaming}
              onSendMessage={handleSendMessage}
              onSelectChunk={setSelectedChunkId}
              onSelectSuggestion={handleSendMessage}
            />
          </div>

          <div className={`flex-1 flex overflow-hidden ${currentTab === 'inspector' ? '' : 'hidden'}`}>
            <InspectorPanel
              onSelectChunk={setSelectedChunkId}
            />
          </div>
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
