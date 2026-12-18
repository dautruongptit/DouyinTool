"""Tên file kiểu mới trong thư mục riêng của 1 video (<ngày>_<ID>_<loại>_<tên truyện>) và ảnh bìa của thư mục."""
import os
import unittest
from pathlib import Path
from unittest import mock

from chung import CoThuMucTam

from douyin_core import douyin, tiktokplan, workspace
from douyin_core.compile import find_srt
from douyin_core.cover import folder_icon
from douyin_core.pipeline import sub_outputs
from douyin_core.review import doubt_path

G = "20261206_7716133654132575542"
VIDEO = f"{G}_videoGoc_一副29块9的情侣手铐.mp4"


class BangTen(unittest.TestCase):
    def test_ten_tung_loai(self):
        v = Path("D:/x") / VIDEO
        mong = {"sub": "sub_一副29块9的情侣手铐.srt", "subViet": "subViet_一副29块9的情侣手铐.srt",
                "thumbnail": "thumbnail_一副29块9的情侣手铐.png", "the_goc": "the_goc_一副29块9的情侣手铐.png",
                "tieuDe": "tieuDe_一副29块9的情侣手铐.txt", "nghi": "nghi_一副29块9的情侣手铐.json",
                "vi_thuyetminh": "vi_thuyetminh_一副29块9的情侣手铐.mp4"}
        for loai, ten in mong.items():
            self.assertEqual(workspace.name_for(v, loai).name, f"{G}_{ten}")
        self.assertEqual(workspace.name_for(v, "the_vi", ".jpg").name, f"{G}_the_vi_一副29块9的情侣手铐.jpg")
        self.assertEqual(sub_outputs(v, v.parent)["both"].name, f"{G}_vi_thuyetminh_一副29块9的情侣手铐.mp4")
        self.assertEqual(doubt_path(workspace.name_for(v, "sub")).name, f"{G}_nghi_一副29块9的情侣手铐.json")

    def test_video_ten_cu_giu_kieu_cu(self):
        v = Path("D:/x") / f"{G}_一副.mp4"
        self.assertEqual(workspace.name_for(v, "subViet").name, f"{G}_一副.vi.srt")
        self.assertEqual(workspace.name_for(v, "thumbnail").name, f"{G}_一副_thumbnail.png")
        self.assertEqual(sub_outputs(v, v.parent)["sub"].name, f"{G}_一副_vi.mp4")
        self.assertEqual(doubt_path(v.with_suffix(".srt")).name, f"{G}_一副.nghi.json")

    def test_nhan_ra_video_xuat_va_video_goc(self):
        self.assertEqual(workspace.output_kind(f"{G}_vi_thuyetminh_a"), "vi_thuyetminh")
        self.assertEqual(workspace.output_kind(f"{G}_vi_a"), "vi")
        self.assertIsNone(workspace.output_kind(f"{G}_videoGoc_a"))
        self.assertEqual(workspace.output_kind("abc_thuyetminh"), "thuyetminh")       # kiểu cũ
        self.assertEqual(workspace.base_stem(f"{G}_vi_thuyetminh_a"), f"{G}_videoGoc_a")
        self.assertEqual(workspace.base_stem("abc_vi"), "abc")
        self.assertEqual(workspace.story_title(f"{G}_videoGoc_一副"), "一副")


class DungTenMoi(CoThuMucTam):
    def test_tim_sub_viet_va_lich_tiktok(self):
        d = "20261212_2315_kenh_一副_575542"
        for ten in (VIDEO, f"{G}_vi_thuyetminh_一副29块9的情侣手铐.mp4", f"{G}_subViet_一副29块9的情侣手铐.srt",
                    f"{G}_thumbnail_一副29块9的情侣手铐.png"):
            self.ghi(f"{d}/{ten}", b"x")
        self.ghi(f"{d}/{G}_tieuDe_一副29块9的情侣手铐.txt", "一副29块9的情侣手铐 #情侣\n\nhttps://www.douyin.com/video/1")
        self.ghi(f"{d}/thong_tin.txt", "PHIẾU")
        thu_muc = self.tam / d
        self.assertEqual(find_srt(thu_muc, Path(VIDEO).stem).name, f"{G}_subViet_一副29块9的情侣手铐.srt")
        video, loi = tiktokplan.pick_video(thu_muc)                         # bản đã xuất được chọn để đăng
        self.assertEqual((video.name, loi), (f"{G}_vi_thuyetminh_一副29块9的情侣手铐.mp4", ""))
        self.assertEqual(tiktokplan.find_cover(video).name, f"{G}_thumbnail_一副29块9的情侣手铐.png")
        self.assertEqual(tiktokplan.source_text(video), "一副29块9的情侣手铐 #情侣")
        self.assertEqual(douyin.downloaded_file(self.tam, dict(aweme_id="7716133654132575542")).name, VIDEO)

    def test_doi_ten_cu_sang_moi_trong_thu_muc_rieng(self):
        d = "20261212_2315_kenh_一副_575542"
        cu = f"{G}_一副29块9的情侣手铐"
        for duoi in (".mp4", ".srt", ".srt.bak", ".vi.srt", "_thumbnail.png", ".txt", "_vi_thuyetminh.mp4"):
            self.ghi(f"{d}/{cu}{duoi}", duoi)
        self.ghi(f"{d}/anh_rieng.png", b"x")
        moi, doi = workspace.organize(self.tam / d / f"{cu}.mp4", self.log)
        ten = sorted(f.name for f in moi.parent.iterdir())
        self.assertEqual(moi.name, VIDEO)
        for t in ("sub_一副29块9的情侣手铐.srt", "sub_一副29块9的情侣手铐.srt.bak", "subViet_一副29块9的情侣手铐.srt",
                  "thumbnail_一副29块9的情侣手铐.png", "tieuDe_一副29块9的情侣手铐.txt",
                  "vi_thuyetminh_一副29块9的情侣手铐.mp4"):
            self.assertIn(f"{G}_{t}", ten)
        self.assertIn("anh_rieng.png", ten)                                   # file tự đặt tên: giữ nguyên
        self.assertEqual(len(doi), 7)


