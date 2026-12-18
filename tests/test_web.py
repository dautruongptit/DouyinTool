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
