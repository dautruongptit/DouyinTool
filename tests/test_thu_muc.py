"""Thư mục theo kênh (tab 1, 1b) và thư mục riêng của mỗi video (tab Sub Douyin)."""
import unittest
from pathlib import Path
from unittest import mock

from chung import CoThuMucTam

from douyin_core import douyin, phieu, workspace

TEN = "20260728_7667417324178112155_【自制动画】聊斋志异系列之《种梨》 仙梨入口甜"
TAC_GIA = dict(nickname="古卷残灯", uid="7599951724154487857", unique_id="34744914116", sec_uid="MS4wLjAB_abc-1")


def video_gia(so=1, tac_gia=TAC_GIA):
    return dict(aweme_id=f"76674173241781121{so:02d}", create_time=1785200000, desc=f"video {so}", author=tac_gia,
                video=dict(play_addr=dict(url_list=["http://vi.du/v.mp4"])))


class MoiVideoMotThuMuc(CoThuMucTam):
    """Tab 1b: mỗi video tải về là một thư mục riêng (kèm phiếu thong_tin.txt), không xếp vào thư mục kênh."""

    def tai(self, items, hong=()):
        """Chạy download_items ở chế độ thư mục riêng, giả lập việc tải (video có ID trong `hong` thì tải hỏng)."""
        def gia(session, url, dest, stop, retries=3, log=None, **k):
            if any(h in str(dest) for h in hong):
                return False, "mất mạng"
            Path(dest).write_bytes(b"video")
            return True, None
        cfg = dict(out=str(self.tam / "Tiktok"), per_video=True, thumbs=False, info=False, sleep=0)
        res = dict(items=items, cookies=[], ua="thu")
        with mock.patch.object(douyin, "download_file", gia):
            douyin.download_items(cfg, res, self.log, self.prog, self.stop())
        return res

    def test_ten_thu_muc_va_dung_dang_thu_muc_chung(self):
        from datetime import datetime
        a = dict(video_gia(1), desc="【自制动画】聊斋志异系列之《水莽鬼》 #动画")
        ten = phieu.folder_name(a, douyin.channel_of(a), datetime(2026, 12, 12, 18, 42))
        self.assertEqual(ten, f"20261212_1842_古卷残灯_水莽鬼_{a['aweme_id'][-6:]}")
        self.assertTrue(workspace.PROJECT_DIR.fullmatch(ten))             # tab Sub Douyin làm việc ngay tại đó
        self.assertFalse(douyin.is_channel_folder(ten))                   # không bị nhầm là thư mục kênh

    def test_moi_video_mot_thu_muc_kem_phieu(self):
        a1, a2 = video_gia(1), video_gia(2, dict(TAC_GIA, nickname="杜哈哈", uid="70509525723", unique_id="duhaha777"))
        res = self.tai([a1, a2])
        thu_muc = sorted(Path(f) for f in res["folders"])
        self.assertEqual(len(thu_muc), 2)
        self.assertTrue(all(f.parent == self.tam / "Tiktok" for f in thu_muc))   # nằm thẳng, không có thư mục kênh
        self.assertFalse([d for d in (self.tam / "Tiktok").iterdir() if douyin.is_channel_folder(d.name)])
        for a, ten_kenh in ((a1, "古卷残灯"), (a2, "杜哈哈")):
            mp4 = douyin.downloaded_file(self.tam / "Tiktok", a)
            self.assertIn(ten_kenh, mp4.parent.name)
            self.assertTrue(workspace.in_project(mp4))
            self.assertEqual(workspace.places(mp4)["out_dir"], mp4.parent)    # tab 3 xuất ngay trong thư mục này
            phieu_txt = (mp4.parent / "thong_tin.txt").read_text(encoding="utf-8")
            self.assertIn(ten_kenh, phieu_txt)
            self.assertIn(f"https://www.douyin.com/video/{a['aweme_id']}", phieu_txt)
            self.assertIn("Tải lúc:", phieu_txt)
            self.assertIn("Tải video gốc", "\n".join(phieu.read_log(mp4.parent)))
            self.assertTrue(workspace.name_for(mp4, "tieuDe").is_file())     # tiêu đề đầy đủ cạnh video
            self.assertIn("_videoGoc_", mp4.name)                            # tên kiểu mới
        self.assertTrue(any("Lần tải này: 2 video" in m for m in self.nhat_ky))

    def test_tai_lai_khong_tao_thu_muc_moi(self):
        a = video_gia(1)
        dau = self.tai([a])["folders"]
        lan2 = self.tai([a])["folders"]
        self.assertEqual(dau, lan2)
        self.assertEqual(len([d for d in (self.tam / "Tiktok").iterdir() if d.is_dir()]), 1)
        self.assertTrue(any("đã tải từ trước, đang ở" in m for m in self.nhat_ky))

    def test_video_da_co_o_thu_muc_kenh_thi_giu_cho_cu(self):
        a = video_gia(1)
        cu = self.tam / "Tiktok" / TAC_GIA["nickname"] / f"20260728_{a['aweme_id']}_video 1.mp4"
        self.ghi(str(cu.relative_to(self.tam)), b"v")
        self.assertEqual(self.tai([a])["folders"], [str(cu.parent)])
        self.assertEqual(len(list((self.tam / "Tiktok").iterdir())), 1)

    def test_tai_hong_thi_bo_thu_muc_vua_tao(self):
        a1, a2 = video_gia(1), video_gia(2)
        res = self.tai([a1, a2], hong=(a2["aweme_id"],))
        self.assertEqual(len(res["folders"]), 1)
        self.assertEqual(len([d for d in (self.tam / "Tiktok").iterdir() if d.is_dir()]), 1)


