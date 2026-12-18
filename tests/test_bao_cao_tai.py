"""Báo cáo video vừa tải vào Google Sheet (trang "douyin"): dòng gửi đi, không lộ mã bí mật, lỗi không làm hỏng việc tải,
và Apps Script (chạy với Sheet giả bằng node)."""
import json
import shutil
import subprocess
import unittest
from datetime import datetime
from pathlib import Path
from unittest import mock

from chung import GOC, CoThuMucTam

from douyin_core import douyin, sheetdownload
from douyin_core.sheetdownload import DownloadSheet

URL = "https://script.google.com/macros/s/AKfycbx-rat-dai/exec"
MA = "ma-rat-bi-mat-123"
TAC_GIA = dict(nickname="小禾英语", uid="1430896066704154", unique_id="39361549877", sec_uid="MS4wLjABAAAAx_y-1")
LUC = datetime(2026, 12, 17, 21, 5)


def video_gia(so=1):
    return dict(aweme_id=f"77105672901981176{so:02d}", create_time=1785200000, desc=f"Chủ đề {so}  #英语", author=TAC_GIA,
                statistics=dict(digg_count=5, play_count=1234), video=dict(play_addr=dict(url_list=["http://vi.du/v.mp4"])))


class MaySheet:
    """Thay requests.Session: ghi lại các lần gửi và trả lời như Apps Script."""
    def __init__(self, tra_loi=None, loi=None):
        self.da_gui, self.tra_loi, self.loi = [], tra_loi or {"ok": True, "added": 1, "updated": 0}, loi

    def post(self, url, data=None, headers=None, timeout=None):
        self.da_gui.append(json.loads(data))
        if self.loi:
            raise self.loi
        return mock.Mock(status_code=200, json=lambda: self.tra_loi)


class DongBaoCao(unittest.TestCase):
    def test_cac_cot_dung_ten_trong_sheet(self):
        d = DownloadSheet(URL, MA, via="tool").row(video_gia(1), Path("E:/Tiktok/a"), "Đã tải", LUC)
        self.assertEqual(d["Tải lúc"], "17/12/2026 21:05")
        self.assertEqual(d["Nơi lưu"], str(Path("E:/Tiktok/a")))
        self.assertEqual((d["Tên Kênh"], d["Username"]), ("小禾英语", "39361549877"))
        self.assertEqual(d["Link kênh"], "https://www.douyin.com/user/MS4wLjABAAAAx_y-1")
        self.assertEqual(d["ID video"], "7710567290198117601")                 # chữ, không làm tròn thành số
        self.assertEqual(d["Link video"], "https://www.douyin.com/video/7710567290198117601")
        self.assertEqual(d["Ngày đăng"], datetime.fromtimestamp(1785200000).strftime("%d/%m/%Y"))
        self.assertEqual((d["Tổng view"], d["Tải bằng web or tool"]), (1234, "tool"))
        self.assertIn("Chủ đề 1", d["Tiêu đề"])

    def test_ban_web_ghi_noi_luu_tuong_doi_va_the_web(self):
        sheet = DownloadSheet(URL, MA, via="web", base="/data/media")
        d = sheet.row(video_gia(1), Path("/data/media/video_le/x"), "Đã tải", LUC)
        self.assertEqual((d["Nơi lưu"], d["Tải bằng web or tool"]), ("video_le/x", "web"))
        self.assertEqual(sheet.where(Path("/noi/khac/y")), str(Path("/noi/khac/y")))   # ngoài thư mục gốc: giữ nguyên

    def test_khong_co_view_thi_de_trong(self):
        a = dict(video_gia(1), statistics=dict(digg_count=5, play_count=0))
        self.assertEqual(DownloadSheet(URL, MA).row(a, None, "x", LUC)["Tổng view"], "")

    def test_trang_thai(self):
        self.assertEqual(sheetdownload.status_ok(), "Đã tải")
        self.assertEqual(sheetdownload.status_ok(True), "Đã tải (không âm thanh)")
        self.assertTrue(sheetdownload.status_failed("mất mạng\nlần 2").startswith("Lỗi: mất mạng lần 2"))
        self.assertLessEqual(len(sheetdownload.status_failed("x" * 500)), 130)

    def test_chua_cai_thi_khong_gui(self):
        for sheet in (None, DownloadSheet("", ""), DownloadSheet(URL, "")):
            self.assertIsNone(sheetdownload.deliver(sheet, [(video_gia(1), None, "Đã tải")], LUC, print))
        self.assertEqual(DownloadSheet(URL, "").state(), "no_secret")
        self.assertEqual(DownloadSheet("", "").state(), "off")


