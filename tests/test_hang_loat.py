"""Làm hàng loạt: tìm video, chuẩn bị, xuất, một video lỗi không làm dừng cả loạt."""
import unittest
from pathlib import Path
from unittest import mock

from chung import CO_FFMPEG, CoThuMucTam, co_thu_vien

from douyin_core import batch

TEN = "20260101_76000000000000001{:02d}_《测试》"


class TimVaChay(CoThuMucTam):
    def test_tim_video_bo_ban_xuat(self):
        self.ghi("a.mp4")
        self.ghi("kenh_1234567890/b.mp4")
        self.ghi("kenh_1234567890/20260101_x_000001/c.mp4")
        self.ghi("kenh_1234567890/20260101_x_000001/c_vi_thuyetminh.mp4")
        self.ghi("sub_viet/d.mp4")
        self.ghi("e.part.mp4")
        self.assertEqual(sorted(p.name for p in batch.find_videos(self.tam)), ["a.mp4", "b.mp4", "c.mp4"])

    def chuan_bi(self, dich):
        videos = [self.ghi(TEN.format(i) + ".mp4") for i in (1, 2, 3)]

        def tao_sub(cfg, *a):
            if "02_" in cfg["video"]:
                raise RuntimeError("video hỏng")
            Path(cfg["out"]).write_text("1\n00:00:01,000 --> 00:00:02,000\n你好\n", encoding="utf-8")

        with mock.patch.object(batch, "zh_sub", tao_sub), mock.patch.object(batch, "run_translate", dich), \
                mock.patch.object(batch.introcard, "find_card", lambda *a, **k: None):
            return batch.run(videos, batch.prepare_one, dict(model="m", translate=True), self.log, self.prog, self.stop())

    def test_loi_mot_video_van_lam_tiep(self):
        def dich(cfg, *a):
            Path(cfg["dst"]).write_text("1\n00:00:01,000 --> 00:00:02,000\nChào\n", encoding="utf-8")
        kq = self.chuan_bi(dich)
        self.assertEqual([r["error"] for r in kq], [False, True, False])
        self.assertTrue(batch.state(kq[0]["video"])["vi"])
        self.assertTrue(kq[1]["video"].is_file())          # video lỗi vẫn theo được tới chỗ mới
        self.assertIn("lỗi 1", batch.summary(kq))

    def test_google_chan_thi_thoi_gui(self):
        goi = []

        def dich(cfg, *a):
            goi.append(1)
            raise RuntimeError("Google đang CHẶN (429)")
        kq = self.chuan_bi(dich)
        self.assertEqual(len(goi), 1)
        self.assertTrue(batch.state(kq[2]["video"])["zh"])


@unittest.skipUnless(CO_FFMPEG and co_thu_vien("PIL", "numpy"), "thiếu ffmpeg hoặc thư viện ảnh")
class XuatLoat(CoThuMucTam):
    def test_xuat_va_bo_qua(self):
        co = self.video(TEN.format(1) + ".mp4", 3)
        self.srt(TEN.format(1) + ".vi.srt", ["Chào", "♪"])
        chua = self.video("khac/" + TEN.format(2) + ".mp4", 2)
        opts = dict(burn=True, dub=False, size=7.0, overwrite=False)
        kq = batch.run([co, chua], batch.export_one, opts, self.log, self.prog, self.stop())
        self.assertEqual([r["skipped"] for r in kq], [False, True], [r["note"] for r in kq])
        self.assertEqual(batch.state(kq[0]["video"])["outputs"], ["sub"])
        lai = batch.run([kq[0]["video"]], batch.export_one, opts, self.log, self.prog, self.stop())
        self.assertIn("đã xuất rồi", lai[0]["note"])


if __name__ == "__main__":
    unittest.main()
