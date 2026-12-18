"""Tên file video ngắn (<ngày>_<ID>_<tên truyện>) và file .txt giữ tiêu đề đầy đủ."""
import unittest
from datetime import datetime
from pathlib import Path
from unittest import mock

from chung import CoThuMucTam

from douyin_core import douyin, workspace

ID = "7671151749335355750"
DESC = "【自制动画】聊斋系列之《水莽鬼》 取材自《聊斋志异》的《水莽鬼》 原著情节是一个叫祝生的人 #动画 #聊斋"
LUC = 1786060800
NGAY = datetime.fromtimestamp(LUC).strftime("%Y%m%d")


def bai(desc=DESC):
    return dict(aweme_id=ID, create_time=LUC, desc=desc, video=dict(play_addr=dict(url_list=["http://vi.du/v.mp4"])))


class TenNgan(unittest.TestCase):
    def test_ngay_id_ten_truyen(self):
        self.assertEqual(douyin.video_name(bai()), f"{NGAY}_{ID}_水莽鬼")
        self.assertEqual(douyin.video_name(bai("小猫钓鱼，好看的动画 #猫")), f"{NGAY}_{ID}_小猫钓鱼")
        self.assertEqual(douyin.video_name(bai("")), f"{NGAY}_{ID}_video")
        self.assertEqual(douyin.video_name(bai("《" + "长" * 50 + "》")), f"{NGAY}_{ID}_" + "长" * 20)
        self.assertEqual(douyin.video_name(bai("《" + "长" * 50 + "》"), 8), f"{NGAY}_{ID}_" + "长" * 8)

    def test_khong_trung_duoi_video_xuat(self):
        for desc in ("vi", "thuyetminh", "《a_vi》"):
            self.assertFalse(douyin.video_name(bai(desc)).endswith(workspace.OUTPUTS), desc)

    def test_thu_muc_va_ten_truyen_tu_ten_moi(self):
        ten = f"{NGAY}_{ID}_水莽鬼"
        self.assertEqual(workspace.folder_name(Path(ten + ".mp4")), f"{NGAY}_水莽鬼_355750")
        self.assertEqual(workspace.story_title(ten), "水莽鬼")


class TieuDeDayDu(CoThuMucTam):
    def tai(self, desc=DESC):
        def gia(session, url, dest, stop, retries=3, log=None, **k):
            Path(dest).write_bytes(b"gia")
            return True, None
        with mock.patch.object(douyin, "download_file", gia):
            douyin.download_items(dict(out=str(self.tam), thumbs=False, info=False, sleep=0, by_channel=False),
                                  dict(items=[bai(desc)], cookies=[], ua="x"), self.log, self.prog, self.stop())
        return next(self.tam.rglob("*.mp4"))

    def test_ghi_txt_va_di_theo_video(self):
        mp4 = self.tai()
        note = mp4.with_suffix(".txt")
        self.assertIn(DESC, note.read_text(encoding="utf-8"))
        self.assertIn(f"/video/{ID}", note.read_text(encoding="utf-8"))
        note.write_text("đã sửa tay", encoding="utf-8")
        self.tai()                                                   # tải lại: không ghi đè
        self.assertEqual(note.read_text(encoding="utf-8"), "đã sửa tay")
        moi, _ = workspace.organize(mp4, self.log)
        self.assertEqual(workspace.name_for(moi, "tieuDe").read_text(encoding="utf-8"), "đã sửa tay")
        self.assertTrue(douyin.is_downloaded(self.tam, bai()))

    def test_video_ten_dai_cu_van_nhan_ra(self):
        cu = self.ghi(f"{NGAY}_{ID}_" + "旧" * 50 + ".mp4", b"cu")
        self.assertEqual(self.tai(), cu)                             # không tải thêm bản tên ngắn
        self.assertTrue(cu.with_suffix(".txt").is_file())            # bù tiêu đề đầy đủ cho video cũ


