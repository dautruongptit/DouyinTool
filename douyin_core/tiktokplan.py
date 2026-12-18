"""Lịch đăng TikTok từ file Excel: mỗi dòng một video (thời gian đăng, tiêu đề, hashtag, thư mục video, ai được xem).
Tạo file mẫu, đọc và kiểm tra từng dòng, cho biết dòng nào tới giờ đăng, ghi trạng thái ra lại file Excel.
Không có giao diện, không tự đăng: việc đăng do tiktokpost.Studio làm (bản web gọi theo lịch)."""
import json
import os
import re
import time
import unicodedata
from datetime import datetime, timedelta, timezone
from pathlib import Path

from .common import Stopped
from .report import read_xlsx, write_xlsx
from .workspace import base_stem, name_for, output_kind, parse_name

COLUMNS = ["STT", "Thời gian đăng", "Tiêu đề", "Hashtag", "Thư mục video", "Ai được xem", "Tự động đăng", "Trạng thái",
           "Ghi chú", "Tiêu đề gốc"]
WIDTHS = [6, 20, 50, 40, 60, 16, 14, 16, 50, 50]
AUTO_OFF = {"false", "0", "không", "khong", "no", "n", "bỏ", "bo", "tắt", "tat", "off", "sai"}
TZ = timezone(timedelta(hours=float(os.environ.get("TIKTOK_TZ_OFFSET", "7"))))   # giờ Việt Nam, không đổi theo mùa
PRIVACY = {"": "", "mặc định": "", "theo mặc định": "",
           "công khai": "PUBLIC_TO_EVERYONE", "mọi người": "PUBLIC_TO_EVERYONE", "everyone": "PUBLIC_TO_EVERYONE",
           "bạn bè": "MUTUAL_FOLLOW_FRIENDS", "friends": "MUTUAL_FOLLOW_FRIENDS",
           "chỉ mình tôi": "SELF_ONLY", "riêng tư": "SELF_ONLY", "only you": "SELF_ONLY"}
PRIVACY_NAME = {"": "Theo mặc định", "PUBLIC_TO_EVERYONE": "Công khai", "MUTUAL_FOLLOW_FRIENDS": "Bạn bè",
                "SELF_ONLY": "Chỉ mình tôi"}
MUSIC_FOLDER = "nhac_nen"                                 # thư mục nhạc nền trong media (cột "Nhạc nền")
OUTPUT_ORDER = ("_vi_thuyetminh", "_vi", "_thuyetminh")    # thư mục của một video: ưu tiên bản đã xuất
VIDEO_EXT = (".mp4", ".mov", ".webm")
MAX_CAPTION = 2200
LATE = timedelta(minutes=60)          # tool tắt / bận quá giờ này thì không tự đăng nữa (tránh đăng dồn)
PAST_OK = timedelta(minutes=10)       # giờ đăng trong file đã qua không quá chừng này: vẫn nhận
CLOSE = timedelta(minutes=5)          # hai video cách nhau ít hơn: cảnh báo

WAIT, DONE, FAIL, ERROR, MISSED, POSTING = "Chờ đăng", "Đã đăng", "Lỗi khi đăng", "Lỗi trong file", "Lỡ giờ", "Đang đăng"
SKIP = "Không đăng"
SKIP_NOTE = "Đã bỏ tích 'Tự động đăng'."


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


def auto_on(value):
    """Ô "Tự động đăng": trống / TRUE / Có / x -> True; FALSE / Không / 0 / Bỏ -> False."""
    if isinstance(value, bool):
        return value
    if isinstance(value, (int, float)):
        return value != 0
    return str(value or "").strip().lower() not in AUTO_OFF


def show_time(when):
    return when.strftime("%H:%M %d/%m/%Y") if when else ""


def no_accent(text):
    """"Hoạt Hình Đáng Yêu" -> "Hoat Hinh Dang Yeu" (hashtag tiếng Việt không dấu: dễ tìm, khớp hashtag phổ biến)."""
    text = unicodedata.normalize("NFD", str(text or "").replace("đ", "d").replace("Đ", "D"))
    return unicodedata.normalize("NFC", "".join(c for c in text if not unicodedata.combining(c)))


