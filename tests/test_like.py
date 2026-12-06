"""Số like / view: đọc, hiện, lọc theo ngưỡng."""
import unittest
from datetime import datetime

import chung  # noqa: F401  (thêm thư mục dự án vào đường dẫn)

from douyin_core import douyin


class LuotThich(unittest.TestCase):
    def test_doc_so(self):
        for chu, so in (("5k", 5000), ("1,5k", 1500), ("2.1万", 21000), ("10000", 10000), ("10.000", 10000),
                        ("1.2亿", 120000000), ("3M", 3000000), ("abc", None), ("", None)):
            self.assertEqual(douyin.parse_count(chu), so, chu)

    def test_hien_so(self):
        for so, chu in ((None, "-"), (856, "856"), (4999, "4,9k"), (5000, "5k"), (132035, "132k"), (1350000, "1,3M")):
            self.assertEqual(douyin.format_count(so), chu if so != 132035 else "132k", so)

    def test_loc_va_view_an(self):
        a = dict(aweme_id="1", statistics=dict(digg_count=21380, play_count=0))
        b = dict(aweme_id="2", statistics=dict(digg_count=4999))
        c = dict(aweme_id="3")
        self.assertEqual(douyin.video_stats(a), (21380, None))
        self.assertEqual(douyin.video_stats(c), (None, None))
        self.assertEqual(douyin.filter_items([a, b, c], min_like=5000), ["1"])

    def test_loc_theo_nam_va_like(self):
        def video(so, nam, like):
            return dict(aweme_id=so, create_time=int(datetime(nam, 6, 15).timestamp()), statistics=dict(digg_count=like))
        ds = [video("1", 2025, 30000), video("2", 2026, 6000), video("3", 2026, 25000), dict(aweme_id="4")]
        self.assertEqual(douyin.filter_items(ds, year=2026), ["2", "3"])
        self.assertEqual(douyin.filter_items(ds, year=2026, min_like=20000), ["3"])
        self.assertEqual(douyin.filter_items(ds, min_like=10000), ["1", "3"])
        self.assertEqual(douyin.filter_items(ds), ["1", "2", "3", "4"])

    def test_doc_tu_luoi_trang_kenh(self):
        a = douyin.dom_to_aweme(dict(id="7667417324178112155", title="x", likes="2.1万"))
        self.assertEqual(douyin.video_stats(a)[0], 21000)
        self.assertNotIn("statistics", douyin.dom_to_aweme(dict(id="7667417324178112155", title="x")))

    def test_so_toi_da_dem_video_khop(self):
        items = [dict(aweme_id=str(i), create_time=1_780_000_000 - i, statistics=dict(digg_count=like))
                 for i, like in enumerate([100, 9000, 200, 8000, 7000, 300])]
        self.assertFalse(douyin.enough_matches(items[:3], 2, None, 5000))
        self.assertTrue(douyin.enough_matches(items[:4], 2, None, 5000))
        self.assertFalse(douyin.enough_matches(items, 0, None, 5000))                    # 0 = lấy tất cả
        self.assertEqual([a["aweme_id"] for a in douyin.cut_to_limit(items, 2, None, 5000)], ["0", "1", "2", "3"])
        self.assertEqual(len(douyin.cut_to_limit(items, 2)), 2)                          # không điều kiện: như cũ
        self.assertEqual(len(douyin.cut_to_limit(items, 9, None, 5000)), 6)
        self.assertEqual(len(douyin.cut_to_limit(items, 0, None, 5000)), 6)


if __name__ == "__main__":
    unittest.main()
