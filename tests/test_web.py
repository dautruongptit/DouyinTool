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


if __name__ == "__main__":
    unittest.main()
