import { Link, NavLink } from 'react-router-dom';
import logoScale from '../../assets/figma/logo-scale.svg';
import iconUser from '../../assets/figma/icon-user.svg';

// Header chung theo Figma (Screen 1, node 60:4862): logo, điều hướng Tư vấn / Thủ tục, trạng thái, tài khoản quản trị
const NAV_ITEMS = [
  { to: '/', label: 'Tư vấn', end: true },
  { to: '/thu-tuc', label: 'Thủ tục', end: false },
];

export function AppHeader() {
  return (
    <header className="sticky top-0 z-30 w-full bg-law-surface/95 backdrop-blur-md shadow-law-header">
      <div className="flex h-16 items-center justify-between gap-4 px-4 sm:px-10">
        <Link to="/" className="flex items-center gap-1 shrink-0" aria-label="LawBot - trang tư vấn">
          <img src={logoScale} alt="" width={16.6667} height={15.8333} className="shrink-0" />
          <span className="flex flex-col">
            <span className="font-serif font-semibold text-xl leading-[25px] tracking-[-0.5px] text-law-navy">LawBot</span>
            <span className="hidden sm:block text-[10px] leading-[12.5px] text-law-subtle">Trợ lý tra cứu pháp luật &amp; TTHC</span>
          </span>
        </Link>

        <nav aria-label="Điều hướng chính" className="flex items-center gap-1 rounded-lg bg-law-surface p-1">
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

        <div className="flex items-center gap-3 sm:gap-6 shrink-0">
          <span className="hidden sm:flex items-center gap-1 rounded-xl bg-white px-4 py-1 shadow-law-pill">
            <span className="size-2 rounded-xl bg-law-subtle" aria-hidden="true" />
            <span className="text-xs font-medium leading-4 tracking-[0.24px] text-law-muted">Trực tuyến</span>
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
