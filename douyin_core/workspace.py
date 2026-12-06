"""Thư mục chung của một video ở tab Sub Douyin: video, phụ đề Trung / Việt, ảnh thẻ mở đầu, ảnh đã dịch và video
xuất nằm cùng một chỗ, không có thư mục con. Tên thư mục: <ngày đăng>_<tên truyện>_<6 số cuối ID video>.
Thư mục được tạo ngay trong thư mục đang chứa video. Không có giao diện.

Video chưa gom thì vẫn dùng cách cũ (subtitles/, the_chu/, sub_viet/ cạnh video) cho tới khi organize()."""
import hashlib
import os
import re
import shutil
from datetime import datetime
from pathlib import Path

from .common import safe
from .translate import backup

PROJECT_DIR = re.compile(r"\d{8}_.+_\d{6}(_\d+)?")                  # <ngày>_<tên truyện>_<6 số>
DOUYIN_NAME = re.compile(r"(\d{8})_(\d{15,21})_(.*)", re.S)          # tên file do tool tải: <ngày>_<ID>_<tiêu đề>
SERIES = ("聊斋", "太平广记")                                        # tên bộ truyện, không phải tên truyện
FLAT = (".srt", ".vi.srt", "_the_goc.png")                           # có cạnh video nghĩa là các file đã nằm chung
CARD_EXT = (".png", ".jpg", ".jpeg", ".webp")
VIDEO_EXT = (".mp4", ".mov", ".mkv", ".webm")
OUTPUTS = ("_vi", "_thuyetminh", "_vi_thuyetminh")
LONGEST_TAIL = len("_vi_thuyetminh.part.mp4")
WINDOWS_PATH = 259


def story_title(text):
    """Tên truyện trong tiêu đề: chữ trong 《》 (bỏ tên bộ truyện nếu còn tên khác), không có thì cụm chữ đầu tiên.
    Đưa cả tên file do tool tải (<ngày>_<ID>_<tiêu đề>) thì chỉ xét phần tiêu đề."""
    named = DOUYIN_NAME.fullmatch(text or "")
    if named:
        text = named.group(3)
    names = [n.strip() for n in re.findall(r"《([^《》]+)》", text or "") if n.strip()]
    own = [n for n in names if not n.startswith(SERIES)] or names
    if own:
        return own[0]
    plain = re.sub(r"【[^】]*】|#\S+", " ", text or "")
    return next((p for p in re.split(r"[\s，。！？、；：!?,;:|]+", plain) if p), "")


def short_title(text, limit=20):
    """Tên truyện rút gọn, dùng được trong tên file và tên thư mục."""
    return " ".join(safe(story_title(text) or "video", limit).split()).strip(". _") or "video"


def video_stem(date, number, desc, limit=20):
    """Tên file video ngắn: <ngày đăng>_<ID đầy đủ>_<tên truyện>."""
    title = short_title(desc, min(20, limit))
    if f"_{title}".endswith(OUTPUTS):                    # không để trùng đuôi của video đã xuất (_vi, _thuyetminh)
        title += " goc"
    return f"{date}_{number}_{title}"


def short_name(stem):
    """Tên rút gọn của một video tải từ trước (chép cả tiêu đề). Tên đã ngắn, video đã xuất, hoặc file không phải do
    tool tải thì giữ nguyên."""
    m = DOUYIN_NAME.fullmatch(stem)
    if not m or stem.endswith(OUTPUTS):
        return stem
    date, number, title = m.groups()
    if len(title) <= 20 and not re.search("[《【]", title):
        return stem
    return video_stem(date, number, title)


def folder_name(video):
    """Tên thư mục chung của một video. File không phải do tool tải: lấy ngày sửa file và 6 số tính từ tên file."""
    video = Path(video)
    m = DOUYIN_NAME.fullmatch(video.stem)
    if m:
        date, number, text = m.groups()
        tag = number[-6:]
    else:
        date = datetime.fromtimestamp(video.stat().st_mtime).strftime("%Y%m%d")
        text = video.stem
        tag = f"{int(hashlib.md5(video.stem.encode('utf-8')).hexdigest(), 16) % 10 ** 6:06d}"
    return f"{date}_{short_title(text)}_{tag}"


