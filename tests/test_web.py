"""Bản web: quyền xem của khách, danh sách video, thông báo "Em bé" khi có thư mục kênh. Không cần fastapi."""
import atexit
import os
import shutil
import sys
import tempfile
import types
import unittest
from pathlib import Path
from unittest import mock

from chung import GOC, CoThuMucTam

_du_lieu = tempfile.mkdtemp(prefix="dt_web_")
atexit.register(shutil.rmtree, _du_lieu, True)
_cu = os.environ.get("DOUYIN_TOOL_DATA_DIR")
os.environ["DOUYIN_TOOL_DATA_DIR"] = _du_lieu          # chỉ trong lúc nạp config, không đụng dữ liệu thật
_goi = types.ModuleType("websrc")
_goi.__path__ = [str(GOC / "web" / "src")]
sys.modules["websrc"] = _goi
from websrc import config, push, store  # noqa: E402

if _cu is None:
    del os.environ["DOUYIN_TOOL_DATA_DIR"]
else:
    os.environ["DOUYIN_TOOL_DATA_DIR"] = _cu

KENH = "ten_7599951724154487857_user"


class QuyenXem(CoThuMucTam):
    def setUp(self):
        super().setUp()
        vi_tri = mock.patch.object(config, "MEDIA_DIR", self.tam)
        vi_tri.start()
        self.addCleanup(vi_tri.stop)

    def test_khach(self):
        for rel, duoc in (("em_be/a.mp4", True), (f"em_be/{KENH}/a.mp4", True), ("em_be/rieng/a.mp4", False),
                          (f"video_le/{KENH}/a.mp4", False), ("upload/a.mp4", False), ("em_be/../upload/a.mp4", False)):
            self.ghi(rel)
            self.assertEqual(store.guest_may_see(self.tam / rel), duoc, rel)

    def test_danh_sach_gom_thu_muc_kenh(self):
        self.ghi("em_be/a.mp4")
        self.ghi(f"em_be/{KENH}/b.mp4")
        self.ghi("em_be/rieng/c.mp4")
        self.assertEqual(sorted(v["name"] for v in store.list_videos("em_be")), ["a.mp4", "b.mp4"])
        self.assertIn(f"em_be/{KENH}", store.list_media_folders())

    def test_thong_bao_video_moi_trong_thu_muc_kenh(self):
        gui = []
        (self.tam / "em_be" / KENH).mkdir(parents=True)
        xem = push.FolderWatcher(self.tam / "em_be", self.tam / "seen.json",
                                 types.SimpleNamespace(send=lambda *a, **k: gui.append(a)), settle=0)
        xem.check()
        self.ghi(f"em_be/{KENH}/moi.mp4")
        self.assertEqual(xem.check(), ["moi.mp4"])
        self.assertEqual(len(gui), 1)


class ThemThuMuc(CoThuMucTam):
    """Ô "Lưu vào thư mục" (tab 1b) cho thêm thư mục mới ngay trên web."""

    def setUp(self):
        super().setUp()
        vi_tri = mock.patch.object(config, "MEDIA_DIR", self.tam)
        vi_tri.start()
        self.addCleanup(vi_tri.stop)

    def test_tao_thu_muc_moi_va_hien_trong_danh_sach(self):
        self.assertEqual(store.make_folder("  Phim   mới 2026 "), "Phim mới 2026")      # gọn khoảng trắng
        self.assertTrue((self.tam / "Phim mới 2026").is_dir())
        self.assertIn("Phim mới 2026", store.list_media_folders())

    def test_da_co_thi_dung_lai_khong_xoa_gi(self):
        self.ghi("Phim/a.mp4")
        self.assertEqual(store.make_folder("Phim"), "Phim")
        self.assertTrue((self.tam / "Phim" / "a.mp4").is_file())

    def test_ten_khong_hop_le_bi_chan(self):
        for ten in ("", "   ", "..", "../upload", "a/b", "a\\b", ".an", "cham.", "a:b", "x" * 61, "$RECYCLE.BIN",
                    "System Volume Information", "lost+found"):
            with self.assertRaises(ValueError, msg=repr(ten)):
                store.make_folder(ten)
        self.assertEqual([p.name for p in self.tam.iterdir()], [])        # không tạo gì ra ngoài

    def test_thu_muc_he_thong_khong_hien_trong_danh_sach(self):
        for ten in ("$RECYCLE.BIN", "System Volume Information", "video_le", "em_be"):
            (self.tam / ten).mkdir()
        self.assertEqual(store.list_media_folders(), ["em_be", "video_le"])

    def test_noi_day_trang_va_may_chu(self):
        html = (GOC / "web" / "src" / "webui" / "templates" / "index.html").read_text(encoding="utf-8")
        js = (GOC / "web" / "src" / "webui" / "static" / "app.js").read_text(encoding="utf-8")
        main = (GOC / "web" / "src" / "main.py").read_text(encoding="utf-8")
        self.assertIn('<option value="__new__">', html)
        self.assertLess(html.index('value="video_le"'), html.index('value="__new__"'))      # mục thêm nằm cuối
        self.assertIn('post("/api/folders/new"', js)
        self.assertIn('@app.post("/api/folders/new")', main)


