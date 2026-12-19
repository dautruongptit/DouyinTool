"""Tool tự báo cáo các video vừa tải từ LINK (tab 1b, mỗi lần bấm tải) vào Google Sheet; tải cả kênh (tab 1) không báo cáo (trang "douyin": STT, Tải lúc, Nơi lưu, Tiêu đề, Tên Kênh, Username,
Link kênh, ID video, Link video, Ngày đăng, Trạng thái download, Tổng view, Tải bằng web or tool) qua Google Apps Script.
Không có giao diện, không cần khoá Google Cloud: dán apps_script_bao_cao_tai.gs vào Sheet, triển khai thành "Ứng dụng web",
rồi điền đường link + mã bí mật (máy tính: nút "Báo cáo Google Sheet..."; web: DOWNLOAD_SHEET_URL, DOWNLOAD_SHEET_SECRET
trong .env). Mã bí mật và đường link không bao giờ ghi ra nhật ký / thông báo lỗi. Lỗi báo cáo không làm hỏng việc tải."""
import json
import os
from datetime import datetime
from pathlib import Path


APPS_SCRIPT = Path(__file__).with_name("apps_script_bao_cao_tai.gs")
MAX_ERROR = 120
SEED_FILE = "bao_cao_sheet.json"      # trong thư mục dữ liệu của tool: {"url": ..., "secret": ...}; cài sẵn khi chưa nhập trong tool


def saved_login(data_dir):
    """Link /exec + mã bí mật cài sẵn trong thư mục dữ liệu của tool (file bao_cao_sheet.json), hoặc ("", "")."""
    try:
        d = json.loads((Path(data_dir) / SEED_FILE).read_text(encoding="utf-8-sig"))
        return str(d.get("url", "")).strip(), str(d.get("secret", "")).strip()
    except (OSError, ValueError, AttributeError):
        return "", ""


class DownloadSheet:
    def __init__(self, url, secret="", via="tool", base=None, session=None):
        """via: "tool" (bản máy tính) hoặc "web" (ghi ở cột 'Tải bằng web or tool'). base: thư mục gốc để ghi 'Nơi lưu'
        theo đường dẫn tương đối (bản web ghi tương đối với thư mục media); None = đường dẫn đầy đủ."""
        self.url, self.secret = (url or "").strip(), (secret or "").strip()
        self.via, self.base = via, Path(base) if base else None
        self._session = session

    @classmethod
    def from_env(cls, via="web", base=None):
        return cls(os.environ.get("DOWNLOAD_SHEET_URL", ""), os.environ.get("DOWNLOAD_SHEET_SECRET", ""), via, base)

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
            raise RuntimeError("Đường link báo cáo phải là link 'Ứng dụng web' của Apps Script "
                               "(https://script.google.com/macros/s/.../exec).")
        if not self.secret:
            raise RuntimeError("Chưa có mã bí mật (giống dòng SECRET trong Apps Script).")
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
        """Thử kết nối: -> (tên trang, số dòng, các cột còn thiếu)."""
        body = self._call(dict(action="ping"))
        return body.get("sheet", ""), body.get("rows", 0), list(body.get("missing") or [])

    def where(self, folder):
        """Nơi lưu: thư mục chứa video (bản web ghi tương đối với thư mục media)."""
        if not folder:
            return ""
        folder = Path(folder)
        if self.base:
            try:
                return folder.relative_to(self.base).as_posix() or "."
            except ValueError:
                pass
        return str(folder)

    def row(self, a, folder, status, when):
        """Một dòng của Sheet (khoá là tên cột). a: thông tin video lấy từ Douyin."""
        from .douyin import channel_of, video_stats            # nhập lúc dùng: douyin.py cũng nhập module này
        ch = channel_of(a) or {}
        posted = a.get("create_time")
        views = video_stats(a)[1]
        return {"Tải lúc": when.strftime("%d/%m/%Y %H:%M"), "Nơi lưu": self.where(folder),
                "Tiêu đề": " ".join((a.get("desc") or "").split()), "Tên Kênh": ch.get("name", ""),
                "Username": ch.get("username", ""), "Link kênh": ch.get("url", ""), "ID video": str(a["aweme_id"]),
                "Link video": f"https://www.douyin.com/video/{a['aweme_id']}",
                "Ngày đăng": datetime.fromtimestamp(posted).strftime("%d/%m/%Y") if posted else "",
                "Trạng thái download": status, "Tổng view": views if views is not None else "",
                "Tải bằng web or tool": self.via}

    def send(self, rows):
        """Gửi các dòng lên Sheet (khoá "ID video": đã có thì cập nhật, không ghi trùng). -> câu kết quả."""
        if not rows:
            return "không có video nào để báo cáo"
        body = self._call(dict(action="rows", rows=rows))
        text = f"ghi mới {body.get('added', 0)}, cập nhật {body.get('updated', 0)}"
        if body.get("skipped"):
            text += f", đã có sẵn {body['skipped']}"
        lack = body.get("missing") or []
        return text + (f" (Sheet thiếu cột: {', '.join(lack)})" if lack else "")


def status_ok(mute=False, music=""):
    """Trạng thái video tải được: bỏ tiếng gốc thì ghi "không âm thanh", có ghép nhạc thì ghi tên bài."""
    if mute and music:
        return f"Đã tải (thay nhạc: {music})"
    return "Đã tải" + (" (không âm thanh)" if mute else "")


def status_failed(error):
    return "Lỗi: " + " ".join(str(error or "không rõ").split())[:MAX_ERROR]


def deliver(sheet, entries, when, log):
    """Báo cáo các video vừa xử lý. entries: [(thông tin video, thư mục, trạng thái)]. Chưa cài thì bỏ qua; lỗi thì chỉ
    ghi nhật ký, không bao giờ làm hỏng việc tải."""
    if not sheet or not sheet.configured or not entries:
        return None
    try:
        text = sheet.send([sheet.row(a, folder, status, when) for a, folder, status in entries])
    except Exception as e:
        note = f"LỖI báo cáo Google Sheet (video vẫn tải xong): {e}"
    else:
        note = f"Đã báo cáo {len(entries)} video vào Google Sheet: {text}."
    log(note)
    return note
