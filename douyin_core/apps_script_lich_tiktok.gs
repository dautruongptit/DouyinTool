// Douyin Tool - ghi kết quả đăng TikTok vào Google Sheet này.
// Cách cài: Tiện ích mở rộng -> Apps Script -> xoá hết chữ có sẵn, dán toàn bộ file này -> đổi SECRET bên dưới
// -> Lưu -> Triển khai -> Tùy chọn triển khai mới -> loại "Ứng dụng web", Thực thi với tư cách "Tôi",
// Ai có quyền truy cập "Bất kỳ ai" -> Triển khai -> cho phép quyền -> chép "URL ứng dụng web" (kết thúc bằng /exec).
// Trên server, file .env: TIKTOK_SHEET_URL=<URL đó>, TIKTOK_SHEET_SECRET=<giống SECRET bên dưới>.

const SECRET = 'DOI_THANH_MA_BI_MAT_CUA_BAN';   // tự đặt một chuỗi dài, khó đoán; không chia sẻ cho ai
const SHEET = 'Lịch đăng';                       // tên trang chứa lịch (không có thì dùng trang đầu tiên)

function doPost(e) {
  let d;
  try { d = JSON.parse(e.postData.contents); } catch (err) { return out_({ ok: false, error: 'Dữ liệu gửi lên hỏng' }); }
  if (SECRET.indexOf('DOI_THANH') === 0) return out_({ ok: false, error: 'Chưa đổi SECRET trong Apps Script' });
  if (d.secret !== SECRET) return out_({ ok: false, error: 'Sai mã bí mật (TIKTOK_SHEET_SECRET)' });
  const book = SpreadsheetApp.getActiveSpreadsheet();
  const sh = book.getSheetByName(SHEET) || book.getSheets()[0];
  const last = sh.getLastRow();
  const head = sh.getRange(1, 1, 1, sh.getLastColumn()).getValues()[0].map(function (h) { return String(h).trim(); });
  const col = function (name) { return head.indexOf(name) + 1; };
  if (d.action === 'ping') return out_({ ok: true, sheet: sh.getName(), rows: Math.max(0, last - 1) });
  if (d.action === 'list') return out_({ ok: true, sheet: sh.getName(), rows: sh.getDataRange().getDisplayValues() });
  const row = findRow_(sh, col, last, d);
  if (!row) return out_({ ok: false, error: 'Không tìm thấy dòng của video ' + d.folder });
  if (d.action === 'check') {                       // ngay trước giờ đăng: còn tích "Tự động đăng" không
    const ca = col('Tự động đăng');
    if (!ca) return out_({ ok: true, row: row, auto: null });
    const v = sh.getRange(row, ca).getValue();
    if (typeof v === 'boolean') return out_({ ok: true, row: row, auto: v });
    const t = String(v).trim().toLowerCase();
    const off = ['false', '0', 'không', 'khong', 'no', 'n', 'bỏ', 'bo', 'tắt', 'tat', 'off', 'sai'];
    return out_({ ok: true, row: row, auto: off.indexOf(t) < 0 });
  }
  if (!col('Trạng thái')) return out_({ ok: false, error: 'Trang "' + sh.getName() + '" không có cột "Trạng thái"' });
  const lock = LockService.getScriptLock();
  lock.waitLock(20000);
  try {
    sh.getRange(row, col('Trạng thái')).setValue(d.status || '');
    if (col('Ghi chú')) sh.getRange(row, col('Ghi chú')).setValue(d.note || '');
    return out_({ ok: true, row: row });
  } finally {
    lock.releaseLock();
  }
}

function findRow_(sh, col, last, d) {             // tìm dòng theo cột "Thư mục video", không thấy thì theo số dòng
  const cf = col('Thư mục video');
  if (cf && d.folder && last > 1) {
    const vals = sh.getRange(2, cf, last - 1, 1).getValues();
    for (let i = 0; i < vals.length; i++) {
      if (String(vals[i][0]).trim() === String(d.folder).trim()) return i + 2;
    }
  }
  return (d.line >= 2 && d.line <= last) ? d.line : 0;
}

function out_(obj) {
  return ContentService.createTextOutput(JSON.stringify(obj)).setMimeType(ContentService.MimeType.JSON);
}
