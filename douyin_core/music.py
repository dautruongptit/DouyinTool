"""Ghép nhạc nền vào video trước khi đăng (tab Đăng TikTok). Không có giao diện.

Nhạc lặp lại cho đủ dài video, nhỏ hơn tiếng gốc (mặc định 30%), mờ dần 2 giây cuối; hình giữ nguyên (không nén lại).
Chỉ dùng nhạc bạn có quyền dùng (nhạc miễn phí bản quyền, tự làm, đã mua): nhạc có bản quyền thì TikTok tắt tiếng / gỡ."""
import hashlib
import os
import subprocess
from pathlib import Path

from .common import NO_WINDOW, need, probe

MUSIC_EXT = (".mp3", ".m4a", ".aac", ".wav", ".ogg", ".flac", ".opus")
RANDOM_WORDS = {"ngẫu nhiên", "ngau nhien", "random", "auto", "tự chọn", "tu chon", "có", "co", "x", "true"}
DEFAULT_VOLUME = 30            # % âm lượng nhạc (tiếng gốc giữ 100%)
FADE = 2.0                     # giây mờ dần cuối video


def tracks(folder):
    """Các file nhạc trong thư mục (không lấy thư mục con), xếp theo tên."""
    folder = Path(folder)
    if not folder.is_dir():
        return []
    return sorted(f for f in folder.iterdir() if f.is_file() and f.suffix.lower() in MUSIC_EXT)


def pick(cell, resolve, default_folder, key):
    """Ô "Nhạc nền" -> (file nhạc hoặc None, lỗi). Trống = không ghép nhạc. "ngẫu nhiên" = bốc một bài trong thư mục nhạc
    mặc định (cùng video luôn ra cùng bài, khác video thì đổi bài). Tên file / thư mục trong media = dùng đúng bài đó /
    bốc trong thư mục đó. resolve(chữ) -> Path (báo lỗi bằng ValueError)."""
    text = str(cell or "").strip()
    if not text or text.lower() in {"không", "khong", "no", "false", "0"}:
        return None, ""
    try:
        if text.lower() in RANDOM_WORDS:
            place = resolve(default_folder)
        else:
            place = resolve(text)
            if not place.exists():                        # chỉ ghi tên bài: tìm trong thư mục nhạc mặc định
                place = resolve(f"{default_folder}/{text}")
    except ValueError as e:
        return None, f"Nhạc nền: {e or 'đường dẫn không hợp lệ.'}"
    if place.is_file():
        if place.suffix.lower() not in MUSIC_EXT:
            return None, "Nhạc nền phải là file nhạc (.mp3 .m4a .wav ...)."
        return place, ""
    if place.is_dir():
        found = tracks(place)
        if not found:
            return None, f"Thư mục nhạc nền '{place.name}' chưa có bài nào (.mp3 .m4a .wav ...)."
        n = int(hashlib.md5(str(key).encode("utf-8")).hexdigest(), 16) % len(found)
        return found[n], ""
    return None, f"Không thấy nhạc nền '{text}' (chép nhạc vào thư mục media/{default_folder})."


def build_cmd(video, track, out, duration, has_audio, volume=DEFAULT_VOLUME, fade=FADE):
    """Lệnh ffmpeg ghép nhạc: lặp nhạc cho đủ dài, nhạc = volume%, mờ dần cuối, hình copy nguyên."""
    vol = max(0.0, min(float(volume), 200.0)) / 100
    fade = min(fade, max(duration / 3, 0.1))
    music = (f"[1:a]volume={vol:.2f},atrim=0:{duration:.3f},afade=t=out:st={max(duration - fade, 0):.3f}:d={fade:.3f},"
             f"aresample=48000[m]")
    if has_audio:
        graph = f"{music};[0:a]aresample=48000[o];[o][m]amix=inputs=2:duration=first:dropout_transition=0:normalize=0[a]"
    else:
        graph = music.replace("[m]", "[a]")
    return ["ffmpeg", "-y", "-v", "error", "-i", str(video), "-stream_loop", "-1", "-i", str(track),
            "-filter_complex", graph, "-map", "0:v:0", "-map", "[a]", "-c:v", "copy", "-c:a", "aac", "-b:a", "192k",
            "-t", f"{duration:.3f}", "-movflags", "+faststart", str(out)]


def mix(video, track, out, volume=DEFAULT_VOLUME, log=print, replace=False):
    """Ghép nhạc nền -> file `out` (video gốc giữ nguyên). replace=True: BỎ HẲN tiếng cũ, chỉ còn nhạc (không trộn).
    Nhạc luôn khớp dòng thời gian của video: dài thì cắt, ngắn thì lặp, hết video là hết nhạc (mờ dần 2 giây cuối).
    Lỗi thì ném RuntimeError tiếng Việt."""
    need("ffmpeg")
    info = probe(video)
    if not info:
        raise RuntimeError(f"Không đọc được video {Path(video).name}.")
    duration, has_audio = info
    has_audio = has_audio and not replace
    if not probe_audio(track):
        raise RuntimeError(f"Không đọc được file nhạc {Path(track).name}.")
    out = Path(out)
    out.parent.mkdir(parents=True, exist_ok=True)
    log(f"   ghép nhạc nền: {Path(track).name} ({int(volume)}%)...")
    r = subprocess.run(build_cmd(video, track, out, duration, has_audio, volume), capture_output=True, text=True,
                       encoding="utf-8", errors="replace", creationflags=NO_WINDOW)
    if r.returncode != 0 or not out.is_file() or out.stat().st_size == 0:
        raise RuntimeError(f"Ghép nhạc nền lỗi: {(r.stderr or '').strip()[-300:]}")
    return out


def replace_audio(video, track, volume=100, log=print):
    """Bỏ hẳn âm thanh hiện có của video (nếu có) và thay bằng một bài nhạc: nhạc lặp / cắt cho ĐÚNG độ dài video (hết video là
    hết nhạc), mờ dần 2 giây cuối, hình giữ nguyên. Ghi đè chính `video`. -> True nếu xong; lỗi thì ghi nhật ký, video giữ
    nguyên (âm thanh cũ không đổi) và trả False."""
    video = Path(video)
    tmp = video.with_name(video.stem + ".nhac.part.mp4")
    try:
        mix(video, track, tmp, volume, log, replace=True)
        os.replace(tmp, video)
        return True
    except (RuntimeError, OSError) as e:
        log(f"   không ghép được nhạc vào {video.name} (video giữ nguyên, âm thanh cũ không đổi): {e}")
        return False
    finally:
        if tmp.exists():
            tmp.unlink()


def probe_audio(path):
    """File có luồng âm thanh đọc được không."""
    r = subprocess.run(["ffprobe", "-v", "error", "-select_streams", "a:0", "-show_entries", "stream=codec_type",
                        "-of", "csv=p=0", str(path)], capture_output=True, text=True, creationflags=NO_WINDOW)
    return r.returncode == 0 and "audio" in r.stdout
