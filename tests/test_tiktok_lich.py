"""Lịch đăng TikTok từ file Excel (tab 8 bản web): file mẫu, đọc / kiểm tra từng dòng, tới giờ thì đăng, ghi trạng thái.
Không mở Chrome, không vào tiktok.com: phần đăng là bộ giả."""
import atexit
import os
import shutil
import sys
import tempfile
import types
import unittest
import zipfile
from datetime import datetime, timedelta
from unittest import mock

from chung import GOC, CoThuMucTam

from douyin_core import report, tiktokplan as tp, tiktokpost

_du_lieu = tempfile.mkdtemp(prefix="dt_tiktok_")
atexit.register(shutil.rmtree, _du_lieu, True)
_cu = os.environ.get("DOUYIN_TOOL_DATA_DIR")
os.environ["DOUYIN_TOOL_DATA_DIR"] = _du_lieu
if "websrc" not in sys.modules:
    _goi = types.ModuleType("websrc")
    _goi.__path__ = [str(GOC / "web" / "src")]
    sys.modules["websrc"] = _goi
from websrc import config, tiktok  # noqa: E402
from websrc.jobs import Job  # noqa: E402

if _cu is None:
    del os.environ["DOUYIN_TOOL_DATA_DIR"]
else:
    os.environ["DOUYIN_TOOL_DATA_DIR"] = _cu

BAY_GIO = datetime(2026, 12, 7, 18, 0, tzinfo=tp.TZ)


class DocO(unittest.TestCase):
    def test_thoi_gian(self):
        muon = datetime(2026, 12, 7, 20, 0, tzinfo=tp.TZ)
        for o in ("2026-12-07 20:00", "07/12/2026 20:00", "20:00 07/12/2026", "07/12/2026 20h00", 46363.833333333336):
            self.assertEqual(tp.parse_time(o), muon, o)
        for o in ("", None, "mai", "12/31/2026 20:00", 12):
            self.assertIsNone(tp.parse_time(o), o)

    def test_hashtag_va_chu_thich(self):
        self.assertEqual(tp.hashtags("vui nhộn, #hoathinh love #HoatHinh"), ["#vui", "#nhộn", "#hoathinh", "#love"])
        self.assertEqual(tp.caption("Bé  học #love", "love, hoathinh"), "Bé học #love #hoathinh")

    def test_chon_video_trong_thu_muc(self):
        d = tempfile.mkdtemp()
        self.addCleanup(shutil.rmtree, d, True)
        thu_muc = os.path.join(d, "v")
        os.makedirs(thu_muc)
        for ten in ("a.mp4", "a_vi.mp4", "a_vi_thuyetminh.mp4", "a_vi_thuyetminh.part.mp4", "a.txt"):
            open(os.path.join(thu_muc, ten), "wb").write(b"x")
        self.assertEqual(tp.pick_video(thu_muc)[0].name, "a_vi_thuyetminh.mp4")
        os.remove(os.path.join(thu_muc, "a_vi_thuyetminh.mp4"))
        self.assertEqual(tp.pick_video(thu_muc)[0].name, "a_vi.mp4")
        os.remove(os.path.join(thu_muc, "a_vi.mp4"))
        open(os.path.join(thu_muc, "b.mp4"), "wb").write(b"x")
        self.assertIn("2 video", tp.pick_video(thu_muc)[1])
        self.assertEqual(tp.pick_video(os.path.join(thu_muc, "b.mp4"))[0].name, "b.mp4")


def ghi_lich(f, dong):
    return report.write_xlsx(f, [("Lịch đăng", tp.WIDTHS, [tp.COLUMNS] + dong)])