def hashtags(text):
    """"vui nhộn, #hoathinh love" -> ["#vui", "#nhon", "#hoathinh", "#love"]: thêm # nếu thiếu, bỏ dấu tiếng Việt,
    bỏ trùng."""
    found = []
    for raw in re.split(r"[\s,;]+", str(text or "")):
        tag = no_accent(raw.strip().lstrip("#").strip("#"))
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
        hits = [f for f in videos if output_kind(f.stem) == tail[1:]]
        if len(hits) == 1:
            return hits[0], ""
        if hits:
            return None, f"Thư mục có {len(hits)} video '{tail}': ghi rõ tên file video."
    if len(videos) == 1:
        return videos[0], ""
    if not videos:
        return None, "Thư mục không có video."
    return None, f"Thư mục có {len(videos)} video: ghi rõ tên file video cần đăng."


def find_cover(video):
    """Ảnh bìa của video: thumbnails/<tên>.png (tên video, hoặc tên gốc khi là bản đã xuất _vi_thuyetminh...),
    <tên>_thumbnail.png cạnh video. Không có -> None."""
    video = Path(video)
    own = name_for(video.with_name(strip_tail(video.stem) + video.suffix), "thumbnail")   # tên kiểu mới …_thumbnail_…
    if own.is_file():
        return own
    for stem in dict.fromkeys((video.stem, strip_tail(video.stem))):
        for folder in (video.parent / "thumbnails", video.parent.parent / "thumbnails", video.parent):
            for name in (f"{stem}.png", f"{stem}.jpg", f"{stem}.jpeg", f"{stem}.webp", f"{stem}_thumbnail.png"):
                if (folder / name).is_file():
                    return folder / name
    return None


def video_key(video):
    """Nhận ra một video đã đăng: đường dẫn + dung lượng (xuất lại ra file khác dung lượng thì coi là video mới)."""
    video = Path(video)
    return f"{video.resolve()}|{video.stat().st_size}"


def make_template(path):
    """File mẫu: trang "Lịch đăng" (2 dòng ví dụ) và trang "Hướng dẫn"."""
    start = (now() + timedelta(days=1)).replace(hour=19, minute=0, second=0, microsecond=0)
    rows = [COLUMNS,
            [1, start.strftime("%Y-%m-%d %H:%M"), "Bé học đếm số cùng các bạn thú", "#hoathinh #nimokids #behoc",
             "video_le/Ten_kenh/20260101_7123456789012345678_Be hoc dem", "Chỉ mình tôi", True, "", "", ""],
            [2, (start + timedelta(hours=3)).strftime("%Y-%m-%d %H:%M"), "Chú mèo đi lạc", "hoathinh, love",
             "video_le/Ten_kenh/meo_di_lac_vi_thuyetminh.mp4", "Công khai", False, "", "", ""]]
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
             ["Tự động đăng", "TRUE (hoặc để trống) = tới giờ thì đăng; FALSE / Không = không đăng dòng này. Lịch nối "
                              "Google Sheet thì ngay trước giờ đăng tool hỏi lại ô này trên Sheet: bỏ tích lúc nào "
                              "cũng được, không cần tải file lên lại."],
             ["Trạng thái, Ghi chú", "Tool ghi. Dòng đã có 'Đã đăng' thì tool bỏ qua."],
             ["Tiêu đề gốc", "Không bắt buộc, tool không đăng cột này: chỉ để đối chiếu khi tool tự dịch tiêu đề."],
             ["Nhạc nền", "Không bắt buộc. Trống = không ghép nhạc. 'ngẫu nhiên' = bốc một bài trong thư mục media/nhac_nen. "
                          "Hoặc ghi tên file nhạc (trong nhac_nen) / đường dẫn trong media. Chỉ dùng nhạc bạn có quyền dùng."],
             ["Nhạc TikTok", "Không bắt buộc. Trống = giữ tiếng gốc. Ghi tên bài trong danh sách âm thanh Yêu thích của "
                             "tài khoản TikTok (không cần dấu, viết tắt được, vd '3107-2'); nhiều bài cách nhau bằng '|' "
                             "thì bốc một bài; 'ngẫu nhiên' = bốc một bài bất kỳ trong Yêu thích. Lúc đăng tool gắn bài "
                             "đó trong TikTok Studio (nhạc có bản quyền của TikTok); không tìm thấy thì đăng tiếng gốc."],
             ["Lưu ý", "Chỉ đăng video của bạn hoặc đã được tác giả đồng ý. Nên cách nhau ít nhất vài chục phút. "
                       "Tool tắt hoặc bận quá 60 phút sau giờ đăng thì dòng đó thành 'Lỡ giờ', không tự đăng."]]
    return write_xlsx(path, [("Lịch đăng", WIDTHS, rows), ("Hướng dẫn", [22, 110], guide)])


