"""Đọc / kiểm / dịch phụ đề."""
import unittest
from pathlib import Path
from unittest import mock

from chung import CO_FFMPEG, CoThuMucTam

from douyin_core import compile as ncompile
from douyin_core import translate, voiceover


class CauKhongPhaiChu(CoThuMucTam):
    def test_nhan_biet(self):
        for t in ("♪", "<i>♪ ♪</i>", r"{\an8}…", "", "?!"):
            self.assertFalse(ncompile.has_text(t), t)
        for t in ("Ha ha", "12", r"{\an8}Xin chào", "你好"):
            self.assertTrue(ncompile.has_text(t), t)

    def test_bao_chi_tiet(self):
        f = self.srt("a.vi.srt", ["Chào", "♪", "♪", "Tạm biệt", ""])
        bad, total = ncompile.textless_cues(f)
        self.assertEqual(([n for n, *_ in bad], total), ([2, 3, 5], 5))
        bao = ncompile.textless_report(bad, total)
        self.assertIn("câu 2–3, 5", bao)
        self.assertIn("(bỏ trống)", bao)
        self.assertIsNone(ncompile.textless_report([], 3))

    def test_khong_chen_khong_doc(self):
        self.srt("v.vi.srt", ["Chào", "♪"])
        cues, found = ncompile.merge_srts([(Path("v.mp4"), 10.0, None)], self.tam)
        self.assertEqual([t for _, _, t in cues], ["Chào"])
        self.assertEqual(voiceover.speakable("<i>♪</i>"), "")
        self.assertEqual(voiceover.speakable("你好吗"), "")

    def test_doc_bo_dau_trang_tri(self):
        self.assertEqual(voiceover.speakable("thật~ thật~ thật~ là tốt"), "thật thật thật là tốt")
        self.assertEqual(voiceover.speakable("Anh hỏi đi～ ♪"), "Anh hỏi đi")
        self.assertEqual(voiceover.speakable("Nhớ nhé~♡\nnha"), "Nhớ nhé nha")
        self.assertEqual(voiceover.speakable("~~~"), "")

    def test_chu_tren_video_bo_dau_trang_tri(self):
        self.srt("v.vi.srt", ["thật~ thật~ thật~ là tốt", "Anh hỏi đi～\nnha ♪", "~~~", "Chào"])
        cues, _ = ncompile.merge_srts([(Path("v.mp4"), 10.0, None)], self.tam)
        self.assertEqual([t for _, _, t in cues], ["thật thật thật là tốt", "Anh hỏi đi\nnha", "Chào"])
        self.assertIn("~", (self.tam / "v.vi.srt").read_text(encoding="utf-8"))   # file sub giữ nguyên

    def test_lech_so_cau(self):
        a = ncompile.read_srt(self.srt("a.srt", ["一", "二"]))
        b = ncompile.read_srt(self.srt("b.srt", ["một"]))
        self.assertIsNone(ncompile.srt_mismatch(a, a))
        self.assertIn("Số câu lệch", ncompile.srt_mismatch(a, b))


class Dich(CoThuMucTam):
    def test_gop_lo(self):
        lo = list(translate.google_batches(["a"] * 65, max_lines=30))
        self.assertEqual([len(x) for x in lo], [30, 30, 5])

    def test_ghi_file_va_giu_ban_cu(self):
        zh = self.srt("a.srt", ["你好", "再见"])
        vi = self.ghi("a.vi.srt", "cu")
        with mock.patch.object(translate, "google_translate", lambda texts, *a, **k: ["Chào", "Tạm biệt"]):
            translate.run_translate(dict(src=str(zh), dst=str(vi), method="google"), self.log, self.prog, self.stop())
        self.assertEqual([t for _, _, t in ncompile.read_srt(vi)], ["Chào", "Tạm biệt"])
        self.assertEqual((self.tam / "a.vi.srt.bak").read_text(encoding="utf-8"), "cu")
        self.assertFalse((self.tam / "thong_tin.txt").exists())          # không phải thư mục riêng: không ghi phiếu

    def test_dich_trong_thu_muc_rieng_ghi_vao_phieu(self):
        from douyin_core import phieu
        zh = self.srt("20261212_1842_kenh_truyen_123456/a.srt", ["你好", "再见"])
        vi = zh.with_name("a.vi.srt")
        with mock.patch.object(translate, "google_translate", lambda texts, *a, **k: ["Chào", "Tạm biệt"]):
            translate.run_translate(dict(src=str(zh), dst=str(vi), method="google"), self.log, self.prog, self.stop())
        self.assertIn("Dịch sub sang tiếng Việt (Google, 2 câu): a.vi.srt", "\n".join(phieu.read_log(zh.parent)))

    def test_bao_khi_chep_de_ban_da_sua(self):
        import os
        dang_dung = self.ghi("a.vi.srt", "da sua")
        goc = self.ghi("goc.vi.srt", "con dau ~")
        os.utime(goc, (1000, 1000))
        os.utime(dang_dung, (5000, 5000))                                    # bản đang dùng sửa sau
        self.assertEqual(translate.newer_edit(dang_dung, goc.read_bytes(), 1000), (5000, 1000))
        self.assertIsNone(translate.newer_edit(dang_dung, b"da sua", 1000))   # cùng nội dung: không hỏi
        self.assertIsNone(translate.newer_edit(dang_dung, goc.read_bytes(), 9000))   # file chọn mới hơn: không hỏi
        self.assertIsNone(translate.newer_edit(self.tam / "chua_co.vi.srt", b"x", 1000))


