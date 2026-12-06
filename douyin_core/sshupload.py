"""Gửi file lên server qua SSH (cổng 22) bằng chương trình ssh có sẵn của Windows. Server không cần cài thêm gì.

Đăng nhập bằng KHÓA SSH: tool không hỏi và không lưu mật khẩu server. Cài khóa một lần trong cửa sổ lệnh riêng
(python -m douyin_core.sshupload tài-khoản@máy cổng), người dùng tự gõ mật khẩu cho chương trình ssh ở đó.
File nằm trong <thư mục gốc trên server>/<thư mục chọn>/[thư mục kênh]/, y như khi gửi qua trang web."""
import base64
import re
import shlex
import shutil
import subprocess
import sys
import threading
from pathlib import Path
from urllib.parse import urlsplit

from .common import NO_WINDOW, Stopped
from .upload import DEFAULT_FOLDER, PORT, _Retry, relative

DEFAULT_USER = "mos"
DEFAULT_ROOT = "/media/mos/PhotoStorage"
KEY_NAME = "douyin_tool_ed25519"           # khóa riêng của tool, muốn thu hồi thì xóa đúng dòng "douyin-tool" trên server
WEB_UID = 1001                             # tài khoản trong container web (xem .env.example)
PIECE = 256 * 1024
SETUP_HINT = "Bấm 'Cài khóa SSH (lần đầu)' ở tab '5. Lên server' rồi làm theo cửa sổ hiện ra."


def target(address, user=""):
    """Chữ người dùng gõ -> (tài khoản, máy, cổng). Nhận: IP, tài-khoản@IP, IP:2222, cả khi dán http://IP:8600."""
    text = (address or "").strip()
    if not text:
        raise RuntimeError("Chưa nhập địa chỉ server (IP của server, ví dụ 100.x.x.x).")
    web = "://" in text
    try:
        parts = urlsplit(text if web else "//" + text)
        host, port, named = parts.hostname or "", parts.port, parts.username
    except ValueError:
        host, port, named = "", None, None
    user = (named or user or "").strip()
    if web or port in (None, PORT):                      # cổng của trang web không phải cổng SSH
        port = 22
    if not re.fullmatch(r"[A-Za-z0-9][A-Za-z0-9._:-]*", host):
        raise RuntimeError("Địa chỉ server không hợp lệ. Gõ IP của server, ví dụ 100.x.x.x")
    if not re.fullmatch(r"[A-Za-z_][A-Za-z0-9._-]*", user):
        raise RuntimeError("Tài khoản SSH không hợp lệ: đó là tên đăng nhập trên server.")
    return user, host, port


def _program(name):
    found = shutil.which(name)
    if not found:
        raise RuntimeError(f"Máy chưa có chương trình {name}. Vào Settings → System → Optional features, thêm "
                           "'OpenSSH Client'.")
    return found


def key_options():
    """Khóa đưa cho ssh. Đã chỉ -i thì ssh thôi tự tìm khóa mặc định, nên kể luôn cả khóa mặc định đang có."""
    folder = Path.home() / ".ssh"
    if not (folder / KEY_NAME).is_file():
        return []
    options = []
    for name in (KEY_NAME, "id_ed25519", "id_ecdsa", "id_rsa"):
        if (folder / name).is_file():
            options += ["-i", str(folder / name)]
    return options


def ssh_command(user, host, port, remote):
    return [_program("ssh"), "-p", str(port), "-o", "BatchMode=yes", "-o", "ConnectTimeout=15",
            "-o", "ServerAliveInterval=15", "-o", "ServerAliveCountMax=4", *key_options(), f"{user}@{host}", remote]


def wrap(script):
    """Đoạn lệnh sh -> một đối số cho ssh. Mã hóa base64 để tên file tiếng Trung, dấu cách, dấu nháy không bị hỏng."""
    code = base64.b64encode(script.encode("utf-8")).decode("ascii")
    return f'sh -c "$(echo {code} | base64 -d)"'


