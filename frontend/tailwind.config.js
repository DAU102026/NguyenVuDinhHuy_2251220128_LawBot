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
        navy: {
          950: '#070a12',
          900: '#0b0f19',
          850: '#0f1626',
          800: '#131b2e',
          750: '#172036',
          700: '#1c2844',
          600: '#233355',
          500: '#1B4D89', // Navy accent chính
          400: '#2a69b7',
          300: '#488bd9',
        },
        gold: {
          700: '#8c6508',
          600: '#B8860B', // Vàng đồng accent
          500: '#D4AF37', // Vàng gold sáng
          400: '#e5c158',
          300: '#f3d98b',
          100: '#fef9e7',
        },
        surface: {
          DEFAULT: '#172036',
          hover: '#1c2844',
          border: 'rgba(255, 255, 255, 0.08)',
          card: 'rgba(23, 32, 54, 0.75)',
        }
      },
      fontFamily: {
        sans: ['Outfit', 'Inter', 'sans-serif'],
        mono: ['JetBrains Mono', 'Fira Code', 'monospace'],
      },
      boxShadow: {
        'glow-navy': '0 0 25px rgba(27, 77, 137, 0.35)',
        'glow-gold': '0 0 25px rgba(184, 134, 11, 0.3)',
      }
    },
  },
  plugins: [],
}
