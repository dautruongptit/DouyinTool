"""Sub khớp gốc: sửa chữ đọc nhầm theo xác suất của bộ đọc chữ và giọng đọc, đưa chữ phồn thể lẻ về giản thể, đánh
dấu câu còn đáng ngờ. Xác suất và cách đọc tự đặt: không cần GPU hay PaddleOCR."""
import json
import os
import unittest

from chung import CoThuMucTam, co_thu_vien

from douyin_core import hanzi, hardsub, hybridsub, review, workspace

WINDOWS = os.name == "nt"
CUNG_AM = {frozenset("他她"), frozenset("试视")}


def doc_giong(a, b):
    return a == b or frozenset((a, b)) in CUNG_AM


def tu(bat_dau, chuoi, moi_chu=0.2):
    return [(bat_dau + i * moi_chu, bat_dau + (i + 1) * moi_chu, c) for i, c in enumerate(chuoi)]


def sua(chu, nghe, thong_tin, same=doc_giong):
    """thong_tin: {vị trí: (độ chắc, {chữ khác: xác suất})}; khóa viết dạng chuỗi như sau khi đi qua file JSON."""
    ngo = []
    chi_tiet = [{str(k): [v[0], v[1]] for k, v in thong_tin.items()}]
    cues, da_sua = hardsub.fix_by_voice([(10.0, 12.0, chu)], tu(10.0, nghe), details=chi_tiet, same=same, doubts=ngo)
    return cues[0][2], dict(da_sua), [n for d in ngo for n in d["notes"]]


class SuaTheoXacSuat(unittest.TestCase):
    def test_chu_ngoai_danh_sach_duoc_sua(self):
        self.assertEqual(sua("不知可否过一些茶叶", "不知可否讨一些茶叶", {4: (0.35, {"讨": 0.37, "付": 0.29})}),
                         ("不知可否讨一些茶叶", {"过→讨": 1}, []))
        self.assertEqual(sua("她天人送终", "她无人送终", {1: (0.999, {"无": 8e-4})})[0], "她无人送终")

    def test_dong_am_giu_chu_tren_hinh(self):
        self.assertEqual(sua("求取他穿过的裤子", "求取她穿过的裤子", {2: (0.999, {"她": 5e-3})}), ("求取他穿过的裤子", {}, []))

    def test_hinh_khong_thay_chu_kia_thi_tin_hinh(self):
        self.assertEqual(sua("请问误差可知", "请问务差可知", {2: (0.99, {"务": 5e-8})}), ("请问误差可知", {}, []))

    def test_lung_chung_thi_danh_dau(self):
        self.assertEqual(sua("店家讨碗水喝", "店家泡碗水喝", {2: (0.9, {"泡": 3e-5})}),
                         ("店家讨碗水喝", {}, [["讨", "泡", "nghe"]]))

    def test_hinh_phan_van_ma_giong_khong_xac_nhan(self):
        info = {1: (0.55, {"问": 0.34})}
        self.assertEqual(sua("斋间了", "", info)[2], [["间", "问", "hình"]])
        self.assertEqual(sua("斋间了", "斋间了", info)[2], [])                    # giọng đọc đúng chữ đó: không ngờ

    def test_khong_co_bo_phat_am_thi_chi_sua_cap_da_biet(self):
        self.assertEqual(sua("过一些", "讨一些", {0: (0.35, {"讨": 0.37})}, same=None),
                         ("过一些", {}, [["过", "讨", "nghe"]]))
        self.assertEqual(sua("母亲八子", "母亲儿子", {2: (0.5, {"儿": 0.48})}, same=None)[:2], ("母亲儿子", {"八→儿": 1}))

    @unittest.skipUnless(WINDOWS, "đổi phồn/giản dùng hàm của Windows")
    def test_phan_van_giua_phon_va_gian_khong_phai_ngo(self):
        self.assertEqual(sua("公子别走", "", {2: (0.55, {"別": 0.44, "另": 0.01})})[2], [])
        self.assertEqual(sua("好久不贝啊", "好久不見啊", {3: (0.99, {"見": 5e-3})})[0], "好久不見啊")