class SshLink:
    """cfg: url (IP server), user, root (thư mục gốc trên server), folder."""

    def __init__(self, cfg):
        self.user, self.host, self.port = target(cfg.get("url"), cfg.get("user") or DEFAULT_USER)
        self.root = (cfg.get("root") or DEFAULT_ROOT).strip().rstrip("/")
        if not re.match(r"(/|[A-Za-z]:/)", self.root) or "\n" in self.root:
            raise RuntimeError("Thư mục trên server phải là đường dẫn đầy đủ, ví dụ " + DEFAULT_ROOT)
        self.folder = cfg.get("folder") or DEFAULT_FOLDER

    def _fix_rights(self, folder):
        path = shlex.quote(f"{self.root}/{folder}")
        rights = ",".join(f"{kind}u:{who}:rwX" for kind in ("", "d:") for who in (self.user, WEB_UID))
        return (f"Tài khoản '{self.user}' chưa có quyền ghi vào {self.root}/{folder} trên server.\n\n"
                f"Chạy lệnh này trên server một lần:\nsudo mkdir -p {path} && sudo setfacl -R -m {rights} {path}")

    def _explain(self, code, error):
        text = error.decode("utf-8", "replace").strip()
        low, last = text.lower(), (text.splitlines() or [f"mã lỗi {code}"])[-1]
        if code == 255:                                       # lỗi của chính ssh
            if "identification has changed" in low:
                raise RuntimeError("Khóa nhận dạng của server khác lần trước nên ssh từ chối. Nếu đúng là bạn vừa cài "
                                   f"lại server thì chạy trên máy này: ssh-keygen -R {self.host}")
            if "host key verification failed" in low:
                raise RuntimeError("Máy này chưa xác nhận server. " + SETUP_HINT)
            if "permission denied (" in low:
                raise RuntimeError(f"Server không cho tài khoản '{self.user}' đăng nhập bằng khóa SSH. " + SETUP_HINT)
            raise _Retry(f"Không nối được tới server qua SSH: {last}")
        if "permission denied" in low:
            raise RuntimeError(self._fix_rights(self.folder))
        if "no space left" in low:
            raise RuntimeError("Ổ trên server đã đầy.")
        raise _Retry(f"Server báo lỗi khi nhận file: {last}")

    def _run(self, script, stop=None, feed=None):
        """Chạy đoạn lệnh trên server -> chữ nó in ra. feed = (file, từ byte, sent): đổ nội dung file vào lệnh."""
        stop = stop or threading.Event()
        command = ssh_command(self.user, self.host, self.port, wrap(script))
        process = subprocess.Popen(command, stdin=subprocess.PIPE if feed else subprocess.DEVNULL,
                                   stdout=subprocess.PIPE, stderr=subprocess.PIPE, creationflags=NO_WINDOW)
        finished = threading.Event()

        def watch():                                          # bấm Dừng khi đang kẹt mạng vẫn dừng được
            while not finished.wait(0.2):
                if stop.is_set():
                    process.kill()
                    return

        threading.Thread(target=watch, daemon=True).start()
        try:
            if feed:
                path, offset, sent = feed
                try:
                    with open(path, "rb") as f:
                        f.seek(offset)
                        for data in iter(lambda: f.read(PIECE), b""):
                            try:
                                process.stdin.write(data)
                                process.stdin.flush()
                            except OSError:                   # ssh đã thoát: lý do nằm ở phần lỗi của nó
                                break
                            offset += len(data)
                            sent(offset)
                finally:
                    try:
                        process.stdin.close()
                    except OSError:
                        pass
                    process.stdin = None
            try:
                out, error = process.communicate(timeout=600 if feed else 60)
            except subprocess.TimeoutExpired:
                raise _Retry("Server không trả lời.")
        finally:
            finished.set()
            if process.poll() is None:
                process.kill()
                process.communicate()
        if stop.is_set():
            raise Stopped()
        if process.returncode:
            self._explain(process.returncode, error)
        return out.decode("utf-8", "replace")

    def ping(self):
        """Thử đăng nhập, kiểm tra quyền ghi -> dict(folders)."""
        script = (f"cd {shlex.quote(self.root)} 2>/dev/null || {{ echo DT:NOROOT; exit 0; }}\n"
                  f"t={shlex.quote(self.folder)}\n"
                  '[ -d "$t" ] || t=.\n'
                  'if [ -w "$t" ]; then echo DT:WRITE; else echo DT:NOWRITE; fi\n'
                  'for d in */; do [ -d "$d" ] && printf "DT:F %s\\n" "${d%/}"; done\n'
                  "exit 0\n")
        try:
            lines = [line[3:] for line in self._run(script).splitlines() if line.startswith("DT:")]
        except _Retry as e:
            raise RuntimeError(f"{e}\n\nKiểm tra IP, và Tailscale (hoặc mạng nhà) đang bật ở cả hai máy.")
        if "NOROOT" in lines:
            raise RuntimeError(f"Trên server không có (hoặc không được vào) thư mục {self.root}.")
        if "WRITE" not in lines:
            if "NOWRITE" in lines:
                raise RuntimeError(self._fix_rights(self.folder))
            raise RuntimeError("Server trả lời lạ, không kiểm tra được thư mục.")
        found = sorted(line[2:] for line in lines if line.startswith("F ") and not line[2:].startswith("."))
        return dict(folders=[DEFAULT_FOLDER] + [n for n in found if n != DEFAULT_FOLDER])

    def _path(self, query):
        rel = relative(query["folder"], query["channel"], query["name"], query["total"])
        return shlex.quote(f"{self.root}/{rel}")

    def status(self, query, stop=None):
        total = query["total"]
        script = (f"f={self._path(query)}\n"
                  f'if [ -f "$f" ] && [ "$(stat -c %s "$f")" = {total} ]; then echo DT:done\n'
                  'elif [ -f "$f.part" ]; then echo "DT:$(stat -c %s "$f.part")"\n'
                  "else echo DT:0; fi\n")
        answer = self._answer(self._run(script, stop))
        if answer == "done":
            return dict(done=True, offset=total)
        have = int(answer)
        return dict(done=False, offset=have if have < total else 0)

    def push(self, query, path, offset, sent, stop):
        """Gửi phần còn lại của file; đủ cỡ thì server mới đổi sang tên thật."""
        total = query["total"]
        check = f'[ "$(stat -c %s "$f.part")" = {offset} ] || exit 3\n' if offset else ""
        script = ("set -e\n"
                  "umask 000\n"                               # để trang web (tài khoản khác) vẫn xem / xóa được
                  f"f={self._path(query)}\n"
                  'mkdir -p "$(dirname "$f")"\n'
                  f"{check}"
                  f'cat {">>" if offset else ">"} "$f.part"\n'
                  'n=$(stat -c %s "$f.part")\n'
                  f'if [ "$n" = {total} ]; then mv -f "$f.part" "$f"; echo DT:done; else echo "DT:$n"; fi\n')
        answer = self._answer(self._run(script, stop, (path, offset, sent)))
        return dict(done=answer == "done", received=total if answer == "done" else int(answer))

    @staticmethod
    def _answer(out):
        found = [line[3:].strip() for line in out.splitlines() if line.startswith("DT:")]
        if not found or not (found[-1] == "done" or found[-1].isdigit()):
            raise _Retry("Server trả lời lạ.")
        return found[-1]


