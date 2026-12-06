"""Gửi video kèm thumbnail từ máy tính lên máy chủ (bản web), và phần máy chủ nhận file. Không có giao diện.

Hai đường gửi: qua SSH cổng 22 (sshupload.py, đăng nhập bằng khóa SSH), hoặc qua địa chỉ trang web, chia khúc nhỏ,
kèm "mã tải lên" lấy trên web. Đứt mạng thì gửi tiếp từ chỗ dở.
Trên máy chủ, file nằm trong <thư mục media>/<thư mục chọn, mặc định video_le>/[thư mục kênh]/, thumbnail trong
thumbnails/ cạnh đó."""
import ipaddress
import re
import shutil
import tempfile
import time
from pathlib import Path, PurePosixPath
from urllib.parse import urlsplit

from .common import Stopped
from .cover import extract_cover, sidecar
from .douyin import is_channel_folder

DEFAULT_FOLDER = "video_le"
HEADER = "x-dt-upload"
VIDEO_EXT = (".mp4", ".mov", ".mkv", ".webm")
IMAGE_EXT = (".png", ".jpg", ".jpeg")
VIDEO_MAX = 4 * 1024 ** 3
IMAGE_MAX = 20 * 1024 ** 2
CHUNK = 8 * 1024 ** 2                 # Cloudflare chặn yêu cầu > 100 MB nên phải chia khúc
CHUNK_MAX = 32 * 1024 ** 2
NAME_BYTES = 200                      # Linux giới hạn tên file 255 byte; tên tiếng Trung mỗi chữ 3 byte
PORT = 8600                           # cổng bản web, dùng khi người dùng chỉ gõ IP
TAILNET = ipaddress.ip_network("100.64.0.0/10")    # địa chỉ Tailscale: đường truyền đã được Tailscale mã hóa


# ---------------------------------------------------------------- phần máy chủ
def safe_name(text, limit=NAME_BYTES):
    """Một đoạn tên file an toàn: không dấu gạch đường dẫn, không ký tự lạ, không bắt đầu bằng dấu chấm, vừa giới hạn."""
    text = re.sub(r'[\x00-\x1f\x7f<>:"/\\|?*]', "_", text or "")
    text = text.encode("utf-8", "ignore")[:limit].decode("utf-8", "ignore")
    return text.strip().strip(".").strip()


def folders(base):
    """Các thư mục trên máy chủ nhận được file; video_le đứng đầu."""
    base = Path(base)
    found = sorted(p.name for p in base.iterdir() if p.is_dir() and not p.name.startswith(".")) if base.is_dir() else []
    return [DEFAULT_FOLDER] + [n for n in found if n != DEFAULT_FOLDER]


def relative(folder, channel, name, total):
    """Chỗ đặt file gửi lên, tính từ thư mục gốc: <thư mục>/[kênh]/[thumbnails]/<tên>. Tên gửi lên được làm sạch."""
    folder = folder or DEFAULT_FOLDER
    if safe_name(folder, 240) != folder:
        raise ValueError(f"Tên thư mục '{folder}' không hợp lệ.")
    if "/" in (name or "") or "\\" in name:
        raise ValueError("Tên file không hợp lệ.")
    ext = Path(name).suffix.lower()
    if ext not in VIDEO_EXT + IMAGE_EXT:
        raise ValueError("Chỉ nhận video (.mp4 .mov .mkv .webm) và thumbnail (.png .jpg).")
    if not 0 < total <= (VIDEO_MAX if ext in VIDEO_EXT else IMAGE_MAX):
        raise ValueError("File rỗng hoặc quá lớn.")
    stem = safe_name(Path(name).stem) or "video"
    channel = safe_name(channel or "", 240)
    parts = [folder]
    if channel and is_channel_folder(channel):
        parts.append(channel)
    if ext in IMAGE_EXT:
        parts.append("thumbnails")
    return PurePosixPath(*parts, f"{stem}{ext}")


