"""Tải video Douyin: đứt / đứng / nhỏ giọt thì nối lại và TẢI TIẾP phần dở (douyin.download_file). Không gọi mạng:
dùng phiên HTTP giả."""
import os
import threading
from unittest import mock
import unittest

from chung import CoThuMucTam

from douyin_core import douyin

DATA = bytes(range(256)) * 4096                 # 1 MB


class Tra:
    def __init__(self, status, body, headers, loi_sau=None, moi_mieng=None, dut_cuoi=False):
        self.status_code, self.headers = status, headers
        self.body, self.loi_sau, self.moi_mieng, self.dut_cuoi = body, loi_sau, moi_mieng, dut_cuoi

    def __enter__(self):
        return self

    def __exit__(self, *a):
        return False

    def iter_content(self, chunk_size):
        sent = 0
        for i in range(0, len(self.body), chunk_size):
            if self.loi_sau is not None and sent >= self.loi_sau:
                raise ConnectionError("Read timed out.")
            if self.moi_mieng:
                self.moi_mieng()
            yield self.body[i:i + chunk_size]
            sent += chunk_size
        if self.dut_cuoi:
            raise ConnectionError("Read timed out.")


class PhienGia:
    """kich_ban: mỗi lần get dùng một mục: ('dut', số byte gửi rồi đứt) | ('du',) | ('200',) bỏ qua Range |
    ('cham',) gửi rất chậm | ('loi', mã HTTP)."""

    def __init__(self, kich_ban, gio=None):
        self.kich_ban, self.gio, self.ranges = list(kich_ban), gio, []

    def get(self, url, stream=True, timeout=None, headers=None):
        rng = (headers or {}).get("Range", "")
        self.ranges.append(rng)
        self.links = getattr(self, "links", []) + [url]
        start = int(rng[6:-1]) if rng else 0
        kieu = self.kich_ban.pop(0) if self.kich_ban else ("du",)
        if kieu[0] == "loi":
            return Tra(kieu[1], b"", {})
        if kieu[0] == "khac_ban":                        # máy chủ giờ có file khác dung lượng
            return Tra(206, DATA[:1000], {"Content-Range": f"bytes {start}-999/1000", "Content-Length": "1000"})
        if kieu[0] == "416":
            return Tra(416, b"", {"Content-Range": f"bytes */{len(DATA)}"})
        if kieu[0] == "du_khong_co_co":                  # gửi đủ nhưng không báo dung lượng, rồi đứt ngay cuối
            return Tra(200, DATA, {}, dut_cuoi=True)
        if kieu[0] == "200" or not rng:
            dau = (lambda: self.gio.__setitem__(0, self.gio[0] + 262144 / kieu[1])) if kieu[0] == "toc_do" else None
            return Tra(200, DATA, {"Content-Length": str(len(DATA))},
                       loi_sau=kieu[1] if kieu[0] == "dut" else None, moi_mieng=dau)
        body = DATA[start:]
        h = {"Content-Range": f"bytes {start}-{len(DATA) - 1}/{len(DATA)}", "Content-Length": str(len(body))}
        cham = (lambda: self.gio.__setitem__(0, self.gio[0] + 40)) if kieu[0] == "cham" else None
        if kieu[0] == "toc_do":                          # đều đặn kieu[1] byte/giây (đồng hồ giả chạy theo)
            cham = lambda: self.gio.__setitem__(0, self.gio[0] + 262144 / kieu[1])
        return Tra(206, body, h, loi_sau=kieu[1] if kieu[0] == "dut" else None, moi_mieng=cham)


