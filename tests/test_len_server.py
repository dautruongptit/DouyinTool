"""Gửi video lên server: máy chủ thử trên chính máy này (lớp đăng nhập thật + phần nhận file thật). Không cần fastapi."""
import asyncio
import importlib.util
import json
import threading
import unittest
from http.server import BaseHTTPRequestHandler, ThreadingHTTPServer
from unittest import mock
from urllib.parse import parse_qs, urlsplit

from chung import GOC, CoThuMucTam, co_thu_vien

from douyin_core import upload

_spec = importlib.util.spec_from_file_location("web_auth", GOC / "web" / "src" / "auth.py")
auth = importlib.util.module_from_spec(_spec)
_spec.loader.exec_module(auth)

KENH = "ten_7599951724154487857_user"


class MayChu:
    """Ba đường /api/up/* làm y như web/src/main.py, đứng sau AuthGate thật."""

    def __init__(self, media, du_lieu):
        self.media, self.goi, self.hong = media, [], 0      # hong: số khúc tiếp theo trả lỗi 502
        self.cong = auth.Auth(du_lieu)
        gate = auth.AuthGate(self.app, self.cong)
        chu = self

        class H(BaseHTTPRequestHandler):
            def log_message(self, *a):
                pass

            def xu_ly(self):
                u = urlsplit(self.path)
                than = self.rfile.read(int(self.headers.get("Content-Length") or 0))
                scope = dict(type="http", method=self.command, path=u.path, query_string=u.query.encode(), scheme="http",
                             client=self.client_address,
                             headers=[(k.lower().encode(), v.encode("latin-1")) for k, v in self.headers.items()])
                ra = {"than": b""}

                async def receive():
                    return dict(type="http.request", body=than, more_body=False)

                async def send(m):
                    if m["type"] == "http.response.start":
                        ra["ma"] = m["status"]
                    else:
                        ra["than"] += m.get("body", b"")
                asyncio.run(gate(scope, receive, send))
                self.send_response(ra["ma"])
                self.send_header("Content-Type", "application/json")
                self.send_header("Content-Length", str(len(ra["than"])))
                self.end_headers()
                self.wfile.write(ra["than"])

            do_GET = do_POST = xu_ly

        self.srv = ThreadingHTTPServer(("127.0.0.1", 0), H)
        self.url = f"http://127.0.0.1:{self.srv.server_address[1]}"
        threading.Thread(target=lambda: chu.srv.serve_forever(0.05), daemon=True).start()

    async def app(self, scope, receive, send):
        q = {k: v[0] for k, v in parse_qs(scope["query_string"].decode(), keep_blank_values=True).items()}
        duong, ma = scope["path"], 200
        self.goi.append(duong)
        try:
            if duong == "/api/up/ping":
                than = dict(ok=True, version="thu", folders=upload.folders(self.media))
            elif duong == "/api/up/status":
                than = upload.status(self.media, q["folder"], q.get("channel", ""), q["name"], int(q["total"]))
            elif self.hong:
                self.hong -= 1
                ma, than = 502, {}
            else:
                data = (await receive())["body"]
                than = upload.receive(self.media, q["folder"], q.get("channel", ""), q["name"], int(q["offset"]),
                                      int(q["total"]), data)
        except ValueError as e:
            ma, than = 400, {"error": str(e)}
        du = json.dumps(than).encode()
        await send(dict(type="http.response.start", status=ma, headers=[]))
        await send(dict(type="http.response.body", body=du))

    def dong(self):
        self.srv.shutdown()
        self.srv.server_close()