if __name__ == "__main__":
    unittest.main()


class NenSauChuViet(unittest.TestCase):
    """Nền đen bo góc sau chữ Việt: ôm sát chữ, chỉ cần che đúng dòng chữ Trung (không tính phần nới lúc dò)."""
    FONT = r"C:\Windows\Fonts\arialbd.ttf"

    def nen(self, cao, dong="Ôi 7 giờ 18"):
        cover = dict(top=83.0, height=cao, width=100, style="none", fit=True, pad=0.5)
        lay = ncompile.plan_layout(1280, 720, cover, dict(size=5.0, bg=1.0), [(0, 5, dong)], self.FONT)
        return lay["plates"][0][2:], lay["fs"]

    @unittest.skipUnless(Path(FONT).is_file(), "cần font Arial Bold")
    def test_nen_khong_du_tren_duoi(self):
        (x, y, w, h), fs = self.nen(9.0)
        self.assertEqual(h, 48)                                    # trước đây 64: dư 1,2% chiều cao mỗi đầu
        self.assertLessEqual(y, 720 * (0.83 + ncompile.REGION_PAD))           # vẫn che kín chữ Trung thật
        self.assertGreaterEqual(y + h, 720 * (0.92 - ncompile.REGION_PAD))
        (_, _, _, h2), _ = self.nen(3.0)                           # vùng chữ Trung nhỏ: nền theo cỡ chữ
        self.assertEqual(h2, int(round(fs * (1 + ncompile.PLATE_PAD) / 2)) * 2)

    @unittest.skipUnless(Path(FONT).is_file(), "cần font Arial Bold")
    def test_tu_chon_co_chu_vua_chu_trung(self):
        for cao in (6.0, 8.8, 12.0):
            size = ncompile.fit_size(cao)
            cover = dict(top=63.0, height=cao, width=100, style="none", fit=True, pad=0.5)
            lay = ncompile.plan_layout(1080, 1920, cover, dict(size=size, bg=1.0), [(0, 5, "Ôi 7 giờ 18")], self.FONT)
            h = lay["plates"][0][5]
            dong_trung = 1920 * (cao / 100 - 2 * ncompile.REGION_PAD)
            self.assertGreaterEqual(h, dong_trung - 1)                 # vẫn che kín dòng chữ Trung
            self.assertLessEqual(h, dong_trung + 4)                    # mà không dư (chỉ lệch do làm tròn)
        self.assertEqual(ncompile.fit_size(1.0), ncompile.SIZE_MIN)    # chặn hai đầu
        self.assertEqual(ncompile.fit_size(40.0), ncompile.SIZE_MAX)


