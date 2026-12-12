"""Ghép nhạc nền trước khi đăng TikTok (douyin_core/music.py) và cột "Nhạc nền" trong lịch."""
import subprocess
import unittest
from datetime import datetime

from chung import CO_FFMPEG, CoThuMucTam

from douyin_core import music, report, tiktokplan as tp, tiktokpost


def tao_video(path, giay=3, co_tieng=True):
    vao = ["-f", "lavfi", "-i", f"color=c=blue:s=160x120:d={giay}"]
    if co_tieng:
        vao += ["-f", "lavfi", "-i", f"sine=frequency=440:duration={giay}"]
    subprocess.run(["ffmpeg", "-y", "-v", "error", *vao, "-c:v", "libx264", "-pix_fmt", "yuv420p", "-c:a", "aac",
                    "-shortest", str(path)], check=True)


def tao_nhac(path, giay=1):
    subprocess.run(["ffmpeg", "-y", "-v", "error", "-f", "lavfi", "-i", f"sine=frequency=880:duration={giay}",
                    str(path)], check=True)


class ChonNhac(CoThuMucTam):
    def setUp(self):
        super().setUp()
        self.ghi("media/nhac_nen/a.mp3", b"1")
        self.ghi("media/nhac_nen/b.m4a", b"2")
        self.ghi("media/nhac_nen/ghi_chu.txt", b"x")
        self.resolve = lambda t: self.tam / "media" / t

    def test_cac_cach_ghi_o_nhac_nen(self):
        self.assertEqual(music.pick("", self.resolve, "nhac_nen", "k"), (None, ""))
        self.assertEqual(music.pick("Không", self.resolve, "nhac_nen", "k"), (None, ""))
        mot, loi = music.pick("ngẫu nhiên", self.resolve, "nhac_nen", "video1")
        self.assertEqual(loi, "")
        self.assertIn(mot.name, ("a.mp3", "b.m4a"))
        self.assertEqual(music.pick("ngẫu nhiên", self.resolve, "nhac_nen", "video1")[0], mot)   # cùng video, cùng bài
        self.assertEqual(music.pick("b.m4a", self.resolve, "nhac_nen", "k")[0].name, "b.m4a")      # tên bài trong nhac_nen
        self.assertEqual(music.pick("nhac_nen/a.mp3", self.resolve, "nhac_nen", "k")[0].name, "a.mp3")
        self.assertIn("Không thấy", music.pick("khong_co.mp3", self.resolve, "nhac_nen", "k")[1])
        self.assertIn("file nhạc", music.pick("nhac_nen/ghi_chu.txt", self.resolve, "nhac_nen", "k")[1])

    def test_thu_muc_trong_thi_bao_loi(self):
        (self.tam / "media" / "rong").mkdir()
        self.assertIn("chưa có bài", music.pick("ngẫu nhiên", self.resolve, "rong", "k")[1])

    def test_cot_nhac_nen_trong_lich(self):
        self.ghi("media/kenh/v1.mp4", b"1")
        self.ghi("media/kenh/v2.mp4", b"22")
        cot = tp.COLUMNS + ["Nhạc nền"]
        f = report.write_xlsx(self.tam / "lich.xlsx", [("Lịch đăng", [10] * len(cot), [
            cot, [1, "2026-12-09 20:00", "a", "", "kenh/v1.mp4", "", True, "", "", "", "ngẫu nhiên"],
            [2, "2026-12-09 21:00", "b", "", "kenh/v2.mp4", "", True, "", "", "", "khong_co.mp3"]])])
        dong = tp.read_plan(f, self.resolve, {}, datetime(2026, 12, 9, 18, 0, tzinfo=tp.TZ))
        self.assertEqual(dong[0]["status"], tp.WAIT)
        self.assertTrue(dong[0]["music"].endswith((".mp3", ".m4a")))
        self.assertEqual(dong[1]["status"], tp.ERROR)
        self.assertIn("nhạc nền", dong[1]["note"].lower())


