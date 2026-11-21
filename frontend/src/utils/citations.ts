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
