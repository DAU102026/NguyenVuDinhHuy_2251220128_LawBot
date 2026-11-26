// Xuất CSV cho các trang quản trị. Ô chữ bắt đầu bằng = + - @ (hoặc Tab, xuống dòng) bị Excel/LibreOffice
// hiểu là công thức; câu hỏi của người dùng ẩn danh nằm trong file nên có thể chèn công thức độc
// (CSV injection). Thêm dấu ' phía trước để ô luôn là chữ. Ô số giữ nguyên để vẫn tính toán được.
export type CsvCell = string | number | null | undefined;

const FORMULA_START = /^[=+\-@\t\r]/;

export function csvCell(value: CsvCell): string {
  if (value === null || value === undefined) return '""';
  let text = String(value);
  if (typeof value !== 'number' && FORMULA_START.test(text.trimStart())) text = `'${text}`;
  return `"${text.replace(/"/g, '""')}"`;
}

export function toCsv(rows: CsvCell[][]): string {
  return rows.map((r) => r.map(csvCell).join(',')).join('\r\n');
}

// BOM để Excel đọc đúng tiếng Việt
export function downloadCsv(rows: CsvCell[][], filename: string): void {
  const url = URL.createObjectURL(new Blob(['\ufeff', toCsv(rows)], { type: 'text/csv;charset=utf-8' }));
  const a = document.createElement('a');
  a.href = url;
  a.download = filename;
  a.click();
  URL.revokeObjectURL(url);
}
