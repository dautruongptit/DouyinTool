"""Tải không có âm thanh (tab 1, 1b): bỏ tiếng sau khi tải, giữ nguyên hình; lỗi thì giữ bản có tiếng."""
import json
import shutil
import subprocess
import unittest
from pathlib import Path
from unittest import mock

from chung import CoThuMucTam

from douyin_core import common, douyin, music, phieu
from douyin_core.sheetdownload import DownloadSheet

CO_FFMPEG = bool(shutil.which("ffmpeg") and shutil.which("ffprobe"))
URL_SHEET = "https://script.google.com/macros/s/AKfycbx-thu/exec"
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


def tao_nhac(dest, giay=3):
    subprocess.run(["ffmpeg", "-v", "error", "-y", "-f", "lavfi", "-i", f"sine=frequency=660:duration={giay}",
                    "-c:a", "pcm_s16le", str(dest)], check=True)


@unittest.skipUnless(CO_FFMPEG, "máy chưa có ffmpeg")
class ThayNhac(CoThuMucTam):
    """Tải không có âm thanh + chọn một bài nhạc: nhạc thay vào tiếng gốc, hình giữ nguyên."""

    def test_thay_nhac_vao_video_da_bo_tieng(self):
        f, nhac = self.tam / "a.mp4", self.tam / "bai.wav"
        tao_video(f)
        tao_nhac(nhac, giay=3)                                     # nhạc dài hơn video 1 giây: phải cắt cho vừa
        self.assertTrue(common.strip_audio(f, self.log))
        self.assertFalse(common.probe(f)[1])
        self.assertTrue(music.replace_audio(f, nhac, 100, self.log))
        thoi_luong, co_tieng = common.probe(f)
        self.assertTrue(co_tieng)
        self.assertAlmostEqual(thoi_luong, 1.0, delta=0.4)        # dài đúng video, không dài theo nhạc
        self.assertEqual(sorted(p.name for p in self.tam.iterdir()), ["a.mp4", "bai.wav"])      # không để file tạm

    def test_nhac_hong_thi_video_giu_nguyen_khong_tieng(self):
        f, nhac = self.tam / "a.mp4", self.tam / "hong.mp3"
        tao_video(f)
        common.strip_audio(f, self.log)
        goc = f.read_bytes()
        nhac.write_bytes(b"khong phai nhac")
        self.assertFalse(music.replace_audio(f, nhac, 100, self.log))
        self.assertEqual(f.read_bytes(), goc)
        self.assertIn("không ghép được nhạc", "\n".join(self.nhat_ky))
        self.assertEqual(sorted(p.name for p in self.tam.iterdir()), ["a.mp4", "hong.mp3"])


@unittest.skipUnless(CO_FFMPEG, "máy chưa có ffmpeg")
class TaiThayNhac(CoThuMucTam):
    def tai(self, may=None, **cfg_them):
        def gia(session, url, dest, stop, retries=3, log=None, **k):
            tao_video(dest)
            return True, None
        cfg = dict(out=str(self.tam / "Tiktok"), per_video=True, thumbs=False, info=False, sleep=0, **cfg_them)
        if may:
            cfg["report"] = DownloadSheet(URL_SHEET, "ma", session=may)
        with mock.patch.object(douyin, "download_file", gia):
            douyin.download_items(cfg, dict(items=[video_gia(1)], cookies=[], ua="thu"), self.log, self.prog, self.stop())
        return douyin.downloaded_file(self.tam / "Tiktok", video_gia(1))

    def test_bo_tieng_roi_thay_nhac_va_ghi_vao_phieu_va_sheet(self):
        nhac = self.tam / "I DO - 911.wav"
        tao_nhac(nhac)
        may = mock.Mock()
        may.post.return_value = mock.Mock(status_code=200, json=lambda: {"ok": True, "added": 1, "updated": 0})
        mp4 = self.tai(may, mute=True, music=str(nhac), music_volume=80)
        self.assertTrue(common.probe(mp4)[1])                                          # có tiếng: là tiếng của nhạc
        self.assertIn("thay nhạc: I DO - 911", "\n".join(phieu.read_log(mp4.parent)))
        rows = json.loads(may.post.call_args.kwargs["data"])["rows"]
        self.assertEqual(rows[0]["Trạng thái download"], "Đã tải (thay nhạc: I DO - 911)")

    def test_khong_tich_bo_tieng_thi_bo_qua_nhac(self):
        nhac = self.tam / "bai.wav"
        tao_nhac(nhac)
        mp4 = self.tai(music=str(nhac))                                                 # mute không bật
        self.assertTrue(common.probe(mp4)[1])
        self.assertNotIn("thay nhạc", "\n".join(phieu.read_log(mp4.parent)))

    def test_chon_nhac_nhung_file_mat_thi_bao_loi_truoc_khi_tai(self):
        with self.assertRaises(RuntimeError) as e:
            self.tai(mute=True, music=str(self.tam / "mat.mp3"))
        self.assertIn("file nhạc", str(e.exception))
        self.assertFalse((self.tam / "Tiktok").exists() and any((self.tam / "Tiktok").iterdir()))   # chưa tải gì


class ThieuFfmpeg(CoThuMucTam):
    def test_bao_loi_ro_rang_truoc_khi_tai(self):
        cfg = dict(out=str(self.tam / "T"), thumbs=False, info=False, sleep=0, mute=True)
        with mock.patch.object(douyin.shutil, "which", lambda name: None):
            with self.assertRaises(RuntimeError) as e:
                douyin.download_items(cfg, dict(items=[video_gia(1)], cookies=[], ua="thu"), self.log, self.prog, self.stop())
        self.assertIn("ffmpeg", str(e.exception))


if __name__ == "__main__":
    unittest.main()
