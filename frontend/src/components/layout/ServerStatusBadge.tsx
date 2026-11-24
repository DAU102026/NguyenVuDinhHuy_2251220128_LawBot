import { useCallback, useEffect, useRef, useState } from 'react';
import { fetchServerHealth, type ServerHealth } from '../../services/api';
import { STATUS_REFRESH_EVENT } from '../../utils/events';

// Nút trạng thái ở header: hỏi /api/health/ mỗi 30 giây (tạm ngừng khi tab bị ẩn) và báo
//   xanh  "Trực tuyến"     máy chủ, CSDL và Gemini bình thường
//   vàng  "Gemini quá tải" Gemini vừa báo lỗi ở lần gọi gần nhất (vẫn tra cứu thủ tục được)
//   đỏ    "Mất kết nối"    không gọi được máy chủ hoặc CSDL lỗi
// Bấm vào để xem chi tiết và kiểm tra lại. API này không gọi Gemini nên không tốn hạn mức.
const POLL_MS = 30_000;

type Level = 'checking' | 'ok' | 'degraded' | 'down';

const LEVELS: Record<Level, { label: string; dot: string; text: string }> = {
  checking: { label: 'Đang kiểm tra', dot: 'bg-law-subtle', text: 'text-law-muted' },
  ok: { label: 'Trực tuyến', dot: 'bg-emerald-500', text: 'text-emerald-700' },
  degraded: { label: 'Gemini quá tải', dot: 'bg-amber-500', text: 'text-amber-700' },
  down: { label: 'Mất kết nối', dot: 'bg-red-500', text: 'text-red-700' },
};

const clock = (iso: string | null | undefined) =>
  iso ? new Date(iso).toLocaleTimeString('vi-VN', { hour: '2-digit', minute: '2-digit', second: '2-digit' }) : '';

