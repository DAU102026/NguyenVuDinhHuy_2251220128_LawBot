import React, { useEffect, useState } from 'react';
import { Link, Navigate, useLocation, useNavigate } from 'react-router-dom';
import { adminLogin } from '../../services/api';
import { getAdminSession, saveAdminSession } from '../../services/adminAuth';
import logoScale from '../../assets/figma/logo-scale.svg';
import iconUserId from '../../assets/figma/icon-user-id.svg';
import iconLockField from '../../assets/figma/icon-lock-field.svg';
import iconEye from '../../assets/figma/icon-eye.svg';
import iconEyeOff from '../../assets/figma/icon-eye-off.svg';
import iconArrowWhite from '../../assets/figma/icon-arrow-white.svg';
import iconBackGray from '../../assets/figma/icon-back-gray.svg';
import bgRings from '../../assets/figma/bg-login-rings.svg';
import bgDongson from '../../assets/figma/bg-dongson.png';

// Đăng nhập quản trị (Figma node 58:823), gọi API 14
export function AdminLoginPage() {
  const navigate = useNavigate();
  const location = useLocation();
  const from = (location.state as { from?: string } | null)?.from || '/quan-tri';
  const [username, setUsername] = useState('');
  const [password, setPassword] = useState('');
  const [show, setShow] = useState(false);
  const [remember, setRemember] = useState(false);
  // Theo dõi Caps Lock trên cả trang: trình duyệt chỉ cho đọc trạng thái qua sự kiện bàn phím/chuột,
  // nên nghe cả di chuột để hiện ngay khi người dùng vừa thao tác, không cần bấm vào ô mật khẩu
  const [capsLock, setCapsLock] = useState(false);
  useEffect(() => {
    const read = (e: KeyboardEvent | MouseEvent) => {
      if (typeof e.getModifierState === 'function') setCapsLock(e.getModifierState('CapsLock'));
    };
    const events = ['keydown', 'keyup', 'mousemove', 'mousedown'] as const;
    events.forEach((t) => window.addEventListener(t, read as EventListener, { passive: true }));
    return () => events.forEach((t) => window.removeEventListener(t, read as EventListener));
  }, []);
  const [sending, setSending] = useState(false);
  const [error, setError] = useState('');
  const expired = (location.state as { expired?: boolean } | null)?.expired;

  // Đã có phiên còn hạn thì vào thẳng trang quản trị
  if (getAdminSession()) return <Navigate to={from} replace />;

  const submit = async (e: React.FormEvent) => {
    e.preventDefault();
    if (!username.trim() || !password || sending) return;
    setSending(true);
    setError('');
    const res = await adminLogin(username.trim(), password);
    setSending(false);
    if (!res.ok) {
      setError(res.error);
      return;
    }
    saveAdminSession({ access: res.access, username: res.username, expires_in: res.expires_in }, remember);
    navigate(from, { replace: true });
  };

  return (
    <div className="relative flex min-h-screen items-center justify-center overflow-hidden bg-law-bg px-4 py-16 font-sans text-law-ink">
      {/* Họa tiết nền mờ 4% */}
      <img src={bgRings} alt="" aria-hidden="true" className="pointer-events-none absolute left-1/2 top-1/2 size-[820px] max-w-none -translate-x-1/2 -translate-y-1/2 opacity-[0.04]" />
      <div className="relative flex w-full max-w-[440px] flex-col gap-4">
        <img src={bgDongson} alt="" aria-hidden="true" className="pointer-events-none absolute -top-24 left-1/2 size-[520px] max-w-none -translate-x-1/2 opacity-[0.04] grayscale" />
        <div className="relative overflow-hidden rounded-lg bg-white shadow-[0_1px_2px_0_rgba(0,0,0,0.05)]">
          <div className="flex flex-col p-6 sm:p-10">
            {/* Logo: biểu tượng + "LawBot" trên một dòng, dòng mô tả bên dưới, tất cả căn giữa */}
            <div className="flex flex-col items-center gap-0.5 pb-10 pt-6 text-center">
              <span className="flex items-center gap-1.5">
                <img src={logoScale} alt="" width={16.667} height={15.833} />
                <span className="font-serif text-xl font-semibold leading-[25px] tracking-[-0.5px] text-law-navy">LawBot</span>
              </span>
              <span className="text-[10px] leading-[12.5px] text-law-subtle">Trợ lý tra cứu pháp luật &amp; TTHC</span>
            </div>

            <h1 className="text-center text-2xl leading-[34px] tracking-[-0.6px] text-law-navy">Đăng nhập quản trị</h1>
            <p className="pb-6 pt-1 text-xs leading-[19.5px] text-law-muted">Dành riêng cho cán bộ quản trị hệ thống và kiểm duyệt dữ liệu pháp lý.</p>

            {expired && !error && (
              <p className="mb-4 rounded bg-law-amber-bg px-3 py-2 text-xs text-law-amber-text" role="status">
                Phiên đăng nhập đã hết hạn. Vui lòng đăng nhập lại.
              </p>
            )}
            {error && (
              <p className="mb-4 rounded bg-red-50 px-3 py-2 text-xs text-red-800" role="alert">{error}</p>
            )}

            <form onSubmit={submit} className="flex flex-col gap-4" noValidate>
              <label className="flex flex-col gap-1">
                <span className="flex items-center justify-between text-xs font-medium leading-4 tracking-[0.24px] text-law-ink">
                  Tên đăng nhập
                  <span className="text-[10px] font-semibold tracking-[0.4px] text-law-muted opacity-75">Bắt buộc</span>
                </span>
                <span className="relative flex items-center">
                  <img src={iconUserId} alt="" width={15} height={15} className="pointer-events-none absolute left-[13.5px]" />
                  <input
                    value={username}
                    onChange={(e) => setUsername(e.target.value)}
                    autoComplete="username"
                    autoFocus
                    required
                    placeholder="admin"
                    className="w-full rounded bg-law-surface py-3 pl-10 pr-3 text-sm text-law-ink placeholder:text-law-muted/50 focus:outline-none focus:ring-1 focus:ring-law-blue/50"
                  />
                </span>
              </label>

              <label className="flex flex-col gap-1">
                <span className="text-xs font-medium leading-4 tracking-[0.24px] text-law-ink">Mật khẩu</span>
                <span className="relative flex items-center">
                  <img src={iconLockField} alt="" width={12} height={15.75} className="pointer-events-none absolute left-[15px]" />
                  <input
                    type={show ? 'text' : 'password'}
                    value={password}
                    onChange={(e) => setPassword(e.target.value)}
                    autoComplete="current-password"
                    required
                    aria-describedby={capsLock ? 'caps-warning' : undefined}
                    placeholder="••••••••••••"
                    className={`w-full rounded bg-law-surface py-3 pl-10 text-sm tracking-[0.35px] text-law-ink placeholder:text-law-muted/50 focus:outline-none focus:ring-1 focus:ring-law-blue/50 ${capsLock ? 'pr-[68px]' : 'pr-10'}`}
                  />
                  {/* Biểu tượng Caps Lock (chỉ icon) trong ô, cạnh nút hiện/ẩn mật khẩu; rê chuột hiện chú thích */}
                  {capsLock && (
                    <span
                      id="caps-warning"
                      role="status"
                      title="Caps Lock đang bật"
                      className="pointer-events-none absolute right-11 flex items-center text-law-amber-text"
                    >
                      <svg width="12" height="13.333" viewBox="0 0 9 10" aria-hidden="true">
                        <path d="M4.5 0 9 5H6.5v2.5h-4V5H0L4.5 0Zm-2 8.5h4V10h-4V8.5Z" fill="currentColor" />
                      </svg>
                      <span className="sr-only">Caps Lock đang bật</span>
                    </span>
                  )}
                  <button
                    type="button"
                    onClick={() => setShow((s) => !s)}
                    className="absolute right-2.5 flex size-7 items-center justify-center rounded-sm hover:bg-law-hover"
                    aria-label={show ? 'Ẩn mật khẩu' : 'Hiện mật khẩu'}
                    aria-pressed={show}
                  >
                    <img src={show ? iconEyeOff : iconEye} alt="" width={16.5} height={show ? 14 : 11.25} />
                  </button>
                </span>
              </label>

              <label className="flex cursor-pointer items-center gap-2 pt-1 text-xs font-medium leading-4 tracking-[0.24px] text-law-muted">
                <input type="checkbox" checked={remember} onChange={(e) => setRemember(e.target.checked)} className="size-4 accent-law-navy" />
                Ghi nhớ phiên đăng nhập
                <span className="font-normal text-law-subtle">(tối đa 1 giờ)</span>
              </label>

              <button
                type="submit"
                disabled={!username.trim() || !password || sending}
                className="mt-2 flex items-center justify-center gap-1 rounded bg-law-navy py-3 text-base font-semibold leading-6 text-white hover:bg-law-navy-hover disabled:opacity-50"
              >
                {sending ? 'Đang đăng nhập…' : 'Đăng nhập'}
                {!sending && <img src={iconArrowWhite} alt="" width={12} height={12} />}
              </button>
            </form>
          </div>
          <p className="bg-law-surface/40 px-4 py-4 text-center text-xs leading-[19.5px] text-law-muted">
            Xác thực phiên làm việc qua JSON Web Token (JWT). Sai mật khẩu quá 5 lần sẽ bị khóa 15 phút.
          </p>
        </div>
        <Link to="/" className="mx-auto flex items-center gap-1.5 rounded-sm px-2 py-1 text-xs font-medium tracking-[0.24px] text-law-muted hover:bg-law-hover">
          <img src={iconBackGray} alt="" width={10.667} height={10.667} />
          Về trang tra cứu
        </Link>
      </div>
    </div>
  );
}
