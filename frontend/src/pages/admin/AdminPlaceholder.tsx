import { useNavigate } from 'react-router-dom';
import { clearAdminSession, getAdminSession } from '../../services/adminAuth';
import { PlaceholderPage } from '../PlaceholderPage';

// Trang tạm sau khi đăng nhập; khung quản trị (sidebar, các màn hình) làm ở bước 4b trở đi
export function AdminPlaceholder() {
  const navigate = useNavigate();
  const session = getAdminSession();
  return (
    <div className="relative h-full">
      <div className="absolute right-6 top-4 flex items-center gap-3 text-xs text-law-muted">
        <span>Đăng nhập: <strong className="font-semibold text-law-ink">{session?.username}</strong></span>
        <button
          type="button"
          onClick={() => {
            clearAdminSession();
            navigate('/quan-tri/dang-nhap', { replace: true });
          }}
          className="rounded border border-law-border px-3 py-1 font-medium text-law-navy hover:bg-law-hover"
        >
          Đăng xuất
        </button>
      </div>
      <PlaceholderPage title="Cổng quản trị" stage="Giai đoạn 4" />
    </div>
  );
}