def target(base, folder, channel, name, total):
    """Nơi đặt file trên máy chủ web. Tên gửi lên không bao giờ được đưa file ra ngoài thư mục đã chọn."""
    folder = folder or DEFAULT_FOLDER
    if folder not in folders(base):
        raise ValueError(f"Máy chủ không có thư mục '{folder}'.")
    path = Path(base) / relative(folder, channel, name, total)
    if Path(base).resolve() not in path.resolve().parents:
        raise ValueError("Đường dẫn không hợp lệ.")
    return path


def status(base, folder, channel, name, total):
    """Máy chủ đã có file này chưa -> dict(done, offset: số byte đã nhận dở, rel)."""
    path = target(base, folder, channel, name, total)
    part = path.with_name(path.name + ".part")
    done = path.is_file() and path.stat().st_size == total
    have = part.stat().st_size if part.is_file() else 0
    return dict(done=done, offset=total if done else (have if have <= total else 0),
                rel=path.relative_to(base).as_posix())


def receive(base, folder, channel, name, offset, total, data):
    """Ghi một khúc; đủ thì mới đổi sang tên thật. -> dict(received, done, rel)."""
    path = target(base, folder, channel, name, total)
    if len(data) > CHUNK_MAX or offset < 0 or offset + len(data) > total:
        raise ValueError("Khúc dữ liệu không hợp lệ.")
    path.parent.mkdir(parents=True, exist_ok=True)
    part = path.with_name(path.name + ".part")
    have = part.stat().st_size if part.is_file() else 0
    if offset and offset != have:
        raise ValueError("Mất đồng bộ khi tải lên, hãy gửi lại.")
    with open(part, "ab" if offset else "wb") as f:
        f.write(data)
    done = offset + len(data) == total
    if done:
        part.replace(path)
    return dict(received=offset + len(data), done=done, rel=path.relative_to(base).as_posix())


# ---------------------------------------------------------------- phần máy tính
def is_home(host):
    """Máy trong mạng nhà hoặc Tailscale (gửi thẳng bằng http được)."""
    try:
        ip = ipaddress.ip_address(host)
    except ValueError:
        return host == "localhost" or host.endswith(".local")
    return ip.is_private or ip in TAILNET


def server_url(text):
    """Địa chỉ máy chủ từ chữ người dùng dán vào (bỏ phần đường dẫn). Chỉ gõ IP mạng nhà / Tailscale thì hiểu là
    http cổng 8600; tên miền thì https. Địa chỉ ngoài mạng nhà bắt buộc https."""
    text = (text or "").strip()
    if not text:
        raise RuntimeError("Chưa nhập địa chỉ trang web của máy chủ.")
    bare = "://" not in text
    try:
        parts = urlsplit("//" + text if bare else text)
        host, port = parts.hostname or "", parts.port
    except ValueError:
        host = ""
    if not host or "@" in parts.netloc or not (bare or parts.scheme in ("http", "https")):
        raise RuntimeError("Địa chỉ máy chủ không hợp lệ. Ví dụ: https://ten-mien-cua-ban hoặc IP của server.")
    home = is_home(host)
    scheme = ("http" if home else "https") if bare else parts.scheme
    if scheme == "http" and not home:
        raise RuntimeError("Địa chỉ ngoài mạng nhà phải dùng https:// để không lộ mã tải lên.")
    return f"{scheme}://{parts.netloc}" + (f":{PORT}" if bare and home and port is None else "")


class _Retry(Exception):
    pass


