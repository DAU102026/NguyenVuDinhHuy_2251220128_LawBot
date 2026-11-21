import React, { useLayoutEffect, useRef, useState } from 'react';
import { parseDocGroups } from '../../utils/procedures';

// Sửa "Thành phần hồ sơ" theo nhóm thay vì gõ cú pháp tay.
// Văn bản được tách bằng đúng parseDocGroups của trang công dân và chỉ ghép lại (serialize) khi người dùng sửa,
// nên dữ liệu gốc từ Cổng DVC giữ nguyên nếu không đụng tới.
interface Item { text: string; qty: string }
interface Group { title: string; isNote: boolean; items: Item[] }

const toGroups = (text: string): Group[] =>
  parseDocGroups(text).map((g) => ({ title: g.title, isNote: g.isNote, items: g.items.map((i) => ({ text: i.text, qty: i.qty || '' })) }));

// Ghép lại đúng định dạng parseDocGroups đọc được: "* Tên nhóm:" rồi mỗi giấy tờ "- nội dung (số lượng)"
const groupsToText = (groups: Group[]) =>
  groups
    .filter((g) => g.title.trim() || g.items.some((i) => i.text.trim()))
    .map((g) =>
      [
        `* ${g.title.trim() || (g.isNote ? 'Lưu ý' : 'Giấy tờ phải nộp')}:`,
        ...g.items
          .filter((i) => i.text.trim())
          // Bỏ dấu ":" cuối để giấy tờ không bị đọc nhầm thành tiêu đề nhóm
          .map((i) => `${g.isNote ? '+' : '-'} ${i.text.trim().replace(/\s*:\s*$/, '')}${i.qty.trim() ? ` (${i.qty.trim()})` : ''}`),
      ].join('\n'),
    )
    .join('\n');

const GROUP_COLORS = ['bg-law-blue', 'bg-[#325f9c]', 'bg-[#773e00]', 'bg-law-navy'];

