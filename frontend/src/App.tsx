import React, { useState, useEffect, useCallback } from 'react';
import { Navbar } from './components/Navbar';
import { ChatSidebar } from './components/ChatSidebar';
import { ChatPanel } from './components/ChatPanel';
import { InspectorPanel } from './components/InspectorPanel';
import { CitationDrawer } from './components/CitationDrawer';
import type { ChatSession, Message } from './types';
import { fetchSessions, createNewSession, fetchSessionMessages, deleteSession, streamChat } from './services/api';

export function App() {
  const [currentTab, setCurrentTab] = useState<'chat' | 'inspector'>('chat');
  const [sessions, setSessions] = useState<ChatSession[]>([]);
  const [activeSessionId, setActiveSessionId] = useState<string | null>(null);
  const [messages, setMessages] = useState<Message[]>([]);
  const [isStreaming, setIsStreaming] = useState(false);
  const [selectedChunkId, setSelectedChunkId] = useState<number | null>(null);

  // Global RAG controls
  const [useRewrite, setUseRewrite] = useState(true);
  const [useRerank, setUseRerank] = useState(true);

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
          use_rewrite: useRewrite,
          use_rerank: useRerank,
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
                      isStreaming: false,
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
    <div className="min-h-screen flex flex-col bg-navy-900 text-slate-100 font-sans">
      
      {/* Top Navbar */}
      <Navbar
        currentTab={currentTab}
        onTabChange={setCurrentTab}
      />

      {/* Main Dual Mode Body */}
      <main className="flex-1 flex overflow-hidden">
        {currentTab === 'chat' ? (
          <div className="flex-1 flex w-full">
            <ChatSidebar
              sessions={sessions}
              activeSessionId={activeSessionId}
              onSelectSession={handleSelectSession}
              onNewSession={handleNewSession}
              onDeleteSession={handleDeleteSession}
              onSelectSuggestion={handleSendMessage}
            />

            <ChatPanel
              messages={messages}
              isStreaming={isStreaming}
              onSendMessage={handleSendMessage}
              onSelectChunk={setSelectedChunkId}
              useRewrite={useRewrite}
              setUseRewrite={setUseRewrite}
              useRerank={useRerank}
              setUseRerank={setUseRerank}
              onSelectSuggestion={handleSendMessage}
            />
          </div>
        ) : (
          <InspectorPanel
            onSelectChunk={setSelectedChunkId}
          />
        )}
      </main>

      {/* Slide-over Citation Drawer */}
      <CitationDrawer
        chunkId={selectedChunkId}
        onClose={() => setSelectedChunkId(null)}
      />

    </div>
  );
}

export default App;