def _call(session, method, url, **kw):
    """Một yêu cầu tới máy chủ -> JSON. Lỗi tạm thời (mạng, 5xx) ném _Retry; lỗi hẳn ném RuntimeError tiếng Việt."""
    import requests
    try:
        r = session.request(method, url, timeout=(15, 180), allow_redirects=False, **kw)
    except requests.RequestException as e:
        raise _Retry(f"Không nối được tới máy chủ ({type(e).__name__}).")
    try:
        body = r.json()
    except ValueError:
        body = None
    if r.status_code == 200 and isinstance(body, dict):
        return body
    message = str((body or {}).get("error") or (body or {}).get("detail") or "") if isinstance(body, dict) else ""
    if r.status_code >= 500:
        raise _Retry(f"Máy chủ báo lỗi {r.status_code}. {message}".strip())
    if "đăng nhập quản trị" in message or r.status_code == 404:
        raise RuntimeError("Máy chủ chưa nhận được file bằng mã: hãy cập nhật bản web trên máy chủ lên bản mới nhất.")
    raise RuntimeError(message or f"Máy chủ từ chối (HTTP {r.status_code}). Kiểm tra lại địa chỉ; nếu qua Cloudflare "
                                  "thì có thể bị chặn ở đó.")


def is_token(text):
    """Có dáng mã tải lên không (web tạo mã dài 32 ký tự). Mật khẩu gõ nhầm vào ô mã thì không được gửi đi hay lưu lại."""
    text = (text or "").strip()
    return len(text) >= 24 and text.isascii() and not any(c.isspace() for c in text)


def _session(token):
    import requests
    if not is_token(token):
        raise RuntimeError("Chưa có mã tải lên, hoặc đó không phải mã. Mã là chuỗi dài chép ở trang web, tab '1b. Video "
                           "lẻ' (không phải mật khẩu đăng nhập).")
    token = token.strip()
    s = requests.Session()
    s.headers.update({HEADER: token, "User-Agent": "DouyinTool"})
    return s


def _ping(session, base):
    try:
        return _call(session, "GET", base + "/api/up/ping")
    except _Retry as e:
        more = ""
        if is_home(urlsplit(base).hostname):
            more = ("\n\nGửi thẳng bằng IP: kiểm tra Tailscale (hoặc mạng nhà) đang bật ở cả hai máy, và server đã mở "
                    "cổng cho đường đó (docs/HUONG_DAN.md, mục 'Gửi video lên server').")
        raise RuntimeError(f"{e}{more}")


class WebLink:
    """Gửi qua trang web bằng mã tải lên. cfg: url, token."""

    def __init__(self, cfg):
        self.base, self.session = server_url(cfg.get("url")), _session(cfg.get("token"))

    def ping(self):
        return _ping(self.session, self.base)

    def status(self, query, stop=None):
        return _call(self.session, "GET", self.base + "/api/up/status", params=query)

    def push(self, query, path, offset, sent, stop):
        """Gửi một khúc -> dict(received, done)."""
        with open(path, "rb") as f:
            f.seek(offset)
            data = f.read(CHUNK)
        answer = _call(self.session, "POST", self.base + "/api/up/chunk", params=dict(query, offset=offset), data=data,
                       headers={"Content-Type": "application/octet-stream"})
        sent(answer["received"])
        return answer


def _link(cfg):
    if cfg.get("method") == "ssh":
        from .sshupload import SshLink
        return SshLink(cfg)
    return WebLink(cfg)


def check(cfg):
    """Thử kết nối theo cfg["method"] ("ssh" hoặc "web") -> dict(folders[, version])."""
    return _link(cfg).ping()


def connect(url, token):
    """Thử kết nối qua trang web -> dict(version, folders)."""
    return check(dict(url=url, token=token))


def find_videos(folder, depth=3):
    """Mọi video trong thư mục và các thư mục con (cả bản đã gắn sub / thuyết minh), bỏ file đang ghi dở."""
    found = []

    def walk(d, left):
        for p in sorted(d.iterdir()):
            if p.is_dir():
                if left > 0 and not p.name.startswith("."):
                    walk(p, left - 1)
            elif p.suffix.lower() in VIDEO_EXT and not p.stem.endswith(".part"):
                found.append(p)

    walk(Path(folder), depth)
    return found


