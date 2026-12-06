"""Sub khớp gốc: tìm dải sub nhờ lời nói, bỏ câu không có chữ trên hình, sửa chữ Trung trong cửa sổ soát.
Bộ đọc chữ giả: không cần GPU."""
import threading
import unittest

from chung import CO_FFMPEG, CoThuMucTam, co_thu_vien

from douyin_core import compile as ghep, hybridsub, review

LOI = [(0.5, 1.5, "来爸爸给你吃一口"), (2.5, 3.5, "你给他吃一口能咋的"), (4.5, 5.5, "来妈妈喂你")]


class ChuKhopLoi(unittest.TestCase):
    def test_khop_va_khong_khop(self):
        self.assertTrue(ghep.says_the_same("你给她吃一口能咋的", "行了行了,你给他吃一口能咋的"))   # hình chỉ có nửa sau
        self.assertTrue(ghep.says_the_same("来妈妈喂你", "来,妈妈喂你"))
        self.assertFalse(ghep.says_the_same("抖音号", "来,妈妈喂你"))
        self.assertFalse(ghep.says_the_same("聊斋系列之水莽鬼", "来爸爸给你吃一口"))
        self.assertFalse(ghep.says_the_same("啊", "啊"))                                          # một chữ: không đủ tin


@unittest.skipUnless(CO_FFMPEG and co_thu_vien("PIL"), "cần ffmpeg, Pillow")
class TimDaiSub(CoThuMucTam):
    def do(self, hints):
        so_lan = [0]

        def doc(path):
            """Khung nào cũng có logo trên cao; chỉ 3 khung đầu được hỏi có dòng sub ở dưới."""
            so_lan[0] += 1
            o = [([[10, 10], [110, 10], [110, 30], [10, 30]], "卡通频道", 0.99)]
            if so_lan[0] <= 3:
                o.append(([[200, 120], [440, 120], [440, 145], [200, 145]], LOI[so_lan[0] - 1][2], 0.99))
            return o
        return ghep.detect_cn_region([self.video("v.mp4")], self.log, threading.Event(), ocr=doc, hints=hints)

    def test_co_loi_thi_tim_dung_dong_sub(self):
        dai = self.do(LOI)                                     # khung 640x360, nửa dưới: dòng sub ở y 300..325
        self.assertTrue(80 < dai["top"] < 85, dai)
        self.assertEqual((dai["seen"], dai["frames"]), (3, 3))

    def test_khong_co_loi_thi_do_rai_deu(self):
        dai = self.do(None)                                    # sub chỉ 3/12 khung: cách cũ chọn nhầm logo
        self.assertTrue(dai["top"] < 60, dai)


@unittest.skipUnless(CO_FFMPEG, "cần ffmpeg")
class LuuAnhCuaCau(CoThuMucTam):
    def test_luu_vao_thu_muc_video_khong_ghi_de(self):
        video = self.video("kenh/truyen.mp4", giay=3)
        cau = dict(start=1.0, end=2.0, zh="", vi="")
        dau, sau = review.save_frame(video, cau), review.save_frame(video, cau)
        self.assertEqual((dau.parent, dau.name, sau.name),
                         (video.parent, "truyen_anh_00m01.5s.png", "truyen_anh_00m01.5s_2.png"))
        self.assertEqual(dau.read_bytes()[:4], b"\x89PNG")

    def test_ngoai_video_thi_bao_loi(self):
        with self.assertRaises(RuntimeError):
            review.save_frame(self.video("v.mp4", giay=1), dict(start=50.0, end=51.0))


class BoCauKhongCoChu(unittest.TestCase):
    def cau(self, *nguon):
        return [(float(i), i + 0.8, f"câu {i}", n) for i, n in enumerate(nguon)]

    def test_loi_hat_cuoi_video_bi_bo(self):
        giu, bo = hybridsub.drop_unseen(self.cau("ocr", "ocr", "ocr", "ocr", "whisper", "whisper"))
        self.assertEqual((len(giu), len(bo)), (4, 2))

    def test_chu_tren_hinh_it_thi_khong_dam_bo(self):
        for nguon in (("ocr", "whisper", "whisper"), ("ocr", "ocr", "whisper", "whisper", "whisper")):
            cau = self.cau(*nguon)
            self.assertEqual(hybridsub.drop_unseen(cau), (cau, []), nguon)


class SuaChuTrung(CoThuMucTam):
    def setUp(self):
        super().setUp()
        self.zh = self.srt("v.srt", ["找什么水啊午的", "公子别走"])

    def test_sua_va_luu_giu_moc_gio(self):
        cau = review.load_rows(self.zh, self.tam / "v.vi.srt")
        self.assertEqual(review.save_zh(self.zh, cau), 0)                       # chưa sửa: không đụng file
        self.assertFalse((self.tam / "v.srt.bak").exists())
        cau[0]["zh"] = "找什么水啊牛的"
        self.assertEqual(review.save_zh(self.zh, cau), 1)
        self.assertEqual(ghep.read_srt(self.zh), [(1.0, 1.8, "找什么水啊牛的"), (2.0, 2.8, "公子别走")])
        self.assertIn("午", (self.tam / "v.srt.bak").read_text(encoding="utf-8"))
        self.assertEqual(review.save_zh(self.zh, cau), 0)

    def test_file_doi_tu_ben_ngoai_thi_bao(self):
        cau = review.load_rows(self.zh, None)
        self.srt("v.srt", ["câu khác", "公子别走"])
        cau[0]["zh"] = "找什么水啊牛的"
        with self.assertRaises(RuntimeError):
            review.save_zh(self.zh, cau)
        self.assertIn("câu khác", self.zh.read_text(encoding="utf-8"))

    def test_dong_gop_nhieu_cau_khong_sua(self):
        vi = self.ghi("v.vi.srt", "1\n00:00:01,000 --> 00:00:02,800\nGộp hai câu\n")
        cau = review.load_rows(self.zh, vi)
        self.assertFalse(review.editable_zh(cau[0]))

    def test_chua_dich_van_thay_cau_nghi(self):
        review.save_doubts(self.zh, [dict(start=1.0, end=1.8, zh="找什么水啊午的", notes=[["午", "牛", "hình"]])])
        cau = review.load_rows(self.zh, None)
        self.assertEqual([review.problem(r) for r in cau], [review.DOUBT, "Chưa có bản dịch"])
        self.assertIn("“牛”", review.explain(cau[0]))
        self.assertNotIn("0 ký tự", review.explain(cau[0]))


if __name__ == "__main__":
    unittest.main()
