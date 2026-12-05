"""Thông báo đẩy (Web Push) khi thư mục em_be có video mới.

- Ai xem trang cũng bật được (không cần đăng nhập); có giới hạn số lần đăng ký để chống spam.
- Khoá VAPID tự tạo một lần, nằm trong /data/app (mất file này thì các máy phải bật lại).
- Nội dung đi qua máy chủ đẩy của trình duyệt (Google/Apple/Mozilla) ở dạng mã hoá.
- Theo dõi bằng cách quét thư mục, nên bắt được mọi cách đưa file vào (tải link, render, chép tay).
"""
import base64
import json
import os
import re
import threading
import time
from pathlib import Path
from urllib.parse import urlparse

from douyin_core.douyin import video_dirs

VIDEO_EXT = {".mp4", ".mov", ".mkv", ".webm"}
MAX_SUBS = 200
MAX_PER_HOUR = 10          # số lần đăng ký tối đa của một địa chỉ trong 1 giờ
# Chỉ gửi tới máy chủ đẩy thật của trình duyệt: không để ai bắt server gọi tới địa chỉ tuỳ ý.
PUSH_HOSTS = ("fcm.googleapis.com", ".push.apple.com", ".push.services.mozilla.com", ".notify.windows.com")
KEY_RE = re.compile(r"^[A-Za-z0-9_\-+/]{10,200}={0,2}$")


def allowed_endpoint(url: str) -> bool:
    u = urlparse(url or "")
    host = u.hostname or ""
    return (u.scheme == "https" and u.port in (None, 443) and len(url) < 1000
            and any(host == h or (h.startswith(".") and host.endswith(h)) for h in PUSH_HOSTS))


class Push:
    def __init__(self, data_dir):
        data_dir = Path(data_dir)
        self.key_file = data_dir / "vapid_private.pem"
        self.subs_file = data_dir / "push_subs.json"
        self.lock = threading.Lock()
        self.hits = {}                       # địa chỉ -> các lần đăng ký gần đây

    # ---------- khoá ----------
    def _key(self):
        from cryptography.hazmat.primitives import serialization
        from cryptography.hazmat.primitives.asymmetric import ec
        with self.lock:
            if not self.key_file.exists():
                self.key_file.parent.mkdir(parents=True, exist_ok=True)
                key = ec.generate_private_key(ec.SECP256R1())
                self.key_file.write_bytes(key.private_bytes(serialization.Encoding.PEM,
                                                            serialization.PrivateFormat.PKCS8,
                                                            serialization.NoEncryption()))
                try:
                    os.chmod(self.key_file, 0o600)
                except OSError:
                    pass
            return serialization.load_pem_private_key(self.key_file.read_bytes(), password=None)

    def public_key(self) -> str:
        """Khoá công khai dạng trình duyệt cần (applicationServerKey)."""
        from cryptography.hazmat.primitives import serialization
        raw = self._key().public_key().public_bytes(serialization.Encoding.X962,
                                                    serialization.PublicFormat.UncompressedPoint)
        return base64.urlsafe_b64encode(raw).rstrip(b"=").decode()

    # ---------- đăng ký ----------
    def too_many(self, who: str, now: float = None) -> bool:
        now = now or time.time()
        recent = [t for t in self.hits.get(who, []) if now - t < 3600]
        blocked = len(recent) >= MAX_PER_HOUR
        self.hits[who] = recent if blocked else recent + [now]
        return blocked

    def load(self) -> list:
        try:
            return json.loads(self.subs_file.read_text(encoding="utf-8"))
        except (OSError, ValueError):
            return []

    def _save(self, subs: list) -> None:
        self.subs_file.parent.mkdir(parents=True, exist_ok=True)
        self.subs_file.write_text(json.dumps(subs), encoding="utf-8")

    def add(self, sub: dict, origin: str = "") -> None:
        endpoint = str((sub or {}).get("endpoint", ""))
        keys = (sub or {}).get("keys") or {}
        if not allowed_endpoint(endpoint) or not all(KEY_RE.match(str(keys.get(k, ""))) for k in ("p256dh", "auth")):
            raise ValueError("Đăng ký thông báo không hợp lệ.")
        item = {"endpoint": endpoint, "keys": {"p256dh": keys["p256dh"], "auth": keys["auth"]},
                "origin": origin if origin.startswith("https://") else ""}
        with self.lock:
            subs = [s for s in self.load() if s["endpoint"] != endpoint]
            if len(subs) >= MAX_SUBS:        # không đẩy thiết bị đã đăng ký trước ra
                raise ValueError("Đã đủ số thiết bị nhận thông báo.")
            self._save(subs + [item])

    def remove(self, endpoint: str) -> None:
        with self.lock:
            self._save([s for s in self.load() if s["endpoint"] != endpoint])

    # ---------- gửi ----------
    def send(self, title: str, body: str, url: str = "/view", log=print, sender=None,
             only: str = "") -> int:
        """Gửi tới mọi thiết bị đã bật. Trả số thiết bị gửi được; đăng ký đã chết thì bỏ."""
        subs = [s for s in self.load() if not only or s["endpoint"] == only]
        if not subs:
            return 0
        if sender is None:
            from pywebpush import webpush as sender
        self._key()
        data = json.dumps({"title": title, "body": body, "url": url}, ensure_ascii=False)
        sent = 0
        for s in subs:
            try:
                sender(subscription_info={"endpoint": s["endpoint"], "keys": s["keys"]}, data=data,
                       vapid_private_key=str(self.key_file), ttl=24 * 3600, timeout=15,
                       vapid_claims={"sub": os.environ.get("VAPID_SUBJECT") or s.get("origin")
                                     or "mailto:admin@example.com"})
                sent += 1
            except Exception as e:
                status = getattr(getattr(e, "response", None), "status_code", None)
                if status in (404, 410):              # người dùng đã gỡ app / tắt thông báo
                    self.remove(s["endpoint"])
                else:
                    log(f"[thông báo] gửi lỗi ({status or type(e).__name__})")
        return sent