class CauHinhTuChonCo(unittest.TestCase):
    def test_vsub_cfg_tu_chon_co_chu(self):
        from douyin_core import pipeline
        with mock.patch.object(pipeline, "video_size", lambda v: (1080, 1920)):
            tay = pipeline.vsub_cfg("v.mp4", "o.mp4", ".", 63.0, 8.8, 7.0)
            tu = pipeline.vsub_cfg("v.mp4", "o.mp4", ".", 63.0, 8.8, 7.0, auto_size=True)
        self.assertEqual(tay["vsub"]["size"], 7.0)
        self.assertEqual(tu["vsub"]["size"], ncompile.fit_size(8.8))

    def test_kieu_vang_vien_den_lam_mo(self):
        from douyin_core import pipeline
        with mock.patch.object(pipeline, "video_size", lambda v: (1080, 1920)):
            c = pipeline.vsub_cfg("v.mp4", "o.mp4", ".", 63.0, 8.8, 7.0, bg=100, blur=False, auto_size=True,
                                  style="vang", zh_width=65.2)
        self.assertEqual(c["vsub"]["bg"], 0)                              # không nền đen
        self.assertEqual(c["cover"]["style"], "blur")                     # luôn làm mờ chữ Trung
        self.assertEqual(c["cover"]["min_width"], 65.2)                   # dải mờ rộng bằng dòng chữ Trung
        self.assertEqual(c["vsub"]["color"], pipeline.YELLOW)
        self.assertEqual(c["vsub"]["size"], ncompile.fit_size(8.8, 1.2))  # font hẹp: chữ to hơn chút
        lay = dict(fs=60, wrapped=[(0, 1, ["Chào"])], cx=540, cy=1300, text_color=pipeline.YELLOW, outline=pipeline.YELLOW_OUTLINE)
        ass = ncompile.make_ass(1080, 1920, lay, "Oswald")
        self.assertIn(f"Style: Vi,Oswald,60,{pipeline.YELLOW},", ass)
        self.assertIn(",1,2,1,5,", ass)                                   # viền mỏng: 60 * 0.04 ≈ 2 px
        trang = ncompile.make_ass(1080, 1920, dict(lay, text_color=None, outline=None), "Arial")
        self.assertIn("Style: Vi,Arial,60,&H00FFFFFF,", trang)            # kiểu cũ giữ nguyên


class DoDongChuTrungThat(unittest.TestCase):
    """Cỡ chữ Việt theo chiều cao THẬT 1 dòng chữ Trung (trung vị ô chữ), không theo vùng gộp đã nới."""
    FONT = r"C:\Windows\Fonts\tahoma.ttf"

    def test_main_row_tra_dong_that(self):
        # 3 khung, ô chữ cao 0.04 nhưng xê dịch lên xuống -> vùng gộp cao hơn hẳn 1 dòng
        boxes = [(1, 0.30, 0.64, 0.640, 0.680), (2, 0.31, 0.62, 0.655, 0.695), (3, 0.30, 0.63, 0.648, 0.688)]
        r = ncompile._main_row(boxes, 3, 2)
        self.assertEqual(r["line"], 4.0)                                  # 1 dòng: 4%
        self.assertGreater(r["height"], 7.0)                              # vùng gộp + nới: gần gấp đôi
        self.assertAlmostEqual(r["mid"], 66.8, places=1)
        self.assertAlmostEqual(r["cx"], 46.5, places=1)                   # dòng chữ lệch trái khỏi giữa

    @unittest.skipUnless(Path(FONT).is_file(), "cần font Tahoma")
    def test_co_chu_theo_dong_that_va_theo_font(self):
        size = ncompile.line_fit_size(4.04, self.FONT)
        self.assertLess(size, ncompile.fit_size(8.8))                     # nhỏ hơn hẳn cách ước theo vùng gộp
        cap = size / 100 * ncompile.cap_ratio(self.FONT)                  # chữ hoa Việt cao ~62% dòng chữ Trung
        self.assertAlmostEqual(cap / 0.0404, ncompile.CAP_TO_LINE, delta=0.03)
        hep = r"C:\Windows\Fonts\Oswald-Bold.ttf"
        if Path(hep).is_file():                                           # font hẹp, chữ hoa thấp: cỡ lớn hơn mới cao bằng
            self.assertGreater(ncompile.line_fit_size(4.04, hep), size)

    def test_uoc_be_ngang_chu_trung(self):
        self.assertAlmostEqual(ncompile.zh_line_width("如果我们以后分手了怎么办", 91), 952, delta=60)   # đo trên video thật
        self.assertAlmostEqual(ncompile.zh_line_width("哎呀 7点18", 81), 377, delta=30)

    @unittest.skipUnless(Path(FONT).is_file(), "cần font Tahoma")
    def test_nen_phu_ca_cau_chu_trung_lech(self):
        cover = dict(top=63.1, height=8.8, width=100, style="none", fit=True, pad=0.5, line=4.04, mid=67.5, cx=46.8)
        vsub = dict(size=4.2, bg=1.0, zh=[(0, 5, "哎呀 7点18 继续睡吧好不好")])
        lay = ncompile.plan_layout(1080, 1920, cover, vsub, [(0, 5, "Ừ")], self.FONT)
        x, y, w, h = lay["plates"][0][2:]
        zh_w = ncompile.zh_line_width("哎呀 7点18 继续睡吧好不好", 1920 * 0.0404)
        left = 1080 * 0.468 - zh_w / 2                                    # mép trái câu chữ Trung (lệch trái)
        self.assertLessEqual(x, left)                                     # câu Việt rất ngắn mà nền vẫn phủ hết
        self.assertGreaterEqual(x + w, left + zh_w)
        self.assertLessEqual(abs((y + h / 2) - 1920 * 0.675), 2)          # nền giữa đúng dòng chữ Trung

    @unittest.skipUnless(Path(FONT).is_file(), "cần font Tahoma")
    def test_dai_mo_cao_vua_dong_chu_trung(self):
        cover = dict(top=63.1, height=8.8, width=100, style="blur", fit=True, pad=0.5, line=4.04, mid=67.5, cx=50)
        lay = ncompile.plan_layout(1080, 1920, cover, dict(size=6.0, bg=0, zh=[(0, 5, "哎呀7点18")]),
                                   [(0, 5, "Ôi 7 giờ 18 rồi đó, dậy thôi nào các bạn ơi")], self.FONT)
        line = 1920 * 0.0404
        self.assertTrue(lay["boxes"])
        for _, _, _, y, _, h in lay["boxes"]:                             # câu dài đã tách: mọi khung đều vậy
            self.assertLessEqual(abs(h - line * ncompile.BLUR_LINE), 2)   # cao theo dòng chữ Trung, không theo chữ Việt
            self.assertLessEqual(abs((y + h / 2) - 1920 * 0.675), 2)      # giữa đúng dòng
        self.assertEqual(lay["feather"], round(line * ncompile.FEATHER_LINE))   # mép mềm mỏng