@unittest.skipUnless(co_thu_vien("requests"), "cần requests")
class LenServer(CoThuMucTam):
    def setUp(self):
        super().setUp()
        self.media = self.tam / "media"
        (self.media / "em_be").mkdir(parents=True)
        self.may = MayChu(self.media, self.tam / "du_lieu")
        self.addCleanup(self.may.dong)
        self.ma = self.may.cong.up_token()
        khuc = mock.patch.object(upload, "CHUNK", 1000)
        khuc.start()
        self.addCleanup(khuc.stop)
        self.video_ = self.ghi(f"may/{KENH}/20260101_thử_1.mp4", bytes(range(256)) * 20)       # 5120 byte
        self.anh = self.ghi(f"may/{KENH}/thumbnails/20260101_thử_1.png", b"anh bia" * 100)

    def gui(self, **them):
        cfg = dict(url=self.may.url, token=self.ma, videos=[self.video_])
        cfg.update(them)
        return upload.run_upload(cfg, self.log, self.prog, self.stop(), wait=lambda s: None)

    def test_gui_vao_video_le_kem_thumbnail(self):
        self.assertEqual(upload.connect(self.may.url, self.ma)["folders"], ["video_le", "em_be"])
        kq = self.gui()
        noi = self.media / "video_le" / KENH
        self.assertEqual((noi / self.video_.name).read_bytes(), self.video_.read_bytes())
        self.assertEqual((noi / "thumbnails" / self.anh.name).read_bytes(), self.anh.read_bytes())
        self.assertEqual(list(self.media.rglob("*.part")), [])
        self.assertIn("Mới gửi: 1", kq)
        so_khuc = self.may.goi.count("/api/up/chunk")
        self.assertIn("Máy chủ đã có: 1", self.gui())                       # gửi lại: bỏ qua
        self.assertEqual(self.may.goi.count("/api/up/chunk"), so_khuc)
        self.gui(folder="em_be")
        self.assertTrue((self.media / "em_be" / KENH / self.video_.name).is_file())

    def test_mang_loi_thi_gui_tiep(self):
        self.may.hong = 2
        self.gui()
        self.assertEqual((self.media / "video_le" / KENH / self.video_.name).read_bytes(), self.video_.read_bytes())
        self.may.hong = 99
        with self.assertRaises(RuntimeError) as e:
            self.gui(folder="em_be")
        self.assertIn("gửi tiếp", str(e.exception))

    def test_sai_ma_va_pham_vi_cua_ma(self):
        import requests
        with self.assertRaises(RuntimeError) as e:
            self.gui(token="x" * 32)
        self.assertIn("Mã tải lên sai", str(e.exception))
        self.assertEqual(list(self.media.rglob("*.mp4")), [])
        h = {upload.HEADER: self.ma}
        for duong in ("/api/up/key", "/api/job", "/api/ext/ping"):            # mã tải lên không mở được chỗ khác
            self.assertEqual(requests.get(self.may.url + duong, headers=h, timeout=10).status_code, 401, duong)
        cu, moi = self.ma, self.may.cong.reset_up_token()
        self.assertNotEqual(cu, moi)
        self.assertFalse(self.may.cong.check_up(cu))
        self.assertFalse(self.may.cong.check_ext(moi))                       # khác mã extension

    def test_mat_khau_go_nham_khong_bi_gui_di(self):
        with self.assertRaises(RuntimeError) as e:
            self.gui(token="abc@12")
        self.assertIn("không phải mật khẩu", str(e.exception))
        self.assertEqual(self.may.goi, [])
        self.assertTrue(upload.is_token(self.ma))

    def test_may_chu_khong_cho_ra_ngoai_thu_muc(self):
        xau = (("..", "", "a.mp4"), ("khong_co", "", "a.mp4"), ("video_le", "", "../a.mp4"), ("video_le", "", "a.sh"),
               ("video_le", "", "..\\a.mp4"))
        for thu_muc, kenh, ten in xau:
            with self.assertRaises(ValueError, msg=(thu_muc, ten)):
                upload.target(self.media, thu_muc, kenh, ten, 10)
        noi = upload.target(self.media, "video_le", "../../ngoai", "a.mp4", 10)     # tên kênh lạ: bỏ, không đi ra ngoài
        self.assertEqual(noi, self.media / "video_le" / "a.mp4")
        dai = upload.target(self.media, "video_le", "", "字" * 200 + ".mp4", 10)
        self.assertLessEqual(len(dai.name.encode("utf-8")), 255)

    def test_dia_chi(self):
        self.assertEqual(upload.server_url(" ten-mien.vn/view "), "https://ten-mien.vn")
        self.assertEqual(upload.server_url("http://192.168.1.5:8600/"), "http://192.168.1.5:8600")
        for go, ra in (("100.106.5.35", "http://100.106.5.35:8600"), ("100.106.5.35:9000", "http://100.106.5.35:9000"),
                       ("http://100.106.5.35:8600/", "http://100.106.5.35:8600"), ("192.168.1.5", "http://192.168.1.5:8600"),
                       ("https://100.106.5.35", "https://100.106.5.35"), ("8.8.8.8", "https://8.8.8.8"),
                       ("ten-mien.vn:8443", "https://ten-mien.vn:8443")):
            self.assertEqual(upload.server_url(go), ra, go)
        for xau in ("", "http://ten-mien.vn", "ftp://a.vn", "https://a@b.vn", "http://8.8.8.8", "http://100.200.1.1",
                    "100.106.5.35:abc"):
            with self.assertRaises(RuntimeError, msg=xau):
                upload.server_url(xau)

    def test_tim_video_trong_thu_muc(self):
        self.ghi(f"may/{KENH}/20260101_thử_1_vi.mp4")
        self.ghi(f"may/{KENH}/dang_ghi.part.mp4")
        ten = sorted(p.name for p in upload.find_videos(self.tam / "may"))
        self.assertEqual(ten, ["20260101_thử_1.mp4", "20260101_thử_1_vi.mp4"])


if __name__ == "__main__":
    unittest.main()
