// Plugin rehype cho react-markdown: chèn con trỏ nhấp nháy ngay sau chữ cuối cùng của câu trả lời đang chạy.
// Con trỏ đặt bên ngoài khối Markdown sẽ rơi xuống dòng riêng và đứng yên (khối là <p>/<ul>), nên plugin
// đi xuống phần tử cuối cùng sâu nhất (đoạn văn, mục danh sách, chữ đậm...) rồi chèn con trỏ vào cuối phần tử đó.
type HastNode = { type: string; tagName?: string; value?: string; properties?: Record<string, unknown>; children?: HastNode[] };

// Thẻ không được chứa phần tử con: chèn vào thì React báo lỗi và làm trắng trang (vd. "---" thành <hr>)
const VOID_TAGS = new Set(['hr', 'br', 'img', 'input', 'wbr', 'area', 'col', 'embed', 'source', 'track']);
// Thẻ khung chỉ chứa thẻ con nhất định (bảng, danh sách rỗng): chèn <span> vào thẳng đây là HTML sai
const STRUCTURAL_TAGS = new Set(['table', 'thead', 'tbody', 'tfoot', 'tr', 'ul', 'ol']);

export const rehypeTypingCursor = () => (tree: HastNode) => {
  let node = tree;
  for (;;) {
    const last = [...(node.children ?? [])].reverse().find((c) => c.type === 'element' || (c.type === 'text' && c.value?.trim()));
    if (!last || last.type !== 'element' || VOID_TAGS.has(last.tagName ?? '')) break;
    node = last;
  }
  if (STRUCTURAL_TAGS.has(node.tagName ?? '')) return;
  node.children = [...(node.children ?? []), { type: 'element', tagName: 'span', properties: { className: ['cursor-blink'] }, children: [] }];
};