@unittest.skipUnless(co_thu_vien("numpy"), "cần numpy")
class GhiXacSuat(unittest.TestCase):
    def test_lay_chu_dung_thu_hai(self):
        import numpy as np
        bang = ["", "过", "讨", "水"]
        probs = np.zeros((1, 6, 4))
        probs[0, :, 0] = 1.0
        probs[0, 1] = [0.0, 0.6, 0.4, 0.0]
        probs[0, 4] = [0.0, 0.0, 0.0, 1.0]
        kho = {}
        hardsub.note_chars(kho, probs, ["过水"], bang)
        self.assertAlmostEqual(kho["过水"][0][0], 0.6)
        self.assertAlmostEqual(kho["过水"][0][1]["讨"], 0.4)
        self.assertEqual(kho["过水"][1], (1.0, {}))
        ghep = hardsub.cue_chars("喝过水", kho)
        self.assertEqual(sorted(ghep), [1, 2])
        hardsub.note_chars(kho, probs, ["过水了"], bang)                      # số bước không khớp số chữ: bỏ
        self.assertEqual(list(kho), ["过水"])


@unittest.skipUnless(co_thu_vien("piper"), "cần piper")
class CachDoc(unittest.TestCase):
    def test_dong_am_va_khac_am(self):
        same = hanzi.same_sound_checker()
        if same is None:
            self.skipTest("piper không có bộ phát âm")
        for a, b in ("他她", "清请", "住祝", "长常"):
            self.assertTrue(same(a, b), a + b)
        for a, b in ("八儿", "贝见", "只兄", "天无", "次况", "柳棚", "过讨"):
            self.assertFalse(same(a, b), a + b)


@unittest.skipUnless(WINDOWS, "đổi phồn/giản dùng hàm của Windows")
class PhonGian(unittest.TestCase):
    def test_chu_le_ve_gian_the(self):
        chu, doi = hardsub.one_script(["我許她待母亲百年之后放她投胎", "别人唤她寇三娘别走啊公子"])
        self.assertEqual(chu[0], "我许她待母亲百年之后放她投胎")
        self.assertEqual(dict(doi), {"許→许": 1})

    def test_video_phon_the_giu_nguyen(self):
        goc = ["我許你們過來", "聽說這裡鬧鬼"]
        self.assertEqual(hardsub.one_script(goc)[0], goc)

    def test_chu_windows_doi_sai(self):
        self.assertEqual(hanzi.simplified("著名麼鍾於"), "著名么钟于")


class DanhDauKhiSoat(CoThuMucTam):
    def setUp(self):
        super().setUp()
        self.zh = self.srt("v.srt", ["店家讨碗水喝", "公子别走"])
        self.vi = self.srt("v.vi.srt", ["Chủ quán", "Công tử"])
        ngo = [dict(start=1.0, end=1.8, zh="店家讨碗水喝", notes=[["讨", "泡", "nghe"]])]
        dong = [(1.0, 1.8, "店家讨碗水喝", "ocr"), (2.0, 2.8, "公子别走", "ocr")]
        review.save_doubts(self.zh, hybridsub.place_doubts(ngo, dong))

    def test_hien_va_bo_danh_dau(self):
        cau = review.load_rows(self.zh, self.vi)
        self.assertEqual([review.problem(r) for r in cau], [review.DOUBT, ""])
        self.assertIn("“泡”", review.explain(cau[0]))
        review.clear_doubts(self.zh, [cau[0]])
        self.assertFalse(review.doubt_path(self.zh).exists())
        self.assertEqual(review.problem(review.load_rows(self.zh, self.vi)[0]), "")

    def test_sub_trung_doi_thi_ghi_chu_cu_khong_con_hieu_luc(self):
        self.srt("v.srt", ["店家要碗水喝", "公子别走"])
        self.assertEqual(review.problem(review.load_rows(self.zh, self.vi)[0]), "")

    def test_file_hong_khong_lam_loi(self):
        review.doubt_path(self.zh).write_text("{hỏng", encoding="utf-8")
        self.assertEqual(len(review.load_rows(self.zh, self.vi)), 2)
        review.doubt_path(self.zh).write_text(json.dumps([1, 2]), encoding="utf-8")
        self.assertEqual(review.load_doubts(self.zh), [])

    def test_di_theo_video_khi_gom_thu_muc(self):
        video = self.ghi("kenh/20260101_1234567890123456789_thử.mp4")
        self.ghi("kenh/subtitles/20260101_1234567890123456789_thử.srt", "x")
        self.ghi("kenh/subtitles/20260101_1234567890123456789_thử.nghi.json", "[]")
        moi, _ = workspace.organize(video, self.log)
        self.assertTrue(review.doubt_path(workspace.places(moi)["zh"]).is_file())


if __name__ == "__main__":
    unittest.main()
