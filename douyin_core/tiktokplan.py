"""Lịch đăng TikTok từ file Excel: mỗi dòng một video (thời gian đăng, tiêu đề, hashtag, thư mục video, ai được xem).
Tạo file mẫu, đọc và kiểm tra từng dòng, cho biết dòng nào tới giờ đăng, ghi trạng thái ra lại file Excel.
Không có giao diện, không tự đăng: việc đăng do tiktokpost.Studio làm (bản web gọi theo lịch)."""
import json
import os
import re
import time
from datetime import datetime, timedelta, timezone
from pathlib import Path

from .report import read_xlsx, write_xlsx

COLUMNS = ["STT", "Thời gian đăng", "Tiêu đề", "Hashtag", "Thư mục video", "Ai được xem", "Trạng thái", "Ghi chú"]
WIDTHS = [6, 20, 50, 40, 60, 16, 16, 50]
TZ = timezone(timedelta(hours=float(os.environ.get("TIKTOK_TZ_OFFSET", "7"))))   # giờ Việt Nam, không đổi theo mùa
PRIVACY = {"": "", "mặc định": "", "theo mặc định": "",
           "công khai": "PUBLIC_TO_EVERYONE", "mọi người": "PUBLIC_TO_EVERYONE", "everyone": "PUBLIC_TO_EVERYONE",
           "bạn bè": "MUTUAL_FOLLOW_FRIENDS", "friends": "MUTUAL_FOLLOW_FRIENDS",
           "chỉ mình tôi": "SELF_ONLY", "riêng tư": "SELF_ONLY", "only you": "SELF_ONLY"}
PRIVACY_NAME = {"": "Theo mặc định", "PUBLIC_TO_EVERYONE": "Công khai", "MUTUAL_FOLLOW_FRIENDS": "Bạn bè",
                "SELF_ONLY": "Chỉ mình tôi"}
OUTPUT_ORDER = ("_vi_thuyetminh", "_vi", "_thuyetminh")    # thư mục của một video: ưu tiên bản đã xuất
VIDEO_EXT = (".mp4", ".mov", ".webm")
MAX_CAPTION = 2200
LATE = timedelta(minutes=60)          # tool tắt / bận quá giờ này thì không tự đăng nữa (tránh đăng dồn)
PAST_OK = timedelta(minutes=10)       # giờ đăng trong file đã qua không quá chừng này: vẫn nhận
CLOSE = timedelta(minutes=5)          # hai video cách nhau ít hơn: cảnh báo

WAIT, DONE, FAIL, ERROR, MISSED, POSTING = "Chờ đăng", "Đã đăng", "Lỗi khi đăng", "Lỗi trong file", "Lỡ giờ", "Đang đăng"


def now():
    return datetime.now(TZ)


def parse_time(value):
    """Ô thời gian -> datetime có múi giờ, hoặc None. Nhận ô ngày giờ của Excel (số), "2026-12-07 20:00",
    "07/12/2026 20:00", "20:00 07/12/2026"."""
    if value is None or value == "":
        return None
    if isinstance(value, (int, float)) and not isinstance(value, bool):
        if not 30000 < value < 80000:                       # khoảng năm 1982-2119: số khác là nhập nhầm
            return None
        exact = datetime(1899, 12, 30) + timedelta(days=float(value))        # số lẻ của Excel: 20:00 có thể ra 19:59:59.99
        return (exact + timedelta(seconds=30)).replace(second=0, microsecond=0, tzinfo=TZ)
    text = " ".join(str(value).replace("h", ":").split())
    for fmt in ("%Y-%m-%d %H:%M", "%Y-%m-%d %H:%M:%S", "%d/%m/%Y %H:%M", "%d/%m/%Y %H:%M:%S", "%H:%M %d/%m/%Y",
                "%d-%m-%Y %H:%M", "%Y/%m/%d %H:%M"):
        try:
            return datetime.strptime(text, fmt).replace(tzinfo=TZ)
        except ValueError:
            continue
    return None


def show_time(when):
    return when.strftime("%H:%M %d/%m/%Y") if when else ""