class CaiSan(CoThuMucTam):
    """File bao_cao_sheet.json trong thư mục dữ liệu: link + mã cài sẵn để người dùng không phải điền."""

    def test_doc_duoc_ca_file_co_bom(self):
        (self.tam / sheetdownload.SEED_FILE).write_text(json.dumps(dict(url=f" {URL} ", secret=MA)), encoding="utf-8-sig")
        self.assertEqual(sheetdownload.saved_login(self.tam), (URL, MA))

    def test_thieu_hoac_hong_thi_tra_rong(self):
        self.assertEqual(sheetdownload.saved_login(self.tam), ("", ""))
        (self.tam / sheetdownload.SEED_FILE).write_text("khong phai json", encoding="utf-8")
        self.assertEqual(sheetdownload.saved_login(self.tam), ("", ""))
        (self.tam / sheetdownload.SEED_FILE).write_text("[1, 2]", encoding="utf-8")
        self.assertEqual(sheetdownload.saved_login(self.tam), ("", ""))


class KhongLoMa(unittest.TestCase):
    def test_loi_mang_khong_in_ma_hay_link(self):
        may = MaySheet(loi=OSError(f"Không nối được {URL} với mã {MA}"))
        nhat_ky = []
        note = sheetdownload.deliver(DownloadSheet(URL, MA, session=may), [(video_gia(1), None, "Đã tải")], LUC, nhat_ky.append)
        self.assertIn("LỖI báo cáo Google Sheet", note)
        self.assertNotIn(MA, " ".join(nhat_ky))
        self.assertNotIn(URL, " ".join(nhat_ky))

    def test_link_sai_bi_chan_truoc_khi_gui(self):
        may = MaySheet()
        with self.assertRaises(RuntimeError):
            DownloadSheet("https://vi-du.com/exec", MA, session=may).ping()
        self.assertEqual(may.da_gui, [])

    def test_sheet_bao_loi_ma_sai(self):
        may = MaySheet({"ok": False, "error": f"Sai mã {MA}"})
        with self.assertRaises(RuntimeError) as e:
            DownloadSheet(URL, MA, session=may).ping()
        self.assertNotIn(MA, str(e.exception))


class TaiXongBaoCao(CoThuMucTam):
    def tai(self, may, items, loi=(), **cfg_them):
        def gia(session, url, dest, stop, retries=3, log=None, **k):
            if any(h in str(dest) for h in loi):
                return False, "mất mạng"
            Path(dest).write_bytes(b"video")
            return True, None
        cfg = dict(out=str(self.tam / "T"), per_video=True, thumbs=False, info=False, sleep=0,
                   report=DownloadSheet(URL, MA, via="tool", session=may), **cfg_them)
        res = dict(items=items, cookies=[], ua="thu")
        with mock.patch.object(douyin, "download_file", gia):
            return douyin.download_items(cfg, res, self.log, self.prog, self.stop())

    def test_bao_cao_tung_video_voi_trang_thai(self):
        may = MaySheet()
        a1, a2 = video_gia(1), video_gia(2)
        self.tai(may, [a1, a2], loi=(a2["aweme_id"],))
        self.assertEqual(len(may.da_gui), 1)
        gui = may.da_gui[0]
        self.assertEqual((gui["action"], gui["secret"]), ("rows", MA))
        trang_thai = {r["ID video"]: r["Trạng thái download"] for r in gui["rows"]}
        self.assertEqual(trang_thai[a1["aweme_id"]], "Đã tải")
        self.assertEqual(trang_thai[a2["aweme_id"]], "Lỗi: mất mạng")
        self.assertTrue(next(r for r in gui["rows"] if r["ID video"] == a1["aweme_id"])["Nơi lưu"])      # có thư mục
        self.assertTrue(any("Đã báo cáo 2 video vào Google Sheet" in m for m in self.nhat_ky))

    def test_tai_lai_ghi_da_co_tu_truoc(self):
        a = video_gia(1)
        self.tai(MaySheet(), [a])
        may = MaySheet()
        self.tai(may, [a])
        self.assertEqual(may.da_gui[0]["rows"][0]["Trạng thái download"], "Đã có từ trước")

    def test_khong_am_thanh_ghi_trong_trang_thai(self):
        may = MaySheet()
        with mock.patch.object(douyin, "strip_audio", lambda p, log=None: True), \
                mock.patch.object(douyin.shutil, "which", lambda n: "ffmpeg"):
            self.tai(may, [video_gia(1)], mute=True)
        self.assertEqual(may.da_gui[0]["rows"][0]["Trạng thái download"], "Đã tải (không âm thanh)")

    def test_loi_bao_cao_khong_lam_hong_viec_tai(self):
        a = video_gia(1)
        tom_tat = self.tai(MaySheet(loi=OSError("mất mạng")), [a])
        self.assertIn("Tải mới: 1", tom_tat)
        self.assertIsNotNone(douyin.downloaded_file(self.tam / "T", a))             # video vẫn nằm trên máy
        self.assertTrue(any("LỖI báo cáo Google Sheet" in m for m in self.nhat_ky))

    def test_khong_cai_sheet_thi_tai_binh_thuong(self):
        cfg = dict(out=str(self.tam / "T"), per_video=True, thumbs=False, info=False, sleep=0)
        with mock.patch.object(douyin, "download_file", lambda *a, **k: (Path(a[2]).write_bytes(b"v"), (True, None))[1]):
            tom_tat = douyin.download_items(cfg, dict(items=[video_gia(1)], cookies=[], ua="thu"), self.log, self.prog,
                                            self.stop())
        self.assertIn("Tải mới: 1", tom_tat)


