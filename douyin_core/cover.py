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
                        "-of", "json", str(video)], capture_output=True, text=True, encoding="utf-8", errors="replace",
                       creationflags=NO_WINDOW)
    try:
        found = json.loads(r.stdout).get("streams", [])
    except ValueError:
        return None
    return next((s["index"] for s in found if (s.get("disposition") or {}).get("attached_pic")), None)


def sidecar(video):
    """File thumbnail PNG nằm cạnh video (hai kiểu đặt của tool), hoặc None."""
    from .workspace import name_for
    video = Path(video)
    places = (name_for(video, "thumbnail"), video.parent / f"{video.stem}_thumbnail.png",
              video.parent / "thumbnails" / f"{video.stem}.png")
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


# ---- Ảnh bìa của THƯ MỤC (Windows Explorer) ----
FOLDER_ICON = "folder_cover.ico"          # icon tạo từ ảnh bìa, nằm ẩn trong thư mục
_ICON_SIZES = [(256, 256), (128, 128), (96, 96), (64, 64), (48, 48), (32, 32), (16, 16)]
_INI = ("[.ShellClassInfo]\r\nIconResource={icon},0\r\n"
        "[ViewState]\r\nMode=\r\nVid=\r\nFolderType=Generic\r\n")


def _set_attrs(path, add=0, remove=0):
    import ctypes
    k = ctypes.windll.kernel32
    cur = k.GetFileAttributesW(str(path))
    if cur == 0xFFFFFFFF:
        return False
    return bool(k.SetFileAttributesW(str(path), (cur | add) & ~remove))


def folder_icon(folder, image, log=None):
    """Lấy `image` (ảnh bìa của video) làm hình đại diện của thư mục trong Explorer, để nhìn là nhận ra video / kênh.
    Tạo folder_cover.ico (ảnh đặt giữa ô vuông nền trong suốt) + desktop.ini, cả hai ẩn; thư mục được đánh dấu
    "system" để Explorer đọc desktop.ini. Chỉ chạy trên Windows; lỗi gì cũng bỏ qua (không làm hỏng việc chính).
    -> True nếu đã đặt."""
    if os.name != "nt":
        return False
    folder, image = Path(folder), Path(image)
    if not folder.is_dir() or not image.is_file():
        return False
    HIDDEN, SYSTEM = 0x2, 0x4
    ico, ini = folder / FOLDER_ICON, folder / "desktop.ini"
    try:
        from PIL import Image
        with Image.open(image) as im:
            im = im.convert("RGBA")
            im.thumbnail((256, 256), Image.LANCZOS)
            canvas = Image.new("RGBA", (256, 256), (0, 0, 0, 0))
            canvas.paste(im, ((256 - im.width) // 2, (256 - im.height) // 2))
        for f in (ico, ini):                                  # file ẩn / hệ thống không ghi đè được: bỏ cờ trước
            if f.exists():
                _set_attrs(f, remove=HIDDEN | SYSTEM | 0x1)
        canvas.save(ico, format="ICO", sizes=_ICON_SIZES)
        ini.write_text(_INI.format(icon=FOLDER_ICON), encoding="ascii", newline="")
        _set_attrs(ico, add=HIDDEN | SYSTEM)
        _set_attrs(ini, add=HIDDEN | SYSTEM)
        _set_attrs(folder, add=SYSTEM)                        # có cờ này Explorer mới đọc desktop.ini
        try:                                                  # báo Explorer vẽ lại thư mục ngay
            import ctypes
            ctypes.windll.shell32.SHChangeNotify(0x00001000, 0x0005, str(folder), None)   # SHCNE_UPDATEDIR, PATHW
        except Exception:
            pass
        return True
    except Exception as e:
        if log:
            log(f"   (không đặt được ảnh bìa cho thư mục {folder.name}: {e})")
        return False