class DoChuTrungTungCau(CoThuMucTam):
    """Dải mờ / nền theo ô chữ Trung THẬT của từng câu (đọc chữ trên hình), không theo câu Việt."""
    FONT = r"C:\Windows\Fonts\tahoma.ttf"

    @unittest.skipUnless(Path(FONT).is_file(), "cần font Tahoma")
    def test_dai_mo_theo_o_chu_trung_tung_cau(self):
        cover = dict(top=85, height=12, width=100, style="blur", fit=True, pad=0.5, line=8.4, mid=94, cx=50)
        cau = [(0, 2, "Nếu sau này chúng ta chia tay thì phải làm sao nhỉ?"), (3, 4, "Em...")]
        o = [(0.40, 0.55, 0.90, 0.97), None]                             # câu 1 đo được ô chữ Trung ngắn, lệch phải
        lay = ncompile.plan_layout(1920, 1080, cover, dict(size=8, bg=0, zh_boxes=o, zh_width=60), cau, self.FONT)
        (_, _, x, y, w, h), (_, _, x2, _, w2, _) = lay["boxes"]
        self.assertLess(w, 1920 * 0.25)                                   # KHÔNG dài theo câu Việt (gần hết khung)
        self.assertLessEqual(x, 1920 * 0.40)                              # phủ hết ô chữ Trung đo được
        self.assertGreaterEqual(x + w, 1920 * 0.55)
        self.assertLessEqual(y, 1080 * 0.90 + 1)
        self.assertGreaterEqual(y + h, 1080 * 0.97 - 1)
        self.assertLess(h, 1080 * 0.07 * 1.1 + 2)                         # không cao quá ô chữ Trung
        cover["min_width"] = 60                                           # câu không đo được: theo dòng chữ Trung dài nhất
        lay = ncompile.plan_layout(1920, 1080, cover, dict(size=8, bg=0, zh_boxes=o), cau, self.FONT)
        self.assertEqual(lay["boxes"][1][4], int(round(1920 * 0.6 / 2)) * 2)

    @unittest.skipUnless(Path(FONT).is_file(), "cần font Tahoma")
    def test_nen_den_phu_o_chu_trung_lech_va_cao(self):
        cover = dict(top=63, height=9, width=100, style="none", fit=True, pad=0.5, line=4.0, mid=67.5, cx=50)
        o = [(0.20, 0.45, 0.640, 0.700)]                                  # chữ Trung lệch trái, thấp hơn tâm dòng
        lay = ncompile.plan_layout(1080, 1920, cover, dict(size=4.2, bg=1.0, zh_boxes=o), [(0, 2, "Ừ")], self.FONT)
        x, y, w, h = lay["plates"][0][2:]
        self.assertLessEqual(x, 1080 * 0.20)
        self.assertGreaterEqual(x + w, 1080 * 0.45)
        self.assertLessEqual(y, 1920 * 0.640)
        self.assertGreaterEqual(y + h, 1920 * 0.700)

    @unittest.skipUnless(CO_FFMPEG, "cần ffmpeg")
    def test_do_o_chu_tung_cau_dai_mong_va_toa_do(self):
        import subprocess
        video = self.tam / "v.mp4"
        subprocess.run(["ffmpeg", "-y", "-v", "error", "-f", "lavfi", "-i", "color=c=gray:s=640x360:d=4:r=25",
                        "-pix_fmt", "yuv420p", str(video)], check=True)
        thay = []

        def doc(path):                                                    # máy đọc chữ giả: 1 ô chữ Hán giữa dải
            from PIL import Image
            with Image.open(path) as im:
                W, H = im.size
            thay.append((W, H))
            return [([(100, H / 2 - 8), (300, H / 2 - 8), (300, H / 2 + 8), (100, H / 2 + 8)], "你好", 0.9),
                    ([(400, 1), (500, 1), (500, 9), (400, 9)], "abc", 0.9)]   # không phải chữ Hán: bỏ
        cover = dict(top=80, height=10)
        out = ncompile.measure_zh_boxes(video, [(0, 1, "a"), (2, 3, "b"), (3.2, 3.8, "c")], cover, ocr=doc, only={0, 2})
        self.assertIsNone(out[1])                                         # câu không cần đo
        x0, x1, y0, y1 = out[0]
        self.assertAlmostEqual(x0, 100 / 640, places=3)
        self.assertAlmostEqual(x1, 300 / 640, places=3)
        self.assertAlmostEqual((y0 + y1) / 2, 0.85, delta=0.01)          # giữa dải đọc (đã trừ phần đệm đen)
        self.assertTrue(all(W / H <= 5.1 for W, H in thay))               # dải mỏng được đệm cho RapidOCR tìm ô chữ
        self.assertEqual(len(thay), 4)                                    # 2 câu x 2 lúc, một lượt ffmpeg


