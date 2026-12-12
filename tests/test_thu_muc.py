"""Thư mục theo kênh (tab 1, 1b) và thư mục riêng của mỗi video (tab Sub Douyin)."""
import unittest
from pathlib import Path
from unittest import mock

from chung import CoThuMucTam

from douyin_core import douyin, workspace

TEN = "20260728_7667417324178112155_【自制动画】聊斋志异系列之《种梨》 仙梨入口甜"
TAC_GIA = dict(nickname="古卷残灯", uid="7599951724154487857", unique_id="34744914116", sec_uid="MS4wLjAB_abc-1")


def video_gia(so=1, tac_gia=TAC_GIA):
    return dict(aweme_id=f"76674173241781121{so:02d}", create_time=1785200000, desc=f"video {so}", author=tac_gia,
                video=dict(play_addr=dict(url_list=["http://vi.du/v.mp4"])))


class ThuMucTheoGioTai(unittest.TestCase):
    def test_ten_nam_thang_ngay_gio_phut(self):
        from datetime import datetime
        self.assertEqual(douyin.batch_folder("D:/tai", datetime(2026, 12, 12, 18, 42)), Path("D:/tai/20261212_1842"))
        self.assertEqual(douyin.batch_folder("D:/tai", datetime(2026, 1, 5, 7, 3)).name, "20260105_0703")   # giờ 24h


class ChuyenVideoCuSangGioMoi(CoThuMucTam):
    KENH = "古卷残灯_7599951724154487857_34744914116"

    def test_file_nam_thang_va_thu_muc_rieng(self):
        a1, a2, a3 = video_gia(1), video_gia(2), video_gia(3)
        s1, s2 = f"20260728_{a1['aweme_id']}_mot", f"20260729_{a2['aweme_id']}_hai"
        k = f"tai/20261212_1842/{self.KENH}"
        self.ghi(f"{k}/{s1}.mp4", b"v1")                                    # tải xong, file nằm thẳng
        self.ghi(f"{k}/{s1}.txt", b"t")
        self.ghi(f"{k}/thumbnails/{s1}.png", b"p")
        self.ghi(f"{k}/20260729_hai_xx/{s2}.mp4", b"v2")                    # đã gom vào thư mục riêng (tab Sub)
        self.ghi(f"{k}/20260729_hai_xx/{s2}.vi.srt", b"sub")
        self.ghi(f"tai/20261212_1842/{self.KENH}/20260730_{video_gia(9)['aweme_id']}_khac.mp4", b"x")   # không tải lại
        moi = self.tam / "tai" / "20261212_1930"
        log = []
        self.assertEqual(douyin.adopt_old(self.tam / "tai", moi, [a1, a2, a3], log.append), 2)
        k2 = moi / self.KENH
        self.assertEqual((k2 / f"{s1}.mp4").read_bytes(), b"v1")
        self.assertTrue((k2 / f"{s1}.txt").is_file() and (k2 / "thumbnails" / f"{s1}.png").is_file())
        self.assertEqual((k2 / "20260729_hai_xx" / f"{s2}.vi.srt").read_bytes(), b"sub")
        cu = self.tam / "tai" / "20261212_1842" / self.KENH
        self.assertFalse((cu / f"{s1}.mp4").exists() or (cu / "thumbnails").exists() or (cu / "20260729_hai_xx").exists())
        self.assertTrue(any(cu.glob("*_khac.mp4")))                          # video khác ở lại thư mục cũ
        self.assertTrue(douyin.is_downloaded(moi, a1) and douyin.is_downloaded(moi, a2))   # tải sẽ bỏ qua
        self.assertFalse(douyin.is_downloaded(moi, a3))
        self.assertTrue(all("không tải lại" in x for x in log))

    def test_thu_muc_gio_cu_trong_thi_xoa(self):
        a1 = video_gia(1)
        self.ghi(f"tai/20261212_1842/{self.KENH}/20260728_{a1['aweme_id']}_mot.mp4", b"v1")
        douyin.adopt_old(self.tam / "tai", self.tam / "tai" / "20261212_1930", [a1], lambda m: None)
        self.assertFalse((self.tam / "tai" / "20261212_1842").exists())


class TenThuMucKenh(unittest.TestCase):
    def test_ten_gom_ten_id_username(self):
        self.assertEqual(douyin.channel_of(video_gia())["folder"], "古卷残灯_7599951724154487857_34744914116")

    def test_ky_tu_cam_bi_bo(self):
        ch = douyin.channel_of(dict(author=dict(nickname="A / B: *?", uid="1234567890", sec_uid="x\"><script>")))
        self.assertEqual(ch["folder"], "A B_1234567890")
        self.assertEqual(ch["url"], "")

    def test_khong_co_id_thi_khong_tao_thu_muc(self):
        self.assertEqual(douyin.channel_of(dict(author=dict(nickname="A", sec_uid="b")))["folder"], "")
        self.assertIsNone(douyin.channel_of({}))

    def test_trang_ca_nhan_cho_username(self):
        url = "https://www.douyin.com/user/MS4wLjAB_abc-1"
        bai = dict(author=dict(TAC_GIA, unique_id=None))
        ch = douyin.list_channel(dict(TAC_GIA), [bai], url)
        self.assertEqual(ch["username"], "34744914116")

    def test_nhan_link(self):
        ids, shorts = douyin.parse_video_links("https://www.douyin.com/video/7667417324178112155 https://v.douyin.com/abC/")
        self.assertEqual((ids, shorts), (["7667417324178112155"], ["https://v.douyin.com/abC/"]))