def hashtags(text):
    """"vui nhộn, #hoathinh love" -> ["#vuinhộn", "#hoathinh", "#love"]: thêm # nếu thiếu, bỏ trùng."""
    found = []
    for raw in re.split(r"[\s,;]+", str(text or "")):
        tag = raw.strip().lstrip("#").strip("#")
        if tag and f"#{tag}".lower() not in (t.lower() for t in found):
            found.append(f"#{tag}")
    return found


def caption(title, tags):
    """Chú thích đăng: tiêu đề, cách một dấu cách rồi các hashtag chưa có trong tiêu đề."""
    title = " ".join(str(title or "").split())
    extra = [t for t in hashtags(tags) if t.lower() not in title.lower().split()]
    return " ".join(p for p in [title, " ".join(extra)] if p).strip()


def utf16_len(text):
    return len(text.encode("utf-16-le")) // 2


def pick_video(path):
    """Ô "Thư mục video" -> (file video, lỗi). Là file thì lấy luôn; là thư mục thì lấy bản đã xuất
    (_vi_thuyetminh > _vi > _thuyetminh), không có thì video duy nhất trong thư mục."""
    path = Path(path)
    if path.is_file():
        return (path, "") if path.suffix.lower() in VIDEO_EXT else (None, "Không phải file video (.mp4 .mov .webm).")
    if not path.is_dir():
        return None, "Không thấy thư mục / file video này."
    videos = sorted(f for f in path.iterdir() if f.is_file() and f.suffix.lower() in VIDEO_EXT and ".part" not in f.name)
    for tail in OUTPUT_ORDER:
        hits = [f for f in videos if f.stem.endswith(tail)]
        if len(hits) == 1:
            return hits[0], ""
        if hits:
            return None, f"Thư mục có {len(hits)} video '{tail}': ghi rõ tên file video."
    if len(videos) == 1:
        return videos[0], ""
    if not videos:
        return None, "Thư mục không có video."
    return None, f"Thư mục có {len(videos)} video: ghi rõ tên file video cần đăng."


def video_key(video):
    """Nhận ra một video đã đăng: đường dẫn + dung lượng (xuất lại ra file khác dung lượng thì coi là video mới)."""
    video = Path(video)
    return f"{video.resolve()}|{video.stat().st_size}"


def make_template(path):
    """File mẫu: trang "Lịch đăng" (2 dòng ví dụ) và trang "Hướng dẫn"."""
    start = (now() + timedelta(days=1)).replace(hour=19, minute=0, second=0, microsecond=0)
    rows = [COLUMNS,
            [1, start.strftime("%Y-%m-%d %H:%M"), "Bé học đếm số cùng các bạn thú", "#hoathinh #nimokids #behoc",
             "video_le/Ten_kenh/20260101_7123456789012345678_Be hoc dem", "Chỉ mình tôi", "", ""],
            [2, (start + timedelta(hours=3)).strftime("%Y-%m-%d %H:%M"), "Chú mèo đi lạc", "hoathinh, love",
             "video_le/Ten_kenh/meo_di_lac_vi_thuyetminh.mp4", "Công khai", "", ""]]
    guide = [["Cột", "Cách điền"],
             ["Thời gian đăng", "Giờ Việt Nam. Viết 2026-12-07 20:00 (năm-tháng-ngày giờ:phút) hoặc 07/12/2026 20:00, "
                                "hoặc ô ngày giờ của Excel. Giờ đã qua quá 10 phút thì bị báo lỗi."],
             ["Tiêu đề", "Chữ hiện dưới video. Tiêu đề + hashtag tối đa 2200 ký tự."],
             ["Hashtag", "Cách nhau bằng dấu cách hoặc dấu phẩy; thiếu dấu # thì tool tự thêm."],
             ["Thư mục video", "Đường dẫn trong thư mục media của server (như hiện ở tab Video Douyin), ví dụ "
                               "video_le/Ten_kenh/<thư mục của video>. Là thư mục thì tool lấy bản đã xuất "
                               "(_vi_thuyetminh, rồi _vi, rồi _thuyetminh), không có thì video duy nhất trong đó. "
                               "Hoặc ghi thẳng file .mp4."],
             ["Ai được xem", "Công khai / Bạn bè / Chỉ mình tôi; để trống = theo mặc định của TikTok."],
             ["Trạng thái, Ghi chú", "Tool ghi. Dòng đã có 'Đã đăng' thì tool bỏ qua."],
             ["Lưu ý", "Chỉ đăng video của bạn hoặc đã được tác giả đồng ý. Nên cách nhau ít nhất vài chục phút. "
                       "Tool tắt hoặc bận quá 60 phút sau giờ đăng thì dòng đó thành 'Lỡ giờ', không tự đăng."]]
    return write_xlsx(path, [("Lịch đăng", WIDTHS, rows), ("Hướng dẫn", [22, 110], guide)])


