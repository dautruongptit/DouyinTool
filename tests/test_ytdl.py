"""Tải video YouTube / TikTok: nhận link, đặt tên, ảnh bìa, bỏ qua video đã có, lỗi một video không chặn các video khác.
Bộ tải yt-dlp giả: không cài yt-dlp, không gọi mạng."""
import shutil
import threading
import unittest

from chung import CO_FFMPEG, CoThuMucTam, co_thu_vien

from douyin_core import cover, ytdl
from douyin_core.common import Stopped

YT = "https://www.youtube.com/watch?v=abcDEF12345"
TT = "https://www.tiktok.com/@nimo.kids/video/7123456789012345678"


class NhanLink(unittest.TestCase):
    def test_nhan_youtube_va_tiktok(self):
        chu = f"""xem {YT}&list=PL1&t=5s, và https://youtu.be/abcDEF12345?si=x
        {TT}?lang=en
        https://vm.tiktok.com/ZMabc123/ https://youtube.com/shorts/zzzzzzzzzzz)"""
        got = ytdl.parse_links(chu)
        self.assertEqual([(l["site"], l["id"]) for l in got["links"]],
                         [("youtube", "abcDEF12345"), ("tiktok", "7123456789012345678"), ("tiktok", ""),
                          ("youtube", "zzzzzzzzzzz")])
        self.assertEqual(got["links"][0]["url"], YT)                      # bỏ &list=, &t= và link trùng
        self.assertEqual(got["links"][1]["url"], TT)

    def test_link_kenh_va_trang_khac_bi_bo(self):
        got = ytdl.parse_links("https://www.youtube.com/@kenh https://www.youtube.com/playlist?list=PL1 "
                               "https://www.tiktok.com/@abc https://example.com/v")
        self.assertEqual(got["links"], [])
        self.assertEqual(len(got["ignored"]), 4)

    def test_ten_file(self):
        info = dict(id="abc", upload_date="20260102", title="Mèo con #fyp #viral: ăn cá/uống sữa")
        self.assertEqual(ytdl.video_name(info), "20260102_abc_Mèo con ăn cá uống sữa")
        self.assertEqual(ytdl.video_name(dict(id="a", upload_date="20260102", title="#chi #hashtag")), "20260102_a_video")
        self.assertTrue(ytdl.video_name(dict(id="a", upload_date="20260102", title="xin chao_vi")).endswith("vi goc"))
        self.assertEqual(ytdl.video_name(dict(id="a", timestamp=1767312000, title="x"))[:4], "2026")

    def test_loi_ro_rang(self):
        self.assertIn("riêng tư", ytdl.explain_error("ERROR: [youtube] x: Private video. Sign in"))
        self.assertIn("robot", ytdl.explain_error("ERROR: Sign in to confirm you’re not a bot"))
        self.assertIn("Cập nhật yt-dlp", ytdl.explain_error("ERROR: Unable to extract nsig"))


def bo_tai_gia(mau, thong_tin, loi=()):
    """Lớp thay YoutubeDL: ghi file video mẫu + ảnh bìa vào đúng chỗ mẫu tên chỉ định."""
    from PIL import Image

    class YDL:
        goi = []

        def __init__(self, params):
            self.params = dict(params, outtmpl={"default": "chua-dat"})

        def __enter__(self):
            return self

        def __exit__(self, *a):
            return False

        def extract_info(self, url, download=False, process=True):
            if url in loi:
                raise RuntimeError("ERROR: [youtube] x: Video unavailable")
            return dict(thong_tin[url])

        def process_ie_result(self, info, download=True):
            YDL.goi.append(info["id"])
            mau_ten = self.params["outtmpl"]

            def dich(kind, ext):
                return mau_ten[kind].replace("%%", "%").replace("%(ext)s", ext)
            shutil.copy(mau, dich("default", "mp4"))
            Image.new("RGB", (64, 36), "red").save(dich("thumbnail", "jpg"))
            for hook in self.params["progress_hooks"]:
                hook(dict(status="downloading", downloaded_bytes=5, total_bytes=10))
            return info
    return YDL


