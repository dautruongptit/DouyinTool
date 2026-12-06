"""Gửi file qua SSH. Chương trình ssh được thay bằng sh ngay trên máy này, nên đoạn lệnh chạy trên server được chạy thật
vào một thư mục tạm. Không nối mạng, không đụng khóa SSH của ai."""
import os
import shutil
import subprocess
import unittest
from pathlib import Path
from unittest import mock

from chung import CoThuMucTam

from douyin_core import sshupload, upload

KENH = "ten_7599951724154487857_user"


def tim_sh():
    if os.name != "nt":
        return shutil.which("sh")
    git = shutil.which("git")
    for goc in [Path(git).resolve().parents[1] if git else None, Path("C:/Program Files/Git")]:
        if goc and (goc / "usr" / "bin" / "sh.exe").is_file():
            return str(goc / "usr" / "bin" / "sh.exe")
    return None


SH = tim_sh()


class DiaChi(unittest.TestCase):
    def test_doc_dia_chi(self):
        for go, ra in (("100.106.5.35", ("mos", "100.106.5.35", 22)), (" ai@100.106.5.35:2222 ", ("ai", "100.106.5.35", 2222)),
                       ("http://100.106.5.35:8600/login", ("mos", "100.106.5.35", 22)),
                       ("100.106.5.35:8600", ("mos", "100.106.5.35", 22))):
            self.assertEqual(sshupload.target(go, "mos"), ra, go)
        for go, ai in (("", "mos"), ("-oProxyCommand=x", "mos"), ("a;b", "mos"), ("1.2.3.4", "a b"), ("1.2.3.4", "-x"),
                       ("1.2.3.4", "")):
            with self.assertRaises(RuntimeError, msg=(go, ai)):
                sshupload.target(go, ai)
        with self.assertRaises(RuntimeError):
            sshupload.SshLink(dict(url="1.2.3.4", root="thu_muc"))


@unittest.skipUnless(SH, "cần sh (đi kèm Git)")
class GuiQuaSsh(CoThuMucTam):
    def setUp(self):
        super().setUp()
        self.server = self.tam / "server"
        (self.server / "em_be").mkdir(parents=True)
        self.lenh, self.gia = [], None                       # gia: (mã thoát, dòng lỗi) -> giả lỗi của ssh

        def lenh(user, host, port, remote):
            self.lenh.append((user, host, port))
            if self.gia:
                return [SH, "-c", f"echo '{self.gia[1]}' >&2; exit {self.gia[0]}"]
            return [SH, "-c", remote]
        for va in (mock.patch.object(sshupload, "ssh_command", lenh),
                   mock.patch.dict(os.environ, {"PATH": str(Path(SH).parent) + os.pathsep + os.environ.get("PATH", ""),
                                                "LANG": "C.UTF-8"})):
            va.start()
            self.addCleanup(va.stop)
        self.video_ = self.ghi(f"may/{KENH}/20260101_thử 'một' 虎伥_1.mp4", bytes(range(256)) * 4000)   # ~1 MB
        self.anh = self.ghi(f"may/{KENH}/thumbnails/{self.video_.stem}.png", b"anh bia\r\n\x1a\x00" * 50)
        self.noi = self.server / "video_le" / KENH

    def cfg(self, **them):
        cfg = dict(method="ssh", url="100.64.0.1", user="mos", root=self.server.as_posix(), videos=[self.video_])
        cfg.update(them)
        return cfg

    def gui(self, **them):
        return upload.run_upload(self.cfg(**them), self.log, self.prog, self.stop(), wait=lambda s: None)

    def test_gui_va_bo_qua_file_da_co(self):
        self.assertEqual(upload.check(self.cfg())["folders"], ["video_le", "em_be"])
        self.assertIn("Mới gửi: 1", self.gui())
        self.assertEqual((self.noi / self.video_.name).read_bytes(), self.video_.read_bytes())
        self.assertEqual((self.noi / "thumbnails" / self.anh.name).read_bytes(), self.anh.read_bytes())
        self.assertEqual(list(self.server.rglob("*.part")), [])
        self.assertIn("Máy chủ đã có: 1", self.gui())
        self.gui(folder="em_be")
        self.assertTrue((self.server / "em_be" / KENH / self.video_.name).is_file())

    def test_gui_tiep_tu_cho_do(self):
        goc = self.video_.read_bytes()
        for da_co, tu in ((goc[:300000], 300000), (goc, 0)):       # dở dang -> gửi tiếp; đủ mà chưa đổi tên -> gửi lại
            shutil.rmtree(self.server / "video_le", ignore_errors=True)
            self.noi.mkdir(parents=True)
            (self.noi / (self.video_.name + ".part")).write_bytes(da_co)
            day = []
            that = sshupload.SshLink.push

            def push(link, q, path, offset, sent, stop):
                day.append((path.suffix, offset))
                return that(link, q, path, offset, sent, stop)
            with mock.patch.object(sshupload.SshLink, "push", push):
                self.gui()
            self.assertEqual(day[0], (".mp4", tu))
            self.assertEqual((self.noi / self.video_.name).read_bytes(), goc)

    def test_loi_dang_nhap_bao_ro_khong_thu_lai(self):
        self.gia = (255, "mos@100.64.0.1: Permission denied (publickey,password).")
        with self.assertRaises(RuntimeError) as e:
            self.gui()
        self.assertIn("Cài khóa SSH", str(e.exception))
        self.assertEqual(len(self.lenh), 1)
        self.gia = (255, "Host key verification failed.")
        with self.assertRaises(RuntimeError) as e:
            upload.check(self.cfg())
        self.assertIn("Cài khóa SSH", str(e.exception))

    def test_mat_mang_va_thieu_quyen(self):
        self.gia = (255, "ssh: connect to host 100.64.0.1 port 22: Connection timed out")
        with self.assertRaises(RuntimeError) as e:
            upload.check(self.cfg())
        self.assertIn("Tailscale", str(e.exception))
        link = sshupload.SshLink(self.cfg())
        with self.assertRaises(RuntimeError) as e:
            link._explain(1, b"mkdir: cannot create directory: Permission denied")
        self.assertIn("setfacl -R -m u:mos:rwX,u:1001:rwX,d:u:mos:rwX,d:u:1001:rwX", str(e.exception))
        self.gia = None
        with self.assertRaises(RuntimeError) as e:
            upload.check(self.cfg(root=(self.tam / "khong_co").as_posix()))
        self.assertIn("không có", str(e.exception))

    def test_them_khoa_tren_server(self):
        nha = self.tam / "nha"
        (nha / ".ssh").mkdir(parents=True)
        (nha / ".ssh" / "authorized_keys").write_bytes(b"ssh-rsa CU nguoi-khac")       # không có xuống dòng cuối
        khoa = "ssh-ed25519 AAAAC3Nza+thu/khoa= douyin-tool"
        for _ in range(2):
            subprocess.run([SH, "-c", sshupload.wrap(sshupload.install_script(khoa))], check=True,
                           env=dict(os.environ, HOME=nha.as_posix()))
        dong = [d for d in (nha / ".ssh" / "authorized_keys").read_text().splitlines() if d]
        self.assertEqual(dong, ["ssh-rsa CU nguoi-khac", khoa])


if __name__ == "__main__":
    unittest.main()