export function ServerStatusBadge() {
  const [health, setHealth] = useState<ServerHealth | null>(null);
  const [level, setLevel] = useState<Level>('checking');
  const [checkedAt, setCheckedAt] = useState<string | null>(null);
  const [error, setError] = useState<string | null>(null);
  const [open, setOpen] = useState(false);
  const [busy, setBusy] = useState(false);
  const boxRef = useRef<HTMLDivElement>(null);

  const check = useCallback(async () => {
    setBusy(true);
    try {
      if (!navigator.onLine) throw new Error('offline');
      const h = await fetchServerHealth();
      setHealth(h);
      setLevel(h.status);
      setError(null);
    } catch (e) {
      setHealth(null);
      setLevel('down');
      // Lỗi mạng của trình duyệt ("Failed to fetch") và hết thời gian chờ đều báo bằng câu tiếng Việt
      const msg = e instanceof Error ? e.message : '';
      setError(
        !navigator.onLine
          ? 'Thiết bị đang không có kết nối Internet'
          : msg.startsWith('HTTP ')
            ? `Máy chủ trả lỗi ${msg.slice(5)}`
            : 'Không gọi được máy chủ',
      );
    } finally {
      setCheckedAt(new Date().toISOString());
      setBusy(false);
    }
  }, []);

  useEffect(() => {
    // Lần kiểm tra đầu chạy ở tick kế tiếp (không setState đồng bộ trong effect)
    const first = window.setTimeout(() => void check(), 0);
    const timer = window.setInterval(() => {
      if (document.visibilityState === 'visible') void check();
    }, POLL_MS);
    const onVisible = () => document.visibilityState === 'visible' && void check();
    const onRefresh = () => void check();
    document.addEventListener('visibilitychange', onVisible);
    window.addEventListener('online', onRefresh);
    window.addEventListener('offline', onRefresh);
    window.addEventListener(STATUS_REFRESH_EVENT, onRefresh);
    return () => {
      window.clearTimeout(first);
      window.clearInterval(timer);
      document.removeEventListener('visibilitychange', onVisible);
      window.removeEventListener('online', onRefresh);
      window.removeEventListener('offline', onRefresh);
      window.removeEventListener(STATUS_REFRESH_EVENT, onRefresh);
    };
  }, [check]);

  // Đóng bảng chi tiết khi bấm ra ngoài hoặc nhấn Esc
  useEffect(() => {
    if (!open) return;
    const onDown = (e: MouseEvent) => {
      if (boxRef.current && !boxRef.current.contains(e.target as Node)) setOpen(false);
    };
    const onKey = (e: KeyboardEvent) => e.key === 'Escape' && setOpen(false);
    document.addEventListener('mousedown', onDown);
    document.addEventListener('keydown', onKey);
    return () => {
      document.removeEventListener('mousedown', onDown);
      document.removeEventListener('keydown', onKey);
    };
  }, [open]);

  const lv = LEVELS[level];
  const rows: { name: string; value: string; tone: Level }[] =
    level === 'down' && !health
      ? [{ name: 'Máy chủ', value: error || 'Không phản hồi', tone: 'down' }]
      : [
          { name: 'Máy chủ', value: 'Hoạt động', tone: 'ok' },
          {
            name: 'Cơ sở dữ liệu',
            value: health?.database === 'ok' ? 'Hoạt động' : 'Không truy cập được',
            tone: health?.database === 'ok' ? 'ok' : 'down',
          },
          {
            name: 'Mô hình Gemini',
            value:
              health?.llm === 'overloaded'
                ? `Quá tải lúc ${clock(health.llm_last_unavailable_at)}`
                : health?.llm === 'ok'
                  ? `Bình thường (trả lời lúc ${clock(health.llm_last_ok_at)})`
                  : 'Chưa có câu hỏi nào từ khi khởi động',
            tone: health?.llm === 'overloaded' ? 'degraded' : 'ok',
          },
        ];

  return (
    <div ref={boxRef} className="relative">
      <button
        type="button"
        onClick={() => setOpen((o) => !o)}
        aria-expanded={open}
        aria-haspopup="dialog"
        title="Bấm để xem trạng thái hệ thống"
        className="flex items-center gap-1 rounded-xl bg-law-chip px-2 py-1 transition-colors hover:bg-law-hover sm:bg-white sm:px-4 sm:shadow-law-pill"
      >
        <span className={`size-2 rounded-xl ${lv.dot} ${level === 'checking' || busy ? 'animate-pulse' : ''}`} aria-hidden="true" />
        <span
          role="status"
          className={`text-[10px] font-semibold leading-[14px] tracking-[0.4px] sm:text-xs sm:font-medium sm:leading-4 sm:tracking-[0.24px] ${lv.text}`}
        >
          {lv.label}
        </span>
      </button>

      {open && (
        <div role="dialog" aria-label="Trạng thái hệ thống" className="absolute right-0 top-full z-40 mt-2 w-72 rounded-lg bg-white p-4 shadow-lg ring-1 ring-law-border/40">
          <p className="text-sm font-semibold text-law-ink">Trạng thái hệ thống</p>
          <ul className="mt-3 flex flex-col gap-2">
            {rows.map((r) => (
              <li key={r.name} className="flex items-start gap-2 text-xs leading-5">
                <span className={`mt-1.5 size-2 shrink-0 rounded-xl ${LEVELS[r.tone].dot}`} aria-hidden="true" />
                <span className="w-28 shrink-0 font-medium text-law-ink">{r.name}</span>
                <span className="text-law-muted">{r.value}</span>
              </li>
            ))}
          </ul>
          {level === 'degraded' && (
            <p className="mt-3 rounded-sm bg-amber-50 px-2 py-1.5 text-xs leading-5 text-amber-800">
              Câu hỏi pháp lý có thể bị báo quá tải, vui lòng thử lại sau ít phút. Trang Thủ tục vẫn tra cứu bình thường.
            </p>
          )}
          <div className="mt-3 flex items-center justify-between border-t border-law-border/30 pt-3">
            <span className="text-[11px] text-law-subtle">{checkedAt ? `Kiểm tra lúc ${clock(checkedAt)}` : 'Đang kiểm tra...'}</span>
            <button
              type="button"
              onClick={() => void check()}
              disabled={busy}
              className="rounded-sm px-2 py-1 text-xs font-medium text-law-navy hover:bg-law-hover disabled:opacity-50"
            >
              {busy ? 'Đang kiểm tra...' : 'Kiểm tra lại'}
            </button>
          </div>
        </div>
      )}
    </div>
  );
}
