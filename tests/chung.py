"""Đồ dùng chung cho bộ kiểm thử. Không dùng dữ liệu thật của ai, không gọi mạng."""
import importlib.util
import os
import shutil
import subprocess
import sys
import tempfile
import threading
import unittest
from pathlib import Path

GOC = Path(__file__).resolve().parent.parent
if str(GOC) not in sys.path:
    sys.path.insert(0, str(GOC))

CO_FFMPEG = bool(shutil.which("ffmpeg") and shutil.which("ffprobe"))


def co_thu_vien(*names):
    return all(importlib.util.find_spec(n) for n in names)


class CoThuMucTam(unittest.TestCase):
    """Mỗi bài thử có một thư mục tạm riêng (self.tam), tự xóa khi xong."""

    def setUp(self):
        self.tam = Path(tempfile.mkdtemp(prefix="dt_thu_"))
        self.addCleanup(shutil.rmtree, self.tam, True)
        self.nhat_ky = []

    def log(self, msg):
        self.nhat_ky.append(msg)

    def prog(self, value, total):
        pass

    def stop(self):
        return threading.Event()

    def ghi(self, rel, noi_dung=b"x"):
        f = self.tam / rel
        f.parent.mkdir(parents=True, exist_ok=True)
        f.write_bytes(noi_dung.encode("utf-8") if isinstance(noi_dung, str) else noi_dung)
        return f

    def srt(self, rel, cau):
        """cau: danh sách chữ; câu thứ i hiện từ giây i tới i + 0.8."""
        return self.ghi(rel, "".join(f"{i}\n00:00:{i:02d},000 --> 00:00:{i:02d},800\n{t}\n\n" for i, t in enumerate(cau, 1)))

    def video(self, rel, giay=6):
        """Video thử tạo bằng ffmpeg (hình màu + tiếng)."""
        f = self.tam / rel
        f.parent.mkdir(parents=True, exist_ok=True)
        subprocess.run(["ffmpeg", "-nostdin", "-loglevel", "error", "-y", "-f", "lavfi", "-i",
                        f"color=c=0x205080:s=640x360:r=30:d={giay}", "-f", "lavfi", "-i", f"sine=d={giay}", "-shortest",
                        "-c:v", "libx264", "-pix_fmt", "yuv420p", "-c:a", "aac", str(f)], check=True)
        return f
