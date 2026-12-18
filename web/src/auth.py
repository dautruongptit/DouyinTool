"""Đăng nhập cho bản web: 1 tài khoản quản trị (toàn quyền); khách chỉ được XEM video.

- Mật khẩu chỉ lưu dạng băm PBKDF2 (có muối), không giải ngược được, không có API nào trả ra.
- Phiên đăng nhập là cookie ký HMAC (HttpOnly). Đổi mật khẩu thì mọi phiên cũ hết hiệu lực.
- AuthGate là lớp ASGI bọc cả ứng dụng, MẶC ĐỊNH CHẶN: chỉ những đường dẫn trong danh sách công khai mới
  vào được khi chưa đăng nhập (kể cả WebSocket màn hình Chrome và /novnc).

Đổi mật khẩu: chạy  docker compose exec web python -m web.auth  rồi chép 2 dòng vào file .env.
Chỉ dùng thư viện chuẩn của Python.
"""
import asyncio
import hashlib
import hmac
import json
import os
import secrets
import sys
import time
from pathlib import Path

ITERATIONS = 600_000
DEFAULT_USER = "dautruongptit"
# Chuỗi băm của mật khẩu mặc định (không lưu mật khẩu thật ở đâu cả). Nên đổi bằng biến ADMIN_PASSWORD_HASH.
DEFAULT_HASH = ("pbkdf2_sha256:600000:73e75b5a97c731793d669818f5141d45:9d4295"
                "1549eb03074533b3058c5006c67de75be967d77433198f99a2bbf0846b")

COOKIE = "dt_session"
SESSION_SECONDS = 7 * 24 * 3600
MAX_FAILS, LOCK_SECONDS = 5, 300          # sai 5 lần thì khoá địa chỉ đó 5 phút

# Khách (chưa đăng nhập) chỉ được vào đúng những chỗ này (xem, tải video công khai, nhận thông báo)
PUBLIC_GET = {"/", "/view", "/login", "/health", "/api/folders", "/api/view/folders", "/api/videos", "/api/video", "/api/download", "/api/subs", "/api/meta", "/api/thumb", "/api/wm", "/api/me", "/sw.js",
              "/api/push/key"}
PUBLIC_POST = {"/api/login", "/api/logout", "/api/push/subscribe", "/api/push/unsubscribe"}
PUBLIC_PREFIX = ("/static/",)
# Extension trình duyệt không dùng cookie đăng nhập mà gửi MÃ TRUY CẬP riêng, và chỉ vào được đúng các chỗ này
EXT_HEADER = "x-dt-token"
EXT_ROUTES = {("GET", "/api/ext/ping"), ("GET", "/api/ext/sub"), ("POST", "/api/ext/sub"), ("POST", "/api/ext/stop")}
# Tool máy tính gửi video lên bằng MÃ TẢI LÊN riêng (khác mã extension), và chỉ vào được đúng các chỗ này
UP_HEADER = "x-dt-upload"
UP_ROUTES = {("GET", "/api/up/ping"), ("GET", "/api/up/status"), ("POST", "/api/up/chunk")}


def hash_password(password: str, salt: bytes = None, iterations: int = ITERATIONS) -> str:
    salt = salt or secrets.token_bytes(16)
    digest = hashlib.pbkdf2_hmac("sha256", password.encode("utf-8"), salt, iterations)
    return f"pbkdf2_sha256:{iterations}:{salt.hex()}:{digest.hex()}"


def verify_password(password: str, stored: str) -> bool:
    """Băm mật khẩu vừa nhập theo cùng muối rồi so với chuỗi đã lưu."""
    try:
        kind, iterations, salt, _ = stored.split(":")
        if kind != "pbkdf2_sha256":
            return False
        return hmac.compare_digest(hash_password(password, bytes.fromhex(salt), int(iterations)), stored)
    except (ValueError, AttributeError):
        return False


def is_public(method: str, path: str) -> bool:
    if method in ("GET", "HEAD"):
        return path in PUBLIC_GET or (path.startswith(PUBLIC_PREFIX) and ".." not in path)
    return method == "POST" and path in PUBLIC_POST


