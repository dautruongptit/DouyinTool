"""Đọc / kiểm / dịch phụ đề."""
import unittest
from pathlib import Path
from unittest import mock

from chung import CoThuMucTam

from douyin_core import compile as ncompile
from douyin_core import translate, voiceover


class CauKhongPhaiChu(CoThuMucTam):
    def test_nhan_biet(self):
        for t in ("♪", "<i>♪ ♪</i>", r"{\an8}…", "", "?!"):
            self.assertFalse(ncompile.has_text(t), t)
        for t in ("Ha ha", "12", r"{\an8}Xin chào", "你好"):
            self.assertTrue(ncompile.has_text(t), t)

    def test_bao_chi_tiet(self):
        f = self.srt("a.vi.srt", ["Chào", "♪", "♪", "Tạm biệt", ""])
        bad, total = ncompile.textless_cues(f)
        self.assertEqual(([n for n, *_ in bad], total), ([2, 3, 5], 5))
        bao = ncompile.textless_report(bad, total)
        self.assertIn("câu 2–3, 5", bao)
        self.assertIn("(bỏ trống)", bao)
        self.assertIsNone(ncompile.textless_report([], 3))

    def test_khong_chen_khong_doc(self):
        self.srt("v.vi.srt", ["Chào", "♪"])
        cues, found = ncompile.merge_srts([(Path("v.mp4"), 10.0, None)], self.tam)
        self.assertEqual([t for _, _, t in cues], ["Chào"])
        self.assertEqual(voiceover.speakable("<i>♪</i>"), "")
        self.assertEqual(voiceover.speakable("你好吗"), "")

    def test_lech_so_cau(self):
        a = ncompile.read_srt(self.srt("a.srt", ["一", "二"]))
        b = ncompile.read_srt(self.srt("b.srt", ["một"]))
        self.assertIsNone(ncompile.srt_mismatch(a, a))
        self.assertIn("Số câu lệch", ncompile.srt_mismatch(a, b))


class Dich(CoThuMucTam):
    def test_gop_lo(self):
        lo = list(translate.google_batches(["a"] * 65, max_lines=30))
        self.assertEqual([len(x) for x in lo], [30, 30, 5])

    def test_ghi_file_va_giu_ban_cu(self):
        zh = self.srt("a.srt", ["你好", "再见"])
        vi = self.ghi("a.vi.srt", "cu")
        with mock.patch.object(translate, "google_translate", lambda texts, *a, **k: ["Chào", "Tạm biệt"]):
            translate.run_translate(dict(src=str(zh), dst=str(vi), method="google"), self.log, self.prog, self.stop())
        self.assertEqual([t for _, _, t in ncompile.read_srt(vi)], ["Chào", "Tạm biệt"])
        self.assertEqual((self.tam / "a.vi.srt.bak").read_text(encoding="utf-8"), "cu")


if __name__ == "__main__":
    unittest.main()
