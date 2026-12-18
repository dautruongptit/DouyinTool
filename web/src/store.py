"""Lưu cài đặt và trạng thái nhẹ của bản web vào file JSON trong /data/app.
(Chưa cần SQLite: 1 người dùng, dữ liệu nhỏ. Có thể nâng cấp sau nếu cần lịch sử job.)"""
import json
import re
import secrets
import shutil
import threading
import time
from pathlib import Path

from douyin_core import douyin

from . import config


def load_settings() -> dict:
    try:
        return json.loads(config.SETTINGS_FILE.read_text(encoding="utf-8"))
    except Exception:
        return {}


def save_settings(d: dict) -> None:
    try:
        config.SETTINGS_FILE.write_text(json.dumps(d, ensure_ascii=False, indent=2), encoding="utf-8")
    except Exception:
        pass


def update_settings(**kw) -> None:
    s = load_settings()
    s.update({k: v for k, v in kw.items() if v is not None})
    save_settings(s)


DEFAULT_FOLDERS = ("em_be", "HoatHinh", "Video TH97", "NimoKids",
                   "VocabImage Studio")   # công khai: khách xem / tải được
PRIVATE_FOLDERS = ("video_le",)                          # tạo sẵn nhưng chỉ quản trị thấy


def guest_may_see(path: Path) -> bool:
    """Khách chỉ được xem video nằm trong một thư mục công khai, hoặc trong thư mục kênh (do tool tạo) ngay trong đó.
    So theo đường dẫn đã chuẩn hoá, nên 'em_be/../upload/x.mp4' không lọt."""
    base = config.MEDIA_DIR.resolve()
    parent = path.resolve().parent
    public = {base / name for name in DEFAULT_FOLDERS}
    return parent in public or (parent.parent in public and douyin.is_channel_folder(parent.name))


def ensure_default_folders() -> None:
    """Tạo sẵn các thư mục lưu video hay dùng (chưa có thì tạo)."""
    for name in DEFAULT_FOLDERS + PRIVATE_FOLDERS:
        try:
            (config.MEDIA_DIR / name).mkdir(parents=True, exist_ok=True)
        except OSError as e:       # ổ chứa video chưa cho ghi: web vẫn phải khởi động được
            print(f"Không tạo được thư mục {name}: {e}")


SYSTEM_FOLDERS = {"system volume information", "lost+found"}      # nằm sẵn ở gốc ổ đĩa: không phải nơi lưu video


def is_system_folder(name: str) -> bool:
    return name.startswith("$") or name.lower() in SYSTEM_FOLDERS


def make_folder(name: str) -> str:
    """Tạo thư mục lưu video mới ngay trong /data/media (đã có thì dùng lại). Trả về tên đã chuẩn hoá.
    Chỉ nhận một cấp, tên thường: không đi vào thư mục khác, không trùng thư mục hệ thống."""
    name = " ".join((name or "").split())
    if not name:
        raise ValueError("Chưa nhập tên thư mục.")
    if len(name) > 60:
        raise ValueError("Tên thư mục dài quá 60 ký tự.")
    if re.search(r'[\\/:*?"<>|\x00-\x1f]', name) or name.startswith(".") or name.endswith("."):
        raise ValueError('Tên thư mục không được có / \\ : * ? " < > | và không được bắt đầu hoặc kết thúc bằng dấu chấm.')
    if is_system_folder(name):
        raise ValueError("Tên này là thư mục hệ thống, hãy đặt tên khác.")
    path = safe_media_path(name)
    if path.parent != config.MEDIA_DIR.resolve():
        raise ValueError("Đường dẫn không hợp lệ.")
    try:
        path.mkdir(parents=True, exist_ok=True)
    except OSError as e:
        raise ValueError(f"Không tạo được thư mục: {e}")
    return name


VIEW_KEY = "view_folders"      # thư mục quản trị đã thêm vào trang xem (tab 4); khách vẫn chỉ thấy DEFAULT_FOLDERS


def top_folders() -> list:
    """Tên các thư mục cấp một trong media (bỏ thư mục hệ thống)."""
    return [f for f in list_media_folders() if "/" not in f]


def extra_view_folders() -> list:
    """Thư mục quản trị đã thêm vào trang xem. Chỉ giữ tên còn đúng: thư mục cấp một còn tồn tại, không phải thư mục
    hệ thống, chưa nằm sẵn trong DEFAULT_FOLDERS."""
    raw = load_settings().get(VIEW_KEY)
    found = []
    for name in raw if isinstance(raw, list) else []:
        if (isinstance(name, str) and name not in found and name not in DEFAULT_FOLDERS and "/" not in name
                and not is_system_folder(name) and (config.MEDIA_DIR / name).is_dir()):
            found.append(name)
    return found


def view_folders(admin: bool) -> list:
    """Thư mục hiện ở trang xem: các thư mục công khai còn tồn tại; quản trị còn thấy các thư mục đã thêm."""
    have = set(top_folders())
    shown = [f for f in DEFAULT_FOLDERS if f in have]
    return shown + (extra_view_folders() if admin else [])