def channel_folder(video):
    """Tên thư mục kênh chứa video trên máy (để máy chủ xếp theo kênh y như vậy), hoặc ""."""
    video = Path(video)
    return next((p.name for p in (video.parent, video.parent.parent) if is_channel_folder(p.name)), "")


def _send(link, folder, channel, path, name, sent, log, stop, wait):
    """Gửi một file, tiếp tục từ chỗ máy chủ đang có. sent(byte đã nằm trên máy chủ). -> True nếu có gửi."""
    total = path.stat().st_size
    query = dict(folder=folder, channel=channel, name=name, total=total)
    failures, offset = 0, None
    while True:
        if stop.is_set():
            raise Stopped()
        try:
            if offset is None:                                  # lúc đầu và sau mỗi lỗi: hỏi lại máy chủ đang có gì
                state = link.status(query, stop)
                if state["done"]:
                    sent(total)
                    return False
                offset = state["offset"]
            if offset >= total:
                offset = 0                                      # file dở trên máy chủ đủ byte mà chưa xong: gửi lại
            answer = link.push(query, path, offset, sent, stop)
            if answer["done"]:
                return True
            if answer["received"] <= offset:
                raise _Retry("Máy chủ không nhận thêm dữ liệu.")
            offset, failures = answer["received"], 0
        except _Retry as e:
            failures += 1
            if failures >= 5:
                raise RuntimeError(f"{e}\n\nĐã thử {failures} lần. Bấm gửi lại sau: file dở sẽ được gửi tiếp.")
            log(f"   {e} Thử lại lần {failures + 1}...")
            wait(2 * failures)
            offset = None


def run_upload(cfg, log, prog, stop, wait=time.sleep):
    """cfg: method ("ssh" hoặc "web"), url, folder (mặc định video_le), videos (danh sách đường dẫn); ssh: user, root;
    web: token. Mỗi video đi kèm thumbnail của nó (file PNG cạnh video, không có thì ảnh bìa gắn trong video).
    File máy chủ đã có đúng cỡ thì bỏ qua."""
    videos = list(dict.fromkeys(Path(v) for v in cfg.get("videos") or []))
    videos = [v for v in videos if v.is_file() and v.suffix.lower() in VIDEO_EXT]
    if not videos:
        raise RuntimeError("Không có video nào để gửi.")
    link = _link(cfg)
    folder = cfg.get("folder") or DEFAULT_FOLDER
    link.ping()
    work = Path(tempfile.mkdtemp(prefix="douyin_tool_gui_"))
    try:
        jobs = []
        for n, v in enumerate(videos):
            image = sidecar(v) or extract_cover(v, work / f"{n}.png")
            jobs.append((v, image))
        total = max(1, sum(p.stat().st_size for job in jobs for p in job if p))
        done, sent_count, skipped, failed = 0, 0, 0, []
        log(f"Gửi {len(jobs)} video lên máy chủ, thư mục '{folder}'...")
        prog(0, 1000)
        for n, (video, image) in enumerate(jobs, 1):
            channel = channel_folder(video)
            files = [(video, video.name)] + ([(image, video.stem + image.suffix.lower())] if image else [])
            try:
                new = False
                for path, name in files:
                    new = _send(link, folder, channel, path, name,
                                lambda got: prog(int(1000 * (done + got) / total), 1000), log, stop, wait) or new
                    done += path.stat().st_size
                sent_count += new
                skipped += not new
                log(f"[{n}/{len(jobs)}] {'đã gửi' if new else 'máy chủ đã có'}: {video.name}"
                    + ("" if image else "  (video này không có thumbnail)"))
            except Stopped:
                raise
            except OSError as e:
                failed.append(video.name)
                log(f"[{n}/{len(jobs)}] LỖI đọc file {video.name}: {e}")
        prog(1000, 1000)
    finally:
        shutil.rmtree(work, ignore_errors=True)
    summary = f"Gửi xong vào '{folder}'. Mới gửi: {sent_count} | Máy chủ đã có: {skipped} | Lỗi: {len(failed)}"
    log(summary)
    return summary