class ThuMucXem(CoThuMucTam):
    """Tab 4 (trang xem): quản trị thêm / bỏ thư mục có sẵn trên server; khách vẫn chỉ thấy các thư mục công khai."""

    def setUp(self):
        super().setUp()
        for cach in (mock.patch.object(config, "MEDIA_DIR", self.tam),
                     mock.patch.object(config, "SETTINGS_FILE", self.tam.parent / (self.tam.name + "_cai_dat.json"))):
            cach.start()
            self.addCleanup(cach.stop)
        self.addCleanup(lambda: (self.tam.parent / (self.tam.name + "_cai_dat.json")).unlink(missing_ok=True))
        for ten in ("em_be", "HoatHinh", "Phim moi", "Khac", "$RECYCLE.BIN", "System Volume Information"):
            (self.tam / ten).mkdir()

    def test_mac_dinh_ca_khach_va_quan_tri_chi_thay_thu_muc_cong_khai(self):
        self.assertEqual(store.view_folders(False), ["em_be", "HoatHinh"])          # chỉ cái nào có trên server
        self.assertEqual(store.view_folders(True), ["em_be", "HoatHinh"])

    def test_them_thu_muc_chi_quan_tri_thay(self):
        store.set_view_folder("Phim moi", True)
        self.assertEqual(store.view_folders(True), ["em_be", "HoatHinh", "Phim moi"])
        self.assertEqual(store.view_folders(False), ["em_be", "HoatHinh"])          # khách không thấy
        self.assertFalse(store.guest_may_see(self.tam / "Phim moi" / "a.mp4"))      # và không xem / tải được

    def test_danh_sach_co_the_them_bo_thu_muc_he_thong_va_da_co(self):
        self.assertEqual(store.addable_view_folders(), ["Khac", "Phim moi"])
        store.set_view_folder("Khac", True)
        self.assertEqual(store.addable_view_folders(), ["Phim moi"])

    def test_bo_thu_muc_khoi_danh_sach_khong_xoa_gi(self):
        (self.tam / "Phim moi" / "a.mp4").write_bytes(b"x")
        store.set_view_folder("Phim moi", True)
        store.set_view_folder("Phim moi", False)
        self.assertEqual(store.view_folders(True), ["em_be", "HoatHinh"])
        self.assertTrue((self.tam / "Phim moi" / "a.mp4").is_file())
        self.assertIn("Phim moi", store.addable_view_folders())

    def test_chan_ten_khong_hop_le(self):
        for ten in ("em_be", "khong co", "../x", "Phim moi/con", "$RECYCLE.BIN", "System Volume Information", ""):
            with self.assertRaises(ValueError, msg=repr(ten)):
                store.set_view_folder(ten, True)
        self.assertEqual(store.extra_view_folders(), [])

    def test_thu_muc_bi_xoa_thi_tu_het_khoi_danh_sach(self):
        store.set_view_folder("Phim moi", True)
        shutil.rmtree(self.tam / "Phim moi")
        self.assertEqual(store.view_folders(True), ["em_be", "HoatHinh"])

    def test_noi_day_may_chu_trang_xem(self):
        main = (GOC / "web" / "src" / "main.py").read_text(encoding="utf-8")
        auth = (GOC / "web" / "src" / "auth.py").read_text(encoding="utf-8")
        js = (GOC / "web" / "src" / "webui" / "static" / "viewer.js").read_text(encoding="utf-8")
        html = (GOC / "web" / "src" / "webui" / "templates" / "viewer.html").read_text(encoding="utf-8")
        self.assertIn('@app.get("/api/view/folders")', main)
        self.assertIn('@app.post("/api/view/folders")', main)
        publish = auth[auth.index("PUBLIC_GET"):auth.index("PUBLIC_POST")]
        self.assertIn("/api/view/folders", publish)                 # khách cần đọc danh sách công khai
        self.assertNotIn("/api/view/folders", auth[auth.index("PUBLIC_POST"):auth.index("PUBLIC_PREFIX")])   # thêm / bỏ: chỉ quản trị
        self.assertIn('"/api/view/folders"', js)
        for ma in ("v_manage", "v_add", "v_add_btn", "v_del_btn"):
            self.assertIn(f'id="{ma}"', html)