class SubLuonTrongKhung(unittest.TestCase):
    """Chữ Trung sát đáy khung + câu Việt có xuống dòng sẵn / quá dài: chữ và nền không được lọt ra ngoài khung."""
    FONT = r"C:\Windows\Fonts\tahoma.ttf"
    COVER = dict(top=91.0, height=9.0, line=6.53, mid=95.62, cx=49.14, fit=True, style="blur")

    def bo_cuc(self, cau, bg=1.0, size=6.7):
        return ncompile.plan_layout(1280, 720, dict(self.COVER), dict(size=size, bg=bg), cau, self.FONT)

    def kiem_trong_khung(self, lay):
        h = 720
        for (a, b, lines), y, fi in zip(lay["wrapped"], lay["ys"], lay["sizes"]):
            nua = len(lines) * fi / 2
            self.assertGreaterEqual(y - nua, 0)
            self.assertLessEqual(y + nua, h - h * ncompile.EDGE + 1)
        for a, b, x, y, pw, ph in lay["plates"]:
            self.assertGreaterEqual(y, 0)
            self.assertLessEqual(y + ph, h)

    def test_gop_dong_xuong_san(self):
        self.assertEqual(ncompile.join_lines("Thôi, gác tiền qua một bên đi\nCả đời này bạn thật sự muốn gì?"),
                         "Thôi, gác tiền qua một bên đi. Cả đời này bạn thật sự muốn gì?")
        self.assertEqual(ncompile.join_lines("Anh ơi,\nđợi em"), "Anh ơi, đợi em")

    def test_cau_co_xuong_dong_thanh_1_dong(self):
        lay = self.bo_cuc([(0, 3, "Thôi, gác tiền qua một bên đi\nCả đời này bạn thật sự muốn gì?")])
        self.assertEqual(len(lay["wrapped"][0][2]), 1)
        self.kiem_trong_khung(lay)

    def do_rong(self, text, size=6.7):
        fs = int(720 * size / 100)
        return ncompile.text_measurer(self.FONT, fs)(text) * ncompile.ass_scale(self.FONT)

    def test_cau_hoi_dai_thu_nho_nhe(self):
        max_w, t = 1280 * 0.92, "Cả"
        for tu in "đời này bạn thật sự muốn gì nhất vậy hả bạn ơi nói thật lòng cho mình nghe với nào nhé".split():
            t += " " + tu
            if self.do_rong(t) > max_w:                                   # vừa lố 1 dòng một chút
                break
        self.assertTrue(max_w < self.do_rong(t) <= max_w / ncompile.FIT_SHRINK)
        lay = self.bo_cuc([(0, 3, t), (3, 4, "Tiền")])
        self.assertEqual(len(lay["wrapped"]), 2)                          # không tách câu
        self.assertEqual(lay["wrapped"][0][2], [t])
        self.assertLess(lay["sizes"][0], lay["fs"])
        self.assertEqual(lay["sizes"][1], lay["fs"])                      # câu ngắn giữ cỡ chữ
        self.assertIn("\\fs%d" % lay["sizes"][0], ncompile.make_ass(1280, 720, lay, "Tahoma"))
        self.kiem_trong_khung(lay)

    def test_cau_dai_tach_2_cau_trong_moc_sub(self):
        dai = "Thôi, gác tiền qua một bên đi. Cả đời này bạn thật sự muốn gì nhất, nói thật lòng cho mình nghe với nào?"
        cover = dict(self.COVER, pad=0)
        lay = ncompile.plan_layout(1280, 720, cover, dict(size=6.7, bg=1.0), [(2.0, 8.0, dai), (8.0, 9.0, "Tiền")],
                                   self.FONT)
        dong = lay["wrapped"]
        self.assertEqual(len(dong), 3)
        (a1, b1, l1), (a2, b2, l2) = dong[0], dong[1]
        self.assertEqual(ncompile.split_long("Ừ. " + "Cả đời này bạn muốn gì", len, 18), ["Ừ. Cả đời này", "bạn muốn gì"])
        self.assertEqual(ncompile.split_long("Thôi đi nào. Cả đời này bạn", len, 20), ["Thôi đi nào.", "Cả đời này bạn"])
        self.assertEqual(" ".join(l1 + l2), dai)
        self.assertEqual((a1, b2), (2.0, 8.0))                            # 2 câu nằm đúng trong mốc câu gốc
        self.assertAlmostEqual(b1, a2)
        n1, n2 = (len(x[0].replace(" ", "")) for x in (l1, l2))
        self.assertAlmostEqual(b1, 2.0 + 6.0 * n1 / (n1 + n2), places=6)  # chia thời gian theo số chữ
        self.assertEqual(dong[2][:2], (8.0, 9.0))
        self.assertIn(l1[0][-1], ncompile.SPLIT_MARKS)                   # ngắt ngay sau dấu câu, không giữa cụm từ
        self.assertTrue(all(fi >= int(lay["fs"] * ncompile.FIT_SHRINK) for fi in lay["sizes"]))  # chỉ thu nhỏ nhẹ
        for _, _, lines in dong:
            self.assertEqual(len(lines), 1)
            self.assertLessEqual(self.do_rong(lines[0]), 1280 * 0.92 / ncompile.FIT_SHRINK)
        self.kiem_trong_khung(lay)

    def test_cau_tach_van_dung_o_chu_trung_cua_cau_goc(self):
        dai = "Thôi, gác tiền qua một bên đi. Cả đời này bạn thật sự muốn gì nhất, nói thật lòng cho mình nghe với nào?"
        o = [(0.05, 0.60, 0.92, 0.99), None]                              # câu gốc 1: chữ Trung lệch trái
        lay = ncompile.plan_layout(1280, 720, dict(self.COVER), dict(size=6.7, bg=1.0, zh_boxes=o),
                                   [(0, 6, dai), (6, 7, "Tiền")], self.FONT)
        for a, b, x, y, pw, ph in lay["plates"][:2]:                      # cả 2 câu tách đều phủ ô chữ Trung
            self.assertLessEqual(x, 0.05 * 1280)
            self.assertGreaterEqual(y + ph, 0.99 * 720 - 1)
        self.assertLess(lay["plates"][2][4], lay["plates"][0][4])         # câu "Tiền" không mang ô của câu trước
        self.kiem_trong_khung(lay)

    def test_khong_che_vung_giu_xuong_dong(self):
        lay = ncompile.plan_layout(1280, 720, None, dict(size=6, bg=0), [(0, 3, "Dòng một\nDòng hai")], self.FONT)
        self.assertEqual(lay["wrapped"][0][2], ["Dòng một", "Dòng hai"])