# ---------------------------------------------------------------- cài khóa (chạy trong cửa sổ lệnh riêng)
def key_setup_command(cfg):
    """(lệnh, thư mục chạy) để mở cửa sổ cài khóa SSH."""
    user, host, port = target(cfg.get("url"), cfg.get("user") or DEFAULT_USER)
    python = Path(sys.executable)
    if python.name.lower() == "pythonw.exe":
        python = python.with_name("python.exe")
    return ([str(python), "-X", "utf8", "-m", "douyin_core.sshupload", f"{user}@{host}", str(port)],
            str(Path(__file__).resolve().parent.parent))


def make_key(folder):
    """Tạo khóa riêng của tool nếu chưa có -> dòng khóa công khai."""
    key = Path(folder) / KEY_NAME
    if not key.is_file():
        key.parent.mkdir(parents=True, exist_ok=True)
        done = subprocess.run([_program("ssh-keygen"), "-q", "-t", "ed25519", "-N", "", "-C", "douyin-tool", "-f",
                               str(key)], capture_output=True, creationflags=NO_WINDOW)
        if done.returncode:
            raise RuntimeError("Không tạo được khóa SSH: " + done.stderr.decode("utf-8", "replace").strip())
    kind, data = key.with_name(key.name + ".pub").read_text(encoding="utf-8").split()[:2]
    return f"{kind} {data} douyin-tool"


def install_script(public):
    """Đoạn lệnh chạy trên server: thêm khóa công khai (đã có thì thôi)."""
    data = public.split()[1]
    return ("set -e\numask 077\nmkdir -p ~/.ssh\n"
            f"grep -qF {shlex.quote(data)} ~/.ssh/authorized_keys 2>/dev/null || "
            f"printf '\\n%s\\n' {shlex.quote(public)} >> ~/.ssh/authorized_keys\n")


def main(argv):
    destination, port = argv[0], argv[1]
    print(f"CÀI KHÓA SSH LÊN SERVER {destination} (chỉ làm một lần)\n")
    print('- Nếu hỏi "Are you sure you want to continue connecting": gõ yes rồi Enter.')
    print("- Khi hỏi password: gõ mật khẩu đăng nhập server rồi Enter. Chữ KHÔNG hiện ra khi gõ, đó là bình thường.")
    print("- Mật khẩu do chương trình ssh của Windows nhận; Douyin Tool không đọc và không lưu.\n")
    try:
        public = make_key(Path.home() / ".ssh")
        code = subprocess.call([_program("ssh"), "-p", port, destination, wrap(install_script(public))])
    except (RuntimeError, OSError) as e:
        print(e)
        code = 1
    print("\nXONG. Quay lại tool, bấm 'Kiểm tra kết nối'." if code == 0 else "\nCHƯA cài được. Xem dòng lỗi ở trên.")
    input("\nBấm Enter để đóng cửa sổ này...")
    return code


if __name__ == "__main__":
    sys.exit(main(sys.argv[1:]))