def sound_note(want, used):
    """Ghi chú sau khi đăng cho cột Nhạc TikTok. want: chữ trong ô; used: tên bài đã gắn (None = không gắn được)."""
    if not want:
        return ""
    return f" Nhạc TikTok: {used}." if used else f" Không gắn được nhạc TikTok '{want}' (đã đăng tiếng gốc)."


def _cell(row, i):
    value = row[i] if i < len(row) else None
    return "" if value is None else value


def read_plan(path, resolve, history=None, clock=None):
    """Đọc file Excel lịch đăng -> danh sách dòng (dict), đã kiểm tra. resolve(chữ trong ô) -> Path (web: đường dẫn
    trong media, chặn thoát ra ngoài; báo lỗi bằng ValueError). history: {video_key: dict} các video đã đăng."""
    return plan_from_rows(read_xlsx(path), resolve, history, clock)


def plan_from_rows(rows, resolve, history=None, clock=None):
    """Bảng lịch (dòng đầu là tên cột; từ file Excel hoặc từ Google Sheet) -> danh sách dòng đã kiểm tra.
    Cột "Trạng thái" đang là Đã đăng / Lỗi khi đăng / Lỡ giờ thì giữ nguyên (xoá ô đó trên Sheet để đăng lại)."""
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
        kept = next((st for st in (DONE, FAIL, MISSED) if old.startswith(st)), None)
        item = dict(line=n, stt=str(get("STT")), when_raw=str(get("Thời gian đăng")), title=str(get("Tiêu đề")).strip(),
                    tags=str(get("Hashtag")).strip(), folder=str(get("Thư mục video")).strip(),
                    privacy_raw=str(get("Ai được xem")).strip(), status=kept or WAIT,
                    note=str(get("Ghi chú")) if kept else "", problems=[], video="", when=None,
                    source=str(get("Tiêu đề gốc")).strip(), music_raw=str(get("Nhạc nền")).strip(),
                    sound=str(get("Nhạc TikTok")).strip(),
                    auto=auto_on(_cell(row, at["tự động đăng"])) if "tự động đăng" in at else True)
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
            from .music import pick as pick_music
            track, why_music = pick_music(item.get("music_raw", ""), resolve, MUSIC_FOLDER, video_key(video))
            item["music"] = str(track) if track else ""
            if why_music:
                problems.append(why_music)
            cover = find_cover(video)
            item["cover"] = str(cover) if cover else ""
            if video_key(video) in history:
                item["status"], item["note"] = DONE, f"Đã đăng trước đây ({history[video_key(video)].get('time', '')})."
                continue
            if str(video) in seen:
                problems.append(f"Trùng video với dòng {seen[str(video)]}.")
            seen[str(video)] = item["line"]
        item["problems"] = problems
        if not item.get("auto", True):                         # bỏ tích "Tự động đăng": không đăng, khỏi báo lỗi
            item["status"], item["note"] = SKIP, SKIP_NOTE
            continue
        if problems:
            item["status"], item["note"] = ERROR, " ".join(problems)
        elif item["status"] in (ERROR, WAIT, SKIP):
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
                     i["folder"], i["privacy_raw"], bool(i.get("auto", True)), i["status"], i.get("note", ""),
                     i.get("source", "")])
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
        history[video_key(video)] = dict(time=now().strftime("%Y-%m-%d %H:%M"), title=item.get("title", ""))
        self._write(self.history_file, history)


