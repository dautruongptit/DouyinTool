// Douyin Tool - ghi mỗi video vừa tải vào trang "douyin" của Google Sheet này.
// Cách cài: Tiện ích mở rộng -> Apps Script -> xoá hết chữ có sẵn, dán toàn bộ file này -> đổi SECRET bên dưới
// -> Lưu -> Triển khai -> Tùy chọn triển khai mới -> loại "Ứng dụng web", Thực thi với tư cách "Tôi",
// Ai có quyền truy cập "Bất kỳ ai" -> Triển khai -> cho phép quyền -> chép "URL ứng dụng web" (kết thúc bằng /exec).
// Bản máy tính: nút "Báo cáo Google Sheet..." ở tab 1 / 1b, dán URL + mã bí mật.
// Bản web (server): file .env có DOWNLOAD_SHEET_URL=<URL đó>, DOWNLOAD_SHEET_SECRET=<giống SECRET bên dưới>.
//
// Dòng 1 của trang phải có các cột (thứ tự tuỳ ý, cột nào thiếu thì bỏ qua cột đó):
// STT | Tải lúc | Nơi lưu | Tiêu đề | Tên Kênh | Username | Link kênh | ID video | Link video | Ngày đăng |
// Trạng thái download | Tổng view | Tải bằng web or tool
// Cột "ID video" là khoá: video đã có thì cập nhật dòng cũ (không ghi trùng).

const SECRET = 'DOI_THANH_MA_BI_MAT_CUA_BAN';   // tự đặt một chuỗi dài, khó đoán; không chia sẻ cho ai
const SHEET = 'douyin';                          // tên trang (không có thì dùng trang đầu tiên)
const KEY = 'ID video';
const TEXT_COLUMNS = ['ID video', 'Tải lúc', 'Ngày đăng'];   // giữ nguyên chữ: ID dài 19 số, Sheet không được làm tròn
const WANTED = ['STT', 'Tải lúc', 'Nơi lưu', 'Tiêu đề', 'Tên Kênh', 'Username', 'Link kênh', 'ID video', 'Link video',
                'Ngày đăng', 'Trạng thái download', 'Tổng view', 'Tải bằng web or tool'];

function doPost(e) {
  let d;
  try { d = JSON.parse(e.postData.contents); } catch (err) { return out_({ ok: false, error: 'Dữ liệu gửi lên hỏng' }); }
  if (SECRET.indexOf('DOI_THANH') === 0) return out_({ ok: false, error: 'Chưa đổi SECRET trong Apps Script' });
  if (d.secret !== SECRET) return out_({ ok: false, error: 'Sai mã bí mật' });
  const book = SpreadsheetApp.getActiveSpreadsheet();
  const sh = book.getSheetByName(SHEET) || book.getSheets()[0];
  const head = sh.getRange(1, 1, 1, Math.max(1, sh.getLastColumn())).getValues()[0].map(function (h) { return String(h).trim(); });
  const missing = WANTED.filter(function (h) { return head.indexOf(h) < 0; });
  if (d.action === 'ping') return out_({ ok: true, sheet: sh.getName(), rows: Math.max(0, sh.getLastRow() - 1), missing: missing });
  if (head.indexOf(KEY) < 0) return out_({ ok: false, error: 'Trang "' + sh.getName() + '" không có cột "' + KEY + '"' });
  const rows = d.rows || [];
  const lock = LockService.getScriptLock();
  lock.waitLock(30000);
  try {
    TEXT_COLUMNS.forEach(function (name) {          // đặt kiểu "văn bản" cho cả cột trước khi ghi
      const c = head.indexOf(name) + 1;
      if (c) sh.getRange(2, c, Math.max(1, sh.getMaxRows() - 1), 1).setNumberFormat('@');
    });
    const last = sh.getLastRow();
    const keyCol = head.indexOf(KEY) + 1;
    const seen = {};
    if (last > 1) {
      sh.getRange(2, keyCol, last - 1, 1).getDisplayValues().forEach(function (v, i) {
        const id = String(v[0]).trim();
        if (id) seen[id] = i + 2;
      });
    }
    const fresh = [];
    let updated = 0, skipped = 0;
    rows.forEach(function (r) {
      const id = String(r[KEY] || '').trim();
      if (!id) return;
      const status = String(r['Trạng thái download'] || '');
      if (seen[id]) {
        if (status.indexOf('Đã có từ trước') === 0) { skipped++; return; }   // không đè dòng đã có bằng chữ "đã có"
        head.forEach(function (h, i) {
          if (h === KEY || h === 'STT' || r[h] === undefined || r[h] === '') return;
          sh.getRange(seen[id], i + 1).setValue(r[h]);
        });
        updated++;
        return;
      }
      seen[id] = last + fresh.length + 1;
      fresh.push(head.map(function (h) {
        if (h === 'STT') return last - 1 + fresh.length + 1;
        return r[h] === undefined || r[h] === null ? '' : r[h];
      }));
    });
    if (fresh.length) sh.getRange(last + 1, 1, fresh.length, head.length).setValues(fresh);
    return out_({ ok: true, added: fresh.length, updated: updated, skipped: skipped, sheet: sh.getName(), missing: missing });
  } finally {
    lock.releaseLock();
  }
}

function out_(obj) {
  return ContentService.createTextOutput(JSON.stringify(obj)).setMimeType(ContentService.MimeType.JSON);
}