def addable_view_folders() -> list:
    """Thư mục có sẵn trên server mà quản trị có thể thêm vào trang xem."""
    taken = set(DEFAULT_FOLDERS) | set(extra_view_folders())
    return [f for f in top_folders() if f not in taken]


def set_view_folder(name: str, on: bool) -> list:
    """Thêm (on=True) hoặc bỏ (on=False) một thư mục khỏi danh sách xem của quản trị. -> danh sách đã thêm."""
    name = (name or "").strip()
    if name in DEFAULT_FOLDERS:
        raise ValueError("Đây là thư mục công khai sẵn có của trang xem.")
    if on and name not in top_folders():
        raise ValueError("Thư mục này không có trên server.")
    extras = [f for f in extra_view_folders() if f != name]
    if on:
        extras.append(name)
    update_settings(**{VIEW_KEY: extras})
    return extras


def list_media_folders() -> list:
    """Các thư mục con trong /data/media, kèm thư mục kênh nằm trong từng thư mục ("em_be/<tên>_<ID>_<username>")."""
    try:
        found = []
        for top in sorted(p for p in config.MEDIA_DIR.iterdir() if p.is_dir() and not is_system_folder(p.name)):
            found.append(top.name)
            found += [f"{top.name}/{d.name}" for d in douyin.video_dirs(top)[1:]]
        return found
    except Exception:
        return []


UPLOAD_EXT = {".mp4", ".mov", ".mkv", ".webm"}
UPLOAD_MAX = 2 * 1024 ** 3      # 2 GB mỗi file
UPLOAD_CHUNK_MAX = 32 * 1024 ** 2  # trang web gửi từng khúc nhỏ (Cloudflare chặn yêu cầu > 100 MB)


def save_chunk(token: str, name: str, offset: int, total: int, data: bytes) -> dict:
    """Ghi 1 khúc của file tải lên vào media/upload/. Trả {received, done, rel}."""
    if not re.fullmatch(r"[a-z0-9]{8,32}", token or ""):
        raise ValueError("Mã tải lên không hợp lệ.")
    raw = Path((name or "").replace("\\", "/")).name
    ext = Path(raw).suffix.lower()
    if ext not in UPLOAD_EXT:
        raise ValueError("Chỉ nhận video .mp4 .mov .mkv .webm")
    if not 0 < total <= UPLOAD_MAX:
        raise ValueError("File rỗng hoặc lớn hơn 2 GB.")
    if len(data) > UPLOAD_CHUNK_MAX or offset < 0 or offset + len(data) > total:
        raise ValueError("Khúc dữ liệu không hợp lệ.")
    stem = re.sub(r"[^\w\- ]+", "_", Path(raw).stem).strip()[:60] or "video"
    folder = safe_media_path("upload")
    folder.mkdir(parents=True, exist_ok=True)
    final = folder / f"{token[:8]}_{stem}{ext}"
    part = final.with_name(final.name + ".part")
    have = part.stat().st_size if part.exists() else 0
    if offset != have and offset != 0:
        raise ValueError("Mất đồng bộ khi tải lên, hãy chọn lại file.")
    with open(part, "ab" if offset else "wb") as f:
        f.write(data)
    received = offset + len(data)
    done = received == total
    if done:
        part.replace(final)
    return {"received": received, "done": done, "rel": f"upload/{final.name}"}


# ---- tiêu đề tiếng Việt: lưu riêng trong data/app, không đổi tên file video ----
TITLES_FILE = config.APP_DIR / "titles_vi.json"
_titles_lock = threading.Lock()


def title_key(name: str) -> str:
    """Mã video Douyin trong tên file (giữ được tiêu đề khi chép sang thư mục khác); không có thì dùng tên file."""
    m = re.match(r"^\d{8}_(\d{10,})(?:_|\.|$)", name)
    return m.group(1) if m else Path(name).stem


def load_titles() -> dict:
    try:
        return json.loads(TITLES_FILE.read_text(encoding="utf-8"))
    except Exception:
        return {}


def save_titles(new: dict) -> None:
    with _titles_lock:
        TITLES_FILE.write_text(json.dumps({**load_titles(), **new}, ensure_ascii=False, indent=1), encoding="utf-8")


def list_videos(folder: str, limit: int = 1000) -> list:
    """Video trong một thư mục media (kể cả thư mục kênh nằm trong đó), MỚI TẢI VỀ NHẤT đứng trước: [{rel, name, mb, time}].
    time = lúc file được ghi xuống máy chủ (giây epoch)."""
    base = safe_media_path("")
    p = safe_media_path(folder)
    if not p.is_dir():
        return []
    files = [f for d in douyin.video_dirs(p) for f in d.iterdir() if f.is_file() and f.suffix.lower() in UPLOAD_EXT]
    files.sort(key=lambda f: f.stat().st_mtime, reverse=True)
    titles = load_titles()
    return [{"rel": f.resolve().relative_to(base).as_posix(), "name": f.name, "title": titles.get(title_key(f.name), ""),
             "mb": round(f.stat().st_size / 1e6, 1), "time": int(f.stat().st_mtime)} for f in files[:limit]]