def _cell(row, i):
    value = row[i] if i < len(row) else None
    return "" if value is None else value


def read_plan(path, resolve, history=None, clock=None):
    """Đọc file Excel lịch đăng -> danh sách dòng (dict), đã kiểm tra. resolve(chữ trong ô) -> Path (web: đường dẫn
    trong media, chặn thoát ra ngoài; báo lỗi bằng ValueError). history: {video_key: dict} các video đã đăng."""
    rows = read_xlsx(path)
    head = [str(c or "").strip().lower() for c in (rows[0] if rows else [])]
    want = [c.lower() for c in COLUMNS[1:6]]
    if not all(w in head for w in want):
        raise RuntimeError("File không đúng mẫu: cần các cột " + ", ".join(COLUMNS[1:6]) + ". Bấm 'Tải file mẫu'.")
    at = {name: head.index(name) for name in head if name}
    plan = []
    for n, row in enumerate(rows[1:], 2):
        get = lambda name: _cell(row, at[name.lower()]) if name.lower() in at else ""   # noqa: E731
        if not any(str(get(c)).strip() for c in COLUMNS[1:6]):
            continue                                             # dòng trống
        old = str(get("Trạng thái")).strip()
        item = dict(line=n, stt=str(get("STT")), when_raw=str(get("Thời gian đăng")), title=str(get("Tiêu đề")).strip(),
                    tags=str(get("Hashtag")).strip(), folder=str(get("Thư mục video")).strip(),
                    privacy_raw=str(get("Ai được xem")).strip(), status=DONE if old.startswith(DONE) else WAIT,
                    note=str(get("Ghi chú")) if old.startswith(DONE) else "", problems=[], video="", when=None)
        when = parse_time(get("Thời gian đăng"))
        item["when"] = when.isoformat() if when else None
        plan.append(item)
    return check(plan, resolve, history or {}, clock or now())


def check(plan, resolve, history, at):
    """Kiểm tra lại từng dòng (gọi lại được: ví dụ khi đã sửa file video trên server)."""
    seen = {}
    for item in plan:
        if item["status"] in (DONE, POSTING):
            continue
        problems = []
        when = datetime.fromisoformat(item["when"]) if item.get("when") else None
        if not when:
            problems.append(f"Thời gian đăng '{item['when_raw']}' không đọc được (viết 2026-12-07 20:00).")
        elif item["status"] == WAIT and when < at - PAST_OK:
            problems.append(f"Giờ đăng {show_time(when)} đã qua.")
        key = item["privacy_raw"].lower()
        if key not in PRIVACY:
            problems.append(f"'Ai được xem' = '{item['privacy_raw']}' không hiểu (Công khai / Bạn bè / Chỉ mình tôi).")
        item["privacy"] = PRIVACY.get(key, "")
        item["caption"] = caption(item["title"], item["tags"])
        if not item["caption"]:
            problems.append("Chưa có tiêu đề hoặc hashtag.")
        elif utf16_len(item["caption"]) > MAX_CAPTION:
            problems.append(f"Tiêu đề + hashtag dài {utf16_len(item['caption'])} ký tự (tối đa {MAX_CAPTION}).")
        video, why = None, "Chưa ghi thư mục video."
        if item["folder"]:
            try:
                video, why = pick_video(resolve(item["folder"]))
            except ValueError as e:
                video, why = None, str(e) or "Đường dẫn không hợp lệ."
        if not video:
            problems.append(why)
        else:
            item["video"] = str(video)
            if video_key(video) in history:
                item["status"], item["note"] = DONE, f"Đã đăng trước đây ({history[video_key(video)].get('time', '')})."
                continue
            if str(video) in seen:
                problems.append(f"Trùng video với dòng {seen[str(video)]}.")
            seen[str(video)] = item["line"]
        item["problems"] = problems
        if problems:
            item["status"], item["note"] = ERROR, " ".join(problems)
        elif item["status"] in (ERROR, WAIT):
            item["status"], item["note"] = WAIT, ""
    timed = sorted((datetime.fromisoformat(i["when"]), i) for i in plan if i["status"] == WAIT and i.get("when"))
    for (a, _), (b, item) in zip(timed, timed[1:]):
        if b - a < CLOSE:
            item["note"] = f"Lưu ý: cách video trước chưa tới {CLOSE.seconds // 60} phút."
    return plan