class KiemTraLich(CoThuMucTam):
    def setUp(self):
        super().setUp()
        self.ghi("media/kenh/v1/v1_vi_thuyetminh.mp4", b"1")
        self.ghi("media/kenh/v2/v2.mp4", b"22")
        self.ghi("media/kenh/v3.mp4", b"333")

    def doc(self, dong, lich_su=None):
        return tp.read_plan(ghi_lich(self.tam / "lich.xlsx", dong), lambda t: self.tam / "media" / t, lich_su, BAY_GIO)

    def test_file_mau_doc_lai_duoc(self):
        dong = tp.read_plan(tp.make_template(self.tam / "mau.xlsx"), lambda t: self.tam / t)
        self.assertEqual(len(dong), 2)
        self.assertTrue(all(d["status"] == tp.ERROR and "Không thấy" in d["note"] for d in dong))

    def test_bao_loi_tung_dong(self):
        dong = self.doc([
            [1, "2026-12-07 20:00", "Bé vui", "hoathinh", "kenh/v1", "Chỉ mình tôi"],
            [2, "2026-12-07 17:00", "Quá giờ", "", "kenh/v2", ""],
            [3, "mai", "Sai giờ", "", "kenh/v3.mp4", ""],
            [4, "2026-12-07 21:00", "Trùng", "", "kenh/v1/v1_vi_thuyetminh.mp4", "Công khai"],
            [5, "2026-12-07 22:00", "Sai quyền", "", "kenh/v3.mp4", "Bí mật"],
            [6, "2026-12-07 23:00", "x" * 2300, "", "kenh/v2", ""],
            [None, None, None, None, None, None],
        ])
        self.assertEqual([d["line"] for d in dong], [2, 3, 4, 5, 6, 7])
        self.assertEqual(dong[0]["status"], tp.WAIT)
        self.assertEqual((dong[0]["caption"], dong[0]["privacy"]), ("Bé vui #hoathinh", "SELF_ONLY"))
        for d, chu in zip(dong[1:], ("đã qua", "không đọc được", "Trùng video với dòng 2", "không hiểu", "2300 ký tự")):
            self.assertEqual(d["status"], tp.ERROR, d)
            self.assertIn(chu, d["note"])

    def test_video_da_dang_thi_bo_qua(self):
        video = self.tam / "media" / "kenh" / "v3.mp4"
        dong = self.doc([[1, "2026-12-07 20:00", "a", "", "kenh/v3.mp4", ""],
                         [2, "2026-12-07 21:00", "b", "", "kenh/v2", "", "Đã đăng", "hôm qua"]],
                        {tp.video_key(video): dict(time="2026-12-06 10:00")})
        self.assertEqual([d["status"] for d in dong], [tp.DONE, tp.DONE])

    def test_thieu_cot_thi_bao(self):
        report.write_xlsx(self.tam / "sai.xlsx", [("A", [10], [["Tên"], ["x"]])])
        with self.assertRaises(RuntimeError):
            tp.read_plan(self.tam / "sai.xlsx", lambda t: self.tam / t)

    def test_toi_gio_va_lo_gio(self):
        dong = self.doc([[1, "2026-12-07 18:05", "a", "", "kenh/v1", ""], [2, "2026-12-07 18:10", "b", "", "kenh/v2", ""],
                         [3, "2026-12-07 20:00", "c", "", "kenh/v3.mp4", ""]])
        self.assertIsNone(tp.next_due(dong, BAY_GIO))
        self.assertEqual(tp.next_due(dong, BAY_GIO + timedelta(minutes=11))["line"], 2)
        tre = tp.next_due(dong, BAY_GIO + timedelta(hours=2, minutes=1))           # 18:05 và 18:10 quá 60 phút
        self.assertEqual(tre["line"], 4)
        self.assertEqual([d["status"] for d in dong[:2]], [tp.MISSED, tp.MISSED])

    def test_xuat_kem_trang_thai(self):
        dong = self.doc([[1, "2026-12-07 20:00", "a", "#x", "kenh/v1", ""]])
        dong[0]["status"], dong[0]["note"] = tp.DONE, "Đã đăng lúc 20:00"
        lai = report.read_xlsx(tp.export(dong, self.tam / "kq.xlsx"))
        self.assertEqual(lai[1][6:8], [tp.DONE, "Đã đăng lúc 20:00"])


class DocExcelThat(CoThuMucTam):
    def test_o_chu_dung_chung_va_o_ngay(self):
        """File do Excel lưu: chữ nằm ở sharedStrings, ô ngày là số."""
        f = self.tam / "excel.xlsx"
        ns = 'xmlns="http://schemas.openxmlformats.org/spreadsheetml/2006/main"'
        rel = 'xmlns:r="http://schemas.openxmlformats.org/officeDocument/2006/relationships"'
        with zipfile.ZipFile(f, "w") as z:
            z.writestr("xl/workbook.xml", f'<workbook {ns} {rel}><sheets><sheet name="A" sheetId="1" r:id="rId1"/>'
                                          f'</sheets></workbook>')
            z.writestr("xl/_rels/workbook.xml.rels", '<Relationships xmlns="http://schemas.openxmlformats.org/package/'
                       '2006/relationships"><Relationship Id="rId1" Target="worksheets/sheet1.xml" Type="x"/>'
                       '</Relationships>')
            z.writestr("xl/sharedStrings.xml", f'<sst {ns}><si><t>Tiêu đề</t></si><si><r><t>Bé </t></r><r><t>vui'
                                               f'</t></r></si></sst>')
            z.writestr("xl/worksheets/sheet1.xml", f'<worksheet {ns}><sheetData><row r="1"><c r="A1" t="s"><v>0</v>'
                       f'</c></row><row r="3"><c r="A3" t="s"><v>1</v></c><c r="C3"><v>46363.8333333333</v></c>'
                       f'<c r="D3" t="b"><v>1</v></c></row></sheetData></worksheet>')
        self.assertEqual(report.read_xlsx(f), [["Tiêu đề"], [], ["Bé vui", None, 46363.8333333333, True]])
        self.assertEqual(tp.parse_time(46363.8333333333), datetime(2026, 12, 7, 20, 0, tzinfo=tp.TZ))

    def test_file_hong(self):
        (self.tam / "hong.xlsx").write_bytes(b"khong phai zip")
        with self.assertRaises(RuntimeError):
            report.read_xlsx(self.tam / "hong.xlsx")