class TaiTiep(CoThuMucTam):
    def tai(self, phien, gio=None, retries=3, stop=None):
        gio = gio or [0.0]
        self.dich = self.tam / "v.mp4"
        return douyin.download_file(phien, "https://cdn/v.mp4", self.dich, stop or threading.Event(),
                                    retries=retries, log=self.nhat_ky.append, clock=lambda: gio[0],
                                    sleep=lambda s: None)

    def test_dut_giua_chung_thi_tai_tiep_khong_tai_lai(self):
        phien = PhienGia([("dut", 262144), ("dut", 262144 * 2), ("du",)])
        self.assertEqual(self.tai(phien), (True, None))
        self.assertEqual(self.dich.read_bytes(), DATA)
        self.assertEqual(phien.ranges, ["", "bytes=262144-", "bytes=786432-"])   # mỗi lần nối lấy tiếp phần còn lại
        self.assertFalse(self.dich.with_suffix(".mp4.part").exists())
        self.assertTrue(any("nối lại tải tiếp" in d for d in self.nhat_ky), self.nhat_ky)

    def test_may_chu_khong_cho_tai_tiep_thi_tai_lai_tu_dau(self):
        phien = PhienGia([("dut", 262144), ("200",)])
        self.assertEqual(self.tai(phien), (True, None))
        self.assertEqual(self.dich.read_bytes(), DATA)

    def test_nho_giot_thi_noi_lai_va_bao_toc_do(self):
        gio = [0.0]
        phien = PhienGia([("dut", 262144), ("cham",), ("du",)], gio)
        self.assertEqual(self.tai(phien, gio), (True, None))
        self.assertEqual(self.dich.read_bytes(), DATA)
        self.assertEqual(len(phien.ranges), 3)                                    # lần chậm bị cắt, nối lại
        self.assertTrue(any("chậm" in d for d in self.nhat_ky), self.nhat_ky)
        self.assertTrue(any("đã tải" in d and "KB/s" in d and "/ 1.0 MB" in d for d in self.nhat_ky), self.nhat_ky)

    def test_khong_nhich_duoc_thi_bo_cuoc_va_xoa_phan_do(self):
        phien = PhienGia([("dut", 262144)] + [("loi", 403)] * 5)
        ok, loi = self.tai(phien, retries=3)
        self.assertFalse(ok)
        self.assertIn("403", loi)
        self.assertEqual(len(phien.ranges), 4)                                    # 1 lần có tiến + 3 lần đứng yên
        self.assertFalse(self.dich.exists() or self.dich.with_suffix(".mp4.part").exists())

    def test_bam_dung_thi_xoa_phan_do(self):
        stop = threading.Event()
        phien = PhienGia([("dut", 262144)])
        phien.get_goc = phien.get

        def get(*a, **k):
            stop.set()
            return phien.get_goc(*a, **k)
        phien.get = get
        with self.assertRaises(douyin.Stopped):
            self.tai(phien, stop=stop)
        self.assertFalse(self.dich.with_suffix(".mp4.part").exists())

    def test_phan_do_bi_ghi_lan_thi_tai_lai_tu_dau(self):
        phien = PhienGia([("dut", 262144), ("du",), ("du",)])
        dich = self.tam / "v.mp4"

        def chen(_):                                    # nơi khác ghi thêm vào file tạm trong lúc chờ nối lại
            with open(dich.with_suffix(".mp4.part"), "ab") as f:
                f.write(b"x" * len(DATA))
        ok = douyin.download_file(phien, "https://cdn/v.mp4", dich, threading.Event(), log=self.nhat_ky.append,
                                  clock=lambda: 0.0, sleep=chen)
        self.assertEqual(ok, (True, None))
        self.assertEqual(dich.read_bytes(), DATA)
        self.assertEqual(phien.ranges, ["", ""])        # bỏ phần dở hỏng, tải lại từ đầu
        self.assertTrue(any("tải lại từ đầu" in d for d in self.nhat_ky), self.nhat_ky)

    def test_may_chu_bao_416(self):
        phien = PhienGia([("du_khong_co_co",), ("416",)])             # đã đủ mà chưa biết: 416 kèm tổng -> xong
        self.assertEqual(self.tai(phien), (True, None))
        self.assertEqual(self.dich.read_bytes(), DATA)
        self.assertEqual(phien.ranges, ["", f"bytes={len(DATA)}-"])
        phien = PhienGia([("dut", 262144), ("416",), ("du",)])        # 416 mà chưa đủ: bỏ phần dở, tải lại từ đầu
        self.assertEqual(self.tai(phien), (True, None))
        self.assertEqual(self.dich.read_bytes(), DATA)
        self.assertEqual(phien.ranges, ["", "bytes=262144-", ""])

    @unittest.skipUnless(os.name == "nt", "chỉ Windows khoá file đang mở")
    def test_file_tam_dang_bi_noi_khac_giu_thi_bao_loi_khong_sap(self):
        dich = self.tam / "v.mp4"
        with open(dich.with_suffix(".mp4.part"), "wb"):              # cửa sổ tool khác đang ghi file tạm này
            ok, loi = douyin.download_file(PhienGia([]), "https://cdn/v.mp4", dich, threading.Event())
        self.assertFalse(ok)
        self.assertIn("chương trình khác", loi)


