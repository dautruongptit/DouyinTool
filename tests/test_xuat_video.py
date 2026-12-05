"""Xuất video thật bằng ffmpeg trên video tạo sẵn: chèn sub, thay thẻ chữ bằng ảnh."""
import subprocess
import unittest

from chung import CO_FFMPEG, CoThuMucTam, co_thu_vien

from douyin_core.pipeline import sub_video


@unittest.skipUnless(CO_FFMPEG and co_thu_vien("PIL", "numpy", "cv2"), "thiếu ffmpeg hoặc thư viện ảnh")
class XuatVideo(CoThuMucTam):
    def khung(self, video, giay):
        from PIL import Image
        f = self.tam / "khung.png"
        subprocess.run(["ffmpeg", "-nostdin", "-loglevel", "error", "-y", "-ss", str(giay), "-i", str(video),
                        "-frames:v", "1", str(f)], check=True)
        with Image.open(f) as im:
            return im.convert("RGB").copy()

    def test_sub_va_anh_the_chu(self):
        from PIL import Image
        v = self.video("v.mp4")
        sub = self.srt("v.vi.srt", ["♪", "Xin chào", "♪", "Tạm biệt"])
        anh = self.tam / "the.png"
        Image.new("RGB", (640, 360), (200, 30, 30)).save(anh)
        ra = sub_video(dict(video=str(v), srt=str(sub), out_dir=str(self.tam / "ra"), burn=True, dub=False, size=7.0,
                            intro=dict(image=str(anh), start=0.0, end=0.8)), self.log, self.prog, self.stop())[-1]
        self.assertTrue(ra.is_file())
        do = self.khung(ra, 0.4).getpixel((320, 60))
        self.assertGreater(do[0], 150)                                   # ảnh thay thế phủ lên
        self.assertLess(self.khung(ra, 5.5).getpixel((320, 60))[0], 90)  # sau đó là hình gốc
        self.assertTrue(any("không phải chữ" in m for m in self.nhat_ky))

    def test_toan_ky_hieu_thi_khong_xu_ly(self):
        v = self.video("v.mp4", 2)
        with self.assertRaises(RuntimeError) as loi:
            sub_video(dict(video=str(v), srt=str(self.srt("r.srt", ["♪"])), out_dir=str(self.tam / "ra"), burn=True,
                           dub=False), self.log, self.prog, self.stop())
        self.assertIn("không có câu nào là chữ", str(loi.exception))
        self.assertFalse((self.tam / "ra").exists())


if __name__ == "__main__":
    unittest.main()
