// Rút gọn dữ liệu thủ tục (lấy từ Cổng DVC, thường dài nhiều dòng) để hiển thị trên thẻ danh sách

export interface ProcedureListItem {
  id: number;
  name: string;
  procedure_code: string;
  category: string;
  level: string;
  submission_place: string;
  fee: string;
  processing_time: string;
  steps_count: number;
  description: string;
  is_local: boolean;
  issuing_authority: string;
  updated_at: string;
}

// "Ninh Bình_Đính chính…", "An Giang-Cấp đổi…" -> bỏ tên tỉnh ở đầu (tỉnh đã có ở nhãn bản địa phương)
export function displayName(name: string, authority?: string): string {
  let n = name.replace(/^[^_]{2,40}_/, '').replace(/^\([^)]{2,30}\)\s*/, '').trim();
  const province = (authority || '').replace(/^UBND\s+(tỉnh|thành phố)\s+/i, '').trim();
  if (province && n.toLowerCase().startsWith(province.toLowerCase())) {
    n = n.slice(province.length).replace(/^\s*[-_–:]\s*/, '').trim();
  }
  return n;
}

// Bỏ dấu tiếng Việt để tìm kiếm không phân biệt dấu
export const fold = (s: string) =>
  s.normalize('NFD').replace(/[\u0300-\u036f]/g, '').replace(/đ/g, 'd').replace(/Đ/g, 'D').toLowerCase();

const DAY_RE = /(\d{1,3})\)?\s*(ngày làm việc|ngày|giờ làm việc|giờ)/i;

// Bỏ các dòng thử nghiệm của Cổng DVC (vd. "DVC (test): 3 ngày") còn sót trong dữ liệu thu thập
const cleanDuration = (text: string) =>
  (text || '')
    .split('\n')
    .filter((l) => !/^\s*DVC\s*\(test\)/i.test(l))
    .join('\n')
    .trim();

// Có nhiều mức thời hạn khác nhau (tùy trường hợp) hay không
export function hasMultipleDurations(text: string): boolean {
  const all = [...cleanDuration(text).matchAll(new RegExp(DAY_RE.source, 'gi'))].map((m) => `${Number(m[1])} ${m[2].toLowerCase()}`);
  return new Set(all).size > 1;
}

// "Ba (03) ngày làm việc kể từ..." -> "03 ngày làm việc"; "Trực tiếp: 3 ngày làm việc — a) ..." -> "3 ngày làm việc"
export function shortDuration(text: string): string {
  const t = cleanDuration(text);
  if (!t) return 'Chưa cập nhật';
  if (/trong ngày/i.test(t.slice(0, 80))) return 'Trong ngày làm việc';
  const m = t.match(DAY_RE);
  if (m) return `${m[1]} ${m[2].toLowerCase()}`;
  const first = t.split(/\n| — /)[0].replace(/^[^:]{0,60}:\s*/, '');
  return first.length > 28 ? `${first.slice(0, 26)}…` : first;
}

// Số ngày để sắp xếp theo thời gian giải quyết; giờ quy về phần ngày, không rõ thì xếp cuối
export function durationDays(text: string): number {
  const t = cleanDuration(text);
  if (/trong ngày/i.test(t.slice(0, 80))) return 0.5;
  const m = t.match(DAY_RE);
  if (!m) return Number.POSITIVE_INFINITY;
  const n = Number(m[1]);
  return /giờ/i.test(m[2]) ? n / 24 : n;
}

// Cơ quan tiếp nhận: lấy đoạn đầu trước dấu ";", "/" hoặc dòng mới
export function shortAgency(text: string): string {
  const first = (text || '').split(/;|\n| \/ |Nơi tiếp nhận/)[0].replace(/\.$/, '').trim();
  if (!first) return '';
  return first.length > 42 ? `${first.slice(0, 40)}…` : first;
}

// "Đối tượng thực hiện: ... / Kết quả thực hiện: ..." -> "Kết quả: Giấy khai sinh · Đối tượng: Công dân Việt Nam"
export function shortDescription(text: string): string {
  const d = text || '';
  const pick = (label: string) => {
    const m = d.match(new RegExp(`${label}:\\s*([^\\n]+)`, 'i'));
    if (!m) return '';
    const v = m[1].replace(/^-\s*/, '').split(';')[0].trim().replace(/\.$/, '');
    return v.length > 90 ? `${v.slice(0, 88)}…` : v;
  };
  const result = pick('Kết quả thực hiện');
  const who = pick('Đối tượng thực hiện');
  const parts = [result && `Kết quả: ${result}`, who && `Đối tượng: ${who}`].filter(Boolean);
  return parts.length ? parts.join(' · ') : d.split('\n')[0].slice(0, 160);
}

// "Cấp Tỉnh, Cấp Xã" -> ["Cấp tỉnh", "Cấp xã"]
export const levelTags = (level: string) =>
  (level || '')
    .split(',')
    .map((s) => s.trim())
    .filter(Boolean)
    .map((s) => s.charAt(0) + s.slice(1).toLowerCase());
