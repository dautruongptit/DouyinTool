"""Ghi kết quả đăng TikTok vào Google Sheet lịch đăng (cột "Trạng thái", "Ghi chú") qua Google Apps Script.
Không có giao diện. Không cần khoá Google Cloud: người dùng dán APPS_SCRIPT vào Sheet (Tiện ích mở rộng -> Apps Script),
triển khai thành "Ứng dụng web", rồi ghi đường link + mã bí mật vào .env của server:
TIKTOK_SHEET_URL=https://script.google.com/macros/s/.../exec, TIKTOK_SHEET_SECRET=<mã tự đặt, giống trong script>.
Mã bí mật không bao giờ ghi ra nhật ký / thông báo lỗi."""
import json
import os
from pathlib import Path

APPS_SCRIPT = Path(__file__).with_name("apps_script_lich_tiktok.gs")


class SheetReport:
    def __init__(self, url, secret="", session=None):
        self.url, self.secret = (url or "").strip(), (secret or "").strip()
        self._session = session

    @classmethod
    def from_env(cls):
        return cls(os.environ.get("TIKTOK_SHEET_URL", ""), os.environ.get("TIKTOK_SHEET_SECRET", ""))

    @property
    def configured(self):
        return bool(self.url and self.secret)

    def state(self):
        """Cho giao diện: "on" | "no_secret" | "off"."""
        return "on" if self.configured else ("no_secret" if self.url else "off")

    @property
    def session(self):
        if self._session is None:
            import requests
            self._session = requests.Session()
        return self._session

    def _hide(self, text):
        text = str(text)
        for secret in (self.secret, self.url):
            if secret:
                text = text.replace(secret, "<ẩn>")
        return text

    def _call(self, data):
        if not self.url.startswith("https://script.google.com/"):
            raise RuntimeError("TIKTOK_SHEET_URL phải là link 'Ứng dụng web' của Apps Script "
                               "(https://script.google.com/macros/s/.../exec).")
        if not self.secret:
            raise RuntimeError("Chưa có TIKTOK_SHEET_SECRET trong .env (mã bí mật, giống dòng SECRET trong script).")
        try:
            # Apps Script chạy doPost rồi chuyển hướng (302) sang trang kết quả: requests tự đi theo
            r = self.session.post(self.url, data=json.dumps(dict(data, secret=self.secret)),
                                  headers={"Content-Type": "application/json"}, timeout=60)
        except Exception as e:
            raise RuntimeError(f"Không gửi được tới Google Sheet: {self._hide(e)[:200]}")
        try:
            body = r.json()
            if not isinstance(body, dict):
                raise ValueError
        except ValueError:
            hint = (" Kiểm tra khi triển khai đã chọn 'Ai có quyền truy cập: Bất kỳ ai' và dùng link kết thúc bằng /exec."
                    if r.status_code in (200, 401, 403, 404) else "")
            raise RuntimeError(f"Google Sheet trả lời lạ (HTTP {r.status_code}).{hint}")
        if not body.get("ok"):
            raise RuntimeError(f"Google Sheet báo lỗi: {self._hide(body.get('error', '?'))[:200]}")
        return body

    def ping(self):
        """Thử kết nối: -> (tên trang, số dòng)."""
        body = self._call(dict(action="ping"))
        return body.get("sheet", ""), body.get("rows", 0)

    def rows(self):
        """Toàn bộ trang lịch (chữ như hiện trên Sheet), dòng đầu là tên cột."""
        rows = self._call(dict(action="list")).get("rows")
        if not isinstance(rows, list) or not rows:
            raise RuntimeError("Google Sheet không trả về lịch. Cập nhật Apps Script bản mới (có phần 'list') rồi "
                               "triển khai lại: Quản lý các bản triển khai -> Sửa -> Phiên bản mới.")
        return rows

    def check(self, item):
        """Ô "Tự động đăng" của dòng này trên Sheet: True / False, None nếu Sheet không có cột đó."""
        auto = self._call(dict(action="check", folder=item.get("folder", ""), line=item.get("line", 0))).get("auto")
        return None if auto is None else bool(auto)

    def report(self, item, status, note):
        """Ghi trạng thái của một dòng lịch: tìm theo cột "Thư mục video", không thấy thì theo số dòng. -> số dòng đã ghi."""
        return self._call(dict(action="report", folder=item.get("folder", ""), line=item.get("line", 0),
                               status=status, note=note)).get("row")


def reporter(sheet, log=print):
    """Hàm ghi Sheet không bao giờ làm hỏng việc chính: chưa cài thì bỏ qua, lỗi thì chỉ ghi nhật ký."""
    def write(item, status, note):
        if not sheet or not sheet.configured:
            return None
        try:
            return sheet.report(item, status, note)
        except Exception as e:
            log(f"Không ghi được vào Google Sheet: {e}")
            return None
    return write
