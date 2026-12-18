// Chạy file apps_script_bao_cao_tai.gs với Google Sheet giả (không cần Google): in ra JSON các bước để Python kiểm tra.
const fs = require("fs"), vm = require("vm");
const code = fs.readFileSync(process.argv[2], "utf8").replace("DOI_THANH_MA_BI_MAT_CUA_BAN", "ma-bi-mat");

function makeSheet(headers) {
  const grid = [headers.slice()];            // grid[0] = dòng 1
  const formats = {};
  const sh = {
    getName: () => "douyin",
    getLastRow: () => grid.length,
    getLastColumn: () => headers.length,
    getMaxRows: () => 1000,
    getRange(r, c, nr = 1, nc = 1) {
      return {
        getValues: () => Array.from({ length: nr }, (_, i) => Array.from({ length: nc }, (_, j) => (grid[r - 1 + i] || [])[c - 1 + j] ?? "")),
        getDisplayValues() { return this.getValues().map((row) => row.map(String)); },
        setValues: (vals) => vals.forEach((row, i) => { grid[r - 1 + i] = grid[r - 1 + i] || []; row.forEach((v, j) => { grid[r - 1 + i][c - 1 + j] = String(v); }); }),
        setValue: (v) => { grid[r - 1] = grid[r - 1] || []; grid[r - 1][c - 1] = String(v); },
        setNumberFormat: (f) => { formats[c] = f; },
      };
    },
  };
  return { sh, grid, formats };
}
function run(headers, payloads) {
  const { sh, grid, formats } = makeSheet(headers);
  const ctx = {
    SpreadsheetApp: { getActiveSpreadsheet: () => ({ getSheetByName: () => sh, getSheets: () => [sh] }) },
    LockService: { getScriptLock: () => ({ waitLock() {}, releaseLock() {} }) },
    ContentService: { createTextOutput: (t) => ({ text: t, setMimeType() { return this; } }), MimeType: { JSON: "json" } },
    console,
  };
  vm.createContext(ctx); vm.runInContext(code, ctx);
  const replies = payloads.map((p) => JSON.parse(ctx.doPost({ postData: { contents: typeof p === "string" ? p : JSON.stringify(p) } }).text));
  return { replies, grid, formats };
}
const HEAD = ["STT", "Tải lúc", "Nơi lưu", "Tiêu đề", "Tên Kênh", "Username", "Link kênh", "ID video", "Link video", "Ngày đăng", "Trạng thái download", "Tổng view", "Tải bằng web or tool"];
const row = (id, status, extra = {}) => Object.assign({ "ID video": id, "Tiêu đề": "video " + id, "Trạng thái download": status, "Tải lúc": "17/12/2026 21:05", "Tải bằng web or tool": "tool" }, extra);
const S = "ma-bi-mat";
const out = {};
out.ghi_moi = run(HEAD, [{ secret: S, action: "rows", rows: [row("7712370108517158154", "Đã tải"), row("7712370108517158155", "Lỗi: mất mạng")] }]);
out.tai_lai = run(HEAD, [
  { secret: S, action: "rows", rows: [row("7712370108517158154", "Lỗi: mất mạng")] },
  { secret: S, action: "rows", rows: [row("7712370108517158154", "Đã tải", { "Nơi lưu": "E:/v" })] },          // lỗi rồi tải được: cập nhật dòng cũ
  { secret: S, action: "rows", rows: [row("7712370108517158154", "Đã có từ trước"), row("7712370108517158999", "Đã có từ trước")] },
]);
out.sai_ma = run(HEAD, [{ secret: "sai", action: "rows", rows: [row("1", "Đã tải")] }, "khong phai json"]);
out.thieu_cot_khoa = run(HEAD.filter((h) => h !== "ID video"), [{ secret: S, action: "rows", rows: [row("1", "Đã tải")] }]);
out.ping = run(HEAD.filter((h) => h !== "Tổng view"), [{ secret: S, action: "ping" }]);
out.cot_khac_thu_tu = run(["Trạng thái download", "ID video", "STT"], [{ secret: S, action: "rows", rows: [row("42", "Đã tải")] }]);
console.log(JSON.stringify(out));
