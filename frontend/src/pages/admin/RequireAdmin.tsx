import { Navigate, Outlet, useLocation } from 'react-router-dom';
import { getAdminSession, sessionJustExpired } from '../../services/adminAuth';

// Chặn các trang /quan-tri/*: chưa đăng nhập hoặc token đã hết hạn thì chuyển về màn đăng nhập,
// sau khi đăng nhập quay lại đúng trang đang mở.
export function RequireAdmin() {
  const location = useLocation();
  if (!getAdminSession()) {
    return <Navigate to="/quan-tri/dang-nhap" replace state={{ from: `${location.pathname}${location.search}`, expired: sessionJustExpired() }} />;
  }
  return <Outlet />;
}
