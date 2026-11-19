import { useSyncExternalStore } from 'react';
import type { ChatSession, Message } from '../types';

// Trạng thái trò chuyện sống suốt vòng đời của tab, không gắn với component App.
// Rời trang Tư vấn (sang Thủ tục, Quản trị...) thì App bị gỡ nhưng luồng trả lời vẫn ghi tiếp vào đây;
// quay lại thấy đúng câu hỏi và câu trả lời (đang chạy hoặc đã xong), không nạp đè từ server.

// Trình duyệt chỉ biết các phiên do chính nó tạo: lưu {session_id, session_token} trong LocalStorage
const SESSIONS_STORAGE_KEY = 'lawbot_sessions';

export function loadStoredSessions(): ChatSession[] {
  try {
    const parsed = JSON.parse(localStorage.getItem(SESSIONS_STORAGE_KEY) || '[]');
    return Array.isArray(parsed) ? parsed.filter((s) => s?.session_id && s?.session_token) : [];
  } catch {
    return [];
  }
}

export interface ChatState {
  sessions: ChatSession[];
  activeSessionId: string | null;
  messages: Message[];
  isStreaming: boolean;
  // Phiên mà `messages` đang thuộc về: trùng với phiên đang mở thì không nạp lại từ server
  messagesFor: string | null;
  // Đã nạp danh sách phiên từ server trong tab này chưa
  sessionsLoaded: boolean;
}

let state: ChatState = {
  sessions: typeof window === 'undefined' ? [] : loadStoredSessions(),
  activeSessionId: null,
  messages: [],
  isStreaming: false,
  messagesFor: null,
  sessionsLoaded: false,
};
const listeners = new Set<() => void>();

export const getChatState = () => state;

export function patchChat(patch: Partial<ChatState> | ((s: ChatState) => Partial<ChatState>)) {
  const p = typeof patch === 'function' ? patch(state) : patch;
  const next = { ...state, ...p };
  if (next.sessions !== state.sessions) {
    try {
      localStorage.setItem(SESSIONS_STORAGE_KEY, JSON.stringify(next.sessions));
    } catch {
      // Trình duyệt chặn LocalStorage: vẫn chạy, chỉ không nhớ phiên sau khi tải lại
    }
  }
  state = next;
  listeners.forEach((l) => l());
}

// Setter cùng kiểu với setState của React (nhận giá trị hoặc hàm nhận giá trị cũ), dùng được cả khi App đã bị gỡ
type Update<T> = T | ((prev: T) => T);
const setter =
  <K extends keyof ChatState>(key: K) =>
  (v: Update<ChatState[K]>) =>
    patchChat((s) => ({ [key]: typeof v === 'function' ? (v as (p: ChatState[K]) => ChatState[K])(s[key]) : v }) as Partial<ChatState>);

export const setSessions = setter('sessions');
export const setMessages = setter('messages');
export const setIsStreaming = setter('isStreaming');

// Luồng đang chạy: giữ ngoài React để nút "Dừng" vẫn dừng được luồng bắt đầu trước khi rời trang
export const streamAbort: { current: { controller: AbortController; botId: number } | null } = { current: null };

const subscribe = (l: () => void) => {
  listeners.add(l);
  return () => listeners.delete(l);
};

export const useChatState = () => useSyncExternalStore(subscribe, getChatState);