@unittest.skipUnless(CO_FFMPEG and co_thu_vien("PIL"), "cần ffmpeg, Pillow")
class TaiVideo(CoThuMucTam):
    def setUp(self):
        super().setUp()
        self.mau = self.video("mau.mp4", giay=2)
        self.info = {
            YT: dict(id="abcDEF12345", upload_date="20260105", title="Bài hát cho bé #kids", description="Mô tả dài",
                     channel="Nimo Kids", webpage_url=YT),
            TT: dict(id="7123456789012345678", timestamp=1767657600, title="Múa 100% vui", uploader="nimo.kids"),
        }
        self.out = self.tam / "tai"

    def chay(self, text, ydl=None, **cfg):
        ydl = ydl or bo_tai_gia(self.mau, self.info)
        cfg = dict(text=text, out=str(self.out), quality="Tốt nhất", **cfg)
        return ytdl.run_download(cfg, self.log, self.prog, threading.Event(), ydl_class=ydl), ydl

    def test_tai_ve_kem_anh_bia_va_ghi_chu(self):
        kq, _ = self.chay(YT)
        (video,) = kq["files"]
        self.assertEqual((video.parent, video.name), (self.out, "20260105_abcDEF12345_Bài hát cho bé.mp4"))
        self.assertTrue((self.out / "thumbnails" / "20260105_abcDEF12345_Bài hát cho bé.png").is_file())
        self.assertFalse(list((self.out / "thumbnails").glob("*.jpg")))
        self.assertIsNotNone(cover.cover_stream(video))                    # ảnh bìa đã gắn vào file
        self.assertEqual(video.with_suffix(".txt").read_text(encoding="utf-8"),
                         f"Bài hát cho bé #kids\n\nMô tả dài\n\n{YT}\n")
        self.assertIn("Đã tải 1 video", kq["summary"])

    def test_ten_co_dau_phan_tram_khong_hong_mau_ten(self):
        kq, _ = self.chay(TT)
        self.assertTrue(kq["files"][0].name.endswith("_7123456789012345678_Múa 100% vui.mp4"), kq["files"])

    def test_da_co_thi_bo_qua_khong_tai_lai(self):
        self.chay(f"{YT}\n{TT}")
        kq, ydl = self.chay(f"{YT}\n{TT}", by_channel=True)               # đã có ở thư mục gốc: không tải lại
        self.assertEqual((len(kq["files"]), ydl.goi), (2, []))
        self.assertIn("2 video đã có", kq["summary"])

    def test_moi_kenh_mot_thu_muc(self):
        kq, _ = self.chay(f"{YT}\n{TT}", by_channel=True)
        self.assertEqual(sorted(f.parent.name for f in kq["files"]), ["Nimo Kids", "nimo.kids"])

    def test_loi_mot_video_khong_chan_video_khac(self):
        kq, _ = self.chay(f"{YT}\n{TT}", ydl=bo_tai_gia(self.mau, self.info, loi=(YT,)))
        self.assertEqual((len(kq["files"]), kq["failed"]), (1, [YT]))
        self.assertTrue(any("LỖI" in m and "riêng tư" in m for m in self.nhat_ky), self.nhat_ky)

    def test_bam_dung_thi_dung(self):
        dung = threading.Event()
        dung.set()
        with self.assertRaises(Stopped):
            ytdl.run_download(dict(text=YT, out=str(self.out)), self.log, self.prog, dung,
                              ydl_class=bo_tai_gia(self.mau, self.info))

    def test_khong_co_link_thi_bao(self):
        with self.assertRaises(RuntimeError):
            self.chay("https://www.youtube.com/@kenh")


if __name__ == "__main__":
    unittest.main()
