// Test số trích dẫn hiển thị (PR #22). Chạy: npm test (node --test, không cần thư viện ngoài)
import { test } from 'node:test';
import assert from 'node:assert/strict';
import type { CitationSource, Message } from '../types/index.ts';
import { buildDisplayNumber, renumberMarkers } from './citations.ts';

const src = (marker?: number) => ({ marker }) as CitationSource;
const msg = (content: string, markers: (number | undefined)[], extra: Partial<Message> = {}) =>
  ({ sender: 'bot', content, sources: markers.map(src), ...extra }) as Message;

test('số gốc nhảy cóc 1, 3, 4, 5 hiện thành 1, 2, 3, 4', () => {
  const display = buildDisplayNumber(msg('Theo [1], [3] và [4, 5].', [1, 3, 4, 5]));
  assert.deepEqual([1, 3, 4, 5].map(display), [1, 2, 3, 4]);
});

test('thứ tự nguồn đã lưu không ảnh hưởng, trùng số chỉ tính một lần', () => {
  const display = buildDisplayNumber(msg('[5] [2] [2]', [5, 2, 2]));
  assert.equal(display(2), 1);
  assert.equal(display(5), 2);
});

test('đang chạy chữ thì giữ số gốc', () => {
  const display = buildDisplayNumber(msg('Theo [3]', [1, 3], { isStreaming: true }));
  assert.equal(display(3), 3);
});

test('nguồn chưa có marker (tin nhắn cũ) thì giữ số gốc', () => {
  const display = buildDisplayNumber(msg('Theo [2]', [undefined, undefined]));
  assert.equal(display(2), 2);
});

test('câu trả lời có ký hiệu không thuộc nguồn đã lưu thì không đánh lại', () => {
  // [2] không có trong nguồn: nếu đánh lại, [3] sẽ thành 2 và trùng với [2]
  const display = buildDisplayNumber(msg('Theo [1], [2] và [3]', [1, 3]));
  assert.deepEqual([1, 2, 3].map(display), [1, 2, 3]);
});

test('sao chép và xuất văn bản đổi đúng số trong chữ', () => {
  const m = msg('Điều kiện [1]; hồ sơ [3]; lệ phí [4, 5].', [1, 3, 4, 5]);
  assert.equal(renumberMarkers(m.content, buildDisplayNumber(m)), 'Điều kiện [1]; hồ sơ [2]; lệ phí [3, 4].');
});

test('không đánh lại thì chữ sao chép giữ nguyên', () => {
  const m = msg('Theo [3]', [1, 3], { isStreaming: true });
  assert.equal(renumberMarkers(m.content, buildDisplayNumber(m)), 'Theo [3]');
});
