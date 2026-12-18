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


# ---- Tên file trong thư mục riêng của 1 video (từ 9.0.0): <ngày đăng>_<ID>_<loại>_<tên truyện>.<đuôi> ----
# vd 20261206_7716133654132575542_videoGoc_一副29块9的情侣手铐.mp4, ..._sub_....srt, ..._vi_thuyetminh_....mp4.
# Video tên kiểu cũ (<ngày>_<ID>_<tên>.mp4, file đi kèm thêm đuôi: .srt, .vi.srt, _thumbnail.png...) vẫn dùng kiểu cũ.
KINDS = {                     # loại -> (đuôi mặc định của kiểu mới, phần nối sau tên video kiểu cũ)
    "videoGoc": (".mp4", ".mp4"),
    "sub": (".srt", ".srt"),                    # sub tiếng Trung
    "subViet": (".srt", ".vi.srt"),             # sub tiếng Việt
    "thumbnail": (".png", "_thumbnail.png"),    # ảnh bìa gốc
    "the_goc": (".png", "_the_goc.png"),        # ảnh thẻ chữ mở đầu cắt từ video
    "the_vi": (".png", "_the_vi.png"),          # ảnh thẻ đã dịch (đuôi theo ảnh chọn)
    "tieuDe": (".txt", ".txt"),                 # tiêu đề đầy đủ + link gốc
    "nghi": (".json", ".nghi.json"),            # câu sub đọc chưa chắc
    "info": (".json", ".json"),                 # thông tin video lúc tải (tab 1)
    "vi": (".mp4", "_vi.mp4"),                  # video xuất: chèn sub Việt
    "thuyetminh": (".mp4", "_thuyetminh.mp4"),  # video xuất: thuyết minh
    "vi_thuyetminh": (".mp4", "_vi_thuyetminh.mp4"),
}
OUTPUT_KINDS = ("vi_thuyetminh", "vi", "thuyetminh")         # thứ tự ưu tiên khi chọn bản để đăng
_KIND_ALT = "|".join(sorted(KINDS, key=len, reverse=True))   # dài trước: vi_thuyetminh trước vi, subViet trước sub
NEW_NAME = re.compile(rf"(\d{{8}}_\d{{6,21}})_({_KIND_ALT})_(.*)", re.S)


def parse_name(stem):
    """Tên kiểu mới -> (gốc "<ngày>_<ID>", loại, tên truyện); không phải kiểu mới -> None."""
    m = NEW_NAME.fullmatch(stem or "")
    return m.groups() if m else None


def is_new_video(video):
    """Video gốc đặt tên kiểu mới (…_videoGoc_…)."""
    got = parse_name(Path(video).stem)
    return bool(got and got[1] == "videoGoc")


def name_for(video, kind, ext=None):
    """Đường dẫn file loại `kind` (xem KINDS) đi kèm video gốc `video`, cùng thư mục. Video kiểu mới:
    <gốc>_<loại>_<tên truyện><đuôi>; video kiểu cũ: <tên video><phần nối cũ> (ext đổi đuôi ảnh nếu cần)."""
    video = Path(video)
    new_ext, old_tail = KINDS[kind]
    got = parse_name(video.stem)
    if got and got[1] == "videoGoc":
        return video.with_name(f"{got[0]}_{kind}_{got[2]}{ext or new_ext}")
    if ext and old_tail.endswith(new_ext):
        old_tail = old_tail[:-len(new_ext)] + ext
    return video.with_name(video.stem + old_tail)


def output_kind(stem):
    """Video đã xuất thì trả loại ("vi_thuyetminh" | "vi" | "thuyetminh"), không thì None (cả hai kiểu tên)."""
    got = parse_name(stem)
    if got:
        return got[1] if got[1] in OUTPUT_KINDS else None
    return next((k for k in OUTPUT_KINDS if stem.endswith("_" + k)), None)


def is_output(path):
    """File video đã xuất (chèn sub / thuyết minh), không phải video gốc."""
    return output_kind(Path(path).stem) is not None


def base_stem(stem):
    """Tên (không đuôi) của video GỐC ứng với một bản đã xuất / file đi kèm: "abc_vi_thuyetminh" -> "abc";
    "<gốc>_vi_thuyetminh_<tên>" -> "<gốc>_videoGoc_<tên>". Video gốc thì giữ nguyên."""
    got = parse_name(stem)
    if got:
        return f"{got[0]}_videoGoc_{got[2]}"
    kind = output_kind(stem)
    return stem[:-len(kind) - 1] if kind else stem


