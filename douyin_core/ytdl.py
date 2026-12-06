"""Tải video YouTube và TikTok về máy bằng yt-dlp (thư viện tự cài lần đầu), kèm ảnh bìa như các video Douyin.
Không chứa giao diện: dùng chung cho bản máy tính (Tkinter) và bản web.

Tên file: <ngày đăng>_<ID video>_<tiêu đề rút gọn>.mp4, ảnh bìa ở thumbnails/<cùng tên>.png và đã gắn vào file MP4,
tiêu đề đầy đủ + link gốc ghi vào <cùng tên>.txt. Video đã có (cùng ID) thì bỏ qua."""
import glob
import importlib
import re
import sys
from datetime import datetime
from pathlib import Path

from .common import Stopped, need, safe, save_png
from .cover import cover_stream, embed_cover
from .douyin import title_room
from .workspace import OUTPUTS, VIDEO_EXT

QUALITIES = {"Tốt nhất": None, "Tối đa 1080p": 1080, "Tối đa 720p": 720, "Tối đa 480p": 480}
DEFAULT_QUALITY = "Tốt nhất"

LINK = re.compile(r"https?://[^\s<>\"'“”‘’，。]+", re.I)
YOUTUBE = re.compile(r"https?://(?:(?:www|m|music)\.)?(?:youtube\.com/(?:watch\?(?:[^#\s]*?&)?v=|shorts/|live/|embed/)"
                     r"|youtu\.be/)([\w-]{11})(?![\w-])", re.I)
TIKTOK = re.compile(r"https?://(?:www\.|m\.)?tiktok\.com/@[^/\s?#]+/video/(\d{15,22})", re.I)
TIKTOK_SHORT = re.compile(r"https?://(?:(?:vm|vt)\.tiktok\.com/[\w-]+|(?:www\.)?tiktok\.com/t/[\w-]+)", re.I)
MEDIA_EXT = VIDEO_EXT + (".mp3", ".m4a")
SKIP_PARTS = (".part", ".ytdl", ".temp", ".bia.part")


def parse_links(text):
    """Các link YouTube / TikTok trong đoạn chữ (mỗi video một lần, đúng thứ tự dán).
    -> dict(links=[dict(site, id, url)], ignored=[link không phải video lẻ YouTube / TikTok]).
    Link TikTok rút gọn (vm.tiktok.com...) chưa biết ID: id = "" và url giữ nguyên, cần resolve_short()."""
    links, ignored, seen = [], [], set()
    for raw in LINK.findall(text or ""):
        url = raw.rstrip(".,;:)]}>!?")
        m = YOUTUBE.match(url)
        if m:
            site, key, canonical = "youtube", m.group(1), f"https://www.youtube.com/watch?v={m.group(1)}"
        elif TIKTOK.match(url):
            key = TIKTOK.match(url).group(1)
            site, canonical = "tiktok", re.sub(r"[?#].*", "", url)
        elif TIKTOK_SHORT.match(url):
            site, key, canonical = "tiktok", "", TIKTOK_SHORT.match(url).group(0)
        else:
            ignored.append(url)
            continue
        if (site, key or canonical) in seen:
            continue
        seen.add((site, key or canonical))
        links.append(dict(site=site, id=key, url=canonical))
    return dict(links=links, ignored=ignored)


def resolve_short(url, timeout=20):
    """Link TikTok rút gọn -> (ID video, link đầy đủ). Không mở được hoặc không phải video thì (None, url)."""
    import requests
    try:
        r = requests.get(url, allow_redirects=True, timeout=timeout, stream=True,
                         headers={"User-Agent": "Mozilla/5.0 (Windows NT 10.0; Win64; x64) AppleWebKit/537.36 "
                                                "(KHTML, like Gecko) Chrome/124.0 Safari/537.36"})
        final = r.url
        r.close()
    except requests.RequestException:
        return None, url
    m = TIKTOK.match(final)
    return (m.group(1), re.sub(r"[?#].*", "", final)) if m else (None, url)