class Auth:
    def __init__(self, data_dir, user: str = "", password_hash: str = ""):
        self.user = user or DEFAULT_USER
        self.password_hash = password_hash or DEFAULT_HASH
        self.key_file = Path(data_dir) / "session.key"
        self.ext_file = Path(data_dir) / "extension.token"
        self.up_file = Path(data_dir) / "upload.token"
        self.fails = {}                    # địa chỉ -> [số lần sai, thời điểm sai gần nhất]

    def ext_token(self) -> str:
        """Mã truy cập cho extension trình duyệt: tạo ở lần cần đầu tiên, lưu trong thư mục dữ liệu."""
        if not self.ext_file.exists():
            return self.reset_ext_token()
        return self.ext_file.read_text(encoding="ascii").strip()

    def reset_ext_token(self) -> str:
        """Đổi mã: mọi extension đang dùng mã cũ hết vào được."""
        return self._new_token(self.ext_file)

    def check_ext(self, value: str) -> bool:
        return bool(value) and hmac.compare_digest(value.encode("utf-8"), self.ext_token().encode("utf-8"))

    def up_token(self) -> str:
        """Mã tải lên cho tool máy tính: tạo ở lần cần đầu tiên."""
        if not self.up_file.exists():
            return self.reset_up_token()
        return self.up_file.read_text(encoding="ascii").strip()

    def reset_up_token(self) -> str:
        return self._new_token(self.up_file)

    def check_up(self, value: str) -> bool:
        return bool(value) and hmac.compare_digest(value.encode("utf-8"), self.up_token().encode("utf-8"))

    def _new_token(self, path: Path) -> str:
        token = secrets.token_urlsafe(24)
        path.parent.mkdir(parents=True, exist_ok=True)
        path.write_text(token, encoding="ascii")
        try:
            os.chmod(path, 0o600)
        except OSError:
            pass
        return token

    def _key(self) -> bytes:
        if not self.key_file.exists():
            self.key_file.parent.mkdir(parents=True, exist_ok=True)
            self.key_file.write_bytes(secrets.token_bytes(32))
            try:
                os.chmod(self.key_file, 0o600)
            except OSError:
                pass
        return self.key_file.read_bytes()

    def _sign(self, payload: str) -> str:
        message = f"{payload}|{self.user}|{self.password_hash}".encode("utf-8")
        return hmac.new(self._key(), message, hashlib.sha256).hexdigest()

    def new_session(self, now: float = None) -> str:
        expires = str(int((now or time.time()) + SESSION_SECONDS))
        return f"{expires}.{self._sign(expires)}"

    def check_session(self, value: str) -> bool:
        expires, _, signature = (value or "").partition(".")
        if not expires.isdigit() or int(expires) < time.time():
            return False
        return hmac.compare_digest(signature.encode(), self._sign(expires).encode())

    def locked_for(self, who: str) -> int:
        count, last = self.fails.get(who, (0, 0))
        left = int(last + LOCK_SECONDS - time.time())
        if left <= 0:
            self.fails.pop(who, None)
            return 0
        return left if count >= MAX_FAILS else 0

    def login(self, username: str, password: str, who: str):
        """Trả (mã HTTP, thông báo, cookie phiên hoặc None)."""
        left = self.locked_for(who)
        if left:
            return 429, f"Sai quá nhiều lần. Thử lại sau {left // 60 + 1} phút.", None
        ok_password = verify_password(password, self.password_hash)   # luôn băm, kể cả khi sai tên
        ok_user = hmac.compare_digest(username.encode("utf-8"), self.user.encode("utf-8"))
        if ok_user and ok_password:
            self.fails.pop(who, None)
            return 200, "Đã đăng nhập.", self.new_session()
        count, _ = self.fails.get(who, (0, 0))
        self.fails[who] = (count + 1, time.time())
        return 401, "Sai tên đăng nhập hoặc mật khẩu.", None


def _headers(scope) -> dict:
    return {k.decode("latin-1").lower(): v.decode("latin-1") for k, v in scope.get("headers", [])}


def _cookie(headers: dict, name: str) -> str:
    for part in headers.get("cookie", "").split(";"):
        key, _, value = part.strip().partition("=")
        if key == name:
            return value
    return ""


async def _reply(send, status: int, body: dict = None, extra=()):
    data = json.dumps(body or {}, ensure_ascii=False).encode("utf-8")
    headers = [(b"content-type", b"application/json; charset=utf-8"), (b"content-length", str(len(data)).encode()),
               (b"cache-control", b"no-store")] + list(extra)
    await send({"type": "http.response.start", "status": status, "headers": headers})
    await send({"type": "http.response.body", "body": data})


