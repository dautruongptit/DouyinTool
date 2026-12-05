"""Chọn bộ mã hoá khi xuất video và tự quay về CPU khi phần cứng lỗi."""
import unittest
from unittest import mock

from chung import CO_FFMPEG, CoThuMucTam, co_thu_vien

from douyin_core import compile as nc
from douyin_core.pipeline import vsub_cfg


def chi_co(*ten):
    return mock.patch.object(nc, "encoder_works", lambda n: n in ten)


class Chon(unittest.TestCase):
    def setUp(self):
        env = mock.patch.dict("os.environ", {"DOUYIN_ENCODER": ""})
        env.start()
        self.addCleanup(env.stop)

    def test_uu_tien(self):
        with chi_co("h264_nvenc", "h264_qsv"):
            self.assertEqual(nc.pick_encoder(640, 360), "h264_nvenc")
        with chi_co("h264_qsv"):
            self.assertEqual(nc.pick_encoder(1920, 1080), "h264_qsv")
            self.assertEqual(nc.pick_encoder(1024, 576), "libx264")
        with chi_co():
            self.assertEqual(nc.pick_encoder(1920, 1080), "libx264")

    def test_ep_chon(self):
        with chi_co("h264_nvenc"):
            self.assertEqual(nc.pick_encoder(1920, 1080, "cpu"), "libx264")
            self.assertEqual(nc.pick_encoder(1920, 1080, "h264_qsv"), "libx264")


@unittest.skipUnless(CO_FFMPEG and co_thu_vien("PIL"), "thiếu ffmpeg hoặc pillow")
class QuayVeCpu(CoThuMucTam):
    def test_phan_cung_loi_thi_lam_lai(self):
        v = self.video("v.mp4", 2)
        self.srt("v.vi.srt", ["Chào"])
        ra = self.tam / "ra.mp4"
        that = nc.encoder_args
        hong = lambda ten, crf: ["-c:v", "khong_co_bo_nay"] if ten != "libx264" else that(ten, crf)
        with mock.patch.object(nc, "pick_encoder", lambda *a: "h264_gia"), mock.patch.object(nc, "encoder_args", hong), \
                mock.patch.dict(nc._encoder_works, {}):
            nc.run_compile(vsub_cfg(v, ra, self.tam, wm_text=""), self.log, self.prog, self.stop())
        self.assertTrue(ra.is_file())
        self.assertTrue(any("làm lại bằng CPU" in m for m in self.nhat_ky))


if __name__ == "__main__":
    unittest.main()
