import { createBrowserRouter, Navigate } from 'react-router-dom';
import { AppShell } from './components/layout/AppShell';
import App from './App';
import { PlaceholderPage } from './pages/PlaceholderPage';
import { ProcedureListPage } from './pages/ProcedureListPage';
import { ProcedureDetailPage } from './pages/ProcedureDetailPage';
import { AdminLoginPage } from './pages/admin/AdminLoginPage';
import { RequireAdmin } from './pages/admin/RequireAdmin';
import { AdminInspectorPage } from './pages/admin/AdminInspectorPage';
import { AdminPlaceholder } from './pages/admin/AdminPlaceholder';
import { AdminLayout } from './pages/admin/AdminLayout';
import { AdminStatsPage } from './pages/admin/AdminStatsPage';
import { AdminDocumentsPage } from './pages/admin/AdminDocumentsPage';
import { AdminValidityPage } from './pages/admin/AdminValidityPage';
import { AdminProceduresPage } from './pages/admin/AdminProceduresPage';
import { AdminQuestionsPage } from './pages/admin/AdminQuestionsPage';

// Tuyến trang. Các màn hình còn PlaceholderPage sẽ được thay theo từng giai đoạn làm lại giao diện.
export const router = createBrowserRouter([
  // Màn đăng nhập quản trị đứng riêng, không có header chung (Figma 58:823)
  { path: 'quan-tri/dang-nhap', element: <AdminLoginPage /> },
  // Khu quản trị: cần đăng nhập (API 14), có khung riêng (sidebar + header, Figma 58:1521)
  {
    path: 'quan-tri',
    element: <RequireAdmin />,
    children: [
      {
        element: <AdminLayout />,
        children: [
          { index: true, element: <Navigate to="thong-ke" replace /> },
          { path: 'thong-ke', element: <AdminStatsPage /> },
          { path: 'van-ban', element: <AdminDocumentsPage /> },
          { path: 'hieu-luc', element: <AdminValidityPage /> },
          { path: 'thu-tuc', element: <AdminProceduresPage /> },
          { path: 'cau-hoi', element: <AdminQuestionsPage /> },
          { path: 'soi-luong', element: <AdminInspectorPage /> },
          { path: '*', element: <AdminPlaceholder title="Không tìm thấy trang quản trị" stage="404" /> },
        ],
      },
    ],
  },
  {
    element: <AppShell />,
    children: [
      { index: true, element: <App /> },
      { path: 'thu-tuc', element: <ProcedureListPage /> },
      { path: 'thu-tuc/:procedureId', element: <ProcedureDetailPage /> },
      { path: '*', element: <PlaceholderPage title="Không tìm thấy trang" stage="404" /> },
    ],
  },
]);