class FolderWatcher:
    """Quét một thư mục; có video mới thì gọi push.send."""

    def __init__(self, folder, state_file, push: Push, interval: float = 20, settle: float = 10):
        self.folder, self.state_file = Path(folder), Path(state_file)
        self.push, self.interval, self.settle = push, interval, settle

    def _videos(self, now: float) -> dict:
        """{tên: đã ghi xong chưa}, kể cả video trong thư mục kênh. File đang tải có đuôi .part nên không tính."""
        if not self.folder.is_dir():
            raise OSError(f"Chưa có thư mục {self.folder}")      # ổ chưa gắn: giữ nguyên trạng thái cũ
        return {f.name: now - f.stat().st_mtime >= self.settle
                for d in video_dirs(self.folder) for f in d.iterdir() if f.is_file() and f.suffix.lower() in VIDEO_EXT}

    def check(self, now: float = None, **send_kw) -> list:
        """Quét một lần. Trả danh sách video mới vừa báo."""
        try:
            found = self._videos(now or time.time())
        except OSError:                      # ổ chưa gắn / thư mục chưa có: giữ nguyên trạng thái cũ
            return []
        try:
            seen = set(json.loads(self.state_file.read_text(encoding="utf-8")))
            first = False
        except (OSError, ValueError):
            seen, first = set(), True        # lần đầu chạy: ghi nhận, không báo video có sẵn
        ready = {name for name, done in found.items() if done}
        new = [] if first else sorted(ready - seen)
        keep = (seen & set(found)) | ready   # xoá rồi tải lại cùng tên thì vẫn báo
        if first or keep != seen:
            self.state_file.parent.mkdir(parents=True, exist_ok=True)
            self.state_file.write_text(json.dumps(sorted(keep), ensure_ascii=False), encoding="utf-8")
        if new:
            body = Path(new[0]).stem[:120] if len(new) == 1 else f"Có {len(new)} video mới."
            self.push.send("Video mới trong Em bé", body, "/view", **send_kw)
        return new

    def _loop(self):
        while True:
            try:
                self.check()
            except Exception as e:           # không để lỗi gửi làm chết luồng theo dõi
                print(f"[thông báo] lỗi quét thư mục: {type(e).__name__}: {e}")
            time.sleep(self.interval)

    def start(self):
        threading.Thread(target=self._loop, daemon=True, name="watch-em_be").start()