# ---------------------------------------------------------------- tạo lịch tự động từ một thư mục video
TXT_SKIP = {"links.txt", "failed_ids.txt", "thong_tin.txt"}          # thong_tin.txt: phiếu của thư mục riêng
TAG_RE = re.compile(r"#([^#\s]+)")
CHINESE = re.compile(r"[\u3400-\u9fff]")
MAX_SOURCE_TAGS = 5


def strip_tail(stem):
    """"abc_vi_thuyetminh" -> "abc" (bỏ đuôi của video đã xuất); tên kiểu mới "<gốc>_vi_<tên>" -> "<gốc>_videoGoc_<tên>"."""
    return base_stem(stem)


def folder_videos(folder):
    """Các video cần đăng trong một thư mục kênh -> [(file video, thư mục / file để ghi vào lịch)], theo tên (ngày).
    Video để thẳng trong thư mục: mỗi video gốc một dòng, có bản đã xuất (_vi_thuyetminh...) thì lấy bản đó.
    Thư mục con (thư mục của một video): lấy như cột "Thư mục video" (pick_video). Thư mục không chọn được thì bỏ qua."""
    folder = Path(folder)
    if not folder.is_dir():
        raise RuntimeError(f"Không thấy thư mục {folder}.")
    found, skipped, groups = [], [], {}
    for f in sorted(folder.iterdir()):
        if f.is_dir():
            video, why = pick_video(f)
            (found.append((video, f)) if video else skipped.append(f"{f.name}: {why}"))
        elif f.suffix.lower() in VIDEO_EXT and ".part" not in f.name:
            groups.setdefault(strip_tail(f.stem), []).append(f)
    for base, files in groups.items():
        best = min(files, key=lambda f: next((n for n, t in enumerate(OUTPUT_ORDER) if output_kind(f.stem) == t[1:]), 99))
        found.append((best, best))
    found.sort(key=lambda pair: Path(pair[1]).name)
    return found, skipped


def report_titles(folder):
    """File báo cáo của kênh (bao_cao_*.xlsx, tab 1 tạo) trong thư mục -> {ID video: "tiêu đề #hashtag gốc"}."""
    found = {}
    for f in sorted(Path(folder).glob("bao_cao*.xlsx")):          # tên có ngày giờ: file mới đọc sau, đè file cũ
        try:
            rows = read_xlsx(f)
        except Exception:
            continue
        head = [str(c or "").strip().lower() for c in (rows[0] if rows else [])]
        if "id video" not in head or "tiêu đề" not in head:
            continue
        at = {h: head.index(h) for h in head}
        for row in rows[1:]:
            get = lambda h: str(_cell(row, at[h])).strip() if h in at else ""   # noqa: E731
            vid = get("id video")
            if vid:
                found[vid] = " ".join(p for p in (get("tiêu đề"), get("hashtag gốc")) if p)
    return found


def source_text(video, reports=None):
    """Tiêu đề gốc của video (kèm hashtag): file .txt / .json do tool tải ghi cạnh video, rồi file báo cáo của kênh
    (reports: {ID: chữ}), không có thì lấy từ tên file."""
    video = Path(video)
    base = strip_tail(video.stem)
    m = re.fullmatch(r"\d{8}_(\d{6,21})_.*", base, re.S)
    by_report = (reports or {}).get(m.group(1)) if m else None
    names = [base, video.stem]
    for name in names:
        own = video.with_name(name + video.suffix)
        for note in dict.fromkeys((name_for(own, "tieuDe"), video.with_name(name + ".txt"))):
            if not note.is_file():
                continue
            text = note.read_text(encoding="utf-8", errors="replace").strip()
            first = re.split(r"\n\s*\n|https?://", text, maxsplit=1)[0].strip()
            if first:
                return first
        info = name_for(own, "info")
        if info.is_file():
            try:
                desc = (json.loads(info.read_text(encoding="utf-8")) or {}).get("desc")
            except (ValueError, AttributeError):
                desc = None
            if desc and str(desc).strip():
                return str(desc).strip()
    others = {strip_tail(f.stem) for f in video.parent.glob("*") if f.suffix.lower() in VIDEO_EXT}
    if len(others) <= 1:                                       # thư mục của một video: file .txt duy nhất trong đó
        notes = [f for f in video.parent.glob("*.txt") if f.name not in TXT_SKIP and not f.name.endswith(".nguon.txt")]
        if len(notes) == 1:
            text = notes[0].read_text(encoding="utf-8", errors="replace").strip()
            first = re.split(r"\n\s*\n|https?://", text, maxsplit=1)[0].strip()
            if first:
                return first
    if by_report:
        return by_report
    got = parse_name(base)
    m = re.fullmatch(r"\d{8}_\d{6,21}_(.*)", base, re.S)
    return " ".join((got[2] if got else m.group(1) if m else base).replace("_", " ").split())