def format_for(quality):
    """Chuỗi chọn định dạng của yt-dlp: ưu tiên hình H.264 (.mp4) + tiếng AAC để mọi trình xem, phần mềm dựng đều mở được."""
    cap = f"[height<={quality}]" if quality else ""
    return f"bv*{cap}[ext=mp4]+ba[ext=m4a]/bv*{cap}+ba/b{cap}[ext=mp4]/b{cap}"


def ensure_ytdlp(log):
    """Trả về lớp YoutubeDL; chưa có thư viện thì cài (chỉ lần đầu, vài chục giây)."""
    try:
        return importlib.import_module("yt_dlp").YoutubeDL
    except ImportError:
        pass
    from .subtitles import pip_install
    log("Đang cài yt-dlp (thư viện tải YouTube / TikTok, chỉ lần đầu)...")
    if not pip_install(["yt-dlp"], log):
        raise RuntimeError("Cài yt-dlp thất bại. Mở PowerShell chạy: python -m pip install yt-dlp")
    import site
    user_site = site.getusersitepackages()
    if user_site not in sys.path:
        sys.path.append(user_site)
    importlib.invalidate_caches()
    return importlib.import_module("yt_dlp").YoutubeDL


def update_ytdlp(log):
    """YouTube và TikTok đổi cách phát video liên tục: bản yt-dlp cũ sẽ báo lỗi. Cập nhật lên bản mới nhất."""
    from .subtitles import pip_install
    log("Đang cập nhật yt-dlp...")
    if not pip_install(["--upgrade", "yt-dlp"], log):
        raise RuntimeError("Cập nhật yt-dlp thất bại. Mở PowerShell chạy: python -m pip install --upgrade yt-dlp")
    for name in [m for m in sys.modules if m == "yt_dlp" or m.startswith("yt_dlp.")]:
        del sys.modules[name]                                # lần tải sau dùng bản vừa cập nhật
    importlib.invalidate_caches()
    version = importlib.import_module("yt_dlp.version").__version__
    log(f"yt-dlp đã ở bản {version}.")
    return version


def explain_error(message):
    """Lỗi của yt-dlp (tiếng Anh, dài) -> một câu tiếng Việt cho biết nên làm gì."""
    text = re.sub(r"\x1b\[[0-9;]*m", "", str(message)).replace("ERROR: ", "").strip()
    low = text.lower()
    if "not a bot" in low:
        why = "YouTube đang bắt xác nhận không phải robot với máy này. Đợi một lúc rồi thử lại, hoặc bấm 'Cập nhật yt-dlp'."
    elif "private" in low or "unavailable" in low or "removed" in low or "deleted" in low or "not exist" in low:
        why = "Video riêng tư, đã bị xóa hoặc không xem được ở khu vực này."
    elif "sign in" in low or "log in" in low or "login" in low:
        why = "Video cần đăng nhập (giới hạn tuổi, thành viên...). Tool chưa tải được loại này."
    elif "live" in low and "stream" in low:
        why = "Đây là video đang phát trực tiếp; đợi phát xong rồi tải."
    elif "ffmpeg" in low:
        why = "Thiếu ffmpeg để ghép hình và tiếng."
    else:
        why = "Thử bấm 'Cập nhật yt-dlp' rồi tải lại (YouTube và TikTok hay đổi cách phát video)."
    return f"{why}\n      Chi tiết: {text[:300]}"


def video_name(info, room=60):
    """Tên file không đuôi: <ngày đăng>_<ID>_<tiêu đề rút gọn>. Bỏ hashtag khỏi tiêu đề (TikTok toàn hashtag)."""
    date = str(info.get("upload_date") or "")
    if not re.fullmatch(r"\d{8}", date):
        stamp = info.get("timestamp") or info.get("release_timestamp")
        date = datetime.fromtimestamp(stamp).strftime("%Y%m%d") if stamp else datetime.now().strftime("%Y%m%d")
    title = re.sub(r"#\S+", " ", info.get("title") or "")
    title = " ".join(safe(title, room).split()).strip(". _") or "video"
    if f"_{title}".endswith(OUTPUTS):                        # không để trùng đuôi của video đã xuất (_vi, _thuyetminh)
        title += " goc"
    return f"{date}_{info['id']}_{title}"


