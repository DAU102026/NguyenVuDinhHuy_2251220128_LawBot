// Phạm vi tra cứu theo lĩnh vực (khớp RETRIEVAL_SCOPES ở backend core/retriever.py).
// '' = toàn bộ 29 văn bản và 50 thủ tục.
export type Scope = '' | 'Hộ tịch' | 'Đất đai' | 'Lao động';

export interface ScopeOption {
  value: Scope;
  label: string;
  // Dòng mô tả ngắn trong menu
  hint: string;
  // Ví dụ chủ đề để người dùng biết câu hỏi của mình thuộc lĩnh vực nào
  examples: string;
}

export const SCOPE_OPTIONS: ScopeOption[] = [
  { value: '', label: 'Toàn bộ', hint: 'Tìm trong cả 3 lĩnh vực (khuyến nghị khi chưa chắc)', examples: '29 văn bản pháp luật và 50 thủ tục' },
  { value: 'Hộ tịch', label: 'Hộ tịch', hint: 'Giấy tờ nhân thân, gia đình, nơi cư trú', examples: 'khai sinh, khai tử, kết hôn, xác nhận tình trạng hôn nhân, thường trú, tạm trú' },
  { value: 'Đất đai', label: 'Đất đai', hint: 'Quyền sử dụng đất, Giấy chứng nhận nhà ở', examples: 'sổ đỏ, sang tên, chuyển nhượng, thu hồi đất, tiền sử dụng đất' },
  { value: 'Lao động', label: 'Lao động – BHXH', hint: 'Việc làm, tiền lương, bảo hiểm xã hội', examples: 'hợp đồng lao động, nghỉ việc, chốt sổ BHXH, trợ cấp thất nghiệp, lương tối thiểu' },
];

export const scopeLabel = (s: string | undefined | null) => SCOPE_OPTIONS.find((o) => o.value === (s || ''))?.label || 'Toàn bộ';

// Nhớ phạm vi theo từng phiên chat trong LocalStorage; khóa NEW_CHAT_KEY là cuộc trò chuyện mới chưa có phiên
const SCOPES_STORAGE_KEY = 'lawbot_scopes';
export const NEW_CHAT_KEY = '__new';

export function loadScopes(): Record<string, Scope> {
  try {
    const parsed = JSON.parse(localStorage.getItem(SCOPES_STORAGE_KEY) || '{}');
    return parsed && typeof parsed === 'object' ? parsed : {};
  } catch {
    return {};
  }
}

export function saveScopes(map: Record<string, Scope>) {
  try {
    localStorage.setItem(SCOPES_STORAGE_KEY, JSON.stringify(map));
  } catch {
    // Trình duyệt chặn LocalStorage: vẫn chạy, chỉ không nhớ phạm vi sau khi tải lại
  }
}

// Gợi ý "Mới: chọn lĩnh vực" chỉ hiện một lần cho mỗi trình duyệt
const SCOPE_TIP_KEY = 'lawbot_scope_tip_seen';
export const scopeTipSeen = () => {
  try {
    return localStorage.getItem(SCOPE_TIP_KEY) === '1';
  } catch {
    return true;
  }
};
export const markScopeTipSeen = () => {
  try {
    localStorage.setItem(SCOPE_TIP_KEY, '1');
  } catch {
    // bỏ qua
  }
};