class NhacTikTok(unittest.TestCase):
    """Cột "Nhạc TikTok": chọn bài trong danh sách âm thanh Yêu thích (tên như hiện trên TikTok Studio 08/12/2026)."""
    YEU_THICH = ["3 1 0 7 - 2 (feat. DuongG & Nau)", "My Love", "Ngày Em Cưới (Remix)", "3 1 0 7 (short 2)",
                 "Hẹn em ở lần yêu thứ 2 - sped up", "Rồi Ta Sẽ Ngắm Pháo Hoa Cùng Nhau", "Đã Lỡ Yêu Em Nhiều"]

    def chon(self, o, key="v"):
        i = tiktokpost.choose_sound(o, self.YEU_THICH, key)
        return None if i is None else self.YEU_THICH[i]

    def test_tim_theo_ten(self):
        self.assertEqual(tiktokpost.sound_norm("3 1 0 7 - 2 (feat. DuongG & Nau)"), "31072featduonggnau")
        self.assertEqual(self.chon("3107-2"), "3 1 0 7 - 2 (feat. DuongG & Nau)")
        self.assertEqual(self.chon("3107 short 2"), "3 1 0 7 (short 2)")
        self.assertEqual(self.chon("hen em o lan yeu thu 2"), "Hẹn em ở lần yêu thứ 2 - sped up")   # không dấu
        self.assertEqual(self.chon("da lo yeu em nhieu"), "Đã Lỡ Yêu Em Nhiều")                   # chữ Đ
        self.assertEqual(self.chon("my love"), "My Love")                                        # trùng hẳn trước
        self.assertEqual(self.chon("Pháo Hoa"), "Rồi Ta Sẽ Ngắm Pháo Hoa Cùng Nhau")              # chứa trong tên
        self.assertIsNone(self.chon("bai khong co"))
        self.assertIsNone(self.chon(""))
        self.assertIsNone(tiktokpost.choose_sound("ngẫu nhiên", [], "v"))

    def test_ngau_nhien_co_dinh_theo_video(self):
        bai = {self.chon("ngẫu nhiên", f"video{i}") for i in range(40)}
        self.assertGreater(len(bai), 3)                                       # bốc được nhiều bài khác nhau
        self.assertEqual(self.chon("Ngẫu nhiên", "video7"), self.chon("ngẫu nhiên", "video7"))   # cùng video, cùng bài
        nhieu = {self.chon("3107-2 | ngay em cuoi | khong co", f"v{i}") for i in range(30)}
        self.assertEqual(nhieu, {"3 1 0 7 - 2 (feat. DuongG & Nau)", "Ngày Em Cưới (Remix)"})

    def test_cot_nhac_tiktok_va_ghi_chu(self):
        self.assertEqual(tp.sound_note("", None), "")
        self.assertEqual(tp.sound_note("3107", "3 1 0 7 - 2"), " Nhạc TikTok: 3 1 0 7 - 2.")
        self.assertIn("Không gắn được nhạc TikTok '3107'", tp.sound_note("3107", None))


class LenhFfmpeg(unittest.TestCase):
    def test_lenh_ghep(self):
        cmd = music.build_cmd("v.mp4", "n.mp3", "o.mp4", 30.0, True, 30)
        do_thi = cmd[cmd.index("-filter_complex") + 1]
        self.assertIn("volume=0.30", do_thi)
        self.assertIn("amix=inputs=2:duration=first", do_thi)
        self.assertIn("afade=t=out:st=28.000:d=2.000", do_thi)
        self.assertIn("-stream_loop", cmd)
        self.assertEqual(cmd[cmd.index("-c:v") + 1], "copy")                                   # hình không nén lại
        khong_tieng = music.build_cmd("v.mp4", "n.mp3", "o.mp4", 30.0, False, 30)
        self.assertNotIn("amix", khong_tieng[khong_tieng.index("-filter_complex") + 1])


@unittest.skipUnless(CO_FFMPEG, "cần ffmpeg")
class GhepThat(CoThuMucTam):
    def test_ghep_nhac_ngan_hon_video(self):
        video, nhac = self.tam / "v.mp4", self.tam / "n.mp3"
        tao_video(video, 3)
        tao_nhac(nhac, 1)                                                                     # nhạc 1 giây: phải lặp
        ra = music.mix(video, nhac, self.tam / "tam" / "ra.mp4", 30, self.log)
        dai, co_tieng = music.probe(ra)
        self.assertAlmostEqual(dai, 3.0, delta=0.3)
        self.assertTrue(co_tieng)
        self.assertTrue(video.is_file())                                                      # video gốc còn nguyên

    def test_video_khong_tieng(self):
        video, nhac = self.tam / "v.mp4", self.tam / "n.mp3"
        tao_video(video, 2, co_tieng=False)
        tao_nhac(nhac, 3)
        dai, co_tieng = music.probe(music.mix(video, nhac, self.tam / "ra.mp4", 50, self.log))
        self.assertTrue(co_tieng)
        self.assertAlmostEqual(dai, 2.0, delta=0.3)

    def test_file_nhac_hong(self):
        video, nhac = self.tam / "v.mp4", self.tam / "hong.mp3"
        tao_video(video, 1)
        nhac.write_bytes(b"khong phai nhac")
        with self.assertRaises(RuntimeError):
            music.mix(video, nhac, self.tam / "ra.mp4", 30, self.log)


if __name__ == "__main__":
    unittest.main()
