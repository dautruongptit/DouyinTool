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


def do_dai_luong(f, loai):
    """Độ dài (giây) của luồng 'v' (hình) hoặc 'a' (tiếng) trong file, đo bằng ffprobe."""
    import subprocess
    out = subprocess.run(["ffprobe", "-v", "error", "-select_streams", loai, "-show_entries", "stream=duration",
                          "-of", "csv=p=0", str(f)], capture_output=True, text=True, check=True).stdout.split()
    return [float(x) for x in out]


def tao_nhac(dest, giay):
    import subprocess
    subprocess.run(["ffmpeg", "-v", "error", "-y", "-f", "lavfi", "-i", f"sine=frequency=660:duration={giay}",
                    "-c:a", "pcm_s16le", str(dest)], check=True)


@unittest.skipUnless(CO_FFMPEG, "máy chưa có ffmpeg")
class ThayNhacHangLoat(CoThuMucTam):
    """Tab 4, bước 3: tắt tiếng + thay nhạc, tách riêng với sub. Hết video là hết nhạc; video gốc giữ nguyên."""

    def lam(self, ten, giay_video, giay_nhac, **them):
        co = self.video(TEN.format(ten) + ".mp4", giay_video)
        nhac = self.tam / f"bai{ten}.wav"
        tao_nhac(nhac, giay_nhac)
        opts = dict(music=str(nhac), music_volume=100, overwrite=False)
        opts.update(them)
        kq = batch.run([co], batch.music_one, opts, self.log, self.prog, self.stop(), organize=False)[0]
        return co, kq, co.parent / batch.MUSIC_DIR / co.name

    def kiem_tra_khop(self, ra, giay_video):
        hinh, tieng = do_dai_luong(ra, "v"), do_dai_luong(ra, "a")
        self.assertEqual(len(tieng), 1, "chỉ còn MỘT luồng tiếng (nhạc), không trộn với tiếng gốc")
        self.assertAlmostEqual(hinh[0], giay_video, delta=0.3)
        self.assertAlmostEqual(tieng[0], hinh[0], delta=0.15)        # nhạc hết đúng lúc video hết

    def test_nhac_dai_hon_video_thi_cat_cho_vua(self):
        co, kq, ra = self.lam(1, 3, 12)
        self.assertFalse(kq["error"] or kq["skipped"], kq["note"])
        self.kiem_tra_khop(ra, 3)

    def test_nhac_ngan_hon_video_thi_lap_cho_du(self):
        co, kq, ra = self.lam(2, 5, 1)
        self.assertFalse(kq["error"] or kq["skipped"], kq["note"])
        self.kiem_tra_khop(ra, 5)

    def test_video_goc_giu_nguyen_va_khong_gom_thu_muc_va_khong_de_file_tam(self):
        co, kq, ra = self.lam(3, 3, 3)
        self.assertTrue(co.is_file())                                # video gốc vẫn ở chỗ cũ
        self.assertEqual(do_dai_luong(co, "a")[0] > 2.9, True)       # và vẫn là tiếng gốc (sine 3 giây)
        self.assertEqual(sorted(f.name for f in ra.parent.iterdir()), [ra.name])
        self.assertNotIn(batch.MUSIC_DIR, [v.parent.name for v in batch.find_videos(self.tam)])   # không bị coi là video nguồn

    def test_da_thay_roi_thi_bo_qua_tru_khi_xuat_lai(self):
        co, kq, ra = self.lam(4, 3, 3)
        lai = batch.run([co], batch.music_one, dict(music=str(self.tam / "bai4.wav"), overwrite=False), self.log,
                        self.prog, self.stop(), organize=False)[0]
        self.assertTrue(lai["skipped"])
        self.assertIn("đã thay nhạc rồi", lai["note"])
        moi = batch.run([co], batch.music_one, dict(music=str(self.tam / "bai4.wav"), overwrite=True), self.log,
                        self.prog, self.stop(), organize=False)[0]
        self.assertFalse(moi["skipped"], moi["note"])

    def test_chua_chon_nhac_hoac_file_mat_thi_bo_qua(self):
        co, kq, ra = self.lam(5, 3, 3, music=None)
        self.assertIn("chưa chọn nhạc", kq["note"])
        co, kq, ra = self.lam(6, 3, 3, music=str(self.tam / "khong_co.mp3"))
        self.assertIn("không thấy file nhạc", kq["note"])
        self.assertFalse(ra.exists())

    def test_xuat_sub_khong_con_dinh_toi_nhac(self):
        co = self.video(TEN.format(7) + ".mp4", 3)
        self.srt(TEN.format(7) + ".vi.srt", ["Chào", "Tạm biệt"])
        opts = dict(burn=True, dub=False, size=7.0, overwrite=False, music="x.mp3")      # tùy chọn lạ không được làm gì
        kq = batch.run([co], batch.export_one, opts, self.log, self.prog, self.stop())[0]
        self.assertFalse(kq["skipped"], kq["note"])
        self.assertNotIn("nhạc", kq["note"])


if __name__ == "__main__":
    unittest.main()
