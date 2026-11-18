import { createBrowserRouter } from 'react-router-dom';
import { AppShell } from './components/layout/AppShell';
import App from './App';
import { PlaceholderPage } from './pages/PlaceholderPage';
import { ProcedureListPage } from './pages/ProcedureListPage';
import { ProcedureDetailPage } from './pages/ProcedureDetailPage';
import { AdminLoginPage } from './pages/admin/AdminLoginPage';
import { RequireAdmin } from './pages/admin/RequireAdmin';
import { AdminPlaceholder } from './pages/admin/AdminPlaceholder';

// Tuyến trang. Các màn hình còn PlaceholderPage sẽ được thay theo từng giai đoạn làm lại giao diện.
export const router = createBrowserRouter([
  // Màn đăng nhập quản trị đứng riêng, không có header chung (Figma 58:823)
  { path: 'quan-tri/dang-nhap', element: <AdminLoginPage /> },
  {
    element: <AppShell />,
    children: [
      { index: true, element: <App /> },
      { path: 'thu-tuc', element: <ProcedureListPage /> },
      { path: 'thu-tuc/:procedureId', element: <ProcedureDetailPage /> },
      // Các trang quản trị cần đăng nhập (API 14)
      { path: 'quan-tri', element: <RequireAdmin />, children: [{ path: '*', element: <AdminPlaceholder /> }, { index: true, element: <AdminPlaceholder /> }] },
      { path: '*', element: <PlaceholderPage title="Không tìm thấy trang" stage="404" /> },
    ],
  },
]);