class ShortcutDienThoai(unittest.TestCase):
    """Biểu tượng "Thêm vào màn hình chính" của trang xem trên điện thoại: manifest riêng, màu, tên, lối tắt, vùng an toàn."""
    WEB = GOC / "web" / "src" / "webui"

    def doc(self, rel):
        return (self.WEB / rel).read_text(encoding="utf-8")

    def manifest(self):
        import json
        return json.loads(self.doc("static/manifest-view.json"))

    def test_manifest_trang_xem_du_truong_cho_cai_dat(self):
        m = self.manifest()
        self.assertEqual((m["start_url"], m["display"], m["id"]), ("/view", "standalone", "/view"))
        self.assertTrue(m["start_url"].startswith(m["scope"]))
        self.assertLessEqual(len(m["short_name"]), 12)                          # tên dưới biểu tượng không bị cắt
        sizes = {(i["sizes"], i["purpose"]) for i in m["icons"]}
        self.assertTrue({("192x192", "any"), ("512x512", "any"), ("512x512", "maskable")} <= sizes)
        for icon in m["icons"]:
            self.assertTrue((self.WEB / icon["src"].lstrip("/")).is_file(), icon["src"])    # icon có thật

    def test_mau_thanh_trang_thai_khop_nen_trang(self):
        html, m = self.doc("templates/viewer.html"), self.manifest()
        self.assertIn(f'<meta name="theme-color" content="{m["theme_color"]}">', html)
        self.assertEqual(m["theme_color"], m["background_color"])
        self.assertIn("body.viewer{background:" + m["theme_color"], self.doc("static/mobile.css"))   # cùng màu nền với trang

    def test_trang_xem_dung_manifest_rieng_va_ten_ngan_tren_ios(self):
        html = self.doc("templates/viewer.html")
        self.assertIn("/static/manifest-view.json", html)
        self.assertNotIn("/static/manifest.json", html)
        self.assertIn('name="apple-mobile-web-app-title" content="Video Douyin"', html)
        self.assertIn("viewport-fit=cover", html)
        self.assertIn("/static/manifest.json", self.doc("templates/index.html"))     # trang quản trị giữ manifest cũ

    def test_loi_tat_chi_mo_thu_muc_cong_khai(self):
        import urllib.parse
        from websrc import store
        for sc in self.manifest()["shortcuts"]:
            self.assertTrue(sc["url"].startswith("/view?folder="), sc)
            folder = urllib.parse.unquote(sc["url"].split("=", 1)[1])
            self.assertIn(folder, store.DEFAULT_FOLDERS, sc)                    # lối tắt của khách: chỉ thư mục công khai
        self.assertIn('get("folder")', self.doc("static/viewer.js"))               # và trang xem đọc tham số đó

    def test_khoi_quan_tri_khong_hien_voi_khach(self):
        css = self.doc("static/styles.css")
        self.assertIn(".vmanage[hidden]{display:none}", css)                    # display:flex đè hidden là lỗi 9.4.0
        self.assertLess(css.index(".vmanage{display:flex"), css.index(".vmanage[hidden]"))

    def test_cam_giac_ung_dung_va_vung_an_toan(self):
        css = self.doc("static/mobile.css")
        for chuoi in ("overscroll-behavior:none", "-webkit-tap-highlight-color:transparent", "touch-action:manipulation",
                      "env(safe-area-inset-left)", "env(safe-area-inset-right)", "env(safe-area-inset-top)",
                      "env(safe-area-inset-bottom)"):
            self.assertIn(chuoi, css)


class TaiKhongAmThanhWeb(unittest.TestCase):
    """Ô "Tải không có âm thanh" trên web phải đi hết đường tới lõi (máy này không có fastapi nên kiểm tra nối dây
    bằng nội dung file: ô chọn -> trang gửi -> mô hình request -> cfg của lõi). Phần bỏ tiếng đã có bài thử ở test_bo_am_thanh."""

    def doc(self, rel):
        return (GOC / "web" / "src" / rel).read_text(encoding="utf-8")

    def test_o_chon_co_o_ca_hai_tab(self):
        html = self.doc("webui/templates/index.html")
        for ma in ("d_mute", "l_mute"):
            self.assertEqual(html.count(f'id="{ma}"'), 1, ma)
            self.assertNotIn(f'id="{ma}" type="checkbox" checked', html)      # mặc định tắt

    def test_trang_gui_gia_tri_len_may_chu(self):
        js = self.doc("webui/static/app.js")
        self.assertIn('mute: $("d_mute").checked', js)
        self.assertIn('mute: $("l_mute").checked', js)

    def test_may_chu_nhan_va_chuyen_cho_loi(self):
        import re
        src = self.doc("main.py")
        for model in ("DownloadReq", "LinksReq"):
            khoi = re.search(rf"class {model}\(BaseModel\):(.*?)\n\n\n", src, re.S).group(1)
            self.assertIn("mute: bool = False", khoi, model)
        self.assertIn("mute=req.mute", src)
        self.assertEqual(src.count("mute=req.mute"), 2)        # tải từ danh sách kênh và tải từ link


if __name__ == "__main__":
    unittest.main()