def in_project(video):
    """Video đã nằm trong thư mục chung chưa (nhận theo tên thư mục, hoặc có sẵn phụ đề / ảnh thẻ ngay cạnh)."""
    video = Path(video)
    return bool(PROJECT_DIR.fullmatch(video.parent.name)) or \
        any((video.parent / f"{video.stem}{tail}").is_file() for tail in FLAT)


def places(video):
    """Nơi để các file của video: dict(zh, vi, card (ảnh thẻ gốc), out_dir (video xuất))."""
    video = Path(video)
    d, s = video.parent, video.stem
    if in_project(video):
        return dict(zh=d / f"{s}.srt", vi=d / f"{s}.vi.srt", card=d / f"{s}_the_goc.png", out_dir=d)
    return dict(zh=d / "subtitles" / f"{s}.srt", vi=d / "subtitles" / f"{s}.vi.srt", card=d / "the_chu" / f"{s}.png",
                out_dir=d / "sub_viet")


def card_image(video):
    """Ảnh thẻ đã dịch trong thư mục chung (<tên video>_the_vi.png / .jpg / .webp), mới nhất; không có thì None."""
    video = Path(video)
    if not in_project(video):
        return None
    found = [f for f in (video.parent / f"{video.stem}_the_vi{ext}" for ext in CARD_EXT) if f.is_file()]
    return max(found, key=lambda f: f.stat().st_mtime) if found else None


def keep_card_image(video, image):
    """Chép ảnh thay thế vào thư mục chung thành <tên video>_the_vi.<đuôi> (ảnh cũ khác nội dung thì giữ .bak).
    Video chưa gom hoặc không thấy ảnh thì trả lại đường dẫn cũ."""
    video, src = Path(video), Path(image)
    if not in_project(video) or not src.is_file():
        return src
    dest = video.parent / f"{video.stem}_the_vi{src.suffix.lower()}"
    if dest.exists() and src.resolve() == dest.resolve():
        return dest
    if dest.is_file() and dest.read_bytes() != src.read_bytes():
        backup(dest)
    shutil.copyfile(src, dest)
    return dest


def _own_files(parent, stem, new):
    """Các file đang rải ở chỗ cũ của video `stem` -> [(đường dẫn cũ, tên mới)]."""
    found = []
    subs = parent / "subtitles"
    if subs.is_dir():
        for f in subs.iterdir():                       # gồm cả bản .bak; không dùng glob vì tên video có thể có [ ]
            for tail in (".srt", ".vi.srt"):
                if f.is_file() and (f.name == stem + tail or f.name.startswith(stem + tail + ".bak")):
                    found.append((f, new + f.name[len(stem):]))
    found.append((subs / f"{stem}.nghi.json", f"{new}.nghi.json"))             # câu sub đọc chưa chắc
    found.append((parent / "the_chu" / f"{stem}.png", f"{new}_the_goc.png"))
    found += [(parent / "sub_viet" / f"{stem}{o}.mp4", f"{new}{o}.mp4") for o in OUTPUTS]
    found.append((parent / f"{stem}.json", f"{new}.json"))
    found.append((parent / f"{stem}.txt", f"{new}.txt"))                       # tiêu đề đầy đủ
    found.append((parent / "thumbnails" / f"{stem}.png", f"{new}_thumbnail.png"))
    return [(f, name) for f, name in found if f.is_file()]


def _short_stem(folder, stem, windows=None):
    """Windows chỉ cho đường dẫn dài ~259 ký tự: thư mục sâu thì cắt bớt đuôi tiêu đề (giữ ngày và ID)."""
    if not (os.name == "nt" if windows is None else windows):
        return stem
    room = WINDOWS_PATH - len(str(folder.resolve())) - 1 - LONGEST_TAIL
    if len(stem) <= room:
        return stem
    m = DOUYIN_NAME.fullmatch(stem)
    least = len(m.group(1)) + len(m.group(2)) + 3 if m else 8
    if room < least:
        raise RuntimeError(f"Đường dẫn quá dài để tạo thư mục chung:\n{folder}\n\nHãy chuyển video ra thư mục ngắn hơn.")
    return stem[:room].rstrip(". ")


