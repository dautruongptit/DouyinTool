"""Ảnh bìa: gắn thumbnail gốc vào MP4, tải về là có, bản xuất vẫn giữ."""
import shutil
import subprocess
import unittest
from unittest import mock

from chung import CO_FFMPEG, CoThuMucTam, co_thu_vien

from douyin_core import douyin
from douyin_core.compile import run_compile, video_size
from douyin_core.cover import cover_stream, embed_cover, extract_cover, keep_cover, sidecar

DO, XANH = (200, 30, 30), (32, 80, 128)


@unittest.skipUnless(CO_FFMPEG and co_thu_vien("PIL"), "cần ffmpeg và Pillow")
class AnhBia(CoThuMucTam):
    def anh(self, rel):
        """Ảnh bìa đỏ, khổ dọc và to hơn video."""
        from PIL import Image
        f = self.tam / rel
        f.parent.mkdir(parents=True, exist_ok=True)
        Image.new("RGB", (721, 961), DO).save(f)
        return f

    def mau(self, anh):
        from PIL import Image
        return Image.open(anh).convert("RGB").getpixel((10, 10))

    def gan_mau(self, co, mong):
        self.assertTrue(all(abs(a - b) < 20 for a, b in zip(co, mong)), f"{co} != {mong}")

    def khung(self, video):
        """Khung hình đầu, lấy như trang web lấy: không chỉ định luồng."""
        out = self.tam / "khung.png"
        subprocess.run(["ffmpeg", "-y", "-v", "error", "-ss", "1", "-i", str(video), "-frames:v", "1", "-update", "1",
                        str(out)], check=True)
        return self.mau(out)

    def test_gan_va_doc_lai(self):
        v = self.video("a.mp4", 3)
        anh = self.anh("a_thumbnail.png")
        luc = v.stat().st_mtime - 5000
        import os
        os.utime(v, (luc, luc))
        self.assertIsNone(cover_stream(v))
        self.assertEqual(sidecar(v), anh)
        embed_cover(v, anh, self.log)
        embed_cover(v, anh, self.log)                                       # gắn lại: thay, không chồng thêm
        r = subprocess.run(["ffprobe", "-v", "error", "-show_entries", "stream=codec_type", "-of", "csv=p=0", str(v)],
                           capture_output=True, text=True)
        self.assertEqual(sorted(r.stdout.split()), ["audio", "video", "video"])
        self.assertEqual(video_size(v), (640, 360))
        self.gan_mau(self.khung(v), XANH)                                    # hình video không bị bìa chen vào
        self.gan_mau(self.mau(extract_cover(v, self.tam / "ra.png")), DO)
        self.assertAlmostEqual(v.stat().st_mtime, luc, delta=2)
        self.assertEqual(list(self.tam.glob("*.part*")), [])

    def test_anh_hong_khong_lam_hong_video(self):
        v = self.video("a.mp4", 2)
        truoc = v.read_bytes()
        with self.assertRaises(RuntimeError):
            embed_cover(v, self.ghi("hong.png", "khong phai anh"), self.log)
        self.assertEqual(v.read_bytes(), truoc)
        self.assertEqual(list(self.tam.glob("*.part*")), [])
        self.assertFalse(keep_cover(v, v.with_name("khong_co.mp4"), self.log))   # nguồn không có bìa: thôi

    def test_ban_xuat_va_ghep_giu_bia(self):
        v = self.video("nguon/a.mp4", 3)
        embed_cover(v, self.anh("bia.png"), self.log)

        def xuat(nguon, ra):
            run_compile(dict(folder=str(nguon), out=str(ra), target=10 ** 9, tol=0.15, order="oldest", size="640x360",
                             fps=30, exact=False, crf=28, encoder="cpu", wm=dict(mode="none")),
                        self.log, self.prog, self.stop())
            return ra
        mot = xuat(v, self.tam / "ra_mot.mp4")
        self.assertIsNotNone(cover_stream(mot))
        self.gan_mau(self.khung(mot), XANH)
        shutil.copyfile(v, v.with_name("b.mp4"))
        nhieu = xuat(v.parent, self.tam / "ra_nhieu.mp4")                    # ghép nhiều video có bìa vẫn chạy
        self.assertIsNone(cover_stream(nhieu))
        self.assertEqual(video_size(nhieu), (640, 360))

    @unittest.skipUnless(co_thu_vien("requests"), "cần requests")
    def test_tai_ve_la_co_bia(self):
        goc_video, goc_anh = self.video("goc.mp4", 2), self.anh("goc.png")
        goi = []

        def tai(session, url, dest, stop, retries=3, log=None, **k):
            url = url[0] if isinstance(url, list) else url                  # video: danh sách link máy chủ
            goi.append(url)
            shutil.copyfile(goc_video if url.endswith(".mp4") else goc_anh, dest)
            return True, None
        a = dict(aweme_id="7668529620253317193", desc="Thu", create_time=1_780_000_000,
                 video=dict(play_addr=dict(url_list=["https://x/v.mp4"]), cover=dict(url_list=["https://x/c.jpg"])))
        cfg = dict(out=str(self.tam / "ra"), thumbs=True, info=False, sleep=0)
        res = dict(items=[a], cookies=[], ua="thu")
        with mock.patch.object(douyin, "download_file", tai):
            douyin.download_items(cfg, res, self.log, self.prog, self.stop())
            mp4 = douyin.downloaded_file(self.tam / "ra", a)
            self.assertIsNotNone(cover_stream(mp4))
            self.assertIsNotNone(sidecar(mp4))
            shutil.copyfile(goc_video, mp4)                                  # video tải từ bản cũ: chưa có bìa
            so_lan = len(goi)
            douyin.download_items(cfg, res, self.log, self.prog, self.stop())
        self.assertIsNotNone(cover_stream(mp4))
        self.assertEqual(len(goi), so_lan)                                   # không tải lại video lẫn ảnh


if __name__ == "__main__":
    unittest.main()