class TaiDoDungLaiThuMuc(CoThuMucTam):
    def test_tai_do_thi_lan_sau_tai_tiep_vao_dung_thu_muc_cu(self):
        a = video_gia(1)
        cfg = dict(out=str(self.tam / "Tiktok"), per_video=True, thumbs=False, info=False, sleep=0)

        def do(session, url, dest, stop, retries=3, log=None, keep_part=False):
            Path(str(dest) + ".part").write_bytes(b"nua")                 # tải được một nửa rồi mất mạng
            return False, "mất mạng"

        def du(session, url, dest, stop, retries=3, log=None, keep_part=False):
            Path(dest).write_bytes(b"video")
            Path(str(dest) + ".part").unlink(missing_ok=True)
            return True, None
        with mock.patch.object(douyin, "download_file", do):
            res = dict(items=[a], cookies=[], ua="x")
            douyin.download_items(cfg, res, self.log, self.prog, self.stop())
        thu_muc = [d for d in (self.tam / "Tiktok").iterdir() if d.is_dir()]
        self.assertEqual(len(thu_muc), 1)                                  # giữ thư mục vì còn phần dở
        self.assertTrue(any("chưa tải xong" in m for m in self.nhat_ky))
        with mock.patch.object(douyin, "download_file", du), \
                mock.patch.object(douyin, "datetime", wraps=douyin.datetime) as dt:
            from datetime import datetime as that
            dt.now.return_value = that(2030, 1, 1, 9, 9)                   # giờ khác: vẫn không tạo thư mục mới
            dt.fromtimestamp.side_effect = that.fromtimestamp
            res = dict(items=[a], cookies=[], ua="x")
            douyin.download_items(cfg, res, self.log, self.prog, self.stop())
        self.assertEqual([d for d in (self.tam / "Tiktok").iterdir() if d.is_dir()], thu_muc)
        self.assertTrue(douyin.downloaded_file(self.tam / "Tiktok", a).parent == thu_muc[0])
        self.assertTrue(any("tải tiếp vào thư mục của lần tải trước" in m for m in self.nhat_ky))


