"""Báo cáo danh sách video: số liệu, hashtag, tổng hợp, file Excel."""
import unittest
import zipfile
from xml.dom import minidom

from chung import CoThuMucTam

from douyin_core import report


def video(vid, like, desc, **stats):
    return dict(aweme_id=vid, create_time=1_780_000_000, duration=731454, desc=desc,
                statistics=dict(digg_count=like, play_count=0, **stats),
                text_extra=[dict(type=1, hashtag_name=t) for t in ("聊斋", "ai") if t in desc])


KNOWN = {"聊斋": "Liêu Trai"}


class BaoCao(CoThuMucTam):
    def test_mot_dong(self):
        r = report.video_row(video("1", 21380, "Truyện  《种梨》 #聊斋 #ai", comment_count=248, collect_count=0), KNOWN)
        self.assertEqual((r["like"], r["comment"], r["collect"], r["share"], r["view"]), (21380, 248, 0, None, None))
        self.assertEqual((r["seconds"], r["title"]), (731, "Truyện 《种梨》"))
        self.assertEqual((r["tags"], r["tags_vi"]), ("#聊斋 #ai", "#LiêuTrai"))
        self.assertEqual(report.video_row(video("2", 1, "#ai"), {})["title"], "#ai")     # chỉ có hashtag: giữ lại

    def test_tong_hop(self):
        items = [video("1", 6000, "a #聊斋", comment_count=5), video("2", 5000, "b #聊斋 #ai")]
        self.assertEqual(report.totals(items), dict(like=11000, comment=5, collect=None, share=None, view=None))
        text = report.summary_text(items, KNOWN)
        self.assertIn("Tổng 2 video", text)
        self.assertIn("2 hashtag (đã dịch 1)", text)
        self.assertIn("#聊斋 = Liêu Trai (2)", text)
        self.assertNotIn("Lưu", text)                                        # không có số thì không bịa số 0
        self.assertEqual(report.summary_text([], KNOWN), "")

    def test_excel(self):
        items = [video("7599951724154487857", 6000, "a <b> & \x01 #聊斋"), video("2", None, "")]
        sheets = report.report_sheets(items, KNOWN, {"2"}, dict(name="Kênh", id=123, username="u"))
        self.assertEqual([s[0] for s in sheets], ["Video", "Hashtag", "Tổng hợp"])
        head, first, second = sheets[0][2]
        self.assertNotIn("View", head)
        self.assertEqual(first[head.index("Trạng thái")], "Chưa tải")
        self.assertEqual(second[head.index("Trạng thái")], "Đã tải")
        self.assertEqual(sheets[1][2][1], ["#聊斋", "Liêu Trai", "#LiêuTrai", 1, 6000])
        path = report.write_xlsx(self.tam / "sau" / "bc.xlsx", sheets)
        with zipfile.ZipFile(path) as z:
            for name in z.namelist():
                minidom.parseString(z.read(name))                           # mọi phần đều là XML hợp lệ
            first_sheet = z.read("xl/worksheets/sheet1.xml").decode("utf-8")
        self.assertIn("7599951724154487857", first_sheet)                    # ID dài ghi dạng chữ, không mất số
        self.assertIn("a &lt;b&gt; &amp;", first_sheet)
        self.assertEqual(list(path.parent.glob("*.part.xlsx")), [])


if __name__ == "__main__":
    unittest.main()
