"""Tải không có âm thanh (tab 1, 1b): bỏ tiếng sau khi tải, giữ nguyên hình; lỗi thì giữ bản có tiếng."""
import shutil
import subprocess
import unittest
from pathlib import Path
from unittest import mock

from chung import CoThuMucTam

from douyin_core import common, douyin, phieu

CO_FFMPEG = bool(shutil.which("ffmpeg") and shutil.which("ffprobe"))
TAC_GIA = dict(nickname="古卷残灯", uid="7599951724154487857", unique_id="34744914116", sec_uid="MS4wLjAB_abc-1")


def tao_video(dest, co_tieng=True):
    """Video 1 giây 64x64 thật (có tiếng hay không) bằng ffmpeg."""
    cmd = ["ffmpeg", "-v", "error", "-y", "-f", "lavfi", "-i", "testsrc=size=64x64:rate=10:duration=1"]
    cmd += ["-f", "lavfi", "-i", "sine=duration=1", "-c:a", "aac"] if co_tieng else ["-an"]
    subprocess.run(cmd + ["-c:v", "mpeg4", "-pix_fmt", "yuv420p", str(dest)], check=True)


def video_gia(so=1):
    return dict(aweme_id=f"76674173241781121{so:02d}", create_time=1785200000, desc=f"video {so}", author=TAC_GIA,
                video=dict(play_addr=dict(url_list=["http://vi.du/v.mp4"])))


@unittest.skipUnless(CO_FFMPEG, "máy chưa có ffmpeg")
class BoAmThanh(CoThuMucTam):
    def test_bo_tieng_giu_nguyen_hinh(self):
        f = self.tam / "a.mp4"
        tao_video(f)
        self.assertTrue(common.probe(f)[1])                       # ban đầu có tiếng
        self.assertTrue(common.strip_audio(f, self.log))
        thoi_luong, co_tieng = common.probe(f)
        self.assertFalse(co_tieng)
        self.assertAlmostEqual(thoi_luong, 1.0, delta=0.3)        # hình còn nguyên độ dài
        self.assertEqual([p.name for p in self.tam.iterdir()], ["a.mp4"])   # không để lại file tạm

    def test_video_von_khong_co_tieng_khong_dong_vao(self):
        f = self.tam / "b.mp4"
        tao_video(f, co_tieng=False)
        goc = f.read_bytes()
        self.assertTrue(common.strip_audio(f, self.log))
        self.assertEqual(f.read_bytes(), goc)

    def test_file_hong_thi_giu_nguyen_ban_goc(self):
        f = self.tam / "c.mp4"
        f.write_bytes(b"khong phai video")
        self.assertFalse(common.strip_audio(f, self.log))
        self.assertEqual(f.read_bytes(), b"khong phai video")
        self.assertEqual([p.name for p in self.tam.iterdir()], ["c.mp4"])


@unittest.skipUnless(CO_FFMPEG, "máy chưa có ffmpeg")
class TaiKhongAmThanh(CoThuMucTam):
    def tai(self, **cfg_them):
        def gia(session, url, dest, stop, retries=3, log=None, **k):
            tao_video(dest)
            return True, None
        cfg = dict(out=str(self.tam / "Tiktok"), per_video=True, thumbs=False, info=False, sleep=0, **cfg_them)
        res = dict(items=[video_gia(1)], cookies=[], ua="thu")
        with mock.patch.object(douyin, "download_file", gia):
            douyin.download_items(cfg, res, self.log, self.prog, self.stop())
        return douyin.downloaded_file(self.tam / "Tiktok", video_gia(1))

    def test_mute_bat_thi_file_chi_con_hinh(self):
        mp4 = self.tai(mute=True)
        self.assertFalse(common.probe(mp4)[1])
        self.assertIn("đã bỏ âm thanh", "\n".join(self.nhat_ky))
        self.assertIn("đã bỏ âm thanh", "\n".join(phieu.read_log(mp4.parent)))   # phiếu ghi lại

    def test_mac_dinh_van_co_tieng(self):
        mp4 = self.tai()
        self.assertTrue(common.probe(mp4)[1])

    def test_khong_bo_duoc_thi_giu_ban_co_tieng_va_bao(self):
        with mock.patch.object(douyin, "strip_audio", lambda p, log=None: False):
            mp4 = self.tai(mute=True)
        self.assertTrue(common.probe(mp4)[1])
        self.assertIn("GIỮ bản có âm thanh", "\n".join(self.nhat_ky))


class ThieuFfmpeg(CoThuMucTam):
    def test_bao_loi_ro_rang_truoc_khi_tai(self):
        cfg = dict(out=str(self.tam / "T"), thumbs=False, info=False, sleep=0, mute=True)
        with mock.patch.object(douyin.shutil, "which", lambda name: None):
            with self.assertRaises(RuntimeError) as e:
                douyin.download_items(cfg, dict(items=[video_gia(1)], cookies=[], ua="thu"), self.log, self.prog, self.stop())
        self.assertIn("ffmpeg", str(e.exception))


if __name__ == "__main__":
    unittest.main()