def next_due(plan, at):
    """Dòng tới giờ đăng (sớm nhất), hoặc None. Dòng quá giờ đăng hơn LATE thành 'Lỡ giờ' (không tự đăng)."""
    due = None
    for item in plan:
        if item["status"] != WAIT or not item.get("when"):
            continue
        when = datetime.fromisoformat(item["when"])
        if when > at:
            continue
        if at - when > LATE:
            item["status"], item["note"] = MISSED, f"Quá giờ đăng hơn {LATE.seconds // 60} phút (tool tắt / bận)."
            continue
        if not due or when < datetime.fromisoformat(due["when"]):
            due = item
    return due


def upcoming(plan):
    waiting = [i for i in plan if i["status"] == WAIT and i.get("when")]
    return min(waiting, key=lambda i: i["when"]) if waiting else None


def export(plan, path):
    """Ghi lịch kèm trạng thái ra file Excel cùng mẫu (để tải về, sửa, tải lên lại)."""
    rows = [COLUMNS]
    for i in plan:
        when = datetime.fromisoformat(i["when"]) if i.get("when") else None
        rows.append([i["stt"], when.strftime("%Y-%m-%d %H:%M") if when else i["when_raw"], i["title"], i["tags"],
                     i["folder"], i["privacy_raw"], i["status"], i.get("note", "")])
    return write_xlsx(path, [("Lịch đăng", WIDTHS, rows)])


class Store:
    """Lịch đang chạy + lịch sử video đã đăng, lưu JSON (khởi động lại server vẫn còn)."""

    def __init__(self, folder):
        self.folder = Path(folder)
        self.folder.mkdir(parents=True, exist_ok=True)
        self.plan_file, self.history_file = self.folder / "plan.json", self.folder / "history.json"

    def _read(self, f, default):
        try:
            return json.loads(f.read_text(encoding="utf-8"))
        except (OSError, ValueError):
            return default

    def _write(self, f, data):
        tmp = f.with_suffix(".tmp")
        tmp.write_text(json.dumps(data, ensure_ascii=False, indent=1), encoding="utf-8")
        tmp.replace(f)

    def load(self):
        data = self._read(self.plan_file, {})
        data.setdefault("rows", [])
        data.setdefault("running", False)
        for item in data["rows"]:                              # tắt giữa lúc đăng: không biết đã đăng chưa
            if item["status"] == POSTING:
                item["status"], item["note"] = FAIL, "Server tắt giữa lúc đăng: mở TikTok kiểm tra trước khi đăng lại."
        return data

    def save(self, data):
        self._write(self.plan_file, data)

    def history(self):
        return self._read(self.history_file, {})

    def remember(self, video, item):
        history = self.history()
        history[video_key(video)] = dict(time=time.strftime("%Y-%m-%d %H:%M"), title=item.get("title", ""))
        self._write(self.history_file, history)
