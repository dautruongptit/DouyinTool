"""Soát phụ đề: ghép câu, phát hiện vấn đề, lưu file."""
import unittest

from chung import CoThuMucTam

from douyin_core import review
from douyin_core.compile import read_srt


class SoatSub(CoThuMucTam):
    def test_ghep_va_bao_van_de(self):
        zh = self.srt("a.srt", ["一", "二", "三", "四", "五"])
        vi = self.srt("a.vi.srt", ["Một", "♪", "", "四"])
        rows = review.load_rows(zh, vi)
        self.assertEqual([r["zh"] for r in rows], ["一", "二", "三", "四", "五"])
        self.assertEqual([review.problem(r) for r in rows],
                         ["", "Không phải chữ", "Bỏ trống", "Còn chữ Trung", "Chưa có bản dịch"])
        self.assertEqual(review.problem(dict(start=0, end=0.5, vi="x" * 40)), "Giọng đọc không kịp")

    def test_kip_hay_khong_tinh_ca_khoang_lang(self):
        cau = dict(start=0.0, end=1.0, vi="x" * 40)
        self.assertEqual(review.problem(dict(cau, room=2.5)), "Chữ hiện nhanh")      # giọng đọc lấn được khoảng lặng
        self.assertEqual(review.problem(dict(cau, room=1.0)), "Giọng đọc không kịp")
        self.assertEqual(review.problem(dict(cau, vi="x" * 20, room=1.0)), "")
        self.assertIn("rút còn khoảng", review.explain(dict(cau, room=1.0)))
        rows = review.load_rows(None, self.srt("a.vi.srt", ["một", "hai"]))
        self.assertAlmostEqual(rows[0]["room"], 0.95)

    def test_chua_co_sub_viet(self):
        rows = review.load_rows(self.srt("a.srt", ["一", "二"]), self.tam / "a.vi.srt")
        self.assertEqual([r["vi"] for r in rows], [None, None])
        with self.assertRaises(RuntimeError):
            review.save_rows(self.tam / "a.vi.srt", rows)

    def test_luu_giu_gio_va_ban_cu(self):
        zh = self.srt("a.srt", ["一", "二", "三"])
        vi = self.srt("a.vi.srt", ["Một", "♪"])
        rows = review.load_rows(zh, vi)
        rows[1]["vi"], rows[2]["vi"] = "Hai\ndòng hai", "Ba"
        self.assertEqual(review.save_rows(vi, rows), 3)
        self.assertEqual([t for _, _, t in read_srt(vi)], ["Một", "Hai\ndòng hai", "Ba"])
        self.assertEqual(read_srt(vi)[2][0], 3.0)
        self.assertTrue((self.tam / "a.vi.srt.bak").is_file())


if __name__ == "__main__":
    unittest.main()