class RutGonVideoCu(CoThuMucTam):
    CU = f"{NGAY}_{ID}_【自制动画】聊斋系列之《水莽鬼》 取材自《聊斋志异》的《水莽鬼》 原著情节是一个叫祝生的人"
    MOI = f"{NGAY}_{ID}_水莽鬼"
    DUOI = (".mp4", ".srt", ".vi.srt", ".vi.srt.bak", "_the_goc.png", "_the_vi.png", "_thumbnail.png", "_vi_thuyetminh.mp4")
    # tên kiểu mới (9.0.0) của từng file trên: <ngày>_<ID>_<loại>_<tên truyện>
    MOI_TEN = {".mp4": "videoGoc_水莽鬼.mp4", ".srt": "sub_水莽鬼.srt", ".vi.srt": "subViet_水莽鬼.srt",
               ".vi.srt.bak": "subViet_水莽鬼.srt.bak", "_the_goc.png": "the_goc_水莽鬼.png",
               "_the_vi.png": "the_vi_水莽鬼.png", "_thumbnail.png": "thumbnail_水莽鬼.png",
               "_vi_thuyetminh.mp4": "vi_thuyetminh_水莽鬼.mp4"}

    def moi(self, duoi):
        return f"{NGAY}_{ID}_{self.MOI_TEN[duoi]}"

    def chuan_bi(self):
        d = f"{NGAY}_水莽鬼_355750"
        for duoi in self.DUOI:
            self.ghi(f"{d}/{self.CU}{duoi}", duoi.encode())
        self.ghi(f"{d}/Gemini_anh.png", b"cua toi")
        return self.tam / d / (self.CU + ".mp4")

    def test_ten_da_ngan_thi_giu(self):
        for ten in (self.MOI, f"{NGAY}_{ID}_vi goc", "phim cua toi " * 5, self.CU + "_vi"):
            self.assertEqual(workspace.short_name(ten), ten)
        self.assertEqual(workspace.short_name(self.CU), self.MOI)

    def test_rut_ca_sub_va_anh(self):
        cu = self.chuan_bi()
        moi, doi = workspace.organize(cu, self.log)
        self.assertEqual(moi.name, self.moi(".mp4"))
        con = sorted(f.name for f in moi.parent.iterdir())
        self.assertEqual(con, sorted([self.moi(d) for d in self.DUOI] + [f"{NGAY}_{ID}_tieuDe_水莽鬼.txt",
                                                                          "Gemini_anh.png", "thong_tin.txt"]))
        for duoi in self.DUOI:
            self.assertEqual((moi.parent / self.moi(duoi)).read_bytes(), duoi.encode())
        self.assertEqual(len(doi), len(self.DUOI))
        self.assertIn("原著情节", workspace.name_for(moi, "tieuDe").read_text(encoding="utf-8"))
        self.assertEqual(workspace.card_image(moi).name, self.moi("_the_vi.png"))
        self.assertEqual(workspace.places(moi)["vi"].name, self.moi(".vi.srt"))
        self.assertIn("Đổi 8 file sang tên mới", (moi.parent / "thong_tin.txt").read_text(encoding="utf-8"))
        self.assertEqual(workspace.organize(moi, self.log), (moi, {}))

    def test_mot_file_dang_mo_thi_khong_doi_gi(self):
        cu = self.chuan_bi()
        truoc = sorted(f.name for f in cu.parent.iterdir())
        that = Path.rename

        def doi(path, dich):
            if path.name.endswith("_vi_thuyetminh.mp4"):
                raise PermissionError(13, "dang mo")
            return that(path, dich)
        with mock.patch.object(Path, "rename", doi):
            self.assertEqual(workspace.organize(cu, self.log), (cu, {}))
        self.assertEqual(sorted(f.name for f in cu.parent.iterdir()), truoc)

    def test_da_co_file_ten_ngan_thi_khong_de(self):
        cu = self.chuan_bi()
        khac = self.ghi(f"{cu.parent.name}/{self.moi('.vi.srt')}", b"khac")
        self.assertEqual(workspace.organize(cu, self.log), (cu, {}))
        self.assertEqual(khac.read_bytes(), b"khac")


if __name__ == "__main__":
    unittest.main()