HM = r"\s*(\d{1,2})\s*(?:[:hH.]\s*(\d{1,2})?)?\s*"


def _minute(text, whole):
    m = re.fullmatch(HM, text)
    if not m or int(m.group(1)) > 23 or int(m.group(2) or 0) > 59:
        raise RuntimeError(f"Giờ đăng '{whole}' không đọc được (viết kiểu 19:30, hoặc khoảng 18:45-19:15).")
    return int(m.group(1)) * 60 + int(m.group(2) or 0)


def slots(start, times, at, rng=None):
    """Các giờ đăng từ ngày `start`, bỏ giờ đã qua (< at + 10'). `times`: giờ cố định ("19:30") hoặc khoảng giờ
    ("18:45-19:15"): mỗi ngày bốc ngẫu nhiên một phút trong khoảng, để giờ đăng không lặp y hệt mỗi ngày."""
    import random
    rng = rng or random.Random()
    spans = []
    for t in times:
        parts = re.split(r"\s*[-–~]\s*", str(t).strip())
        if len(parts) > 2 or not parts[0]:
            raise RuntimeError(f"Giờ đăng '{t}' không đọc được (viết kiểu 19:30, hoặc khoảng 18:45-19:15).")
        a = _minute(parts[0], t)
        b = _minute(parts[-1], t)
        if b < a:
            raise RuntimeError(f"Khoảng giờ '{t}': giờ sau phải muộn hơn giờ trước.")
        spans.append((a, b))
    if not spans:
        raise RuntimeError("Chưa có giờ đăng trong ngày (ví dụ 06:00-06:30, 10:30-11:00, 18:45-19:15).")
    spans = sorted(set(spans))
    for (a1, b1), (a2, b2) in zip(spans, spans[1:]):
        if a2 <= b1:
            raise RuntimeError("Các khoảng giờ đăng bị chồng lên nhau.")
    day = start.replace(hour=0, minute=0, second=0, microsecond=0)
    while True:
        for a, b in spans:
            when = day + timedelta(minutes=rng.randint(a, b))
            if when >= at + timedelta(minutes=10):
                yield when
        day += timedelta(days=1)


def vi_tags(source_tags, known_file, log, stop):
    """Hashtag gốc (tiếng Trung) -> {gốc: "#TiếngViệt"}: dùng bản dịch đã nhớ (chung với tab hashtag), thiếu thì dịch
    Google. Không dịch được thì giữ hashtag gốc."""
    from . import hashtags as ht
    known = ht.load_known(known_file) if known_file else {}
    todo = [t for t in source_tags if not known.get(t) and CHINESE.search(t)]
    if todo and known_file:
        try:
            known = ht.translate_tags(todo, known_file, log, lambda *a: None, stop)
        except Stopped:
            raise
        except Exception as e:
            log(f"Chưa dịch được hashtag (giữ hashtag gốc): {str(e).splitlines()[0]}")
    return {t: (ht.as_hashtag(known[t]) if known.get(t) else f"#{t}") for t in source_tags}


