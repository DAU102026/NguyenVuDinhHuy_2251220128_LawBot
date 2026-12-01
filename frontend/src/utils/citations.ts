import type { CitationSource, Message } from '../types';

// Tra ký hiệu [n] ra nguồn:
//  1. phiên đang mở: all_sources giữ đủ danh sách đã gửi cho mô hình, [n] là vị trí n
//  2. lịch sử nạp lại: nguồn đã lưu mang trường marker = n
//  3. tin nhắn lưu trước khi có marker: server lưu nguồn đã dùng theo thứ tự [n] tăng dần, nên nếu số ký hiệu
//     khác nhau trong câu trả lời bằng đúng số nguồn đã lưu thì ghép lần lượt; không bằng thì không đoán
export function buildMarkerResolver(message: Message): (n: number) => CitationSource | undefined {
  const all = message.all_sources;
  const saved = message.sources || [];
  if (all && all.length) return (n) => all[n - 1];
  if (saved.some((s) => typeof s.marker === 'number')) return (n) => saved.find((s) => s.marker === n);
  const markers = [...new Set(
    [...(message.content || '').matchAll(/\[(\d+(?:\s*,\s*\d+)*)\]/g)].flatMap((m) => m[1].split(',').map((x) => Number(x.trim()))),
  )].sort((a, b) => a - b);
  if (markers.length && markers.length === saved.length) {
    const map = new Map(markers.map((n, i) => [n, saved[i]]));
    return (n) => map.get(n);
  }
  return () => undefined;
}

// Số hiển thị của ký hiệu [n]: sau khi lọc chỉ còn các nguồn được dùng, số gốc có thể nhảy cóc (1, 3, 4, 5).
// Chỉ đánh lại số khi HIỂN THỊ (1, 2, 3, 4); số gốc vẫn dùng để tra nguồn, lưu lịch sử và gửi máy chủ.
// Đang chạy chữ thì giữ số gốc (danh sách nguồn dùng chưa chốt). Nếu câu trả lời có ký hiệu không thuộc nguồn đã lưu
// thì không đánh lại, tránh hai ký hiệu khác nhau hiện cùng một số.
const MARKER_RE = /\[(\d+(?:\s*,\s*\d+)*)\]/g;

export function buildDisplayNumber(message: Message): (n: number) => number {
  const identity = (n: number) => n;
  if (message.isStreaming) return identity;
  const markers = [...new Set((message.sources || []).map((s) => s.marker).filter((m): m is number => typeof m === 'number'))]
    .sort((a, b) => a - b);
  if (!markers.length) return identity;
  const map = new Map(markers.map((m, i) => [m, i + 1]));
  const inAnswer = [...(message.content || '').matchAll(MARKER_RE)].flatMap((m) => m[1].split(',').map((x) => Number(x.trim())));
  if (inAnswer.some((n) => !map.has(n))) return identity;
  return (n) => map.get(n) ?? n;
}

// Đổi các ký hiệu [n] trong chữ (sao chép, xuất văn bản) sang số hiển thị
export function renumberMarkers(text: string, display: (n: number) => number): string {
  return text.replace(MARKER_RE, (_, nums: string) => `[${nums.split(',').map((x) => display(Number(x.trim()))).join(', ')}]`);
}