class PhieuThongTin(CoThuMucTam):
    def test_chi_ghi_trong_thu_muc_rieng(self):
        rieng = self.tam / "20261212_1842_kenh_truyen_123456"
        self.ghi("20261212_1842_kenh_truyen_123456/a.srt")
        self.assertTrue(phieu.note(rieng / "a.srt", "Tạo sub"))
        self.assertTrue(phieu.note(rieng / "a.vi.srt", "Dịch sub"))       # file chưa có cũng được
        self.assertEqual([l.split("  ", 1)[1] for l in phieu.read_log(rieng)], ["Tạo sub", "Dịch sub"])
        self.ghi("kenh_7599951724154487857/b.srt")
        self.assertFalse(phieu.note(self.tam / "kenh_7599951724154487857" / "b.srt", "x"))
        self.assertFalse((self.tam / "kenh_7599951724154487857" / "thong_tin.txt").exists())

    def test_video_ghep_ghi_nguon_hai_chieu(self):
        g1 = self.tam / "20261212_1842_kenh_mot_111111" / "20260101_1_mot.mp4"
        g2 = self.tam / "kenh_7599951724154487857" / "20260102_2_hai.mp4"
        for g in (g1, g2):
            self.ghi(str(g.relative_to(self.tam)), b"v")
        ra = self.tam / "ghep" / "dai_01.mp4"
        self.ghi("ghep/dai_01.mp4", b"v")
        nguon = phieu.write_sources(ra, [g1, g2])
        noi_dung = nguon.read_text(encoding="utf-8")
        self.assertEqual(nguon.name, "dai_01.nguon.txt")
        self.assertIn(g1.name, noi_dung)
        self.assertIn(str(g2.parent), noi_dung)
        self.assertIn(f"Dùng trong video ghép: {ra}", "\n".join(phieu.read_log(g1.parent)))

    def test_tab2_lay_ca_video_goc_trong_thu_muc_rieng(self):
        from douyin_core.compile import source_videos
        self.ghi("nguon/20260101_1_thang.mp4")
        self.ghi("nguon/20261212_1842_kenh_mot_111111/20260102_2_goc.mp4")
        self.ghi("nguon/20261212_1842_kenh_mot_111111/20260102_2_goc_vi_thuyetminh.mp4")   # video đã xuất: bỏ
        self.ghi("nguon/thumbnails/x.mp4")                                                 # thư mục khác: bỏ
        self.assertEqual([f.name for f in source_videos(self.tam / "nguon")], ["20260101_1_thang.mp4", "20260102_2_goc.mp4"])

    def test_lich_tiktok_bo_qua_phieu(self):
        from douyin_core import tiktokplan
        d = "20261212_1842_kenh_mot_111111"
        self.ghi(f"{d}/20260102_7667417324178112101_goc_vi_thuyetminh.mp4", b"v")
        self.ghi(f"{d}/thong_tin.txt", "PHIẾU THÔNG TIN VIDEO")
        self.ghi(f"{d}/ghi_chu.txt", "Mô tả thật của video")
        video = self.tam / d / "20260102_7667417324178112101_goc_vi_thuyetminh.mp4"
        self.assertEqual(tiktokplan.source_text(video), "Mô tả thật của video")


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
        def gia(session, url, dest, stop, retries=3, log=None, **k):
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
        moi.rename(workspace.name_for(moi, "vi"))                    # chỉ còn video đã xuất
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
        ten = sorted(f.name for f in moi.parent.iterdir())
        self.assertEqual(moi.stem, "20260728_7667417324178112155_videoGoc_种梨")         # tên kiểu mới, đã rút ngắn
        g = "20260728_7667417324178112155"
        self.assertEqual(ten, sorted([f"{g}_videoGoc_种梨.mp4", f"{g}_sub_种梨.srt", f"{g}_tieuDe_种梨.txt",
                                      f"{g}_subViet_种梨.srt", f"{g}_the_goc_种梨.png", f"{g}_thumbnail_种梨.png",
                                      f"{g}_vi_种梨.mp4", "thong_tin.txt"]))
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
        self.assertTrue(list(moi.parent.glob("*_the_vi_*.png.bak*")))


if __name__ == "__main__":
    unittest.main()