def find_existing(out, key):
    """File đã tải của video có ID `key` (trong `out` hoặc thư mục con ngay dưới), hoặc None."""
    out = Path(out)
    if not key or not out.is_dir():
        return None
    for folder in [out] + sorted(d for d in out.iterdir() if d.is_dir()):
        for f in folder.glob(f"*_{glob.escape(key)}_*"):
            if f.suffix.lower() in MEDIA_EXT and not any(p in f.name for p in SKIP_PARTS) \
                    and f.is_file() and f.stat().st_size > 0:
                return f
    return None


def _template(path):
    """Đường dẫn file đích -> mẫu tên của yt-dlp (dấu % trong tên phải viết đôi, phần đuôi để yt-dlp điền)."""
    return str(path).replace("%", "%%") + ".%(ext)s"


def _find_output(folder, name):
    found = [f for f in Path(folder).glob(f"{glob.escape(name)}.*")
             if f.suffix.lower() in MEDIA_EXT and not any(p in f.name for p in SKIP_PARTS)]
    return max(found, key=lambda f: f.stat().st_mtime) if found else None


class _Quiet:
    """Nhật ký của yt-dlp: chỉ cho cảnh báo / lỗi đi qua, bỏ các dòng tiến độ ồn ào."""

    def __init__(self, log):
        self.log = log

    def debug(self, msg):
        pass

    def info(self, msg):
        pass

    def warning(self, msg):
        text = re.sub(r"\x1b\[[0-9;]*m", "", str(msg)).replace("WARNING: ", "").strip()
        if text and "ffmpeg" not in text.lower():
            self.log(f"   (yt-dlp) {text[:200]}")

    def error(self, msg):
        pass                                                  # lỗi đã được ném ra, báo ở chỗ gọi


def _save_thumbnail(thumbs, name):
    """Ảnh bìa yt-dlp vừa tải (webp / jpg) -> PNG cùng tên; trả đường dẫn PNG, không có thì None."""
    png = thumbs / f"{name}.png"
    for f in sorted(thumbs.glob(f"{glob.escape(name)}.*")):
        if f.suffix.lower() == ".png":
            continue
        try:
            save_png(f, png)
        finally:
            f.unlink(missing_ok=True)
    return png if png.is_file() else None


def save_note(video, info, url):
    """Tiêu đề đầy đủ, mô tả và link gốc ghi vào <tên video>.txt cạnh video; đã có thì giữ nguyên."""
    note = Path(video).with_suffix(".txt")
    title = (info.get("title") or "").strip()
    desc = (info.get("description") or "").strip()
    if note.exists() or not (title or desc):
        return
    parts = [title] + ([desc] if desc and desc != title else []) + [info.get("webpage_url") or url]
    note.write_text("\n\n".join(p for p in parts if p) + "\n", encoding="utf-8")