def new_names(video):
    """Video gốc kiểu cũ (có ID trong tên) + các file đi kèm nằm cùng thư mục -> [(file, tên mới kiểu mới)].
    File không bắt đầu bằng tên video (bạn tự đặt) không đổi. Video không có ID trong tên, hoặc đã kiểu mới -> []."""
    video = Path(video)
    m = DOUYIN_NAME.fullmatch(video.stem)
    if not m or is_new_video(video) or output_kind(video.stem):
        return []
    date, number, title = m.groups()
    base, short = f"{date}_{number}", short_title(title)
    if f"_{short}".endswith(tuple("_" + k for k in KINDS)):    # tên truyện trùng tên loại: thêm chữ cho khỏi nhầm
        short += " goc"
    stem = video.stem
    rules = [(".vi.srt", "subViet", ".srt"), (".srt", "sub", ".srt"), (".nghi.json", "nghi", ".json"), (".json", "info", ".json"),
             (".txt", "tieuDe", ".txt"), ("_thumbnail.", "thumbnail", "."), ("_the_goc.", "the_goc", "."),
             ("_the_vi.", "the_vi", "."), ("_vi_thuyetminh.", "vi_thuyetminh", "."),
             ("_thuyetminh.", "thuyetminh", "."), ("_vi.", "vi", ".")]
    out = []
    for f in sorted(video.parent.iterdir()):
        if not f.is_file() or not f.name.startswith(stem):
            continue
        rest = f.name[len(stem):]
        if f == video:
            out.append((f, f"{base}_videoGoc_{short}{video.suffix}"))
            continue
        for old, kind, keep in rules:
            if rest.startswith(old):
                out.append((f, f"{base}_{kind}_{short}{keep}{rest[len(old):]}"))   # giữ phần sau (.bak2, đuôi ảnh)
                break
    return out


def story_title(text):
    """Tên truyện trong tiêu đề: chữ trong 《》 (bỏ tên bộ truyện nếu còn tên khác), không có thì cụm chữ đầu tiên.
    Đưa cả tên file do tool tải (<ngày>_<ID>_<tiêu đề>) thì chỉ xét phần tiêu đề."""
    got = parse_name(text or "")
    named = DOUYIN_NAME.fullmatch(text or "")
    if got:
        text = got[2]
    elif named:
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
    if not m or parse_name(stem) or stem.endswith(OUTPUTS):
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
    return bool(PROJECT_DIR.fullmatch(video.parent.name)) or is_new_video(video) or \
        any((video.parent / f"{video.stem}{tail}").is_file() for tail in FLAT)


def places(video):
    """Nơi để các file của video: dict(zh, vi, card (ảnh thẻ gốc), out_dir (video xuất))."""
    video = Path(video)
    d, s = video.parent, video.stem
    if in_project(video):
        return dict(zh=name_for(video, "sub"), vi=name_for(video, "subViet"), card=name_for(video, "the_goc"), out_dir=d)
    return dict(zh=d / "subtitles" / f"{s}.srt", vi=d / "subtitles" / f"{s}.vi.srt", card=d / "the_chu" / f"{s}.png",
                out_dir=d / "sub_viet")


def card_image(video):
    """Ảnh thẻ đã dịch trong thư mục chung (<tên video>_the_vi.png / .jpg / .webp), mới nhất; không có thì None."""
    video = Path(video)
    if not in_project(video):
        return None
    found = [f for f in (name_for(video, "the_vi", ext) for ext in CARD_EXT) if f.is_file()]
    return max(found, key=lambda f: f.stat().st_mtime) if found else None


def keep_card_image(video, image):
    """Chép ảnh thay thế vào thư mục chung thành <tên video>_the_vi.<đuôi> (ảnh cũ khác nội dung thì giữ .bak).
    Video chưa gom hoặc không thấy ảnh thì trả lại đường dẫn cũ."""
    video, src = Path(video), Path(image)
    if not in_project(video) or not src.is_file():
        return src
    dest = name_for(video, "the_vi", src.suffix.lower())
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
    note = name_for(video, "tieuDe")
    if m and not note.exists():
        note.write_text(f"{m.group(3)}\n\nhttps://www.douyin.com/video/{m.group(2)}\n", encoding="utf-8")


def shorten(video, log):
    """Đổi video (đang nằm trong thư mục chung) và mọi file đi kèm sang tên kiểu mới
    <ngày>_<ID>_<loại>_<tên truyện ngắn> (videoGoc, sub, subViet, thumbnail, the_goc, the_vi, tieuDe, vi_thuyetminh...).
    -> (đường dẫn video mới, {đường dẫn cũ: đường dẫn mới}). Đổi được hết hoặc không đổi gì (có file đang mở).
    Video không có ID trong tên (không do tool tải) hoặc đã đổi rồi thì giữ nguyên."""
    video = Path(video)
    pairs = [(f, f.with_name(name)) for f, name in new_names(video)] if video.is_file() else []
    pairs = [(a, b) for a, b in pairs if a != b]
    if not pairs:
        return video, {}
    taken = next((b for _, b in pairs if b.exists()), None)
    if taken:
        log(f"Giữ tên cũ vì thư mục đã có file tên mới: {taken.name}")
        return video, {}
    done = []
    try:
        for a, b in pairs:
            a.rename(b)
            done.append((a, b))
    except OSError as e:
        for a, b in reversed(done):
            b.rename(a)
        log(f"Chưa đổi được tên file, có thể đang mở trong chương trình khác: {a.name} ({e.strerror}).")
        return video, {}
    target = dict(pairs)[video]
    _keep_title(target, video.stem)
    log(f"Đã đổi {len(pairs)} file sang tên mới: {target.name}")
    try:
        from .phieu import note
        note(target, f"Đổi {len(pairs)} file sang tên mới (…_videoGoc_…, …_sub_…, …_thumbnail_…)")
    except Exception:
        pass
    return target, dict(pairs)


