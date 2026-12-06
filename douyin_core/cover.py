"""Ảnh bìa của video: gắn thumbnail gốc vào chính file MP4 (Explorer, điện thoại, trang web hiện đúng ảnh bìa như trên
Douyin) và giữ ảnh đó cho các bản xuất (chèn sub, thuyết minh, watermark). Không có giao diện.

Ảnh bìa nằm trong file dưới dạng "attached picture": hình và tiếng của video được chép nguyên, không mã hoá lại."""
import json
import os
import shutil
import subprocess
import tempfile
from pathlib import Path

from .common import NO_WINDOW, Stopped, probe
from .openfiles import finish_file


def cover_stream(video):
    """Số thứ tự luồng ảnh bìa trong file, hoặc None nếu file chưa gắn bìa."""
    r = subprocess.run(["ffprobe", "-v", "error", "-show_entries", "stream=index:stream_disposition=attached_pic",
                        "-of", "json", str(video)], capture_output=True, text=True, creationflags=NO_WINDOW)
    try:
        found = json.loads(r.stdout).get("streams", [])
    except ValueError:
        return None
    return next((s["index"] for s in found if (s.get("disposition") or {}).get("attached_pic")), None)


def sidecar(video):
    """File thumbnail PNG nằm cạnh video (hai kiểu đặt của tool), hoặc None."""
    video = Path(video)
    places = (video.parent / f"{video.stem}_thumbnail.png", video.parent / "thumbnails" / f"{video.stem}.png")
    return next((p for p in places if p.is_file()), None)


def extract_cover(video, dest):
    """Chép ảnh bìa đã gắn trong video ra file `dest`. -> dest, hoặc None nếu video không có bìa."""
    index = cover_stream(video)
    if index is None:
        return None
    subprocess.run(["ffmpeg", "-y", "-v", "error", "-i", str(video), "-map", f"0:{index}", "-frames:v", "1", "-update",
                    "1", str(dest)], capture_output=True, creationflags=NO_WINDOW)
    return Path(dest) if Path(dest).is_file() else None


def embed_cover(video, image, log, stop=None):
    """Gắn `image` làm ảnh bìa của file MP4 `video` (thay bìa cũ nếu có). Ngày giờ của file giữ nguyên.
    Ghi ra file tạm, kiểm tra xong mới thay file cũ, nên lỗi giữa chừng không hỏng video."""
    video = Path(video)
    before = probe(video)
    if not before:
        raise RuntimeError("Không đọc được video.")
    stat = video.stat()
    part = video.with_name(video.name + ".bia.part")          # đuôi không phải .mp4: không bị coi là video đã tải
    r = subprocess.run(
        ["ffmpeg", "-y", "-v", "error", "-i", str(video), "-i", str(image), "-map", "0:V:0", "-map", "0:a?",
         "-map", "0:s?", "-map", "1:v:0", "-c", "copy", "-c:v:1", "mjpeg", "-q:v:1", "2", "-pix_fmt:v:1", "yuvj420p",
         "-filter:v:1", "scale=trunc(iw/2)*2:trunc(ih/2)*2", "-disposition:v:1", "attached_pic",
         "-movflags", "+faststart", "-f", "mp4", str(part)],
        capture_output=True, text=True, encoding="utf-8", errors="replace", creationflags=NO_WINDOW)
    after = probe(part) if r.returncode == 0 and part.is_file() else None
    if not after or abs(after[0] - before[0]) > 1.0:
        part.unlink(missing_ok=True)
        raise RuntimeError("ffmpeg không gắn được ảnh bìa: " + (r.stderr or "file ghi ra không đầy đủ").strip()[-300:])
    finish_file(part, video, log, stop)
    os.utime(video, (stat.st_atime, stat.st_mtime))
    return video


def keep_cover(source, output, log, stop=None):
    """Bản xuất `output` mang đúng ảnh bìa của video gốc `source` (bìa gắn sẵn, không có thì file thumbnail cạnh nó).
    Không có bìa hoặc gắn lỗi thì thôi, không làm hỏng việc xuất. -> True nếu đã gắn."""
    source, output = Path(source), Path(output)
    if output.suffix.lower() != ".mp4":
        return False
    work = Path(tempfile.mkdtemp(prefix="douyin_tool_bia_"))
    try:
        image = extract_cover(source, work / "bia.png") or sidecar(source)
        if not image:
            return False
        embed_cover(output, image, log, stop)
        return True
    except Stopped:
        raise
    except Exception as e:
        log(f"(Không gắn được ảnh bìa vào {output.name}: {e})")
        return False
    finally:
        shutil.rmtree(work, ignore_errors=True)