def run_download(cfg, log, prog, stop, ydl_class=None):
    """Tải các link YouTube / TikTok trong cfg["text"] vào thư mục cfg["out"].
    cfg: text, out, quality (khóa của QUALITIES), by_channel (mỗi kênh một thư mục con).
    -> dict(files=[file video trên máy, kể cả video đã có], failed=[link lỗi], summary=câu kết quả)."""
    found = parse_links(cfg["text"])
    links = found["links"]
    for url in found["ignored"]:
        log(f"Bỏ qua (không phải link video lẻ YouTube / TikTok): {url}")
    if not links:
        raise RuntimeError("Chưa nhận ra link YouTube hoặc TikTok nào. Dán link từng video (không phải link kênh).")
    need("ffmpeg")
    out = Path(cfg["out"]).expanduser()
    out.mkdir(parents=True, exist_ok=True)
    quality = QUALITIES.get(cfg.get("quality", DEFAULT_QUALITY))
    Downloader = ydl_class or ensure_ytdlp(log)
    total = len(links)
    state = {"index": 0}

    def hook(d):
        if stop.is_set():
            raise Stopped()
        if d.get("status") == "downloading":
            size = d.get("total_bytes") or d.get("total_bytes_estimate") or 0
            frac = min(1.0, (d.get("downloaded_bytes") or 0) / size) if size else 0.0
            prog(int(((state["index"] - 1) + frac) * 100), total * 100)

    params = dict(quiet=True, no_warnings=False, noplaylist=True, format=format_for(quality), merge_output_format="mp4",
                  writethumbnail=True, progress_hooks=[hook], logger=_Quiet(log), retries=5, fragment_retries=5,
                  concurrent_fragment_downloads=4, noprogress=True, overwrites=False)
    files, failed, done, skipped = [], [], 0, 0
    log(f"Bắt đầu tải {total} video vào {out}")
    prog(0, total * 100)
    with Downloader(params) as ydl:
        for i, link in enumerate(links, 1):
            if stop.is_set():
                raise Stopped()
            state["index"] = i
            url, key, tag = link["url"], link["id"], f"[{i}/{total}]"
            try:
                if not key:                                   # link rút gọn: mở ra mới biết ID
                    key, url = resolve_short(url)
                    if not key:
                        raise RuntimeError("Link TikTok rút gọn này không dẫn tới video nào (hết hạn hoặc là link kênh).")
                have = find_existing(out, key)
                if have:
                    log(f"{tag} bỏ qua (đã có): {have.name}")
                    files.append(have)
                    skipped += 1
                    continue
                info = ydl.extract_info(url, download=False, process=False)
                if info.get("_type") in ("playlist", "multi_video") or not info.get("id"):
                    raise RuntimeError("Link này là danh sách / kênh, không phải một video.")
                if info.get("is_live"):
                    raise RuntimeError("Video đang phát trực tiếp, chưa tải được.")
                folder = out
                if cfg.get("by_channel"):
                    owner = info.get("channel") or info.get("uploader") or info.get("uploader_id")
                    folder = out / " ".join(safe(owner, 40).split()).strip(". _") if owner else out
                name = video_name(info, title_room(folder))
                folder.mkdir(parents=True, exist_ok=True)
                thumbs = folder / "thumbnails"
                thumbs.mkdir(exist_ok=True)
                ydl.params["outtmpl"] = {**(ydl.params.get("outtmpl") or {}), "default": _template(folder / name),
                                         "thumbnail": _template(thumbs / name)}
                log(f"{tag} đang tải: {name}")
                ydl.process_ie_result(info, download=True)
                video = _find_output(folder, name)
                if not video or video.stat().st_size == 0:
                    raise RuntimeError("yt-dlp báo xong nhưng không thấy file video.")
                thumb = _save_thumbnail(thumbs, name)
                save_note(video, info, url)
                if thumb and video.suffix.lower() == ".mp4":
                    try:                                      # Explorer / web hiện đúng ảnh bìa của video gốc
                        if cover_stream(video) is None:
                            embed_cover(video, thumb, log, stop)
                    except Stopped:
                        raise
                    except Exception as e:
                        log(f"   không gắn được ảnh bìa vào {video.name}: {e}")
                log(f"{tag} đã tải: {video.name} ({video.stat().st_size / 1048576:.1f} MB)")
                files.append(video)
                done += 1
            except Stopped:
                raise
            except Exception as e:
                if stop.is_set():
                    raise Stopped()
                log(f"{tag} LỖI {link['url']}: {explain_error(e)}")
                failed.append(link["url"])
            finally:
                prog(i * 100, total * 100)
    parts = [f"Đã tải {done} video"]
    if skipped:
        parts.append(f"{skipped} video đã có từ trước")
    if failed:
        parts.append(f"{len(failed)} video lỗi (xem nhật ký)")
    return dict(files=files, failed=failed, summary=", ".join(parts) + f".\nThư mục: {out}")
