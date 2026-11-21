import React, { useEffect, useState } from 'react';
import { Link, NavLink, Outlet, useLocation, useNavigate } from 'react-router-dom';
import { clearAdminSession, getAdminSession } from '../../services/adminAuth';
import { AdminAuthError, UNANSWERED_CHANGED, fetchAdminStats } from '../../services/adminApi';
import logoScale from '../../assets/figma/logo-scale.svg';
import navDocuments from '../../assets/figma/nav-documents.svg';
import navValidity from '../../assets/figma/nav-validity.svg';
import navProcedures from '../../assets/figma/nav-procedures.svg';
import navQuestions from '../../assets/figma/nav-questions.svg';
import navStats from '../../assets/figma/nav-stats.svg';
import iconLogout from '../../assets/figma/icon-logout.svg';
import navInspector from '../../assets/figma/icon-rag-query.svg';
import iconAvatar from '../../assets/figma/icon-avatar.svg';
import iconBack from '../../assets/figma/icon-back.svg';

// Khung trang quản trị (Figma 58:1521): sidebar trái 288px + header 64px
const ADMIN_NAV = [
  { to: '/quan-tri/van-ban', label: 'Văn bản', icon: navDocuments, w: 13.333, h: 16.667 },
  { to: '/quan-tri/hieu-luc', label: 'Hiệu lực', icon: navValidity, w: 18.333, h: 17.5 },
  { to: '/quan-tri/thu-tuc', label: 'Thủ tục', icon: navProcedures, w: 16.667, h: 15 },
  { to: '/quan-tri/cau-hoi', label: 'Câu hỏi chưa trả lời', icon: navQuestions, w: 16.667, h: 16.667, badge: true },
  { to: '/quan-tri/thong-ke', label: 'Thống kê', icon: navStats, w: 15, h: 15 },
  { to: '/quan-tri/soi-luong', label: 'Soi luồng RAG', icon: navInspector, w: 16.667, h: 10.833 },
];

// Tô màu icon theo chữ (navy khi đang chọn) bằng mask thay vì đổi file SVG
const MaskIcon: React.FC<{ src: string; w: number; h: number }> = ({ src, w, h }) => (
  <span
    aria-hidden="true"
    className="inline-block shrink-0 bg-current"
    style={{ width: w, height: h, WebkitMask: `url("${src}") center / contain no-repeat`, mask: `url("${src}") center / contain no-repeat` }}
  />
);

