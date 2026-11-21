import { NavLink, Outlet } from 'react-router-dom';
import { AppHeader } from './AppHeader';
import iconNavChat from '../../assets/figma/icon-nav-chat.svg';
import iconNavLookup from '../../assets/figma/icon-nav-lookup.svg';

// Thanh điều hướng dưới cho điện thoại (Figma 24:3458). Icon tô theo màu chữ bằng mask: navy khi đang chọn.
const BOTTOM_NAV = [
  { to: '/', label: 'Tư vấn', end: true, icon: iconNavChat, w: 20.1667, h: 17.4167 },
  { to: '/thu-tuc', label: 'Tra cứu', end: false, icon: iconNavLookup, w: 20.1667, h: 14.6667 },
];

// Khung chung: header cố định phía trên, nội dung trang chiếm phần còn lại của màn hình
export function AppShell() {
  return (
    <div className="flex h-dvh flex-col overflow-hidden bg-law-bg text-law-ink font-sans">
      <AppHeader />
      <div className="relative flex-1 min-h-0">
        <Outlet />
      </div>
      <nav
        aria-label="Điều hướng chính"
        className="z-30 flex h-20 shrink-0 items-center justify-around bg-law-bg/90 px-4 pb-[env(safe-area-inset-bottom)] shadow-[0_-2px_12px_rgba(0,0,0,0.04)] backdrop-blur-md md:hidden"
      >
        {BOTTOM_NAV.map((n) => (
          <NavLink
            key={n.to}
            to={n.to}
            end={n.end}
            className={({ isActive }) =>
              `flex size-16 flex-col items-center justify-center gap-1 rounded-xl text-[10px] font-semibold leading-[14px] tracking-[0.4px] ${isActive ? 'text-law-navy' : 'text-law-muted'}`
            }
          >
            {/* Khung icon cao cố định để nhãn hai mục thẳng hàng dù icon cao khác nhau */}
            <span className="flex h-[18px] items-center" aria-hidden="true">
              <span
                className="inline-block shrink-0 bg-current"
                style={{ width: n.w, height: n.h, WebkitMask: `url("${n.icon}") center / contain no-repeat`, mask: `url("${n.icon}") center / contain no-repeat` }}
              />
            </span>
            {n.label}
          </NavLink>
        ))}
      </nav>
    </div>
  );
}
