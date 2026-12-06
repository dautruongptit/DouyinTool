"""Hashtag: lấy, thống kê, nhớ bản dịch; tự dịch rồi dán vào."""
import unittest
from unittest import mock

from chung import CoThuMucTam

from douyin_core import hashtags


def video(like, *tags, desc=""):
    return dict(aweme_id=str(like), desc=desc, statistics=dict(digg_count=like),
                text_extra=[dict(type=1, hashtag_name=t) for t in tags] + [dict(type=0)])


class Hashtag(CoThuMucTam):
    def test_lay_va_dem(self):
        self.assertEqual(hashtags.video_tags(video(1, "聊斋", "ai", "聊斋")), ["聊斋", "ai"])
        self.assertEqual(hashtags.video_tags(dict(desc="hay #聊斋 #ai#aigc")), ["聊斋", "ai", "aigc"])
        rows = hashtags.count_tags([video(10, "a", "b"), video(30, "b"), video(5, "c")])
        self.assertEqual([(r["tag"], r["videos"], r["likes"]) for r in rows], [("b", 2, 40), ("a", 1, 10), ("c", 1, 5)])

    def test_dich_va_nho(self):
        f = self.tam / "h.json"
        hashtags.save_known(f, {"ai": "trí tuệ nhân tạo"})
        gui = []

        def gia(texts, *a, **k):
            gui.extend(texts)
            return ["Liêu Trai chí dị"]
        with mock.patch.object(hashtags, "google_translate", gia):
            known = hashtags.translate_tags(["ai", "聊斋志异"], f, self.log, self.prog, self.stop())
        self.assertEqual(gui, ["聊斋志异"])                          # cái đã nhớ thì không gửi lại
        self.assertEqual(hashtags.as_hashtag(known["聊斋志异"]), "#LiêuTraiChíDị")
        self.assertEqual(hashtags.load_known(f)["聊斋志异"], "Liêu Trai chí dị")
        self.assertEqual(hashtags.load_known(self.tam / "khong_co.json"), {})
        self.assertEqual(hashtags.as_hashtag(""), "")

    def test_tu_dich_roi_dan(self):
        f = self.tam / "h.json"
        self.assertIn("聊斋 = ", hashtags.ask_text(["聊斋", "ai"]))
        dan = "Đây là bản dịch:\n1. 聊斋 = Liêu Trai\n- **#ai** → #trí tuệ nhân tạo\nlạ = bỏ qua\n上美影 = \n"
        self.assertEqual(hashtags.apply_pasted(dan, ["聊斋", "ai", "上美影"], f), 2)
        self.assertEqual(hashtags.load_known(f), {"聊斋": "Liêu Trai", "ai": "trí tuệ nhân tạo"})
        self.assertEqual(hashtags.apply_pasted(hashtags.ask_text(["鸦头"]), ["鸦头"], f), 0)   # dán nhầm bản chưa dịch

    def test_sua_de_trong_la_bo(self):
        f = self.tam / "h.json"
        hashtags.save_known(f, {"ai": "AI", "聊斋": "Liêu Trai"})
        self.assertEqual(hashtags.apply_pasted("ai = \n聊斋 = Liêu Trai chí dị", ["ai", "聊斋"], f, clear=True), 2)
        self.assertEqual(hashtags.load_known(f), {"聊斋": "Liêu Trai chí dị"})

    def test_bi_chan_thi_chi_cach_khac(self):
        def chan(*a, **k):
            raise RuntimeError("Google đang CHẶN (429)")
        with mock.patch.object(hashtags, "google_translate", chan):
            with self.assertRaisesRegex(RuntimeError, "Dán bản dịch"):
                hashtags.translate_tags(["聊斋"], self.tam / "h.json", self.log, self.prog, self.stop())


if __name__ == "__main__":
    unittest.main()