def delete_video(rel: str) -> list:
    """Xoá hẳn 1 video trong media cùng file đi kèm (.json, .txt tiêu đề, thumbnail). Trả tên các file đã xoá."""
    p = safe_media_path(rel)
    if not p.is_file() or p.suffix.lower() not in UPLOAD_EXT:
        raise ValueError("Không tìm thấy video.")
    extra = [p.with_suffix(".json"), p.with_suffix(".txt"), p.parent / f"{p.stem}.cover.jpg", p.parent / f"{p.stem}_thumbnail.png",
             p.parent / "thumbnails" / f"{p.stem}.png", p.parent / "thumbnails" / f"{p.stem}.jpg"]
    gone = []
    for f in [p] + extra:
        if f.is_file():
            f.unlink()
            gone.append(f.name)
    return gone


# ---- thư mục TẠM: video xử lý xong chỉ chờ người dùng tải về, không nằm trong media ----
TEMP_KEEP = 30 * 60                       # giữ 30 phút để kịp tải về (hoặc bấm tải lại)
TEMP_DIR = config.APP_DIR / "tmp"


def clean_temp(max_age: float = TEMP_KEEP) -> None:
    if TEMP_DIR.is_dir():
        for d in TEMP_DIR.iterdir():
            if d.is_dir() and time.time() - d.stat().st_mtime >= max_age:
                shutil.rmtree(d, ignore_errors=True)


def new_temp():
    """Tạo thư mục tạm mới. Trả (mã, đường dẫn)."""
    clean_temp()
    token = secrets.token_hex(16)
    folder = TEMP_DIR / token
    folder.mkdir(parents=True)
    return token, folder


def expire_temp(token: str) -> None:
    """Hẹn xoá sau TEMP_KEEP giây."""
    folder = TEMP_DIR / token
    if folder.is_dir():
        folder.touch()
    t = threading.Timer(TEMP_KEEP, shutil.rmtree, args=(folder,), kwargs={"ignore_errors": True})
    t.daemon = True
    t.start()


def temp_file(token: str, name: str) -> Path:
    if not re.fullmatch(r"[0-9a-f]{32}", token or "") or Path(name or "").name != name:
        raise ValueError("Đường dẫn không hợp lệ.")
    return TEMP_DIR / token / "out" / name


def subtitle_vtt(video: Path) -> str:
    """Phụ đề WebVTT cho trình phát, lấy từ file .srt cùng tên (trong subtitles/ hoặc cạnh video). Không có: ""."""
    from douyin_core.compile import find_srt, read_srt
    srt = find_srt(video.parent / "subtitles", video.stem) or find_srt(video.parent, video.stem)
    if srt is None:
        return ""

    def stamp(t):
        ms = int(round(max(0.0, t) * 1000))
        return f"{ms // 3600000:02d}:{ms // 60000 % 60:02d}:{ms // 1000 % 60:02d}.{ms % 1000:03d}"

    cues = ["%s --> %s\n%s" % (stamp(a), stamp(b),
                              text.replace("&", "&amp;").replace("<", "&lt;").replace(">", "&gt;"))
            for a, b, text in read_srt(srt)]
    return "WEBVTT\n\n" + "\n\n".join(cues) + "\n" if cues else ""


WATERMARK_FOLDERS = {"HoatHinh": "@TH97", "Video TH97": "@TH97",   # tải từ đây ra có hộp chọn watermark,
                     "NimoKids": "@nimokids",                  # điền sẵn chữ này
                     "VocabImage Studio": "@VocabImage Studio"}


WATERMARK_MAX = 40


def clean_watermark(text: str) -> str:
    """Chữ người dùng tự điền: bỏ ký tự điều khiển và ký tự ffmpeg không nhận, cắt còn 40 ký tự."""
    text = "".join(c for c in (text or "") if c.isprintable() and c not in "':\\%")
    return " ".join(text.split())[:WATERMARK_MAX]


def watermark_text(path: Path) -> str:
    """Chữ watermark ĐIỀN SẴN cho video của thư mục này, hoặc "" nếu thư mục không có hộp chọn watermark."""
    parent = path.resolve().parent
    base = config.MEDIA_DIR.resolve()
    return next((text for name, text in WATERMARK_FOLDERS.items() if parent == base / name), "")


def safe_media_path(rel: str) -> Path:
    """Ghép đường dẫn tương đối vào MEDIA_DIR, chặn thoát ra ngoài (path traversal)."""
    base = config.MEDIA_DIR.resolve()
    p = (base / (rel or "")).resolve()
    if base != p and base not in p.parents:
        raise ValueError("Đường dẫn không hợp lệ.")
    return p