class ChiBaoCaoKhiTaiLink(unittest.TestCase):
    """Chỉ tải từng link / video lẻ (tab 1b) mới báo cáo Google Sheet; tải cả kênh (tab 1) thì không."""

    def doc(self, rel):
        return (GOC / rel).read_text(encoding="utf-8")

    def khoi(self, src, bat_dau, ket_thuc):
        i = src.index(bat_dau)
        return src[i:src.index(ket_thuc, i)]

    def test_may_tinh(self):
        src = self.doc("desktop/douyin_tool.py")
        self.assertNotIn("report=", self.khoi(src, "def make_cfg(", "checked = set()"))       # tab 1: tải cả kênh
        self.assertIn("report=make_sheet()", self.khoi(src, "def lk_cfg(", "def lk_wait_user"))   # tab 1b: tải từng link
        self.assertEqual(src.count("report=make_sheet()"), 1)
        self.assertEqual(src.count("sheet_row("), 2)           # định nghĩa + đúng một nơi dùng (tab 1b)

    def test_web(self):
        src = self.doc("web/src/main.py")
        self.assertNotIn("report=", self.khoi(src, "def douyin_download(", "def fn(job)"))     # tải video đã chọn trong kênh
        self.assertIn("report=DownloadSheet.from_env", self.khoi(src, "def douyin_links(", "def fn(job)"))
        self.assertEqual(src.count("DownloadSheet.from_env"), 1)


@unittest.skipUnless(shutil.which("node"), "máy chưa có node")
class AppsScript(unittest.TestCase):
    """Chạy đúng file .gs với Google Sheet giả."""
    @classmethod
    def setUpClass(cls):
        r = subprocess.run(["node", str(GOC / "tests" / "apps_script_mo_phong.js"),
                            str(GOC / "douyin_core" / "apps_script_bao_cao_tai.gs")],
                           capture_output=True, text=True, encoding="utf-8")
        assert r.returncode == 0, r.stderr
        cls.kq = json.loads(r.stdout)

    def test_ghi_dong_moi_co_stt_va_id_nguyen_ven(self):
        k = self.kq["ghi_moi"]
        self.assertEqual(k["replies"][0]["added"], 2)
        self.assertEqual([r[0] for r in k["grid"][1:]], ["1", "2"])                 # STT tự đánh
        self.assertEqual(k["grid"][1][7], "7712370108517158154")                    # ID 19 số giữ nguyên
        self.assertEqual(k["grid"][2][10], "Lỗi: mất mạng")
        self.assertEqual(k["formats"]["8"], "@")                                    # cột ID video là kiểu văn bản

    def test_tai_lai_cap_nhat_dong_cu_khong_ghi_trung(self):
        k = self.kq["tai_lai"]
        self.assertEqual(len(k["grid"]), 3)                                         # tiêu đề + 1 dòng cũ + 1 dòng mới
        self.assertEqual(k["grid"][1][10], "Đã tải")                                # lỗi -> đã tải: cập nhật chính dòng đó
        self.assertEqual(k["grid"][1][2], "E:/v")
        self.assertEqual(k["grid"][1][0], "1")                                      # STT cũ giữ nguyên
        self.assertEqual((k["replies"][1]["updated"], k["replies"][2]["skipped"], k["replies"][2]["added"]), (1, 1, 1))
        self.assertEqual(k["grid"][2][10], "Đã có từ trước")                        # chưa có trong Sheet thì thêm
        self.assertEqual(k["grid"][1][10], "Đã tải")                                # "đã có" không đè dòng đã có

    def test_sai_ma_va_du_lieu_hong(self):
        k = self.kq["sai_ma"]["replies"]
        self.assertFalse(k[0]["ok"])
        self.assertFalse(k[1]["ok"])
        self.assertEqual(len(self.kq["sai_ma"]["grid"]), 1)                         # không ghi gì

    def test_thieu_cot_khoa_va_ping_bao_cot_thieu(self):
        self.assertIn("ID video", self.kq["thieu_cot_khoa"]["replies"][0]["error"])
        ping = self.kq["ping"]["replies"][0]
        self.assertTrue(ping["ok"])
        self.assertEqual(ping["missing"], ["Tổng view"])

    def test_cot_thu_tu_khac_van_dung(self):
        k = self.kq["cot_khac_thu_tu"]["grid"][1]
        self.assertEqual(k, ["Đã tải", "42", "1"])


if __name__ == "__main__":
    unittest.main()
