import { Outlet } from 'react-router-dom';
import { AppHeader } from './AppHeader';

// Khung chung: header cố định phía trên, nội dung trang chiếm phần còn lại của màn hình
export function AppShell() {
  return (
    <div className="flex h-screen flex-col overflow-hidden bg-law-bg text-law-ink font-sans">
      <AppHeader />
      <div className="relative flex-1 min-h-0">
        <Outlet />
      </div>
    </div>
  );
}