def make_plan(cfg, log, prog, stop):
    """Tạo file Excel lịch đăng từ một thư mục video (mỗi video một dòng), để người dùng xem lại rồi tải lên.
    cfg: folder (Path), out (file .xlsx), rel(Path) -> chữ ghi vào cột "Thư mục video", start (datetime: ngày bắt đầu),
    times (["06:00-06:30", "19:30"]: khoảng giờ thì bốc ngẫu nhiên mỗi ngày), tags (hashtag chung), privacy ("Công khai"...), translate (bool), known_file
    (bản dịch hashtag), api_key (Claude, có thể trống), limit (0 = tất cả), skip ({video_key}: đã đăng), clock.
    -> dict(file, count, first, last, skipped)."""
    from .translate import clean_title, translate_titles
    at = cfg.get("clock") or now()
    privacy = str(cfg.get("privacy") or "").strip()
    if privacy.lower() not in PRIVACY:
        raise RuntimeError(f"'Ai được xem' = '{privacy}' không hiểu (Công khai / Bạn bè / Chỉ mình tôi).")
    videos, skipped = folder_videos(cfg["folder"])
    for why in skipped:
        log(f"Bỏ qua {why}")
    done = cfg.get("skip") or set()
    fresh = [(v, place) for v, place in videos if video_key(v) not in done]
    if len(fresh) < len(videos):
        log(f"Bỏ qua {len(videos) - len(fresh)} video đã đăng trước đây.")
    if cfg.get("limit"):
        fresh = fresh[:int(cfg["limit"])]
    if not fresh:
        raise RuntimeError("Thư mục không có video nào cần đăng.")
    reports = report_titles(cfg["folder"])
    log(f"Tìm thấy {len(fresh)} video. Đọc tiêu đề gốc" + (f" (có file báo cáo kênh: {len(reports)} video)..." if reports
                                                          else "..."))
    rows = []
    for n, (video, place) in enumerate(fresh):
        if stop.is_set():
            raise Stopped()
        src = source_text(video, reports)
        rows.append(dict(video=video, place=place, source=src, title=clean_title(src),
                         tags=list(dict.fromkeys(TAG_RE.findall(src)))[:MAX_SOURCE_TAGS]))
        prog(n + 1, len(fresh) * 2)
    if cfg.get("translate", True):
        log("Dịch tiêu đề sang tiếng Việt (tiêu đề gốc vẫn ghi ở cột 'Tiêu đề gốc' để đối chiếu)...")
        unique = list(dict.fromkeys(r["title"] for r in rows))       # kênh hay lặp tiêu đề: mỗi câu chỉ dịch một lần
        vi = translate_titles(dict(enumerate(unique)), log, stop, api_key=cfg.get("api_key"))
        vi = {unique[n]: text for n, text in vi.items()}
        for r in rows:
            r["title"] = vi.get(r["title"]) or r["title"]
        tag_map = vi_tags(list(dict.fromkeys(t for r in rows for t in r["tags"])), cfg.get("known_file"), log, stop)
    else:
        tag_map = {}
    common = hashtags(cfg.get("tags", ""))
    when = slots(cfg.get("start") or at, cfg.get("times") or [], at, cfg.get("rng"))
    table = [COLUMNS]
    for r in rows:
        r["title"] = " ".join(r["title"].replace("@", " ").split())   # gõ "@" trên TikTok Studio bật khung gắn tên người
    same = {}
    for r in rows:
        same.setdefault(r["title"].rstrip(" .。!！~～").lower(), []).append(r)
    for group in same.values():                                     # tiêu đề trùng nhau: thêm P1, P2... theo thứ tự đăng
        if len(group) > 1:
            for k, r in enumerate(group, 1):
                r["title"] = f"{r['title'].rstrip(' .。')} P{k}"
    for n, r in enumerate(rows, 1):
        own = [tag_map.get(t, f"#{t}") for t in r["tags"]]
        tags = " ".join(hashtags(" ".join(common + own)))
        title = r["title"]
        while utf16_len(caption(title, tags)) > MAX_CAPTION and len(title) > 20:
            title = title[:-20].rstrip() + "…"
        r["when"] = next(when)
        table.append([n, r["when"].strftime("%Y-%m-%d %H:%M"), title, tags, cfg["rel"](r["place"]), privacy, True, "", "",
                      r["source"]])
        prog(len(rows) + n, len(rows) * 2)
    write_xlsx(cfg["out"], [("Lịch đăng", WIDTHS, table)])
    first, last = rows[0]["when"], rows[-1]["when"]
    log(f"Đã tạo lịch {len(rows)} video, từ {show_time(first)} tới {show_time(last)}.")
    return dict(file=str(cfg["out"]), count=len(rows), first=show_time(first), last=show_time(last), skipped=skipped)