class StudioGia:
    loi = None
    da_dang = []

    def __init__(self, profile, log, stop, **kw):
        self.kw = kw

    def __enter__(self):
        return self

    def __exit__(self, *a):
        return False

    def post(self, video, caption, privacy, auto_post=True):
        if StudioGia.loi:
            raise StudioGia.loi
        StudioGia.da_dang.append((os.path.basename(video), caption, privacy))
        return "posted"


class ViecGia:
    """Chạy job ngay trong luồng gọi (như JobManager nhưng không có luồng nền)."""

    def __init__(self):
        self.ban = False

    def busy(self):
        return self.ban

    def start(self, name, fn):
        if self.ban:
            return None
        job = Job(name)
        try:
            job.result, job.status = fn(job), "done"
        except Exception as e:
            job.status, job.error = "error", str(e)
        return job


class ChayLich(CoThuMucTam):
    def setUp(self):
        super().setUp()
        for vi_tri in (mock.patch.object(config, "MEDIA_DIR", self.tam / "media"),
                       mock.patch.object(tiktok, "FOLDER", self.tam / "tiktok")):
            vi_tri.start()
            self.addCleanup(vi_tri.stop)
        self.ghi("media/kenh/v1/v1_vi_thuyetminh.mp4", b"1")
        self.ghi("media/kenh/v2.mp4", b"22")
        StudioGia.loi, StudioGia.da_dang = None, []
        self.gio = [BAY_GIO]
        self.viec = ViecGia()
        self.lich = tiktok.Scheduler(folder=self.tam / "tiktok", profile=self.tam / "profile", jobs=self.viec,
                                     clock=lambda: self.gio[0], studio=StudioGia)
        f = ghi_lich(self.tam / "lich.xlsx", [[1, "2026-12-07 18:30", "Bé vui", "hoathinh", "kenh/v1", "Chỉ mình tôi"],
                                              [2, "2026-12-07 19:00", "Mèo", "", "kenh/v2.mp4", ""]])
        self.lich.load_excel(f, "lich.xlsx")

    def trang_thai(self):
        return [r["status"] for r in self.lich.snapshot()["rows"]]

    def test_toi_gio_moi_dang_va_nho_da_dang(self):
        self.lich.set_running(True)
        self.assertIsNone(self.lich.tick())
        self.gio[0] = BAY_GIO + timedelta(minutes=31)
        self.lich.tick()
        self.assertEqual(StudioGia.da_dang, [("v1_vi_thuyetminh.mp4", "Bé vui #hoathinh", "SELF_ONLY")])
        self.assertEqual(self.trang_thai(), [tp.DONE, tp.WAIT])
        self.lich.tick()                                                     # không đăng lại
        self.assertEqual(len(StudioGia.da_dang), 1)
        lai = tiktok.Scheduler(folder=self.tam / "tiktok", profile=self.tam / "profile", jobs=self.viec,
                               clock=lambda: self.gio[0], studio=StudioGia)
        self.assertEqual(lai.snapshot()["running"], True)                    # khởi động lại server: lịch còn nguyên
        self.assertEqual(lai.load_excel(self.tam / "lich.xlsx", "lich.xlsx")["rows"][0]["status"], tp.DONE)

    def test_chua_chay_lich_thi_khong_dang(self):
        self.gio[0] = BAY_GIO + timedelta(minutes=40)
        self.lich.tick()
        self.assertEqual(StudioGia.da_dang, [])

    def test_dang_ban_thi_doi_luot(self):
        self.lich.set_running(True)
        self.gio[0] = BAY_GIO + timedelta(minutes=31)
        self.viec.ban = True
        self.lich.tick()
        self.assertEqual(self.trang_thai(), [tp.WAIT, tp.WAIT])
        self.viec.ban = False
        self.lich.tick()
        self.assertEqual(self.trang_thai()[0], tp.DONE)

    def test_chua_dang_nhap_thi_tam_dung_lich(self):
        self.lich.set_running(True)
        StudioGia.loi = tiktokpost.BrowserFatal("Chưa đăng nhập TikTok")
        self.gio[0] = BAY_GIO + timedelta(hours=1, minutes=1)
        self.lich.tick()
        s = self.lich.snapshot()
        self.assertEqual((s["running"], s["rows"][0]["status"]), (False, tp.FAIL))
        self.assertIn("Chưa đăng nhập", s["message"])
        self.assertEqual(s["rows"][1]["status"], tp.WAIT)

    def test_dang_ngay_va_xuat_excel(self):
        self.lich.post(3, now_=True)
        self.assertEqual(self.trang_thai(), [tp.WAIT, tp.DONE])
        lai = report.read_xlsx(self.lich.export(self.tam / "kq.xlsx"))
        self.assertEqual([r[6] for r in lai[1:]], [tp.WAIT, tp.DONE])
        with self.assertRaises(RuntimeError):
            self.lich.post(3, now_=True)                                     # đã đăng rồi

    def test_duong_dan_thoat_ra_ngoai_bi_chan(self):
        f = ghi_lich(self.tam / "x.xlsx", [[1, "2026-12-07 20:00", "a", "", "../../etc", ""]])
        self.assertEqual(self.lich.load_excel(f, "x.xlsx")["rows"][0]["status"], tp.ERROR)


if __name__ == "__main__":
    unittest.main()