class SapXepLai(CoThuMucTam):
    def test_doi_ten_thu_muc_rieng_trong_va_ngoai_thu_muc_kenh(self):
        for d, cu in (("20261212_2315_kenh_一副_575542", f"{G}_一副"),
                      ("古卷残灯_7599951724154487857_34744914116/20260807_水莽鬼_355750",
                       "20260807_7671151749335355750_水莽鬼")):
            for duoi in (".mp4", ".vi.srt", "_vi_thuyetminh.mp4"):
                self.ghi(f"{d}/{cu}{duoi}", b"x")
        self.ghi("古卷残灯_7599951724154487857_34744914116/20260101_7600000000000000001_le.mp4", b"x")   # video lẻ tab 1
        self.ghi("20261212_1900_kenh_hai video_111111/a.mp4", b"x")
        self.ghi("20261212_1900_kenh_hai video_111111/b.mp4", b"x")                                  # 2 video gốc: bỏ qua
        nhat_ky = []
        kho = workspace.tidy_folders(self.tam, nhat_ky.append, dry=True)
        self.assertEqual(kho["renamed"], 0)
        self.assertTrue((self.tam / "20261212_2315_kenh_一副_575542" / f"{G}_一副.mp4").is_file())   # chạy khô: chưa đổi
        r = workspace.tidy_folders(self.tam, self.log)
        self.assertEqual((r["renamed"], r["skipped"]), (2, 1))
        self.assertTrue((self.tam / "20261212_2315_kenh_一副_575542" / f"{G}_videoGoc_一副.mp4").is_file())
        k = self.tam / "古卷残灯_7599951724154487857_34744914116"
        self.assertTrue((k / "20260807_水莽鬼_355750" / "20260807_7671151749335355750_subViet_水莽鬼.srt").is_file())
        self.assertTrue((k / "20260101_7600000000000000001_le.mp4").is_file())                       # video lẻ giữ tên


@unittest.skipUnless(os.name == "nt", "ảnh bìa thư mục chỉ có trên Windows")
class AnhBiaThuMuc(CoThuMucTam):
    def anh(self, ten, co=(90, 160)):
        from PIL import Image
        f = self.tam / ten
        f.parent.mkdir(parents=True, exist_ok=True)
        Image.new("RGB", co, (200, 40, 40)).save(f)
        return f

    def test_dat_anh_bia_thu_muc(self):
        import ctypes
        d = self.tam / "thu_muc"
        d.mkdir()
        self.assertTrue(folder_icon(d, self.anh("bia.png")))
        ini = (d / "desktop.ini").read_text(encoding="ascii")
        self.assertIn("IconResource=folder_cover.ico,0", ini)
        attr = ctypes.windll.kernel32.GetFileAttributesW
        self.assertTrue(attr(str(d / "desktop.ini")) & 0x2 and attr(str(d / "folder_cover.ico")) & 0x2)   # ẩn
        self.assertTrue(attr(str(d)) & 0x4)                                   # thư mục có cờ system
        self.assertTrue(folder_icon(d, self.anh("bia2.png", (300, 100))))     # đặt lại (đè file ẩn) được
        self.assertFalse(folder_icon(d, self.tam / "khong_co.png"))

    def test_tai_tab_1b_dat_anh_bia_cho_thu_muc(self):
        from PIL import Image

        def gia(session, url, dest, stop, retries=3, log=None, **k):
            if str(dest).endswith(".jpg"):
                Image.new("RGB", (90, 160), (0, 120, 200)).save(dest, "JPEG")
            else:
                Path(dest).write_bytes(b"video")
            return True, None
        a = dict(aweme_id="7716133654132575542", create_time=1785200000, desc="一副29块9的情侣手铐",
                 author=dict(nickname="人间叙影AIGC", uid="12345678901", unique_id="x"),
                 video=dict(play_addr=dict(url_list=["http://x/v.mp4"]), cover=dict(url_list=["http://x/c.jpg"])))
        cfg = dict(out=str(self.tam / "Tiktok"), per_video=True, thumbs=True, info=False, sleep=0)
        with mock.patch.object(douyin, "download_file", gia), mock.patch.object(douyin, "embed_cover", lambda *a, **k: None):
            res = dict(items=[a], cookies=[], ua="x")
            douyin.download_items(cfg, res, self.log, self.prog, self.stop())
        d = Path(res["folders"][0])
        self.assertTrue((d / "desktop.ini").is_file())
        self.assertTrue(workspace.name_for(douyin.downloaded_file(self.tam / "Tiktok", a), "thumbnail").is_file())


if __name__ == "__main__":
    unittest.main()