class GiuPhanDoVaDoiMayChu(CoThuMucTam):
    def tai(self, phien, url="https://cdn/v.mp4", stop=None, gio=None, retries=3):
        gio = gio or [0.0]
        self.dich = self.tam / "v.mp4"
        return douyin.download_file(phien, url, self.dich, stop or threading.Event(), retries=retries,
                                    log=self.nhat_ky.append, clock=lambda: gio[0], sleep=lambda s: None, keep_part=True)

    def test_cham_thi_doi_may_chu_khac_va_tai_tiep(self):
        gio = [0.0]
        phien = PhienGia([("dut", 262144), ("cham",), ("du",)], gio)
        ok = self.tai(phien, ["https://may1/v.mp4", "https://may2/v.mp4", "https://may3/v.mp4"], gio=gio)
        self.assertEqual(ok, (True, None))
        self.assertEqual(self.dich.read_bytes(), DATA)
        self.assertEqual(phien.links, ["https://may1/v.mp4", "https://may2/v.mp4", "https://may3/v.mp4"])
        self.assertEqual(phien.ranges[1], "bytes=262144-")                   # máy chủ mới vẫn tải tiếp từ chỗ dở
        self.assertTrue(any("chuyển sang máy chủ khác (2/3)" in d for d in self.nhat_ky), self.nhat_ky)
        self.assertFalse(self.dich.with_suffix(".mp4.part.size").exists())

    def test_bam_dung_giu_phan_do_lan_sau_tai_tiep(self):
        stop = threading.Event()
        self.dich = self.tam / "v.mp4"
        with self.assertRaises(douyin.Stopped):                             # đứt giữa chừng, lúc chờ nối lại thì bấm Dừng
            douyin.download_file(PhienGia([("dut", 262144)]), "https://cdn/v.mp4", self.dich, stop,
                                 log=self.nhat_ky.append, clock=lambda: 0.0, sleep=lambda s: stop.set(), keep_part=True)
        part = self.dich.with_suffix(".mp4.part")
        self.assertTrue(part.is_file() and part.stat().st_size > 0)
        self.assertEqual(self.dich.with_suffix(".mp4.part.size").read_text(), str(len(DATA)))
        co = part.stat().st_size
        lan2 = PhienGia([("du",)])
        self.assertEqual(self.tai(lan2), (True, None))
        self.assertEqual(self.dich.read_bytes(), DATA)
        self.assertEqual(lan2.ranges, [f"bytes={co}-"])                       # không tải lại từ đầu
        self.assertTrue(any("tải tiếp phần dở của lần trước" in d for d in self.nhat_ky))

    def test_bo_cuoc_giu_phan_do(self):
        phien = PhienGia([("dut", 262144)] + [("loi", 403)] * 5)
        ok, loi = self.tai(phien)
        self.assertFalse(ok)
        self.assertTrue(self.dich.with_suffix(".mp4.part").is_file())
        self.assertTrue(any("giữ phần đã tải" in d for d in self.nhat_ky))

    def test_phan_do_khac_ban_thi_tai_lai_tu_dau(self):
        self.ghi("v.mp4.part", DATA[:5000])
        self.ghi("v.mp4.part.size", "999999")
        phien = PhienGia([("khac_ban",), ("du",)])
        self.assertEqual(self.tai(phien), (True, None))
        self.assertEqual(self.dich.read_bytes(), DATA)
        self.assertEqual(phien.ranges, ["bytes=5000-", ""])

    def test_phan_do_khong_ro_ban_thi_bo(self):
        self.ghi("v.mp4.part", DATA[:5000])                                   # bản cũ không có .part.size
        phien = PhienGia([("du",)])
        self.assertEqual(self.tai(phien), (True, None))
        self.assertEqual(phien.ranges, [""])

    def test_lay_du_link_may_chu_cua_cung_ban(self):
        a = dict(video=dict(bit_rate=[dict(bit_rate=1, play_addr=dict(url_list=["https://t/1"])),
                                      dict(bit_rate=9, play_addr=dict(url_list=["https://a/9", "https://b/9", "https://a/9"]))],
                            play_addr=dict(url_list=["https://p/0"])))
        self.assertEqual(douyin.video_urls(a), ["https://a/9", "https://b/9"])
        self.assertEqual(douyin.pick_video_url(a), "https://a/9")


