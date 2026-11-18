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

/* ---------- Trang chi tiết (Figma 58:357) ---------- */

export interface DocItem { text: string; qty?: string }
export interface DocGroup { title: string; items: DocItem[]; isNote: boolean }

const QTY_RE = /\s*\((\d+\s*bản[^)]*)\)\s*\.?$/i;

// Tách "Thành phần hồ sơ" theo tiêu đề nhóm có sẵn trong văn bản Cổng DVC:
// "* Giấy tờ phải xuất trình:", "a) Đối với trường hợp ...:", "* Lưu ý :" ...
export function parseDocGroups(text: string, fallback: Array<{ name: string; type?: string }> = []): DocGroup[] {
  const groups: DocGroup[] = [];
  let cur = null as DocGroup | null;
  const push = (title: string) => {
    cur = { title, items: [], isNote: /lưu ý/i.test(title) };
    groups.push(cur);
  };
  for (const raw of (text || '').split('\n')) {
    const line = raw.trim();
    if (!line) continue;
    const star = line.match(/^\*\s*(.+?)\s*:?\s*$/);
    const letter = line.match(/^([a-zđ])\)\s+(.+?)\s*[:,]?\s*$/i);
    // Dòng "- Đối với giấy tờ ... trực tuyến:" (kết thúc bằng ":") cũng là tiêu đề nhóm
    const colon = !star && !letter && /:\s*$/.test(line) && line.length < 200 ? line.replace(/^[-+•]\s*/, '').replace(/\s*:\s*$/, '') : '';
    if (star) push(star[1].replace(/\s*:$/, ''));
    else if (letter && (line.endsWith(':') || /đối với|trường hợp/i.test(letter[2]))) push(letter[2].replace(/[.:,]\s*$/, ''));
    else if (colon && !(cur && cur.isNote && /^\+/.test(line))) push(colon);
    else {
      const body = line.replace(/^[-+•]\s*/, '');
      const qty = body.match(QTY_RE)?.[1];
      if (!cur) push('Giấy tờ phải nộp');
      cur!.items.push({ text: body.replace(QTY_RE, ''), qty });
    }
  }
  const nonEmpty = groups.filter((g) => g.items.length);
  if (nonEmpty.length) return nonEmpty;
  if (fallback.length) return [{ title: 'Giấy tờ phải nộp', isNote: false, items: fallback.map((d) => ({ text: d.name, qty: d.type })) }];
  return [];
}

export interface StepView { heading: string; lines: string[] }

// Tiêu đề bước = mệnh đề đầu tiên (đến dấu . ; :) nếu đủ ngắn, giữ nguyên chữ, không cắt "…".
// Phần còn lại của câu và các dòng sau là nội dung, không lặp lại tiêu đề. Mệnh đề quá dài thì để nguyên trong nội dung.
const HEADING_MAX = 160;
function buildStep(rawLines: string[]): StepView {
  const lines = rawLines.map((l) => l.trim()).filter(Boolean);
  const first = (lines[0] || '').replace(/^[-+•]\s*/, '').replace(/^\d{1,2}[.)]\s+/, '');
  const rest = lines.slice(1).map((l) => l.replace(/^-\s*/, ''));
  const cut = first.search(/[.;:](\s|$)/);
  const clause = cut > 0 ? first.slice(0, cut) : first;
  if (clause.length > HEADING_MAX) return { heading: '', lines: [first, ...rest] };
  const after = cut > 0 ? first.slice(cut + 1).trim() : '';
  return { heading: clause, lines: [after, ...rest].filter(Boolean) };
}

// Tách trình tự theo "Bước N:". Cổng DVC đôi khi dồn mọi việc vào "Bước 1": khi đó mỗi đoạn "- " là một bước.
export function parseSteps(stepsText: string, apiSteps: Array<{ title: string; description: string }> = []): StepView[] {
  const text = (stepsText || '').trim();
  if (!text) return apiSteps.map((s) => buildStep((s.description || s.title || '').split('\n')));
  const parts = text.split(/(?:^|\n)\s*Bước\s*\d+\s*[:.]\s*/i).map((p) => p.trim()).filter(Boolean);
  if (parts.length > 1) return parts.map((b) => buildStep(b.split('\n')));
  // Một bước duy nhất: gom theo đoạn bắt đầu bằng "- "
  const paras: string[][] = [];
  for (const l of (parts[0] || '').split('\n').map((x) => x.trim()).filter(Boolean)) {
    if (/^-\s/.test(l) || !paras.length) paras.push([l]);
    else paras[paras.length - 1].push(l);
  }
  return (paras.length > 1 ? paras : [[parts[0] || '']]).map(buildStep);
}

// Lệ phí: rút về một nhãn ngắn, phần đầy đủ hiển thị bên dưới
export function shortFee(fee: string): string {
  const f = (fee || '').trim();
  if (!f) return 'Chưa cập nhật';
  if (/miễn lệ phí|miễn phí|không (thu|mất) (phí|lệ phí)/i.test(f.slice(0, 120))) return 'Miễn lệ phí';
  const money = f.match(/(\d{1,3}(?:[.,]\d{3})+|\d+)\s*(đồng|VNĐ|vnđ)/);
  if (money) return `${money[1]} ${money[2]}`;
  if (/theo (quy định|luật)/i.test(f.slice(0, 80))) return 'Theo quy định hiện hành';
  return f.length > 30 ? `${f.slice(0, 28)}…` : f;
}

// "Ủy ban nhân dân cấp xã / Nơi tiếp nhận hồ sơ: - Nộp trực tiếp ..." -> cơ quan + các kênh nộp
export function splitPlace(text: string): { agency: string; channels: string[] } {
  const [agencyPart, channelPart = ''] = (text || '').split(/Nơi tiếp nhận hồ sơ\s*:/i);
  const agency = agencyPart.split('\n')[0].replace(/[.;]\s*$/, '').trim();
  const channels = channelPart
    .split('\n')
    .map((l) => l.trim().replace(/^[-+•]\s*/, '').replace(/[.;]\s*$/, '').trim())
    .filter(Boolean);
  return { agency, channels };
}

// Tìm không dấu: ưu tiên khớp nguyên cụm; không có kết quả mới tìm theo từng từ (không cần đúng thứ tự).
// Tránh trường hợp "ket hon" khớp "kết cấu ... hơn" ở một thủ tục không liên quan.
export function searchPhraseFirst<T>(items: T[], text: string, hay: (item: T) => string): T[] {
  const phrase = fold(text).replace(/\s+/g, ' ').trim();
  if (!phrase) return items;
  const norm = (i: T) => fold(hay(i)).replace(/\s+/g, ' ');
  const exact = items.filter((i) => norm(i).includes(phrase));
  if (exact.length) return exact;
  const words = phrase.split(' ');
  return items.filter((i) => words.every((w) => norm(i).includes(w)));
}
