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
from pathlib import Path
from unittest import mock

from chung import GOC, CoThuMucTam

from douyin_core import report, sheetreport, telegram, tiktokplan as tp, tiktokpost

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
        self.assertEqual(tp.hashtags("vui nhộn, #hoathinh love #HoatHinh"), ["#vui", "#nhon", "#hoathinh", "#love"])
        self.assertEqual(tp.hashtags("#HoạtHình #ĐángYêuBùngNổ"), ["#HoatHinh", "#DangYeuBungNo"])

    def test_chon_hashtag_nhieu_luot_xem(self):
        for chu, so in (("#hoathinh 12.5M views", 12_500_000), ("#hoathinh\n1,2 Tr lượt xem", 1_200_000),
                        ("#hoathinh · 345 bài đăng", 345), ("#hoathinh 12,345 views", 12_345),
                        ("#hoathinh 3 tỷ lượt xem", 3_000_000_000), ("#hoathinh2024", 0)):
            self.assertEqual(tiktokpost.parse_count(chu), so, chu)
        goi_y = [(0, "#hoathinh", "#hoathinh 2M views"), (1, "#hoathinhvui", "#hoathinhvui 5.1M views"),
                 (2, "#meme", "#meme 9B views"), (3, "#hoathinh2024", "#hoathinh2024")]
        self.assertEqual(tiktokpost.best_tag("#HoatHinh", goi_y), (1, "#hoathinhvui"))     # không đổi sang #meme
        self.assertIsNone(tiktokpost.best_tag("#DangYeu", goi_y))
        ngan = [(0, "#hair", "#hair 90B views"), (1, "#hai", "#hai 2B views"), (2, "#haiphong", "#haiphong 5B views")]
        self.assertEqual(tiktokpost.best_tag("#hai", ngan), (1, "#hai"))       # hashtag ngắn: chỉ nhận đúng nó
        self.assertIsNone(tiktokpost.best_tag("#embe", [(0, "#embedangyeu", "#embedangyeu 3M views")]))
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
        self.assertEqual(dong[0]["status"], tp.ERROR)
        self.assertIn("Không thấy", dong[0]["note"])
        self.assertEqual((dong[1]["status"], dong[1]["auto"]), (tp.SKIP, False))     # dòng mẫu bỏ tích Tự động đăng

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
                         [2, "2026-12-07 21:00", "b", "", "kenh/v2", "", True, "Đã đăng", "hôm qua"]],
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
        self.assertEqual(lai[1][6:9], [True, tp.DONE, "Đã đăng lúc 20:00"])


    def test_bo_tich_tu_dong_dang(self):
        dong = self.doc([[1, "2026-12-07 20:00", "a", "", "kenh/v3.mp4", "Mọi người", False],
                         [2, "2026-12-07 17:00", "b", "", "kenh/v2", "", "Không"],              # quá giờ: không báo lỗi
                         [3, "2026-12-07 21:00", "c", "", "kenh/v1", "", "có"]])
        self.assertEqual([d["status"] for d in dong], [tp.SKIP, tp.SKIP, tp.WAIT])
        self.assertEqual(dong[0]["privacy"], "PUBLIC_TO_EVERYONE")
        self.assertEqual(tp.next_due(dong, BAY_GIO + timedelta(hours=3))["line"], 4)
        self.assertEqual([tp.auto_on(v) for v in (None, "", True, "x", "TRUE", False, "FALSE", "bỏ", 0)],
                         [True, True, True, True, True, False, False, False, False])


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


def dich_gia(texts, log, prog, stop, post=None):
    return ["VI " + t for t in texts]


