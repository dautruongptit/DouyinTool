"""Sub Việt đọc trước cho extension: giữ kết quả đang làm trong bộ nhớ để extension hỏi dần,
kết quả đã xong thì lưu ở /data/app/livesub/<mã video>.json để mở lại là có ngay."""
import json
import re
import threading
import time

from douyin_core import livesub

from . import config, store
from .jobs import manager

CACHE = config.APP_DIR / "livesub"
JOB_NAME = "Sub Việt cho extension"
STOP_WAIT = 20.0                       # giây chờ việc của video cũ dừng hẳn trước khi làm video mới


class Busy(Exception):
    """Máy chủ đang làm việc khác."""


class Live:
    def __init__(self):
        self.entry = None              # video đang làm / vừa làm: dict(id, translator, job, duration, region, ...)
        self._lock = threading.Lock()

    @staticmethod
    def _file(vid):
        if not re.fullmatch(r"\d{15,21}", vid or ""):
            raise ValueError("Mã video không hợp lệ.")
        return CACHE / f"{vid}.json"

    def load(self, vid):
        try:
            return json.loads(self._file(vid).read_text(encoding="utf-8"))
        except (OSError, ValueError):
            return None

    def _save(self, e):
        CACHE.mkdir(parents=True, exist_ok=True)
        data = {k: e[k] for k in ("translator", "duration", "region", "cues")}
        tmp = self._file(e["id"]).with_suffix(".tmp")
        tmp.write_text(json.dumps(data, ensure_ascii=False), encoding="utf-8")
        tmp.replace(self._file(e["id"]))

    def snapshot(self, vid, since=0):
        """Trạng thái của một video: state = none | running | needs_login | done | error | stopped,
        kèm các câu phụ đề từ vị trí `since` trở đi."""
        self._file(vid)                                      # mã lạ thì báo lỗi ngay (ValueError)
        since = max(0, since)
        cached = self.load(vid)
        e = self.entry if self.entry and self.entry["id"] == vid else None
        if e and (e["job"].status in ("running", "needs_login") or not cached):
            job = e["job"]
            lines = [ln[10:] for ln in job.logs[-30:] if ln[10:] and not ln[10:].startswith(("---", "Traceback"))]
            return dict(id=vid, state=job.status, duration=e["duration"], region=e["region"],
                        ready_until=e["ready_until"], translator=e["translator"], cues=e["cues"][since:],
                        total=len(e["cues"]), error=job.error, message=lines[-1] if lines else "")
        if cached:
            return dict(id=vid, state="done", duration=cached["duration"], region=cached["region"],
                        ready_until=cached["duration"], translator=cached["translator"],
                        cues=cached["cues"][since:], total=len(cached["cues"]), error=None, message="Đã có sẵn.")
        return dict(id=vid, state="none", cues=[], total=0, ready_until=0, error=None, message="")

    def start(self, vid, translator, api_key="", force=False):
        """Bắt đầu (hoặc trả kết quả đã có). Đang làm video khác cho extension thì dừng nó để làm video này."""
        with self._lock:
            e = self.entry
            running = bool(e and e["job"].status in ("running", "needs_login"))
            if running and e["id"] == vid and e["translator"] == translator:
                return self.snapshot(vid)
            cached = self.load(vid)
            if cached and not force and cached.get("translator") == translator:
                return self.snapshot(vid)
            if running and manager.current is e["job"]:
                e["job"].stop.set()
                e["job"].do_continue()
                limit = time.time() + STOP_WAIT
                while manager.busy() and time.time() < limit:
                    time.sleep(0.2)
            if manager.busy():
                raise Busy(f"Máy chủ đang bận việc khác: {manager.current.name}. Chờ xong, hoặc bấm Dừng trên web.")
            if force or cached:
                self._file(vid).unlink(missing_ok=True)
            new = dict(id=vid, translator=translator, duration=0.0, region=None, ready_until=0.0, cues=[])
            _, work = store.new_temp()

            def publish(info):
                new["duration"], new["region"] = info["duration"], info["region"]
                new["cues"].extend(info["cues"])
                new["ready_until"] = info["ready_until"]          # đặt SAU CÙNG: người hỏi không thấy mốc mới mà thiếu câu

            def fn(job):
                cfg = dict(video_id=vid, work=str(work), profile=str(config.BROWSER_PROFILE),
                           channel=config.BROWSER_CHANNEL, hidden=config.BROWSER_HIDDEN, translator=translator,
                           api_key=api_key)
                message = livesub.run_livesub(cfg, job.log, job.prog, job.stop, job.wait_user, publish)
                self._save(new)
                job.log(message)
                return {"message": message}

            job = manager.start(JOB_NAME, fn)
            if not job:
                raise Busy("Máy chủ đang bận việc khác. Chờ xong rồi thử lại.")
            new["job"] = job
            self.entry = new
        return self.snapshot(vid)

    def stop(self, vid):
        e = self.entry
        if e and e["id"] == vid and e["job"].status in ("running", "needs_login"):
            e["job"].stop.set()
            e["job"].do_continue()
            return True
        return False


live = Live()