class TaiTheoKenh(CoThuMucTam):
    def tai(self, items, by=True, thumbs=False):
        def gia(session, url, dest, stop, retries=3, log=None):
            Path(dest).write_bytes(b"gia")
            return True, None
        res = dict(items=items, cookies=[], ua="x")
        with mock.patch.object(douyin, "download_file", gia):
            douyin.download_items(dict(out=str(self.tam), thumbs=thumbs, info=False, sleep=0, by_channel=by), res,
                                  self.log, self.prog, self.stop())
        return res

    def test_vao_thu_muc_kenh_va_khong_tai_lai(self):
        res = self.tai([video_gia(1)])
        self.assertEqual(Path(res["folders"][0]).name, "古卷残灯_7599951724154487857_34744914116")
        self.tai([video_gia(1)])
        self.assertEqual(len(list(self.tam.rglob("*.mp4"))), 1)

    def test_kenh_doi_ten_van_dung_thu_muc_cu(self):
        dau = self.tai([video_gia(1)])["folders"][0]
        sau = self.tai([video_gia(2, dict(TAC_GIA, nickname="Ten moi"))])["folders"][0]
        self.assertEqual(dau, sau)

    def test_tat_chia_thu_muc(self):
        self.assertEqual(self.tai([video_gia(1)], by=False)["folders"], [str(self.tam)])

    def test_video_da_gom_van_la_da_tai(self):
        res = self.tai([video_gia(1)])
        mp4 = next(self.tam.rglob("*.mp4"))
        moi, _ = workspace.organize(mp4, self.log)
        self.assertTrue(douyin.is_downloaded(self.tam, res["items"][0]))
        moi.rename(moi.with_name(moi.stem + "_vi.mp4"))             # chỉ còn video đã xuất
        self.assertFalse(douyin.is_downloaded(self.tam, res["items"][0]))

    def test_thu_muc_sau_thi_rut_tieu_de(self):
        self.assertEqual(douyin.title_room("C:/" + "d" * 220, windows=True), 8)
        self.assertEqual(douyin.title_room("C:/" + "d" * 220, windows=False), 60)


class ThuMucVideo(CoThuMucTam):
    def test_ten_thu_muc(self):
        self.assertEqual(workspace.folder_name(Path(TEN + ".mp4")), "20260728_种梨_112155")
        self.assertEqual(workspace.story_title("改编自《聊斋志异》之《画皮》"), "画皮")

    def chuan_bi(self):
        v = self.ghi(TEN + ".mp4", b"video")
        self.srt(f"subtitles/{TEN}.srt", ["你好"])
        self.srt(f"subtitles/{TEN}.vi.srt", ["Chào"])
        self.ghi("subtitles/khac.vi.srt")
        self.ghi(f"the_chu/{TEN}.png")
        self.ghi(f"sub_viet/{TEN}_vi.mp4")
        self.ghi(f"thumbnails/{TEN}.png")
        return v

    def test_gom_du_file_khong_thu_muc_con(self):
        moi, _ = workspace.organize(self.chuan_bi(), self.log)
        duoi = sorted(f.name[len(moi.stem):] for f in moi.parent.iterdir())
        self.assertEqual(moi.stem, "20260728_7667417324178112155_种梨")                  # tên file kiểu cũ được rút ngắn
        self.assertEqual(duoi, [".mp4", ".srt", ".txt", ".vi.srt", "_the_goc.png", "_thumbnail.png", "_vi.mp4"])
        self.assertTrue((self.tam / "subtitles" / "khac.vi.srt").is_file())
        self.assertFalse((self.tam / "the_chu").exists())
        self.assertEqual(workspace.organize(moi, self.log), (moi, {}))

    def test_video_dang_mo_thi_khong_dung_gi(self):
        v = self.chuan_bi()
        with mock.patch.object(Path, "rename", side_effect=PermissionError(13, "dang mo")):
            with self.assertRaises(RuntimeError):
                workspace.organize(v, self.log)
        self.assertTrue(v.is_file())
        self.assertFalse((self.tam / "20260728_种梨_112155").exists())

    def test_anh_dich_duoc_chep_va_giu_ban_cu(self):
        moi, _ = workspace.organize(self.chuan_bi(), self.log)
        anh = self.ghi("a.png", b"1")
        workspace.keep_card_image(moi, anh)
        anh.write_bytes(b"2")
        dich = workspace.keep_card_image(moi, anh)
        self.assertEqual(workspace.card_image(moi), dich)
        self.assertTrue(list(moi.parent.glob("*_the_vi.png.bak*")))


if __name__ == "__main__":
    unittest.main()
