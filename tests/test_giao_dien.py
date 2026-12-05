"""Bản máy tính mở lên được và có đủ tab, nút chính. Không đọc / ghi cài đặt thật."""
import sys
import unittest
from unittest import mock

from chung import GOC

sys.path.insert(0, str(GOC / "desktop"))

try:
    import tkinter as tk
    from tkinter import ttk
    tk.Tk().destroy()
    CO_MAN_HINH = True
except Exception:
    CO_MAN_HINH = False


def tat_ca(w):
    yield w
    for c in w.winfo_children():
        yield from tat_ca(c)


@unittest.skipUnless(CO_MAN_HINH, "không có màn hình")
class GiaoDien(unittest.TestCase):
    def test_mo_duoc(self):
        import douyin_tool
        thay = {}

        def xem(root, n=0):
            root.withdraw()
            loi = []
            root.report_callback_exception = lambda *a: loi.append(a[1])
            for _ in range(5):
                root.update()
            nb = next(w for w in tat_ca(root) if isinstance(w, ttk.Notebook))
            thay["tab"] = [nb.tab(i, "text") for i in nb.tabs()]
            thay["nut"] = {w.cget("text") for w in tat_ca(root) if isinstance(w, (ttk.Button, tk.Button))}
            thay["loi"] = loi
            root.destroy()

        with mock.patch.object(douyin_tool, "load_settings", lambda: {}), \
                mock.patch.object(douyin_tool, "save_settings", lambda d: None), \
                mock.patch.object(tk.Tk, "mainloop", xem):
            douyin_tool.run_gui()
        self.assertEqual(thay["loi"], [])
        for tab in ("1. Tải kênh Douyin", "1b. Tải video từ link", "3. Sub Douyin", "4. Làm hàng loạt"):
            self.assertIn(tab, thay["tab"])
        for nut in ("1. Lấy danh sách video", "Tải video", "Dịch sang tiếng Việt (Google)", "Soát sub...", "1. Chuẩn bị tất cả", "2. Xuất tất cả", "Xuất sub + thuyết minh"):
            self.assertIn(nut, thay["nut"])


if __name__ == "__main__":
    unittest.main()