class TaoLichTuThuMuc(CoThuMucTam):
    """Thư mục kênh chưa có tiêu đề / hashtag: tool tự lấy tiêu đề gốc, dịch, xếp giờ."""

    def setUp(self):
        super().setUp()
        k = "media/Healer_1"
        self.ghi(f"{k}/20230309_7208456708883107072_把有趣的事.mp4", b"1")
        self.ghi(f"{k}/20230309_7208456708883107072_把有趣的事.txt",
                 "把有趣的事分享给想分享的人 #快乐 #动画\n\nhttps://www.douyin.com/video/7208456708883107072\n")
        self.ghi(f"{k}/20230101_7100000000000000001_小猫.mp4", b"22")
        self.ghi(f"{k}/20230101_7100000000000000001_小猫_vi_thuyetminh.mp4", b"333")
        self.ghi(f"{k}/20230505_7300000000000000002_老虎/20230505_7300000000000000002_老虎.mp4", b"4444")
        self.ghi(f"{k}/20230505_7300000000000000002_老虎/20230505_7300000000000000002_老虎.json",
                 '{"desc": "老虎来了 #老虎"}'.encode())
        self.ghi(f"{k}/links.txt", b"x")
        self.kenh = self.tam / k
        for vi_tri in (mock.patch("douyin_core.translate.google_translate", dich_gia),
                       mock.patch("douyin_core.hashtags.google_translate", dich_gia)):
            vi_tri.start()
            self.addCleanup(vi_tri.stop)

    def cfg(self, **them):
        cfg = dict(folder=self.kenh, out=self.tam / "lich.xlsx", rel=lambda p: p.relative_to(self.tam / "media").as_posix(),
                   start=BAY_GIO, times=["19:30", "11:30"], tags="nimokids", privacy="Chỉ mình tôi", translate=True,
                   known_file=self.tam / "hashtags.json", clock=BAY_GIO)
        cfg.update(them)
        return cfg

    def test_lay_tieu_de_goc_dich_va_xep_gio(self):
        import threading
        kq = tp.make_plan(self.cfg(), self.log, self.prog, threading.Event())
        self.assertEqual(kq["count"], 3)
        dong = report.read_xlsx(kq["file"])
        self.assertEqual(dong[0], tp.COLUMNS)
        gio = [d[1] for d in dong[1:]]
        self.assertEqual(gio, ["2026-12-07 19:30", "2026-12-08 11:30", "2026-12-08 19:30"])    # 11:30 hôm nay đã qua
        meo, vui, ho = dong[1:]
        self.assertEqual(meo[4], "Healer_1/20230101_7100000000000000001_小猫_vi_thuyetminh.mp4")  # lấy bản đã xuất
        self.assertEqual(meo[2], "VI 小猫")                                                    # không có .txt: tên file
        self.assertEqual(vui[2], "VI 把有趣的事分享给想分享的人")
        self.assertEqual(vui[3], "#nimokids #VI快乐 #VI动画")
        self.assertTrue(vui[6])                                                                 # tự động đăng: có
        self.assertIn("#快乐", vui[9])                                                          # cột tiêu đề gốc
        self.assertEqual(ho[4], "Healer_1/20230505_7300000000000000002_老虎")
        self.assertEqual(ho[2], "VI 老虎来了")
        self.assertEqual(ho[5], "Chỉ mình tôi")
        lai = tp.read_plan(kq["file"], lambda t: self.tam / "media" / t, {}, BAY_GIO)           # tải lên lại được
        self.assertEqual([i["status"] for i in lai], [tp.WAIT] * 3)
        self.assertTrue(lai[1]["caption"].startswith("VI 把有趣的事分享给想分享的人 #nimokids"))

    def test_khong_dich_bo_qua_video_da_dang_va_gioi_han(self):
        import threading
        da_dang = {tp.video_key(self.kenh / "20230101_7100000000000000001_小猫_vi_thuyetminh.mp4")}
        kq = tp.make_plan(self.cfg(translate=False, skip=da_dang, limit=1), self.log, self.prog, threading.Event())
        dong = report.read_xlsx(kq["file"])[1:]
        self.assertEqual(len(dong), 1)
        self.assertEqual(dong[0][2], "把有趣的事分享给想分享的人")
        self.assertEqual(dong[0][3], "#nimokids #快乐 #动画")

    def test_bao_loi_de_hieu(self):
        import threading
        with self.assertRaises(RuntimeError):
            tp.make_plan(self.cfg(times=["25:00"]), self.log, self.prog, threading.Event())
        with self.assertRaises(RuntimeError):
            tp.make_plan(self.cfg(privacy="ai cũng xem"), self.log, self.prog, threading.Event())
        with self.assertRaises(RuntimeError):
            tp.make_plan(self.cfg(folder=self.tam / "khong_co"), self.log, self.prog, threading.Event())


    def test_lay_tieu_de_tu_file_bao_cao_kenh_va_bo_dau_a_cong(self):
        import threading
        report.write_xlsx(self.kenh / "bao_cao_20261206_210154.xlsx", [("Video", [10] * 3, [
            ["Tiêu đề", "Hashtag gốc", "ID video"], ["小猫来了@", "#可爱", "7100000000000000001"]])])
        kq = tp.make_plan(self.cfg(), self.log, self.prog, threading.Event())
        meo = report.read_xlsx(kq["file"])[1]
        self.assertEqual(meo[2], "VI 小猫来了")                    # bỏ "@" (gõ vào TikTok sẽ bật khung gắn tên)
        self.assertEqual(meo[3], "#nimokids #VI可爱")


    def test_khoang_gio_ngau_nhien_moi_ngay(self):
        import random
        sang = datetime(2026, 12, 7, 0, 0, tzinfo=tp.TZ)
        g = tp.slots(sang, ["18:45-19:15", "6h-6h30", "10:30 - 11:00"], sang, random.Random(1))
        gio = [next(g) for _ in range(30)]
        self.assertEqual(gio, sorted(gio))
        for n, w in enumerate(gio):
            phut = w.hour * 60 + w.minute
            lo, hi = [(360, 390), (630, 660), (1125, 1155)][n % 3]
            self.assertTrue(lo <= phut <= hi, w)
            self.assertEqual(w.date(), (sang + timedelta(days=n // 3)).date())
        self.assertGreater(len({(w.hour, w.minute) for w in gio[::3]}), 1)       # không cố định mỗi ngày
        for sai in (["19:15-18:45"], ["06:00-07:00", "06:30-08:00"], ["25:00"], []):
            with self.assertRaises(RuntimeError):
                next(tp.slots(sang, sai, sang))


    def test_tieu_de_trung_thi_them_p1_p2(self):
        import threading
        self.ghi("media/Healer_1/20230102_7100000000000000009_小猫.mp4", b"9")
        kq = tp.make_plan(self.cfg(), self.log, self.prog, threading.Event())
        tieu_de = [d[2] for d in report.read_xlsx(kq["file"])[1:]]
        self.assertEqual(tieu_de[:2], ["VI 小猫 P1", "VI 小猫 P2"])
        self.assertNotIn("P", tieu_de[2])


class StudioGia:
    loi = None
    da_dang = []

    def __init__(self, profile, log, stop, **kw):
        self.kw = kw

    def __enter__(self):
        return self

    def __exit__(self, *a):
        return False

    nhac_co = ["3 1 0 7 - 2 (feat. DuongG & Nau)", "Cho Em Một Lần Yêu"]    # danh sách Yêu thích giả

    def post(self, video, caption, privacy, auto_post=True, cover=None, sound=None, sound_key="", sound_db=0):
        StudioGia.bia = cover
        StudioGia.nhac = (sound, sound_key, sound_db)
        i = tiktokpost.choose_sound(sound, StudioGia.nhac_co, sound_key) if sound else None
        self.sound_used = StudioGia.nhac_co[i] if i is not None else None
        if StudioGia.loi:
            raise StudioGia.loi
        StudioGia.da_dang.append((os.path.basename(video), caption, privacy))
        return "posted"

    def open_upload(self):
        if StudioGia.loi:
            raise StudioGia.loi

    @property
    def page(self):
        return types.SimpleNamespace(wait_for_timeout=lambda ms: None)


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


class BotGia(telegram.Telegram):
    def __init__(self, chat="123"):
        super().__init__("ma-bi-mat", chat)
        self.tin = []

    def send(self, text, photo=None):
        self.tin.append((text, photo))
        return True


class Tra:
    def __init__(self, status, body):
        self.status_code, self._body = status, body

    def json(self):
        return self._body


class MayTelegram:
    def __init__(self, tra):
        self.tra, self.goi = list(tra), []

    def post(self, url, data=None, files=None, timeout=None):
        self.goi.append((url.rsplit("/", 1)[1], data, sorted(files or {})))
        tra = self.tra.pop(0)
        if isinstance(tra, Exception):
            raise tra
        return tra


class GuiTelegram(CoThuMucTam):
    def test_gui_tin_va_anh(self):
        anh = self.ghi("loi.png", b"PNG")
        may = MayTelegram([Tra(200, {"ok": True, "result": {}})] * 4)
        bot = telegram.Telegram("123:abc", "-100", session=may)
        self.assertTrue(bot.send("xin chào"))
        bot.send("có ảnh", anh)
        bot.send("x" * 2000, anh)                                            # dài hơn chú thích ảnh: gửi thêm tin chữ
        self.assertEqual([g[0] for g in may.goi], ["sendMessage", "sendPhoto", "sendPhoto", "sendMessage"])
        self.assertEqual(may.goi[1][2], ["photo"])

    def test_loi_khong_lo_token(self):
        bot = telegram.Telegram("123:bi-mat-lam", "1", session=MayTelegram([
            OSError("không nối được https://api.telegram.org/bot123:bi-mat-lam/sendMessage"),
            Tra(401, {"ok": False, "error_code": 401, "description": "Unauthorized"})]))
        for _ in range(2):
            with self.assertRaises(RuntimeError) as e:
                bot.send("a")
            self.assertNotIn("bi-mat-lam", str(e.exception))
        self.assertIn("Token bot sai", str(e.exception))

    def test_chat_id_sai_kieu_thi_bao_ro(self):
        for sai in ("111", "<so Id>"):
            tg = telegram.Telegram("111:ABCsecret", sai, session=MayTelegram([]))
            with self.assertRaises(RuntimeError) as loi:
                tg.send("x")
            self.assertNotIn("ABCsecret", str(loi.exception))

    def test_tim_chat_id(self):
        bot = telegram.Telegram("t", "", session=MayTelegram([Tra(200, {"ok": True, "result": [
            {"message": {"chat": {"id": 42, "first_name": "Truong", "last_name": "Dau"}}},
            {"message": {"chat": {"id": -100, "title": "Nhóm đăng video"}}}]})]))
        self.assertEqual(bot.state(), "no_chat")
        self.assertEqual(bot.chats(), [(42, "Truong Dau"), (-100, "Nhóm đăng video")])

    def test_chua_cai_hoac_loi_thi_khong_lam_hong_viec_chinh(self):
        ghi = []
        self.assertFalse(telegram.notifier(telegram.Telegram("", ""), ghi.append)("a"))
        loi = telegram.Telegram("t", "1", session=MayTelegram([OSError("mất mạng")]))
        self.assertFalse(telegram.notifier(loi, ghi.append)("a"))
        self.assertIn("Không báo được", ghi[0])


class MaySheet:
    """Giả Apps Script: nhận JSON, trả lời như doPost."""

    def __init__(self, tra):
        self.tra, self.goi = list(tra), []

    def post(self, url, data=None, headers=None, timeout=None):
        import json
        self.goi.append(json.loads(data))
        tra = self.tra.pop(0)
        if isinstance(tra, Exception):
            raise tra
        return tra


URL_SHEET = "https://script.google.com/macros/s/AKfyc_bi_mat_123/exec"


class GhiGoogleSheet(CoThuMucTam):
    def test_ghi_trang_thai_va_khong_lo_ma(self):
        may = MaySheet([Tra(200, {"ok": True, "sheet": "Lịch đăng", "rows": 1035}), Tra(200, {"ok": True, "row": 5}),
                        Tra(200, {"ok": False, "error": "Sai mã bí mật (TIKTOK_SHEET_SECRET)"}),
                        OSError(f"loi mang {URL_SHEET}"), Tra(200, "khong phai json")])
        sh = sheetreport.SheetReport(URL_SHEET, "ma-rat-bi-mat", session=may)
        self.assertEqual(sh.state(), "on")
        self.assertEqual(sh.ping(), ("Lịch đăng", 1035))
        self.assertEqual(sh.report(dict(folder="kenh/v1", line=5), tp.DONE, "Đã đăng lúc 06:14"), 5)
        self.assertEqual(may.goi[1], dict(action="report", folder="kenh/v1", line=5, status=tp.DONE,
                                          note="Đã đăng lúc 06:14", secret="ma-rat-bi-mat"))
        for _ in range(3):
            with self.assertRaises(RuntimeError) as loi:
                sh.report(dict(folder="x", line=2), tp.DONE, "")
            self.assertNotIn("ma-rat-bi-mat", str(loi.exception))
            self.assertNotIn("AKfyc", str(loi.exception))
        with self.assertRaises(RuntimeError):
            sheetreport.SheetReport("https://vi-du.com/exec", "a", session=may).ping()      # không phải link Apps Script
        self.assertEqual(sheetreport.SheetReport("", "").state(), "off")
        nhat_ky = []
        ghi = sheetreport.reporter(sheetreport.SheetReport(URL_SHEET, "m", session=MaySheet([OSError("x")])),
                                   nhat_ky.append)
        self.assertIsNone(ghi(dict(folder="a"), tp.DONE, ""))                              # lỗi không làm hỏng việc chính
        self.assertEqual(len(nhat_ky), 1)
        self.assertTrue((Path(sheetreport.__file__).with_name("apps_script_lich_tiktok.gs")).is_file())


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
        self.bot = BotGia()
        self.sheet = MaySheet([Tra(200, {"ok": True, "row": 2})] * 5)
        self.sheet.configured, self.sheet.state = True, lambda: "on"
        self.sheet.report = lambda item, status, note: self.sheet.goi.append(
            dict(folder=item["folder"], status=status, note=note)) or 2
        self.bang = [tp.COLUMNS, ["1", "2026-12-07 18:30", "Bé vui", "hoathinh", "kenh/v1", "Chỉ mình tôi", "TRUE", "", ""],
                     ["2", "2026-12-07 19:00", "Mèo", "", "kenh/v2.mp4", "", "TRUE", "", ""]]
        self.sheet.rows = lambda: [list(r) for r in self.bang]                # chữ như hiện trên Google Sheet
        self.lich = tiktok.Scheduler(folder=self.tam / "tiktok", profile=self.tam / "profile", jobs=self.viec,
                                     clock=lambda: self.gio[0], studio=StudioGia, bot=self.bot, sheet=self.sheet)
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
        (tin, anh), = self.bot.tin
        self.assertTrue(tin.startswith("✅ Đã đăng TikTok (dòng 2)") and "Bé vui #hoathinh" in tin and "kenh/v1" in tin, tin)
        self.assertIn("Còn 1 video chờ, kế tiếp lúc 19:00 07/12/2026", tin)
        (ghi,) = self.sheet.goi                                              # điền báo cáo vào Google Sheet
        self.assertEqual((ghi["folder"], ghi["status"]), ("kenh/v1", tp.DONE))
        self.assertTrue(ghi["note"].startswith("Đã đăng lúc"))
        self.lich.tick()                                                     # không đăng lại
        self.assertEqual(len(StudioGia.da_dang), 1)
        lai = tiktok.Scheduler(folder=self.tam / "tiktok", profile=self.tam / "profile", jobs=self.viec,
                               clock=lambda: self.gio[0], studio=StudioGia, bot=BotGia())
        self.assertEqual(lai.snapshot()["running"], True)                    # khởi động lại server: lịch còn nguyên
        self.assertEqual(lai.load_excel(self.tam / "lich.xlsx", "lich.xlsx")["rows"][0]["status"], tp.DONE)

    def test_bo_tich_tren_sheet_thi_khong_dang_tich_lai_thi_dang(self):
        hoi = {"kenh/v1": False, "kenh/v2.mp4": True}
        self.sheet.check = lambda item: hoi[item["folder"]]
        self.lich.set_running(True)
        self.gio[0] = BAY_GIO + timedelta(minutes=31)
        self.assertIsNone(self.lich.tick())                                  # 18:30: Sheet báo bỏ tích -> không đăng
        self.assertEqual(self.trang_thai(), [tp.SKIP, tp.WAIT])
        self.assertEqual(StudioGia.da_dang, [])
        self.assertTrue(self.bot.tin[-1][0].startswith("⏭ Không đăng (dòng 2"))
        self.assertEqual(self.sheet.goi[-1]["status"], tp.SKIP)
        self.lich.recheck()                                                  # kiểm tra lại không đổi về chờ đăng
        self.assertEqual(self.trang_thai(), [tp.SKIP, tp.WAIT])
        hoi["kenh/v1"] = True                                                # tích lại trên Sheet (còn trong 60 phút)
        self.gio[0] = BAY_GIO + timedelta(minutes=35)
        self.lich.tick()
        self.assertEqual(self.trang_thai(), [tp.DONE, tp.WAIT])
        self.assertEqual(len(StudioGia.da_dang), 1)


    def test_tim_anh_bia_va_gui_khi_dang(self):
        self.ghi("media/kenh/thumbnails/v2.png", b"png")
        self.ghi("media/kenh/v1/thumbnails/v1.png", b"png")                      # bản đã xuất: lấy bìa của bản gốc
        self.assertEqual(tp.find_cover(self.tam / "media/kenh/v1/v1_vi_thuyetminh.mp4").name, "v1.png")
        self.assertIsNone(tp.find_cover(self.tam / "media/kenh/khong_co.mp4"))
        self.lich.recheck()
        self.lich.post(3, now_=True)
        self.assertTrue(StudioGia.bia.replace("\\", "/").endswith("kenh/thumbnails/v2.png"), StudioGia.bia)


    def test_gan_nhac_tiktok_theo_cot_tren_sheet(self):
        self.bang[0] = tp.COLUMNS + ["Nhạc nền", "Nhạc TikTok"]
        self.bang[1] += ["", "", "3107-2"]
        self.bang[2] += ["", "", "bai khong co"]
        self.lich.sync_sheet()
        self.lich.post(2, now_=True)
        sound, key, db = StudioGia.nhac
        self.assertEqual((sound, db), ("3107-2", tiktok.SOUND_DB))
        self.assertEqual(key, tp.video_key(self.tam / "media/kenh/v1/v1_vi_thuyetminh.mp4"))
        self.assertIn("Nhạc TikTok: 3 1 0 7 - 2 (feat. DuongG & Nau).", self.sheet.goi[-1]["note"])
        self.assertIn("🎵 Nhạc TikTok: 3 1 0 7 - 2", self.bot.tin[-1][0])
        self.lich.post(3, now_=True)                                         # không có trong Yêu thích: vẫn đăng
        self.assertEqual(self.trang_thai(), [tp.DONE, tp.DONE])
        self.assertIn("Không gắn được nhạc TikTok 'bai khong co'", self.sheet.goi[-1]["note"])

    def test_lay_lich_thang_tu_google_sheet(self):
        self.bang[2][2] = "Mèo con"                                          # sửa tiêu đề trên Sheet
        self.bang[1][7] = "Lỗi khi đăng"                                     # dòng lỗi giữ nguyên, không tự đăng lại
        d = self.lich.sync_sheet()
        self.assertTrue(d["from_sheet"])
        self.assertEqual([r["status"] for r in d["rows"]], [tp.FAIL, tp.WAIT])
        self.assertEqual(d["rows"][1]["caption"], "Mèo con")
        self.bang[1][7] = ""                                                 # xoá ô Trạng thái -> chờ đăng lại
        self.bang[2][6] = "FALSE"                                            # bỏ tích Tự động đăng
        self.lich.synced = 0
        self.lich._auto_sync()                                               # vòng lịch tự lấy lại sau 5 phút
        self.assertEqual(self.trang_thai(), [tp.WAIT, tp.SKIP])
        self.lich.synced = __import__("time").time()
        self.bang[2][2] = "Đổi nữa"
        self.lich._auto_sync()                                               # chưa tới 5 phút: chưa lấy lại
        self.assertEqual(self.lich.snapshot()["rows"][1]["caption"], "Mèo con")
        self.sheet.rows = lambda: (_ for _ in ()).throw(RuntimeError("mất mạng"))
        self.lich.synced = 0
        self.lich._auto_sync()                                               # Sheet lỗi: giữ lịch đang có
        self.assertEqual(self.trang_thai(), [tp.WAIT, tp.SKIP])
        self.assertIn("Không lấy được lịch", self.lich.snapshot()["message"])
        with self.lich.lock:
            self.lich.data["rows"][0]["status"] = tp.POSTING
        self.assertIsNone(self.lich.sync_sheet())                            # đang đăng dở: không thay lịch


    def test_kiem_tra_dang_nhap(self):
        self.assertEqual(self.lich.check_login().status, "done")
        lg = self.lich.snapshot()["login"]
        self.assertTrue(lg["ok"] and lg["at"])
        StudioGia.loi = tiktokpost.BrowserFatal("Chưa đăng nhập TikTok")
        job = self.lich.check_login()
        self.assertEqual(job.result["message"], "Chưa đăng nhập TikTok trên server.")
        self.assertFalse(self.lich.snapshot()["login"]["ok"])
        self.assertEqual(StudioGia.da_dang, [])                              # kiểm tra không đăng gì
        lai = tiktok.Scheduler(folder=self.tam / "tiktok", profile=self.tam / "profile", jobs=self.viec,
                               clock=lambda: self.gio[0], studio=StudioGia, bot=BotGia())
        self.assertFalse(lai.snapshot()["login"]["ok"])                      # khởi động lại vẫn nhớ kết quả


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
        self.assertTrue(self.bot.tin[0][0].startswith("⏸ Lịch đăng TikTok đã TẠM DỪNG"), self.bot.tin)

    def test_lo_gio_thi_bao_mot_lan(self):
        self.lich.set_running(True)
        self.gio[0] = BAY_GIO + timedelta(hours=2, minutes=31)              # 18:30 và 19:00 đều quá 60 phút
        self.lich.tick()
        self.lich.tick()
        self.assertEqual(self.trang_thai(), [tp.MISSED, tp.MISSED])
        self.assertEqual([t.split(",")[0] for t, _ in self.bot.tin],
                         ["⚠️ Lỡ giờ đăng TikTok (dòng 2", "⚠️ Lỡ giờ đăng TikTok (dòng 3"])
        self.assertEqual(StudioGia.da_dang, [])

    def test_loi_khi_dang_thi_bao_kem_ly_do(self):
        self.lich.set_running(True)
        StudioGia.loi = RuntimeError("TikTok không nhận video")
        self.gio[0] = BAY_GIO + timedelta(minutes=31)
        self.lich.tick()
        self.assertEqual(self.trang_thai()[0], tp.FAIL)
        self.assertTrue(self.bot.tin[0][0].startswith("❌ Lỗi đăng TikTok (dòng 2): TikTok không nhận video"))
        self.assertTrue(self.lich.snapshot()["running"])                     # lỗi lẻ: lịch vẫn chạy

    def test_gui_thu_telegram(self):
        self.assertIn("Đã gửi tin thử", self.lich.telegram_test())
        self.assertIn("Tin thử", self.bot.tin[0][0])
        self.lich.bot = telegram.Telegram("", "")
        with self.assertRaises(RuntimeError):
            self.lich.telegram_test()

    def test_dang_ngay_va_xuat_excel(self):
        self.lich.post(3, now_=True)
        self.assertEqual(self.trang_thai(), [tp.WAIT, tp.DONE])
        lai = report.read_xlsx(self.lich.export(self.tam / "kq.xlsx"))
        self.assertEqual([r[7] for r in lai[1:]], [tp.WAIT, tp.DONE])
        with self.assertRaises(RuntimeError):
            self.lich.post(3, now_=True)                                     # đã đăng rồi

    def test_duong_dan_thoat_ra_ngoai_bi_chan(self):
        f = ghi_lich(self.tam / "x.xlsx", [[1, "2026-12-07 20:00", "a", "", "../../etc", ""]])
        self.assertEqual(self.lich.load_excel(f, "x.xlsx")["rows"][0]["status"], tp.ERROR)


    def test_duong_dan_day_du_tren_may_chu(self):
        with mock.patch.dict(os.environ, {"HOST_MEDIA_PATH": "/media/mos/PhotoStorage"}):
            self.assertEqual(tiktok.resolve("/media/mos/PhotoStorage/Healer_1"), (self.tam / "media" / "Healer_1").resolve())
            self.assertEqual(tiktok.resolve("Healer_1"), (self.tam / "media" / "Healer_1").resolve())

if __name__ == "__main__":
    unittest.main()
