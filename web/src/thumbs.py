"""Ảnh thu nhỏ (ảnh bìa gốc nếu có) + thời lượng của video, tạo bằng ffmpeg khi được hỏi tới và nhớ lại trong /data/app/thumbs
(không ghi gì vào thư mục video)."""
import hashlib
import json
import subprocess
import threading
from pathlib import Path

from douyin_core.common import NO_WINDOW, probe
from douyin_core.cover import extract_cover, sidecar

_slots = threading.Semaphore(2)          # server yếu: tối đa 2 ffmpeg cùng lúc


def _key(video: Path) -> str:
    st = video.stat()
    return hashlib.sha1(f"{video.resolve()}|{st.st_size}|{int(st.st_mtime)}".encode("utf-8")).hexdigest()


def info(video: Path, cache: Path) -> dict:
    """{"dur": giây, "image": đường dẫn ảnh jpg hoặc None}. File hỏng thì dur = 0."""
    cache.mkdir(parents=True, exist_ok=True)
    key = _key(video)
    meta, image = cache / f"{key}.json", cache / f"{key}.jpg"
    if not meta.exists():
        with _slots:
            if not meta.exists():
                found = probe(video)
                dur = found[0] if found else 0
                if dur:
                    part = cache / f"{key}.part.jpg"
                    own = cache / f"{key}.bia.png"                # ảnh bìa gốc; không có mới lấy khung hình
                    cover = extract_cover(video, own) or sidecar(video)
                    source = ["-i", str(cover)] if cover else ["-ss", f"{min(1.0, dur / 3):.2f}", "-i", str(video)]
                    subprocess.run(["ffmpeg", "-y", "-loglevel", "error", *source, "-frames:v", "1", "-vf",
                                    "scale='min(480,iw)':-2", "-q:v", "4", str(part)],
                                   capture_output=True, timeout=60, creationflags=NO_WINDOW)
                    own.unlink(missing_ok=True)
                    if part.exists():
                        part.replace(image)
                meta.write_text(json.dumps({"dur": round(dur)}), encoding="utf-8")
    try:
        dur = json.loads(meta.read_text(encoding="utf-8")).get("dur", 0)
    except (OSError, ValueError):
        dur = 0
    return {"dur": dur, "image": image if image.exists() else None}
