/** @type {import('tailwindcss').Config} */
export default {
  content: [
    "./index.html",
    "./src/**/*.{js,ts,jsx,tsx}",
  ],
  darkMode: 'class',
  theme: {
    extend: {
      colors: {
        // Bảng màu giao diện mới theo Figma (file 9SJUSP6rYhytqhnZpW36CE). Các nhóm paper/ink/navy/gold bên dưới
        // là giao diện tối cũ, giữ tạm cho tới khi các màn hình được làm lại xong.
        law: {
          bg: '#f7f9ff',        // nền trang
          surface: '#edf4ff',   // header, sidebar
          chip: '#e4effd',      // nhãn, chip
          hover: '#d9e3f1',
          active: '#9bc7ff',    // mục điều hướng đang chọn
          border: '#c3c6d1',
          ink: '#121c26',       // chữ chính
          muted: '#424750',     // chữ phụ
          subtle: '#737781',    // chú thích
          navy: '#00366b',      // màu nhấn chính, nút chính
          'navy-hover': '#002850',
          blue: '#1b4d89',
          amber: '#7b5800',     // điểm nhấn phụ (chấm, nhãn)
          'amber-bg': '#fcf5e5',
          'amber-border': '#b48316',
          'amber-text': '#855305',
        },
        paper: {
          DEFAULT: '#11161F', // Nền chính: Navy-đen sâu (không phải đen tuyền)
          pure: '#18202C',    // Nền ô nội dung: chênh nhẹ 2-3% độ sáng
          subtle: '#0D121A',  // Nền sidebar / thanh bên
          card: '#151D28',    // Nền thẻ
          border: 'rgba(255, 255, 255, 0.08)',
          'border-subtle': 'rgba(255, 255, 255, 0.04)',
        },
        ink: {
          DEFAULT: '#F0EDE6', // Chữ chính: Trắng ngà sáng, tương phản sắc nét
          muted: '#BAC5D1',   // Chữ phụ: Bạc mềm, rõ ràng không bị mờ
          subtle: '#8291A2',  // Chú thích, placeholder (dễ đọc)
          faint: '#546374',
        },
        navy: {
          DEFAULT: '#205CA5', // Điểm nhấn duy nhất: Xanh navy đĩnh đạc
          hover: '#296BBF',
          active: '#194A85',
          subtle: 'rgba(32, 92, 165, 0.22)',
          border: 'rgba(32, 92, 165, 0.45)',
          // Giữ các thang độ cho backward compatibility
          950: '#070a12',
          900: '#11161F',
          850: '#151D28',
          800: '#18202C',
          750: '#222D3D',
          700: '#2C3A4D',
          600: '#205CA5',
          500: '#205CA5',
          400: '#3577C7',
          300: '#5A94DC',
        },
        gold: {
          DEFAULT: '#D4AF37', // Điểm nhấn phụ cực hạn chế: Vàng đồng / thau
          hover: '#BFA032',
          subtle: 'rgba(212, 175, 55, 0.15)',
          border: 'rgba(212, 175, 55, 0.35)',
          600: '#B8860B',
          500: '#D4AF37',
          400: '#E2C45E',
          300: '#F0DA8A',
        },
        seal: {
          DEFAULT: '#A83232', // Đỏ son triện pháp lý
          subtle: 'rgba(168, 50, 50, 0.18)',
          border: 'rgba(168, 50, 50, 0.35)',
        },
        surface: {
          DEFAULT: '#18202C',
          hover: '#202A3A',
          border: 'rgba(255, 255, 255, 0.08)',
          card: '#151D28',
        }
      },
      fontFamily: {
        serif: ['"Noto Serif"', 'Georgia', 'serif'],
        sans: ['"Be Vietnam Pro"', 'Inter', 'sans-serif'],
        mono: ['"JetBrains Mono"', 'monospace'],
      },
      boxShadow: {
        'subtle': '0 1px 3px 0 rgba(28, 38, 48, 0.04), 0 1px 2px -1px rgba(28, 38, 48, 0.04)',
        'lift': '0 4px 12px 0 rgba(28, 38, 48, 0.06)',
        // Bóng theo Figma
        'law-header': '0 1px 21px rgba(28, 38, 48, 0.05)',
        'law-pill': '0 1px 3px rgba(28, 38, 48, 0.03)',
        'law-card': '0 4px 12px rgba(0, 54, 107, 0.06)',
        // Khu quản trị: tách khung trắng, sidebar, header khỏi nền trang
        'law-panel': '0 1px 2px rgba(18, 28, 38, 0.06), 0 2px 8px rgba(0, 54, 107, 0.06)',
        'law-aside': '2px 0 12px rgba(0, 54, 107, 0.08)',
        'law-bar': '0 2px 10px rgba(0, 54, 107, 0.08)',
      }
    },
  },
  plugins: [],
}