export function AdminLayout() {
  const navigate = useNavigate();
  const location = useLocation();
  const session = getAdminSession();
  const [unresolved, setUnresolved] = useState<number | null>(null);
  const [model, setModel] = useState('');
  const [navOpen, setNavOpen] = useState(false);

  // Số câu hỏi chưa xử lý cho huy hiệu ở sidebar (API 21)
  useEffect(() => {
    let alive = true;
    fetchAdminStats(30)
      .then((s) => {
        if (!alive) return;
        setUnresolved(s.details.unanswered_unresolved);
        setModel(s.details.models_config.primary);
      })
      .catch((e) => {
        if (e instanceof AdminAuthError) navigate('/quan-tri/dang-nhap', { replace: true, state: { from: location.pathname, expired: true } });
      });
    // Trang khác đổi trạng thái câu hỏi: cập nhật huy hiệu ngay, không chờ tải lại trang
    const onChanged = (e: Event) => {
      const count = (e as CustomEvent<number | undefined>).detail;
      if (typeof count === 'number') setUnresolved(count);
      else
        fetchAdminStats(30)
          .then((s) => alive && setUnresolved(s.details.unanswered_unresolved))
          .catch(() => {});
    };
    window.addEventListener(UNANSWERED_CHANGED, onChanged);
    return () => {
      alive = false;
      window.removeEventListener(UNANSWERED_CHANGED, onChanged);
    };
    // chỉ tải một lần khi vào khu quản trị
    // eslint-disable-next-line react-hooks/exhaustive-deps
  }, []);

  const current = ADMIN_NAV.find((n) => location.pathname.startsWith(n.to));
  const logout = () => {
    clearAdminSession();
    navigate('/quan-tri/dang-nhap', { replace: true });
  };

  const aside = (
    <aside className="relative z-20 flex h-full w-[288px] flex-col justify-between border-r border-law-border/60 bg-law-chip shadow-law-aside">
      <div className="flex flex-col">
        <div className="flex flex-col gap-1 p-6">
          <Link to="/quan-tri/thong-ke" className="flex h-[42px] items-center gap-1" aria-label="LawBot - trang quản trị">
            <img src={logoScale} alt="" width={16.667} height={15.833} />
            <span className="flex flex-col">
              <span className="font-serif text-xl font-semibold leading-[25px] tracking-[-0.5px] text-law-navy">LawBot</span>
              <span className="text-[10px] leading-[12.5px] text-law-subtle">Trợ lý tra cứu pháp luật &amp; TTHC</span>
            </span>
          </Link>
          <span className="mt-1 flex w-fit items-center gap-1.5 rounded bg-white px-2 py-0.5 text-[10px] font-semibold leading-[14px] tracking-[0.4px] text-law-ink">
            <span className="size-1.5 rounded-full bg-law-navy" aria-hidden="true" />
            Quản trị hệ thống
          </span>
        </div>
        <nav aria-label="Quản trị" className="flex flex-col gap-1 px-2">
          {ADMIN_NAV.map((n) => (
            <NavLink
              key={n.to}
              to={n.to}
              onClick={() => setNavOpen(false)}
              className={({ isActive }) =>
                `flex items-center justify-between rounded px-4 py-2.5 text-sm font-medium leading-5 ${
                  isActive ? 'bg-white text-law-navy shadow-law-pill ring-1 ring-law-border/50' : 'text-law-muted hover:bg-white/60'
                }`
              }
            >
              <span className="flex items-center gap-2">
                <span className="flex w-[19px] justify-center">
                  <MaskIcon src={n.icon} w={n.w} h={n.h} />
                </span>
                {n.label}
              </span>
              {n.badge && !!unresolved && (
                <span className="rounded-xl bg-[#fdc34d] px-2 py-0.5 text-[10px] font-semibold leading-[14px] tracking-[0.4px] text-[#715000] tabular-nums" aria-label={`${unresolved} câu chưa xử lý`}>
                  {unresolved}
                </span>
              )}
            </NavLink>
          ))}
        </nav>
      </div>
      <div className="flex flex-col gap-2 border-t border-law-border/50 bg-law-surface/60 p-4">
        <div className="flex items-center gap-2 p-1">
          <span className="flex size-8 shrink-0 items-center justify-center rounded-xl bg-law-navy">
            <img src={iconAvatar} alt="" width={12} height={12} />
          </span>
          <span className="flex min-w-0 flex-col">
            <span className="truncate text-[11px] font-medium leading-4 tracking-[0.24px] text-law-ink">Quản trị viên</span>
            <span className="truncate text-[10px] font-semibold leading-[14px] tracking-[0.4px] text-law-muted">{session?.username}</span>
          </span>
        </div>
        <button type="button" onClick={logout} className="flex w-fit items-center gap-1.5 rounded px-1 py-1 text-xs font-medium leading-4 tracking-[0.24px] text-law-muted hover:bg-law-hover">
          <img src={iconLogout} alt="" width={13.5} height={13.5} />
          Đăng xuất
        </button>
        <p className="pt-0.5 text-center text-[10px] font-semibold leading-[14px] tracking-[0.4px] text-law-muted opacity-80">
          {model && <>{model}<br /></>}
          Dữ liệu vbpl.vn, dichvucong.gov.vn
        </p>
      </div>
    </aside>
  );

  return (
    <div className="flex h-screen overflow-hidden bg-law-bg font-sans text-law-ink">
      {/* Sidebar cố định trên màn rộng; trên màn hẹp mở bằng nút ☰ */}
      <div className="hidden lg:block">{aside}</div>
      {navOpen && (
        <div className="fixed inset-0 z-40 flex lg:hidden" role="dialog" aria-modal="true" aria-label="Menu quản trị">
          {aside}
          <button type="button" className="flex-1 bg-law-ink/20" onClick={() => setNavOpen(false)} aria-label="Đóng menu" />
        </div>
      )}
      <div className="flex min-w-0 flex-1 flex-col">
        <header className="relative z-10 flex h-16 shrink-0 items-center justify-between gap-3 border-b border-law-border/50 bg-white px-4 shadow-law-bar sm:px-6">
          <div className="flex min-w-0 items-center gap-2">
            <button type="button" onClick={() => setNavOpen(true)} className="rounded px-2 py-1 text-lg text-law-navy hover:bg-law-hover lg:hidden" aria-label="Mở menu quản trị">
              ☰
            </button>
            <nav aria-label="Đường dẫn" className="flex min-w-0 items-center gap-2 text-xs font-medium leading-4 tracking-[0.24px]">
              <span className="hidden text-law-muted sm:inline">Hệ thống Quản trị</span>
              <span className="hidden text-[10px] font-semibold text-law-subtle sm:inline">/</span>
              <span className="truncate font-semibold text-law-navy">{current?.label || 'Tổng quan'}</span>
            </nav>
          </div>
          <div className="flex items-center gap-1.5">
            <Link to="/" className="flex items-center gap-1.5 rounded bg-[#dfe9f7] px-3 py-1.5 text-xs font-medium leading-4 tracking-[0.24px] text-law-navy hover:bg-law-hover">
              <img src={iconBack} alt="" width={10.667} height={10.667} />
              <span className="hidden sm:inline">Trang tra cứu công dân</span>
            </Link>
            <span className="flex size-8 items-center justify-center rounded-xl bg-law-navy" title={session?.username} aria-label={`Tài khoản ${session?.username || ''}`}>
              <img src={iconAvatar} alt="" width={12} height={12} />
            </span>
          </div>
        </header>
        <main className="min-h-0 flex-1 overflow-y-auto">
          <Outlet />
        </main>
      </div>
    </div>
  );
}
