// Sự kiện dùng chung giữa các phần giao diện không có quan hệ cha con
// Nút ☰ ở header (điện thoại) mở ngăn lịch sử tra cứu của trang Tư vấn
export const OPEN_HISTORY_EVENT = 'lawbot:open-history';
// Một câu trả lời vừa gặp lỗi Gemini hoặc mất kết nối: nút trạng thái ở header kiểm tra lại ngay
export const STATUS_REFRESH_EVENT = 'lawbot:status-refresh';
