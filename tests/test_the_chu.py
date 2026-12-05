"""Thẻ chữ mở đầu: dò đoạn nền đen, xóa dấu ✦ ở góc ảnh thay thế."""
import unittest

from chung import CoThuMucTam, co_thu_vien

from douyin_core import introcard


@unittest.skipUnless(co_thu_vien("numpy", "cv2", "PIL"), "thiếu numpy / opencv / pillow")
class DauSao(CoThuMucTam):
    def anh(self, co_dau=True):
        import numpy as np
        from PIL import Image, ImageDraw
        im = Image.new("RGB", (1376, 768), (8, 8, 6))
        ImageDraw.Draw(im).text((200, 300), "XIN CHAO", fill=(245, 235, 210))
        a = np.array(im).astype(np.float32)
        if co_dau:
            lop = (0.5 * introcard._star(48))[..., None]
            o = a[624:672, 1232:1280]
            a[624:672, 1232:1280] = o * (1 - lop) + 255 * lop
        return Image.fromarray(a.astype(np.uint8))

    def test_xoa_dung_cho(self):
        import numpy as np
        sach, cho = introcard.remove_sparkle(self.anh())
        self.assertIsNotNone(cho)
        self.assertLessEqual(abs(cho[0] - 1232) + abs(cho[1] - 624), 4)
        self.assertLess(int(np.array(sach)[620:676, 1228:1284].max()), 30)

    def test_anh_khong_co_dau_giu_nguyen(self):
        goc = self.anh(co_dau=False)
        sach, cho = introcard.remove_sparkle(goc)
        self.assertIsNone(cho)
        self.assertEqual(sach.tobytes(), goc.tobytes())

    def test_anh_ve_dung_khung(self):
        from PIL import Image
        nguon = self.tam / "a.png"
        self.anh().save(nguon)
        introcard.prepare_image(nguon, 640, 360, self.tam / "b.png", clean=True, log=self.log)
        with Image.open(self.tam / "b.png") as im:
            self.assertEqual(im.size, (640, 360))

    def test_anh_hong(self):
        with self.assertRaises(RuntimeError):
            introcard.prepare_image(self.ghi("hong.png", b"khong phai anh"), 64, 36, self.tam / "c.png")


class DoDoanDen(unittest.TestCase):
    def test_doan_du_dai_moi_tinh(self):
        den, canh, the = (0.99, 0.0, 10.0), (0.1, 0.8, 250.0), (0.9, 0.05, 250.0)
        muc = [canh] * 30 + [the] * 60 + [canh] * 30 + [the] * 5 + [den] * 3
        doan = introcard.candidate_runs(muc)
        self.assertEqual(doan[0], (30, 89))
        self.assertEqual(len(doan), 1)


if __name__ == "__main__":
    unittest.main()
