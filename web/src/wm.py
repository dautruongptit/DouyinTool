"""Bản có watermark để tải về: làm khi có người bấm tải, giữ lại trong /data/app/wm để lần sau tải ngay.

Chạy nền vì video dài có thể mất vài phút (Cloudflare cắt yêu cầu sau ~100 giây). Mỗi lúc chỉ làm 1 video,
hàng chờ có giới hạn để khách không làm nghẽn máy chủ. Video gốc không bị đụng tới.
"""
import hashlib
import threading
import time
from pathlib import Path

from douyin_core import pipeline

MAX_WAITING = 6                      # số video tối đa đang làm + đang chờ
MAX_PER_HOUR = 12                    # số bản MỚI một địa chỉ được yêu cầu trong 1 giờ (chữ tự điền nên phải chặn spam)
MAX_FILES = 60                       # số bản có watermark giữ tối đa, quá thì xoá bản lâu không dùng nhất
KEEP_SECONDS = 7 * 24 * 3600         # bản có watermark quá 7 ngày không dùng thì xoá


class Marker:
    def __init__(self, cache_dir):
        self.cache = Path(cache_dir)
        self.jobs = {}               # khoá -> {"state": queued|working|error, "pct": int}
        self.lock = threading.Lock()
        self.hits = {}               # địa chỉ -> thời điểm các lần yêu cầu bản mới
        self.slot = threading.Semaphore(1)

    def _key(self, video: Path, text: str, style: str) -> str:
        st = video.stat()
        raw = f"{video.resolve()}|{st.st_size}|{int(st.st_mtime)}|{text}|{style}"
        return hashlib.sha1(raw.encode("utf-8")).hexdigest()

    def ready(self, video: Path, text: str, style: str = "chay"):
        """Đường dẫn bản đã đóng watermark nếu có, không thì None."""
        out = self.cache / f"{self._key(video, text, style)}.mp4"
        return out if out.is_file() else None

    def status(self, video: Path, text: str, who: str = "", style: str = "chay") -> dict:
        """Trạng thái; chưa có thì xếp hàng làm."""
        done = self.ready(video, text, style)
        if done:
            done.touch()
            return {"state": "ready", "pct": 100}
        key = self._key(video, text, style)
        with self.lock:
            job = self.jobs.get(key)
            if job and job["state"] != "error":
                return dict(job)
            if job:                                  # lần trước lỗi: báo một lần, lần sau thử lại
                del self.jobs[key]
                return job
            if sum(j["state"] != "error" for j in self.jobs.values()) >= MAX_WAITING:
                return {"state": "busy", "pct": 0}
            if who:
                now = time.time()
                recent = [t for t in self.hits.get(who, []) if now - t < 3600]
                if len(recent) >= MAX_PER_HOUR:
                    return {"state": "busy", "pct": 0}
                self.hits[who] = recent + [now]
            self.jobs[key] = {"state": "queued", "pct": 0}
        threading.Thread(target=self._work, args=(key, video, text, style), daemon=True).start()
        return {"state": "queued", "pct": 0}

    def _clean(self):
        files = sorted(self.cache.glob("*.mp4"), key=lambda f: f.stat().st_mtime, reverse=True)
        for n, f in enumerate(files):
            try:
                if n >= MAX_FILES - 1 or time.time() - f.stat().st_mtime > KEEP_SECONDS:
                    f.unlink()
            except OSError:
                pass

    def _work(self, key, video, text, style="chay"):
        job = self.jobs[key]
        out, part = self.cache / f"{key}.mp4", self.cache / f"{key}.part.mp4"
        with self.slot:
            try:
                job["state"] = "working"
                self.cache.mkdir(parents=True, exist_ok=True)
                self._clean()
                pipeline.add_watermark(video, part, text, lambda m: None,
                                       lambda v, m: job.update(pct=int(99 * v / max(1, m))), threading.Event(),
                                       style=style)
                part.replace(out)
                with self.lock:
                    self.jobs.pop(key, None)
            except Exception as e:
                print(f"[watermark] lỗi {video.name}: {type(e).__name__}: {e}")
                job.update(state="error", pct=0)
                if part.exists():
                    part.unlink()
