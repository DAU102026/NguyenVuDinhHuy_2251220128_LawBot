// Phiên quản trị (API 14 cấp JWT access hết hạn sau expires_in giây; hệ thống không có API làm mới token).
// "Ghi nhớ phiên đăng nhập": lưu localStorage (giữ qua lần đóng trình duyệt, vẫn hết hạn theo token);
// không ghi nhớ: sessionStorage (đóng tab là mất phiên).
const KEY = 'lawbot_admin_session';
const LEGACY_TOKEN_KEY = 'lawbot_admin_access_token';

export interface AdminSession {
  access: string;
  username: string;
  expiresAt: number; // ms epoch
}

const stores = (): Storage[] => {
  const s: Storage[] = [];
  try { s.push(window.localStorage); } catch { /* bị chặn */ }
  try { s.push(window.sessionStorage); } catch { /* bị chặn */ }
  return s;
};

export function saveAdminSession(data: { access: string; username: string; expires_in: number }, remember: boolean) {
  clearAdminSession();
  expiredFlag = false;
  const session: AdminSession = { access: data.access, username: data.username, expiresAt: Date.now() + data.expires_in * 1000 };
  try {
    (remember ? window.localStorage : window.sessionStorage).setItem(KEY, JSON.stringify(session));
  } catch { /* trình duyệt chặn lưu trữ: phiên chỉ còn trong bộ nhớ tới khi tải lại trang */ }
  memory = session;
}

let memory: AdminSession | null = null;
let expiredFlag = false;

// Có phiên vừa bị xóa vì hết hạn không (để màn đăng nhập báo lý do). Chỉ đọc, không xóa:
// StrictMode render hai lần nên xóa khi đọc sẽ làm mất cờ; cờ được xóa khi đăng nhập lại.
export const sessionJustExpired = (): boolean => expiredFlag;

export function getAdminSession(): AdminSession | null {
  let s = memory;
  if (!s) {
    for (const st of stores()) {
      try {
        const raw = st.getItem(KEY);
        if (raw) { s = JSON.parse(raw) as AdminSession; break; }
      } catch { /* bỏ qua */ }
    }
  }
  // Hết hạn trước 30 giây để tránh gửi token sắp hết hạn
  if (!s || !s.access || s.expiresAt - 30_000 < Date.now()) {
    if (s) {
      clearAdminSession();
      expiredFlag = true;
    }
    return null;
  }
  memory = s;
  return s;
}

export function clearAdminSession() {
  memory = null;
  for (const st of stores()) {
    try { st.removeItem(KEY); st.removeItem(LEGACY_TOKEN_KEY); } catch { /* bỏ qua */ }
  }
}
