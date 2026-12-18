"""Tạo sub khớp chữ trên hình: câu chỉ nghe được mà chữ nằm NGOÀI dải sub (chữ to giữa khung đoạn mở đầu, chữ viết
tay cuối video) không được bỏ như lời hát (hybridsub.rescue_unseen). Không cần ffmpeg / bộ đọc chữ thật."""
import unittest
from pathlib import Path

from chung import CoThuMucTam

from douyin_core import hybridsub

STATIC = [([[0, 0], [100, 0], [100, 20], [0, 20]], "人间叙影AIGC", "0.9"),            # tên kênh luôn có
          ([[1800, 100], [1830, 100], [1830, 500], [1800, 500]], "无不良引导请树立正确的价值观", "0.8")]


def o(y, text, score="0.85"):
    return [[400, y - 20], [900, y - 20], [900, y + 20], [400, y + 20]], text, score


class ChuNgoaiDaiSub(CoThuMucTam):
    def chay(self, man, unseen):
        """man(t) -> các dòng chữ trên cả khung hình ở giây t."""
        lan = []

        def grab(video, t, dest, max_w=None):
            lan.append(round(t, 2))
            Path(dest).write_bytes(b"x")
            return True

        def read(path):
            return STATIC + man(lan[-1]), 0.1
        return hybridsub.rescue_unseen(self.tam / "v.mp4", unseen, read, grab=grab, work=self.tam, duration=80), lan

    def test_chu_giua_khung_khop_loi_thi_giu_va_lay_chu_tren_hinh(self):
        man = lambda t: [o(460, "你生理期提前")] + ([o(570, "你自己身上没感觉吗")] if t >= 1 else [])
        (giu, bo, nghi), _ = self.chay(man, [(0.0, 2.2, "你生理期提前你自己身上没感觉嘛", "whisper")])
        self.assertEqual(giu, [(0.0, 2.2, "你生理期提前你自己身上没感觉吗", "ocr")])   # 2 dòng ghép theo thứ tự trên-dưới
        self.assertEqual((bo, nghi), ([], []))

    def test_khop_vua_thi_giu_chu_nghe_va_danh_dau(self):
        man = lambda t: [o(460, "真的只在相爱的时候作数")]
        (giu, bo, nghi), _ = self.chay(man, [(78.6, 80.5, "真的只在相爱的时候做数呀呀", "whisper")])
        self.assertEqual(giu, [(78.6, 80.5, "真的只在相爱的时候做数呀呀", "whisper")])
        self.assertEqual(nghi[0]["notes"], [["做", "作", "hình"]])

    def test_chu_hien_tre_hon_tieng_van_nhan(self):
        man = lambda t: [o(260, "相爱时说")] if 77 < t < 78 else ([o(260, "相爱时说的话")] if t >= 78 else [])
        (giu, bo, _), lan = self.chay(man, [(76.0, 77.2, "相爱时说的话", "whisper")])
        self.assertEqual(giu, [(76.0, 77.2, "相爱时说的话", "ocr")])          # lấy bản viết đủ, bỏ bản đang viết dở
        self.assertTrue(any(t > 77.2 for t in lan))

    def test_loi_hat_khong_co_chu_thi_van_bo(self):
        (giu, bo, _), _ = self.chay(lambda t: [], [(10.0, 12.0, "爱你一万年", "whisper")])
        self.assertEqual((giu, bo), ([], [(10.0, 12.0, "爱你一万年", "whisper")]))

    def test_chu_tren_hinh_khong_lien_quan_thi_van_bo(self):
        (giu, bo, _), _ = self.chay(lambda t: [o(400, "欢迎关注点赞")], [(10.0, 12.0, "爱你一万年", "whisper")])
        self.assertEqual(len(bo), 1)


if __name__ == "__main__":
    unittest.main()
