/**
 * Utility functions for formatting legal content and document/chunk statuses
 */

export function cleanLegalContent(text: string): string {
  if (!text) return '';

  return text
    // 1. LaTeX comparisons & math symbols (\ge, \le, \times, etc.)
    .replace(/\\(?:ge|geq)\b/g, '≥')
    .replace(/\\(?:le|leq)\b/g, '≤')
    .replace(/\\times\b/g, '×')
    .replace(/\\approx\b/g, '≈')
    .replace(/\\(?:ne|neq)\b/g, '≠')
    .replace(/\\%/g, '%')

    // 2. Specific zero conditions: ($=0$), ($= 0$), $=0$, $= 0$
    .replace(/\(\s*\\?\$?\s*=\s*0\s*\\?\$?\s*\)/g, '(= 0)')
    .replace(/\\?\$?\s*=\s*0\s*\\?\$?/g, '= 0')

    // 3. Units of measurement: $m^2$, m^2, $m^3$, etc.
    .replace(/\$?\s*m\^\{?2\}?\$?/g, 'm²')
    .replace(/\$?\s*m\^\{?3\}?\$?/g, 'm³')
    .replace(/\$?\s*cm\^\{?2\}?\$?/g, 'cm²')
    .replace(/\$?\s*km\^\{?2\}?\$?/g, 'km²')

    // 4. Clean dollar signs around math formulas or variables ($...$ -> ...)
    .replace(/\$([^$\n]+)\$/g, '$1')
    .replace(/\$(\d+)/g, '$1');
}

export function formatDocumentStatus(status?: string): {
  label: string;
  colorClass: string;
  icon: 'check' | 'warning' | 'expired';
} {
  const s = (status || '').trim().toLowerCase();

  if (s === 'active' || s.includes('còn hiệu lực')) {
    return {
      label: 'Còn hiệu lực',
      colorClass: 'bg-emerald-950/60 text-emerald-400 border-emerald-500/30',
      icon: 'check',
    };
  }

  if (
    s === 'partially_expired' ||
    s.includes('một phần') ||
    s.includes('sắp hết') ||
    s.includes('sửa đổi') ||
    s.includes('bổ sung')
  ) {
    return {
      label: 'Hết hiệu lực một phần',
      colorClass: 'bg-amber-950/60 text-amber-300 border-amber-500/30',
      icon: 'warning',
    };
  }

  if (s === 'expired' || s.includes('hết hiệu lực') || s.includes('bãi bỏ')) {
    return {
      label: 'Hết hiệu lực',
      colorClass: 'bg-rose-950/60 text-rose-400 border-rose-500/30',
      icon: 'expired',
    };
  }

  return {
    label: status || 'Chưa xác định',
    colorClass: 'bg-paper text-ink-muted border-paper-border',
    icon: 'warning',
  };
}

export function formatValidityStatus(status?: string): {
  label: string;
  colorClass: string;
} {
  const s = (status || '').trim().toLowerCase();

  if (s === 'active' || s.includes('còn hiệu lực')) {
    return {
      label: 'Còn hiệu lực',
      colorClass: 'bg-emerald-950/60 text-emerald-400 border-emerald-500/30',
    };
  }
  if (s === 'amended' || s.includes('sửa đổi') || s.includes('bổ sung')) {
    return {
      label: 'Sửa đổi, bổ sung',
      colorClass: 'bg-amber-950/60 text-amber-300 border-amber-500/30',
    };
  }
  if (s === 'repealed' || s.includes('bãi bỏ') || s.includes('hết')) {
    return {
      label: 'Bãi bỏ',
      colorClass: 'bg-rose-950/60 text-rose-400 border-rose-500/30',
    };
  }
  return {
    label: status || 'Còn hiệu lực',
    colorClass: 'bg-paper text-ink-muted border-paper-border',
  };
}


/**
 * Đọc thời điểm từ API ("HH:MM dd/mm/YYYY", giờ Việt Nam) hoặc chuỗi ISO.
 * Không dùng Date.parse trực tiếp cho định dạng của API: trình duyệt hiểu "11/12/2026" là tháng/ngày.
 */
export function parseServerDate(value?: string | null): Date | null {
  if (!value) return null;
  const m = value.match(/^(\d{1,2}):(\d{2})\s+(\d{1,2})\/(\d{1,2})\/(\d{4})$/);
  if (m) {
    const [, hh, mm, dd, mo, yyyy] = m.map(Number);
    return new Date(yyyy, mo - 1, dd, hh, mm);
  }
  if (/^\d{4}-\d{2}-\d{2}T/.test(value)) {
    const d = new Date(value);
    return Number.isNaN(d.getTime()) ? null : d;
  }
  return null;
}