class AuthGate:
    """Middleware ASGI: xử lý đăng nhập/đăng xuất và chặn mọi thứ không công khai."""

    def __init__(self, app, auth: Auth):
        self.app, self.auth = app, auth

    async def __call__(self, scope, receive, send):
        if scope["type"] not in ("http", "websocket"):
            return await self.app(scope, receive, send)
        headers = _headers(scope)
        admin = self.auth.check_session(_cookie(headers, COOKIE))
        scope["admin"] = admin
        path = scope.get("path", "")

        if scope["type"] == "websocket":                 # màn hình Chrome: chỉ quản trị
            if admin:
                return await self.app(scope, receive, send)
            await receive()
            return await send({"type": "websocket.close", "code": 1008})

        method = scope.get("method", "GET")
        if path.startswith("//"):                        # //login -> /login (không cho nhảy sang trang khác)
            target = "/" + path.lstrip("/\\")
            await send({"type": "http.response.start", "status": 308,
                        "headers": [(b"location", target.encode("utf-8")), (b"content-length", b"0")]})
            return await send({"type": "http.response.body", "body": b""})

        secure = "; Secure" if headers.get("x-forwarded-proto") == "https" or scope.get("scheme") == "https" else ""
        if method == "POST" and path == "/api/login":
            return await self._login(scope, receive, send, headers, secure)
        if method == "POST" and path == "/api/logout":
            cookie = f"{COOKIE}=; Path=/; Max-Age=0; HttpOnly; SameSite=Lax{secure}"
            return await _reply(send, 200, {"ok": True}, [(b"set-cookie", cookie.encode())])
        if path == "/api/me" and method == "GET":
            return await _reply(send, 200, {"admin": admin})

        if admin or is_public(method, path):
            return await self.app(scope, receive, send)
        if (method, path) in EXT_ROUTES:
            if self.auth.check_ext(headers.get(EXT_HEADER, "")):
                return await self.app(scope, receive, send)
            return await _reply(send, 401, {"error": "Mã truy cập của extension sai hoặc đã đổi. Lấy mã mới ở tab "
                                                     "Extension trên web rồi dán vào phần Cài đặt extension."})
        if (method, path) in UP_ROUTES:
            if self.auth.check_up(headers.get(UP_HEADER, "")):
                return await self.app(scope, receive, send)
            return await _reply(send, 401, {"error": "Mã tải lên sai hoặc đã đổi. Lấy mã mới trên trang web, tab "
                                                     "'1b. Video lẻ', rồi dán vào tool."})
        return await _reply(send, 401, {"error": "Cần đăng nhập quản trị."})

    async def _login(self, scope, receive, send, headers, secure):
        if "application/json" not in headers.get("content-type", ""):
            return await _reply(send, 415, {"error": "Yêu cầu không hợp lệ."})
        body = b""
        while True:
            message = await receive()
            body += message.get("body", b"")
            if len(body) > 4096:
                return await _reply(send, 413, {"error": "Yêu cầu quá lớn."})
            if not message.get("more_body"):
                break
        try:
            data = json.loads(body or b"{}")
            username, password = str(data.get("username", "")), str(data.get("password", ""))
        except (ValueError, AttributeError):
            return await _reply(send, 400, {"error": "Yêu cầu không hợp lệ."})
        # qua Cloudflare thì địa chỉ thật nằm ở CF-Connecting-IP
        who = headers.get("cf-connecting-ip") or (scope.get("client") or ["?"])[0]
        status, message, session = await asyncio.to_thread(self.auth.login, username, password, who)
        if not session:
            return await _reply(send, status, {"error": message})
        cookie = f"{COOKIE}={session}; Path=/; Max-Age={SESSION_SECONDS}; HttpOnly; SameSite=Lax{secure}"
        await _reply(send, 200, {"ok": True}, [(b"set-cookie", cookie.encode())])


def main():
    """Tạo chuỗi băm cho mật khẩu mới để đưa vào .env (mật khẩu không hiện lên màn hình)."""
    from getpass import getpass
    user = input(f"Tên đăng nhập [{DEFAULT_USER}]: ").strip() or DEFAULT_USER
    first, again = getpass("Mật khẩu mới: "), getpass("Nhập lại: ")
    if first != again or len(first) < 8:
        sys.exit("Hai lần nhập không khớp, hoặc mật khẩu ngắn hơn 8 ký tự.")
    print("\nChép 2 dòng này vào file .env rồi chạy: docker compose up -d\n")
    print(f"ADMIN_USER={user}")
    print(f"ADMIN_PASSWORD_HASH={hash_password(first)}")


if __name__ == "__main__":
    main()
