import { createBrowserRouter } from 'react-router-dom';
import { AppShell } from './components/layout/AppShell';
import App from './App';
import { PlaceholderPage } from './pages/PlaceholderPage';
import { ProcedureListPage } from './pages/ProcedureListPage';
import { ProcedureDetailPage } from './pages/ProcedureDetailPage';

// Tuyến trang. Các màn hình còn PlaceholderPage sẽ được thay theo từng giai đoạn làm lại giao diện.
export const router = createBrowserRouter([
  {
    element: <AppShell />,
    children: [
      { index: true, element: <App /> },
      { path: 'thu-tuc', element: <ProcedureListPage /> },
      { path: 'thu-tuc/:procedureId', element: <ProcedureDetailPage /> },
      { path: 'quan-tri/*', element: <PlaceholderPage title="Cổng quản trị" stage="Giai đoạn 4" /> },
      { path: '*', element: <PlaceholderPage title="Không tìm thấy trang" stage="404" /> },
    ],
  },
]);
