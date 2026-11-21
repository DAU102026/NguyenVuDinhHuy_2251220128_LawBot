import { Link, NavLink, useLocation } from 'react-router-dom';
import logoScale from '../../assets/figma/logo-scale.svg';
import iconUser from '../../assets/figma/icon-user.svg';
import iconMenu from '../../assets/figma/icon-menu.svg';
import { OPEN_HISTORY_EVENT } from '../../utils/events';

// Header chung theo Figma (Screen 1, node 60:4862; bản điện thoại 24:3439): logo, điều hướng Tư vấn / Thủ tục,
// trạng thái, tài khoản quản trị. Trên điện thoại điều hướng chuyển xuống thanh dưới (AppShell),
// còn nút ☰ mở ngăn lịch sử tra cứu của trang Tư vấn.
const NAV_ITEMS = [
  { to: '/', label: 'Tư vấn', end: true },
  { to: '/thu-tuc', label: 'Thủ tục', end: false },
];

export function AppHeader() {
  const { pathname } = useLocation();
  return (
    <header className="sticky top-0 z-30 w-full bg-law-surface/95 backdrop-blur-md shadow-law-header">
      <div className="flex h-16 items-center justify-between gap-4 px-4 sm:px-10">
        <div className="flex min-w-0 items-center gap-1">
          {pathname === '/' && (
            <button
              type="button"
              onClick={() => window.dispatchEvent(new Event(OPEN_HISTORY_EVENT))}
              className="-ml-3 flex size-11 shrink-0 items-center justify-center rounded-xl hover:bg-law-hover md:hidden"
              aria-label="Mở lịch sử tra cứu"
            >
              <img src={iconMenu} alt="" width={16.5} height={11} />
            </button>
          )}
          <Link to="/" className="flex min-w-0 items-center gap-1" aria-label="LawBot - trang tư vấn">
            <img src={logoScale} alt="" width={16.6667} height={15.8333} className="shrink-0" />
            <span className="flex min-w-0 flex-col">
              <span className="font-serif font-semibold text-xl leading-[25px] tracking-[-0.5px] text-law-navy">LawBot</span>
              <span className="truncate text-[10px] leading-[12.5px] text-law-subtle">Trợ lý tra cứu pháp luật &amp; TTHC</span>
            </span>
          </Link>
        </div>

        <nav aria-label="Điều hướng chính" className="hidden items-center gap-1 rounded-lg bg-law-surface p-1 md:flex">
          {NAV_ITEMS.map((item) => (
            <NavLink
              key={item.to}
              to={item.to}
              end={item.end}
              className={({ isActive }) =>
                `rounded px-4 py-1.5 text-sm font-medium leading-5 text-law-muted transition-colors ${
                  isActive ? 'bg-law-active' : 'hover:bg-law-hover'
                }`
              }
            >
              {item.label}
            </NavLink>
          ))}
        </nav>

        <div className="flex shrink-0 items-center gap-2 sm:gap-6">
          <span className="flex items-center gap-1 rounded-xl bg-law-chip px-2 py-1 sm:bg-white sm:px-4 sm:shadow-law-pill">
            <span className="size-2 rounded-xl bg-law-subtle" aria-hidden="true" />
            <span className="text-[10px] font-semibold leading-[14px] tracking-[0.4px] text-law-navy sm:text-xs sm:font-medium sm:leading-4 sm:tracking-[0.24px] sm:text-law-muted">Trực tuyến</span>
          </span>
          <Link
            to="/quan-tri"
            className="flex size-8 items-center justify-center rounded-xl bg-law-navy hover:bg-law-navy-hover transition-colors"
            aria-label="Đăng nhập quản trị"
            title="Đăng nhập quản trị"
          >
            <img src={iconUser} alt="" width={12} height={12} />
          </Link>
        </div>
      </div>
    </header>
  );
}