def organize(video, log):
    """Chuyển video cùng phụ đề, ảnh thẻ, video đã xuất của nó vào thư mục chung, đồng thời rút ngắn tên file kiểu cũ
    (đã ở trong thư mục chung thì chỉ rút tên).
    -> (đường dẫn video mới, {đường dẫn cũ: đường dẫn mới}). Video không chuyển được thì không đụng gì."""
    video = Path(video)
    if in_project(video):
        final, renamed = shorten(video, log)
        _cover_folder(final)
        return final, renamed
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
    final, renamed = shorten(target, log)                # đổi luôn sang tên kiểu mới trong thư mục chung
    if renamed:
        moved = {old: renamed.get(now, now) for old, now in moved.items()}
    _cover_folder(final)
    return final, moved


def _cover_folder(video):
    """Lấy ảnh bìa của video làm hình đại diện của thư mục chung (Windows Explorer)."""
    try:
        from .cover import folder_icon
        thumb = name_for(video, "thumbnail")
        if thumb.is_file():
            folder_icon(Path(video).parent, thumb)
    except Exception:
        pass


def _original(folder):
    """Video GỐC duy nhất trong thư mục riêng của 1 video (bỏ video đã xuất, file đang ghi dở), hoặc None."""
    videos = [f for f in Path(folder).iterdir() if f.is_file() and f.suffix.lower() in VIDEO_EXT
              and ".part" not in f.name and not is_output(f)]
    return videos[0] if len(videos) == 1 else None


def _thumb_of(video):
    """Ảnh bìa đi kèm video (tên mới hoặc cũ); không có file mà video có gắn bìa thì chép bìa ra file thumbnail."""
    from .cover import extract_cover, sidecar
    found = sidecar(video)
    if found:
        return found
    try:
        return extract_cover(video, name_for(video, "thumbnail"))
    except Exception:
        return None


def tidy_folders(root, log, dry=False):
    """Sắp xếp lại thư mục video có sẵn trong `root` (và trong các thư mục kênh ngay bên trong nó):
    - thư mục riêng của từng video: đổi video + file đi kèm sang tên kiểu mới (shorten), lấy ảnh bìa video làm ảnh
      thư mục;
    - thư mục kênh: lấy ảnh bìa video đăng mới nhất (tên file bắt đầu bằng ngày đăng) làm ảnh thư mục.
    dry=True: chỉ ghi nhật ký sẽ làm gì. -> dict(renamed, covered, skipped)."""
    from .cover import folder_icon
    root = Path(root).expanduser()
    if not root.is_dir():
        raise RuntimeError(f"Không thấy thư mục {root}.")
    renamed = covered = skipped = 0
    tops = sorted(d for d in root.iterdir() if d.is_dir())
    singles, channels = [], []
    for d in tops:
        if PROJECT_DIR.fullmatch(d.name):
            singles.append(d)
        else:
            channels.append(d)
            singles += sorted(x for x in d.iterdir() if x.is_dir() and PROJECT_DIR.fullmatch(x.name))
    for d in singles:
        video = _original(d)
        if not video:
            skipped += 1
            log(f"Bỏ qua {d.name}: không có đúng 1 video gốc trong thư mục.")
            continue
        pairs = new_names(video)
        if pairs and dry:
            log(f"{d.name}: sẽ đổi {len(pairs)} file sang tên mới, vd {video.name} -> {pairs[0][1]}")
        elif pairs:
            video, done = shorten(video, log)
            renamed += bool(done)
        if dry:
            continue
        thumb = _thumb_of(video)
        if thumb and folder_icon(d, thumb, log):
            covered += 1
    for d in channels:
        thumbs = [f for f in (d / "thumbnails").glob("*.png")] if (d / "thumbnails").is_dir() else []
        for x in d.iterdir():
            if x.is_dir() and PROJECT_DIR.fullmatch(x.name):
                v = _original(x)
                t = sidecar_safe(v) if v else None
                if t:
                    thumbs.append(t)
        if not thumbs:
            continue
        newest = max(thumbs, key=lambda f: f.name)            # tên bắt đầu bằng ngày đăng: lớn nhất = mới nhất
        if dry:
            log(f"{d.name}: ảnh thư mục lấy từ {newest.name}")
        elif folder_icon(d, newest, log):
            covered += 1
    if not dry:
        log(f"Đã đổi tên {renamed} thư mục video, đặt ảnh bìa cho {covered} thư mục, bỏ qua {skipped}.")
    return dict(renamed=renamed, covered=covered, skipped=skipped)


def sidecar_safe(video):
    from .cover import sidecar
    try:
        return sidecar(video)
    except Exception:
        return None