if __name__ == "__main__":
    unittest.main()


class ThuMayChuKhiCham(CoThuMucTam):
    """Tốc độ mỗi máy chủ Douyin chênh nhau cả trăm lần: dưới FAST_BPS thì thử hết các máy chủ rồi ở lại máy nhanh nhất."""

    KB = 1024
    MAY = ["https://may1/v.mp4", "https://may2/v.mp4", "https://may3/v.mp4"]

    def tai(self, kich_ban, urls=None):
        gio = [0.0]
        self.phien = PhienGia(kich_ban, gio)
        self.dich = self.tam / "v.mp4"
        with mock.patch.object(douyin, "SLOW_WINDOW", 1), mock.patch.object(douyin, "REPORT_EVERY", 0):
            return douyin.download_file(self.phien, urls or self.MAY, self.dich, threading.Event(),
                                        log=self.nhat_ky.append, clock=lambda: gio[0], sleep=lambda s: None, keep_part=True)

    def test_may_dau_cham_thi_thu_may_khac_roi_o_lai_may_nhanh(self):
        ok = self.tai([("toc_do", 150 * self.KB), ("toc_do", 100 * self.KB), ("toc_do", 5000 * self.KB)])
        self.assertEqual(ok, (True, None))
        self.assertEqual(self.dich.read_bytes(), DATA)
        self.assertEqual(self.phien.links, self.MAY)                          # thử lần lượt 3 máy chủ, máy 3 nhanh nên ở lại

    def test_thu_het_roi_ve_may_nhanh_nhat_mot_lan(self):
        # máy 1 = 250 KB/s (khá nhất), máy 2 = 100, máy 3 = 120: sau khi đo hết thì về máy 1 và ở lại đó
        ok = self.tai([("toc_do", 250 * self.KB), ("toc_do", 100 * self.KB), ("toc_do", 120 * self.KB), ("toc_do", 250 * self.KB)])
        self.assertEqual(ok, (True, None))
        self.assertEqual(self.dich.read_bytes(), DATA)
        self.assertEqual(self.phien.links, [self.MAY[0], self.MAY[1], self.MAY[2], self.MAY[0]])
        self.assertEqual(self.phien.ranges[3], "bytes=786432-")               # về máy 1 vẫn tải tiếp từ chỗ dở

    def test_toc_do_tot_thi_khong_doi_may_chu(self):
        self.assertEqual(self.tai([("toc_do", 5000 * self.KB)]), (True, None))
        self.assertEqual(self.phien.links, [self.MAY[0]])

    def test_chi_co_mot_may_chu_thi_khong_co_gi_de_doi(self):
        self.assertEqual(self.tai([("toc_do", 150 * self.KB)], urls=[self.MAY[0]]), (True, None))
        self.assertEqual(self.phien.links, [self.MAY[0]])

    def test_nhat_ky_ghi_ro_may_chu_va_toc_do(self):
        self.tai([("toc_do", 5000 * self.KB)])
        self.assertTrue(any("KB/s, máy chủ 1/3: may1" in d for d in self.nhat_ky), self.nhat_ky)