export const DocsGroupEditor: React.FC<{ value: string; onChange: (text: string) => void; expanded: boolean }> = ({ value, onChange, expanded }) => {
  const [mode, setMode] = useState<'groups' | 'raw'>('groups');
  const [groups, setGroups] = useState<Group[]>(() => toGroups(value));
  // Giá trị bên ngoài đổi (tải thủ tục khác, Hủy thay đổi, sửa ở chế độ văn bản gốc): tách lại nhóm
  const [lastValue, setLastValue] = useState(value);
  if (value !== lastValue) {
    setLastValue(value);
    if (value !== groupsToText(groups)) setGroups(toGroups(value));
  }

  const update = (next: Group[]) => {
    setGroups(next);
    const text = groupsToText(next);
    setLastValue(text);
    onChange(text);
  };
  const setGroup = (gi: number, patch: Partial<Group>) => update(groups.map((g, i) => (i === gi ? { ...g, ...patch } : g)));
  const setItem = (gi: number, ii: number, patch: Partial<Item>) =>
    setGroup(gi, { items: groups[gi].items.map((it, j) => (j === ii ? { ...it, ...patch } : it)) });
  const moveGroup = (gi: number, d: -1 | 1) => {
    const next = [...groups];
    const j = gi + d;
    if (j < 0 || j >= next.length) return;
    [next[gi], next[j]] = [next[j], next[gi]];
    update(next);
  };

  let letter = 0;
  const tab = (m: 'groups' | 'raw', label: string) => (
    <button
      type="button"
      onClick={() => setMode(m)}
      aria-pressed={mode === m}
      className={`rounded-sm px-2.5 py-1 text-[10px] font-semibold tracking-[0.4px] ${mode === m ? 'bg-white text-law-navy shadow-law-pill' : 'text-law-muted hover:text-law-ink'}`}
    >
      {label}
    </button>
  );

  return (
    <section className="flex flex-col gap-3">
      <div className="flex flex-wrap items-center justify-between gap-2">
        <h3 className="text-base font-semibold text-law-ink">Thành phần hồ sơ</h3>
        <span className="flex rounded bg-law-chip p-0.5" role="group" aria-label="Cách sửa thành phần hồ sơ">
          {tab('groups', 'Theo nhóm')}
          {tab('raw', 'Văn bản gốc')}
        </span>
      </div>

      {mode === 'raw' ? (
        <>
          <p className="text-[11px] leading-4 text-law-subtle">Sửa trực tiếp văn bản. Dòng bắt đầu bằng dấu * là tên nhóm, dòng bắt đầu bằng dấu - là một giấy tờ.</p>
          <AutoArea grow={expanded} value={value} onChange={(e) => onChange(e.target.value)} rows={10} className="w-full rounded-sm bg-law-surface px-3 py-2 font-mono text-[11px] leading-[17px] text-law-ink focus:outline-none focus:ring-1 focus:ring-law-blue/50" />
        </>
      ) : (
        <div className="flex flex-col gap-3">
          {!groups.length && <p className="text-xs text-law-subtle">Chưa có giấy tờ nào.</p>}
          {groups.map((g, gi) => {
            const badge = g.isNote ? '!' : String.fromCharCode(65 + letter++);
            return (
              <div key={gi} className={`flex flex-col gap-2 rounded-lg p-3 ring-1 ${g.isNote ? 'bg-law-amber-bg/60 ring-law-amber-border/30' : 'bg-law-surface ring-law-border/40'}`}>
                <div className="flex items-start gap-2">
                  <span className={`mt-1 flex size-6 shrink-0 items-center justify-center rounded-sm text-xs font-semibold text-white ${g.isNote ? 'bg-law-amber' : GROUP_COLORS[(badge.charCodeAt(0) - 65) % GROUP_COLORS.length]}`}>{badge}</span>
                  <AutoArea
                    grow
                    rows={1}
                    value={g.title}
                    onChange={(e) => setGroup(gi, { title: e.target.value.replace(/\n/g, ' ') })}
                    placeholder={g.isNote ? 'Lưu ý' : 'Tên nhóm, vd. Giấy tờ phải nộp'}
                    aria-label={`Tên nhóm ${badge}`}
                    className="min-w-0 flex-1 rounded-sm bg-white px-2 py-1 text-[13px] font-semibold leading-5 text-law-ink focus:outline-none focus:ring-1 focus:ring-law-blue/50"
                  />
                  <span className="flex shrink-0 items-center text-[11px] text-law-muted">
                    <button type="button" onClick={() => moveGroup(gi, -1)} disabled={gi === 0} className="rounded px-1.5 py-1 hover:bg-white disabled:opacity-30" aria-label="Đưa nhóm lên">↑</button>
                    <button type="button" onClick={() => moveGroup(gi, 1)} disabled={gi === groups.length - 1} className="rounded px-1.5 py-1 hover:bg-white disabled:opacity-30" aria-label="Đưa nhóm xuống">↓</button>
                    <button type="button" onClick={() => update(groups.filter((_, i) => i !== gi))} className="rounded px-1.5 py-1 font-semibold text-red-700 hover:bg-red-50">Xóa nhóm</button>
                  </span>
                </div>
                <ul className="flex flex-col gap-1.5 pl-8">
                  {g.items.map((it, ii) => (
                    <li key={ii} className="flex items-start gap-2">
                      <span className="mt-2.5 size-1.5 shrink-0 rounded-full bg-law-subtle" aria-hidden="true" />
                      <AutoArea
                        grow
                        rows={1}
                        value={it.text}
                        onChange={(e) => setItem(gi, ii, { text: e.target.value.replace(/\n/g, ' ') })}
                        placeholder="Tên giấy tờ hoặc nội dung lưu ý"
                        aria-label={`Giấy tờ ${ii + 1} của nhóm ${badge}`}
                        className="min-w-0 flex-1 rounded-sm bg-white px-2 py-1 text-xs leading-[18px] text-law-ink focus:outline-none focus:ring-1 focus:ring-law-blue/50"
                      />
                      {!g.isNote && (
                        <input
                          value={it.qty}
                          onChange={(e) => setItem(gi, ii, { qty: e.target.value })}
                          placeholder="Số lượng"
                          aria-label={`Số lượng giấy tờ ${ii + 1}`}
                          className="w-28 shrink-0 rounded-sm bg-white px-2 py-1 text-[11px] text-law-muted focus:outline-none focus:ring-1 focus:ring-law-blue/50"
                        />
                      )}
                      <button
                        type="button"
                        onClick={() => setGroup(gi, { items: g.items.filter((_, j) => j !== ii) })}
                        className="shrink-0 rounded px-1.5 py-1 text-sm leading-none text-law-subtle hover:bg-red-50 hover:text-red-700"
                        aria-label={`Xóa giấy tờ ${ii + 1}`}
                        title="Xóa dòng này"
                      >
                        ×
                      </button>
                    </li>
                  ))}
                </ul>
                <button
                  type="button"
                  onClick={() => setGroup(gi, { items: [...g.items, { text: '', qty: g.isNote ? '' : '1 bản chính' }] })}
                  className="ml-8 w-fit rounded-sm px-2 py-0.5 text-[10px] font-semibold tracking-[0.4px] text-law-navy hover:bg-white"
                >
                  + {g.isNote ? 'Thêm lưu ý' : 'Thêm giấy tờ'}
                </button>
              </div>
            );
          })}
          <span className="flex gap-2">
            <button type="button" onClick={() => update([...groups, { title: '', isNote: false, items: [{ text: '', qty: '1 bản chính' }] }])} className="rounded-sm bg-law-chip px-2.5 py-1 text-[10px] font-semibold tracking-[0.4px] text-law-navy hover:bg-law-hover">
              + Thêm nhóm giấy tờ
            </button>
            {!groups.some((g) => g.isNote) && (
              <button type="button" onClick={() => update([...groups, { title: 'Lưu ý', isNote: true, items: [{ text: '', qty: '' }] }])} className="rounded-sm px-2.5 py-1 text-[10px] font-semibold tracking-[0.4px] text-law-amber hover:bg-law-amber-bg">
                + Thêm mục lưu ý
              </button>
            )}
          </span>
        </div>
      )}
    </section>
  );
};

// Ô văn bản tự giãn theo nội dung (grow) hoặc số dòng cố định
const AutoArea: React.FC<React.TextareaHTMLAttributes<HTMLTextAreaElement> & { grow: boolean }> = ({ grow, className = '', ...rest }) => {
  const ref = useRef<HTMLTextAreaElement>(null);
  useLayoutEffect(() => {
    const el = ref.current;
    if (!el) return;
    if (!grow) {
      el.style.height = '';
      return;
    }
    el.style.height = 'auto';
    el.style.height = `${el.scrollHeight + 2}px`;
  }, [grow, rest.value]);
  return <textarea ref={ref} {...rest} className={`${className} ${grow ? 'resize-none overflow-hidden' : 'resize-y'}`} />;
};
