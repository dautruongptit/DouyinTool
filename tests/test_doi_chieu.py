"""Sub khớp gốc: đối chiếu chữ đọc trên hình với giọng đọc, lọc câu thừa, đọc đủ dòng dài. Dữ liệu tự đặt, không cần GPU."""
import unittest

from chung import CO_FFMPEG, CoThuMucTam, co_thu_vien

from douyin_core import hardsub


def o(x, rong, chu, y=40, cao=40, diem=0.99):
    """Một ô chữ như bộ đọc chữ trả về."""
    return ([[x, y], [x + rong, y], [x + rong, y + cao], [x, y + cao]], chu, diem)


def tu(bat_dau, chuoi, moi_chu=0.2):
    """Chuỗi chữ Whisper nghe được -> mỗi chữ một mốc."""
    return [(bat_dau + i * moi_chu, bat_dau + (i + 1) * moi_chu, c) for i, c in enumerate(chuoi)]


class ChuNgoaiRia(unittest.TestCase):
    def test_bo_watermark_goc_giu_dong_sub(self):
        khung = [o(300, 160, "师父"), o(500, 400, "昨夜井中有异响"), o(1600, 150, "抖音号")]    # ảnh rộng 1766
        self.assertEqual(hardsub._frame_text(khung, 1766), "师父昨夜井中有异响")
        self.assertEqual(hardsub._frame_text(khung), "师父昨夜井中有异响抖音号")                # không biết bề ngang: giữ hết
        self.assertEqual(hardsub._frame_text([o(1600, 150, "抖音号")], 1766), "")

    def test_bo_chu_trang_tri_lech_cao_do(self):
        khung = [o(565, 107, "娘", y=0, cao=69), o(694, 381, "婆婆我不想害人", y=22, cao=73)]         # số đo từ video thật
        self.assertEqual(hardsub._frame_text(khung, 1768), "婆婆我不想害人")
        self.assertEqual(hardsub._frame_text([o(700, 130, "师父", y=24), o(850, 300, "昨夜井中有异响", y=28)], 1768),
                         "师父昨夜井中有异响")                                                        # lệch vài điểm: cùng dòng

    def test_dong_dai_va_chu_ngan_o_giua(self):
        self.assertEqual(hardsub._frame_text([o(20, 1720, "不想就永远困在这荒山野岭做孤魂")], 1766), "不想就永远困在这荒山野岭做孤魂")
        self.assertEqual(hardsub._frame_text([o(860, 45, "你")], 1766), "你")

    def test_dai_doc_chu_luon_rong(self):
        self.assertEqual(hardsub._crop_width(dict(width=36.3)), hardsub.WIDE)
        self.assertEqual(hardsub._crop_width(dict(width=100.0)), 1.0)


class SuaTheoGiong(unittest.TestCase):
    def sua(self, chu, nghe, a=10.0, b=12.0, tu_giay=10.0):
        cues, da_sua = hardsub.fix_by_voice([(a, b, chu)], tu(tu_giay, nghe))
        self.assertEqual(cues[0][:2], (a, b))
        return cues[0][2], dict(da_sua)

    def test_sua_chu_giong_hinh(self):
        self.assertEqual(self.sua("母亲八子不孝", "母亲儿子不孝"), ("母亲儿子不孝", {"八→儿": 1}))
        self.assertEqual(self.sua("好久不贝啊", "好久不見啊")[0], "好久不见啊")                 # Whisper nghe ra chữ phồn thể
        self.assertEqual(self.sua("祝只，你信我", "主兄你信我")[0], "祝兄，你信我")              # 祝/主 đồng âm: giữ chữ trên hình

    def test_o_dau_va_cuoi_cau_khi_lan_loi_cau_ben_canh(self):
        self.assertEqual(self.sua("次且我不想投生", "理的事况且我不想投生只想", tu_giay=9.2)[0], "况且我不想投生")
        self.assertEqual(self.sua("听我差遺", "你随我一日听我差遣待她百年", tu_giay=9.0)[0], "听我差遣")
        self.assertEqual(self.sua("孤苦天依", "年事已高孤苦无依我这一走", tu_giay=9.2)[0], "孤苦无依")

    def test_khong_sua_khi_giong_doc_khong_xac_nhan(self):
        for chu, nghe in (("我数到八", "我数到八"), ("今天天气好", "今天天气好"), ("八个人", "")):
            self.assertEqual(self.sua(chu, nghe), (chu, {}), chu)
        self.assertEqual(self.sua("母亲八子不孝", "母亲儿子不孝", tu_giay=40.0), ("母亲八子不孝", {}))   # lời ở lúc khác


class LocCauWhisper(unittest.TestCase):
    def loc(self, span, cues, voice=None):
        giu, bo = hardsub.clean_spans([span], cues, [voice] if voice else None)
        return bo[0][3] if bo else None

    def test_nghe_trung_cau_ben_canh(self):
        for span, cue in (((178.76, 179.16, "他"), (179.3, 181.5, "他该已经死了吧")),
                          ((205.32, 205.72, "你"), (206.3, 207.1, "你")),
                          ((77.68, 78.30, "主兄"), (78.1, 78.5, "祝只")),
                          ((172.62, 173.92, "别看了"), (173.3, 175.3, "別看了快走吧"))):
            self.assertEqual(self.loc(span, [cue]), "nghe trùng câu sub bên cạnh", span)

    def test_cau_that_khong_co_sub_thi_giu(self):
        sub = [(10.0, 12.0, "公子开门啊")]
        self.assertIsNone(self.loc((40.0, 43.0, "师父昨夜井中有异响"), sub, [0.97, 0.0]))     # nhạc to nhưng Whisper nghe chắc
        self.assertIsNone(self.loc((40.0, 43.0, "师父昨夜井中有异响"), sub, [0.5, 0.9]))      # chắc thấp nhưng có tiếng người
        self.assertIsNone(self.loc((12.5, 14.0, "快走"), sub, [0.5, 0.0]))                    # sát câu thoại: không coi là nhạc
        self.assertIsNone(self.loc((40.0, 43.0, "快走"), sub))                                # không có số đo giọng

    def test_chu_nghe_ra_tu_nhac(self):
        sub = [(10.0, 12.0, "公子开门啊")]
        self.assertEqual(self.loc((40.0, 43.0, "啦啦啦啦"), sub, [0.6, 0.05]), "nhạc hoặc tiếng ồn")

    def test_cau_da_co_tren_hinh_khong_tinh_la_bo(self):
        giu, bo = hardsub.clean_spans([(10.0, 12.0, "公子开门啊")], [(10.0, 12.0, "公子开门啊")], [[0.1, 0.0]])
        self.assertEqual((len(giu), bo), (1, []))


@unittest.skipUnless(CO_FFMPEG and co_thu_vien("numpy", "PIL"), "cần ffmpeg, numpy, Pillow")
class DocDaiRong(CoThuMucTam):
    def test_bo_doc_nhan_dai_rong(self):
        from PIL import Image
        rong = []

        def doc(path):
            w = Image.open(path).width
            rong.append(w)
            return [o(w * 0.3, w * 0.4, "有一位书生"), o(w * 0.93, w * 0.06, "抖音")]
        cues = hardsub.ocr_cues(self.video("v.mp4", giay=2), dict(top=80.0, height=10.0, width=30.0), self.log, self.prog,
                                self.stop(), read=doc)
        self.assertAlmostEqual(rong[0], 640 * hardsub.WIDE, delta=2)                       # không cắt theo bề ngang dò được
        self.assertEqual([c[2] for c in cues], ["有一位书生"])


if __name__ == "__main__":
    unittest.main()