def _keep_title(video, old_stem):
    """Tên bị rút ngắn thì giữ lại tiêu đề (phần có trong tên cũ) và link gốc ở <tên mới>.txt, nếu chưa có file đó."""
    m = DOUYIN_NAME.fullmatch(old_stem)
    note = video.with_suffix(".txt")
    if m and not note.exists():
        note.write_text(f"{m.group(3)}\n\nhttps://www.douyin.com/video/{m.group(2)}\n", encoding="utf-8")


def shorten(video, log):
    """Rút ngắn tên video và mọi file đi kèm (sub, ảnh thẻ, video đã xuất...) trong thư mục chung của nó.
    -> (đường dẫn video mới, {đường dẫn cũ: đường dẫn mới}). Đổi được hết hoặc không đổi gì (có file đang mở)."""
    video = Path(video)
    stem, new = video.stem, short_name(video.stem)
    if new == stem or not video.is_file():
        return video, {}
    files = [video] + sorted(f for f in video.parent.iterdir()
                             if f != video and f.is_file() and f.name.startswith((stem + ".", stem + "_")))
    pairs = [(f, f.with_name(new + f.name[len(stem):])) for f in files]
    taken = next((b for _, b in pairs if b.exists()), None)
    if taken:
        log(f"Giữ tên cũ vì thư mục đã có file tên ngắn: {taken.name}")
        return video, {}
    done = []
    try:
        for a, b in pairs:
            a.rename(b)
            done.append((a, b))
    except OSError as e:
        for a, b in reversed(done):
            b.rename(a)
        log(f"Chưa rút ngắn được tên file, có thể đang mở trong chương trình khác: {a.name} ({e.strerror}).")
        return video, {}
    target = pairs[0][1]
    _keep_title(target, stem)
    log(f"Đã rút ngắn tên {len(pairs)} file thành: {new}...")
    return target, dict(pairs)


def organize(video, log):
    """Chuyển video cùng phụ đề, ảnh thẻ, video đã xuất của nó vào thư mục chung, đồng thời rút ngắn tên file kiểu cũ
    (đã ở trong thư mục chung thì chỉ rút tên).
    -> (đường dẫn video mới, {đường dẫn cũ: đường dẫn mới}). Video không chuyển được thì không đụng gì."""
    video = Path(video)
    if in_project(video):
        return shorten(video, log)
    if not video.is_file():
        raise RuntimeError("Không thấy video.")
    parent, stem = video.parent, video.stem
    base = folder_name(video)
    folder, n = parent / base, 1
    while folder.is_dir() and any(f.suffix.lower() in VIDEO_EXT for f in folder.iterdir()):
        n += 1                                         # đã có video khác (hoặc bản sao) ở đó: không trộn vào
        folder = parent / f"{base}_{n}"
    new = _short_stem(folder, short_name(stem))
    others = _own_files(parent, stem, new)
    made = not folder.exists()
    folder.mkdir(exist_ok=True)
    target = folder / f"{new}{video.suffix}"
    try:
        video.rename(target)
    except OSError as e:
        if made:
            folder.rmdir()
        raise RuntimeError(f"Không chuyển được video vào thư mục chung:\n{video.name}\n\nCó thể video đang mở trong "
                           f"chương trình khác (VLC, phần mềm dựng video...). Đóng lại rồi bấm làm lại.\n({e.strerror})")
    moved = {video: target}
    for f, name in others:
        dest = folder / name
        if dest.exists():
            log(f"Giữ nguyên chỗ cũ vì thư mục chung đã có file cùng tên: {f}")
            continue
        try:
            f.rename(dest)
            moved[f] = dest
        except OSError as e:
            log(f"CẢNH BÁO: chưa chuyển được {f.name} ({e.strerror}); file vẫn ở chỗ cũ.")
    for old in ("subtitles", "the_chu", "sub_viet", "thumbnails"):      # chỉ bỏ thư mục cũ khi đã trống
        try:
            (parent / old).rmdir()
        except OSError:
            pass
    log(f"Đã chuyển video và {len(moved) - 1} file đi kèm vào thư mục chung: {folder}")
    if new != stem:
        _keep_title(target, stem)
    return target, moved
