"""Tab "8. Đăng TikTok" của bản web: lịch đăng từ file Excel, tới giờ thì đăng qua Chrome trên màn ảo (Xvfb).
Nghiệp vụ ở douyin_core.tiktokplan (đọc / kiểm tra lịch) và douyin_core.tiktokpost (thao tác TikTok Studio).
Mỗi lần đăng là một job của JobManager (log, tiến độ, Dừng như các việc khác); đang có việc nặng thì chờ tới lượt."""
import os
import threading
import time
from datetime import datetime, timedelta
from pathlib import Path

from douyin_core import sheetreport, telegram, tiktokplan as tp
from douyin_core import tiktokpost

from . import config, store
from .jobs import manager

FOLDER = config.APP_DIR / "tiktok"
PROFILE = config.DATA_DIR / "tiktok_profile"          # hồ sơ Chrome riêng cho TikTok (khác hồ sơ Douyin)
TICK = 20                                             # giây giữa hai lần xem lịch
SYNC = 300                                            # giây giữa hai lần lấy lại lịch từ Google Sheet


def resolve(text):
    """Ô 'Thư mục video' -> đường dẫn trong /data/media (chặn thoát ra ngoài). Nhận cả đường dẫn đầy đủ trong
    container (/data/media/...) lẫn đường dẫn trên máy chủ (HOST_MEDIA_PATH, ví dụ /media/mos/PhotoStorage/...)."""
    text = str(text).strip().strip('"').replace("\\", "/")
    for base in (str(config.MEDIA_DIR.resolve()), os.environ.get("HOST_MEDIA_PATH", "")):
        base = base.replace("\\", "/").rstrip("/")
        if base and (text == base or text.startswith(base + "/")):
            text = text[len(base):]
            break
    return store.safe_media_path(text.lstrip("/"))


def relative(path):
    """Đường dẫn file trên server -> đường dẫn trong media (để hiện lên trang)."""
    try:
        return Path(path).resolve().relative_to(config.MEDIA_DIR.resolve()).as_posix()
    except ValueError:
        return str(path)


class Scheduler:
    def __init__(self, folder=FOLDER, profile=PROFILE, jobs=manager, clock=tp.now, studio=tiktokpost.Studio, bot=None,
                 sheet=None):
        self.store = tp.Store(folder)
        self.profile, self.jobs, self.clock, self.Studio = profile, jobs, clock, studio
        self.lock = threading.Lock()
        self.data = self.store.load()
        self.message = ""
        self.bot = bot if bot is not None else telegram.Telegram.from_env()     # báo kết quả về Telegram (nếu cài)
        self.notify = telegram.notifier(self.bot, lambda m: setattr(self, "message", m))
        self.sheet = sheet if sheet is not None else sheetreport.SheetReport.from_env()   # ghi kết quả vào Google Sheet
        self.write_sheet = sheetreport.reporter(self.sheet, lambda m: setattr(self, "message", m))
        self.synced = 0.0                                                         # lần lấy lịch từ Sheet gần nhất
        self.login_state = self.data.get("login") or {}                         # lần kiểm tra đăng nhập gần nhất

    def _about(self, item):
        """Mấy dòng mô tả một video cho tin nhắn Telegram."""
        return (f"{item.get('caption', '')[:300]}\n🎬 {relative(item['video']) if item.get('video') else item['folder']}\n"
                f"👁 {tp.PRIVACY_NAME.get(item.get('privacy', ''), '')}")

    # ------------------------------------------------------------ đọc / xem lịch
    def load_excel(self, path, name):
        rows = tp.read_plan(path, resolve, self.store.history(), self.clock())
        with self.lock:
            self.data = dict(rows=rows, running=False, file=name, loaded=time.strftime("%H:%M %d/%m/%Y"),
                             login=self.data.get("login"))
            self.store.save(self.data)
        return self.snapshot()

    def sync_sheet(self):
        """Lấy lịch thẳng từ Google Sheet (không cần tải file lên). Đang đăng dở thì để lần sau.
        -> snapshot, hoặc None nếu chưa nối Sheet / đang đăng."""
        if not self.sheet.configured:
            return None
        with self.lock:
            if any(i["status"] == tp.POSTING for i in self.data["rows"]):
                return None
        self.synced = time.time()
        rows = self.sheet.rows()                              # gọi mạng: ngoài khoá
        plan = tp.plan_from_rows(rows, resolve, self.store.history(), self.clock())
        with self.lock:
            if any(i["status"] == tp.POSTING for i in self.data["rows"]):
                return None
            asked = {i["folder"] for i in self.data["rows"] if i.get("asked")}
            for item in plan:
                if item["folder"] in asked:
                    item["asked"] = True
            self.data = dict(rows=plan, running=self.data.get("running", False), file="Google Sheet", sheet=True,
                             loaded=time.strftime("%H:%M %d/%m/%Y"), login=self.data.get("login"))
            self.store.save(self.data)
            if self.message.startswith("Không lấy được lịch"):
                self.message = ""
        return self.snapshot()

    def _auto_sync(self):
        if self.sheet.configured and time.time() - self.synced >= SYNC:
            try:
                self.sync_sheet()
            except Exception as e:                            # Sheet lỗi: chạy tiếp theo lịch đang có
                self.message = f"Không lấy được lịch từ Google Sheet (chạy theo lịch đang có): {e}"

    def recheck(self):
        with self.lock:
            tp.check(self.data["rows"], resolve, self.store.history(), self.clock())
            self.store.save(self.data)

    def snapshot(self):
        with self.lock:
            rows = []
            for i in self.data["rows"]:
                when = datetime.fromisoformat(i["when"]) if i.get("when") else None
                rows.append(dict(line=i["line"], stt=i["stt"], when=tp.show_time(when) or i["when_raw"],
                                 caption=i.get("caption", ""), video=relative(i["video"]) if i.get("video") else i["folder"],
                                 privacy=tp.PRIVACY_NAME.get(i.get("privacy", ""), i["privacy_raw"]),
                                 status=i["status"], note=i.get("note", "")))
            nxt = tp.upcoming(self.data["rows"])
            count = {s: sum(1 for i in self.data["rows"] if i["status"] == s) for s in
                     (tp.WAIT, tp.DONE, tp.ERROR, tp.FAIL, tp.MISSED, tp.SKIP)}
            return dict(rows=rows, running=self.data["running"], file=self.data.get("file", ""), telegram=self.bot.state(), sheet=self.sheet.state(), from_sheet=bool(self.data.get("sheet")),
                        loaded=self.data.get("loaded", ""), message=self.message, count=count,
                        next=tp.show_time(datetime.fromisoformat(nxt["when"])) if nxt else "",
                        now=tp.show_time(self.clock()), logged_in=self.profile.is_dir(), login=dict(self.login_state))

    def export(self, path):
        with self.lock:
            return tp.export(self.data["rows"], path)

    # ------------------------------------------------------------ chạy lịch
    def set_running(self, on):
        if on and self.sheet.configured:
            self.sync_sheet()
        if on:
            self.recheck()
        with self.lock:
            if on and not any(i["status"] == tp.WAIT for i in self.data["rows"]):
                raise RuntimeError("Không có dòng nào đang chờ đăng.")
            self.data["running"] = bool(on)
            self.message = "" if on else "Đã tạm dừng lịch."
            self.store.save(self.data)

    def clear(self):
        with self.lock:
            self.data = dict(rows=[], running=False, login=self.data.get("login"))
            self.store.save(self.data)
            self.message = ""

    def tick(self):
        """Gọi đều đặn: dòng nào tới giờ thì bắt đầu job đăng (đang có job khác thì để lần sau)."""
        with self.lock:
            if not self.data["running"]:
                return None
            missed = {i["line"] for i in self.data["rows"] if i["status"] == tp.MISSED}
            item = tp.next_due(self.data["rows"], self.clock())
            self.store.save(self.data)
            late = [i for i in self.data["rows"] if i["status"] == tp.MISSED and i["line"] not in missed]
        for i in late:
            self.write_sheet(i, tp.MISSED, i.get("note", ""))
            self.notify(f"⚠️ Lỡ giờ đăng TikTok (dòng {i['line']}, hẹn {tp.show_time(datetime.fromisoformat(i['when']))}): "
                        f"không tự đăng nữa, vào tab 8 bấm 'Đăng ngay' nếu vẫn muốn.\n{self._about(i)}")
        if self.jobs.busy():
            return None
        if not item:
            item = self._revived()
        elif self._ask_sheet(item) is False:                  # vừa bỏ tích "Tự động đăng" trên Google Sheet
            self._skip(item)
            return None
        if not item:
            return None
        try:
            return self.post(item["line"])
        except RuntimeError:                                  # vừa có việc khác chen vào: lần sau đăng
            return None

    def _ask_sheet(self, item):
        """Hỏi ô 'Tự động đăng' của dòng này trên Google Sheet ngay trước giờ đăng. -> True / False / None (chưa nối
        Sheet, dòng không có ô đó, hoặc lỗi: theo file đã tải lên)."""
        if not self.sheet.configured:
            return None
        try:
            return self.sheet.check(item)
        except Exception as e:
            self.message = f"Không hỏi được Google Sheet (đăng theo file đã tải lên): {e}"
            return None

    def _skip(self, item):
        with self.lock:
            item["auto"] = False
        self._set(item["line"], tp.SKIP, tp.SKIP_NOTE)
        self.notify(f"⏭ Không đăng (dòng {item['line']}, hẹn {tp.show_time(datetime.fromisoformat(item['when']))}): "
                    f"đã bỏ tích 'Tự động đăng'.\n{self._about(item)}")

    def _revived(self):
        """Dòng 'Không đăng' tới giờ mà trên Sheet đã tích lại 'Tự động đăng' -> chuyển về chờ đăng (hỏi mỗi dòng 1 lần)."""
        if not self.sheet.configured:
            return None
        at = self.clock()
        with self.lock:
            due = [i for i in self.data["rows"] if i["status"] == tp.SKIP and i.get("when") and not i.get("asked")
                   and i.get("video") and not i.get("problems")
                   and timedelta(0) <= at - datetime.fromisoformat(i["when"]) <= tp.LATE]
        for item in due:
            item["asked"] = True
            if self._ask_sheet(item):
                with self.lock:
                    item["auto"], item["status"], item["note"] = True, tp.WAIT, ""
                    self.store.save(self.data)
                return item
        return None

    def post(self, line, now_=False):
        """Bắt đầu job đăng dòng `line`. now_: bấm 'Đăng ngay' (không chờ giờ)."""
        with self.lock:
            item = next((i for i in self.data["rows"] if i["line"] == line), None)
            if not item or item["status"] not in ((tp.WAIT, tp.FAIL, tp.MISSED, tp.SKIP) if now_ else (tp.WAIT,)):
                raise RuntimeError("Dòng này không ở trạng thái chờ đăng.")
            if not item.get("video"):
                raise RuntimeError("Dòng này chưa có video hợp lệ.")
            before = (item["status"], item.get("note", ""))
            item["status"], item["note"] = tp.POSTING, ""
            self.store.save(self.data)
        job = self.jobs.start(f"Đăng TikTok dòng {line}", lambda job: self._run(job, line))
        if not job:
            self._set(line, *before)
            raise RuntimeError("Đang có việc khác chạy. Chờ xong hoặc bấm Dừng trước.")
        return job

    def _set(self, line, status, note):
        with self.lock:
            hit = None
            for i in self.data["rows"]:
                if i["line"] == line:
                    i["status"], i["note"] = status, note
                    hit = dict(i)
            self.store.save(self.data)
        if hit and status in (tp.DONE, tp.FAIL, tp.MISSED, tp.SKIP):
            self.write_sheet(hit, status, note)

    def _run(self, job, line):
        item = next(i for i in self.data["rows"] if i["line"] == line)
        job.log(f"Dòng {line}: {item['caption'][:80]}")
        job.log(f"Video: {relative(item['video'])} | Ai được xem: {tp.PRIVACY_NAME.get(item['privacy'], '')}")
        shot = {"path": None}
        try:
            with self.Studio(self.profile, job.log, job.stop, channel=config.BROWSER_CHANNEL,
                             dump_dir=FOLDER / "loi", login_wait=30) as s:
                try:
                    how = s.post(item["video"], item["caption"], item["privacy"] or None, auto_post=True,
                                 cover=item.get("cover") or None)
                    tags = " ".join(getattr(s, "used_tags", None) or [])   # hashtag thật sự đã chọn trên TikTok
                    cover_note = "" if not item.get("cover") or getattr(s, "cover_ok", True) is not False else \
                        " Chưa đặt được ảnh bìa (TikTok tự chọn bìa)."
                except Exception:
                    try:                                      # ảnh màn hình lúc lỗi: gửi kèm tin Telegram
                        shot["path"] = s.dump(f"dong_{line}")
                    except Exception:                         # chụp hỏng thì thôi, đừng che mất lỗi thật
                        pass
                    raise
        except tiktokpost.Stopped:
            self._set(line, tp.FAIL, "Đã bấm Dừng giữa lúc đăng: mở TikTok kiểm tra trước khi đăng lại.")
            self.notify(f"⏹ Đã dừng giữa lúc đăng TikTok (dòng {line}): mở TikTok kiểm tra.\n{self._about(item)}")
            raise
        except tiktokpost.BrowserFatal as e:
            self._mark_login(False, str(e)[:120])
            self._set(line, tp.FAIL, str(e))
            with self.lock:
                self.data["running"] = False
                self.store.save(self.data)
            self.message = f"Lịch đã tạm dừng: {e}"
            self.notify(f"⏸ Lịch đăng TikTok đã TẠM DỪNG (dòng {line}): {e}\nVào tab 8 xử lý rồi bấm 'Bắt đầu chạy lịch'.",
                        shot["path"])
            raise
        except Exception as e:
            self._set(line, tp.FAIL, str(e))
            self.notify(f"❌ Lỗi đăng TikTok (dòng {line}): {e}\n{self._about(item)}", shot["path"])
            raise
        self._mark_login(True, "")
        self.store.remember(item["video"], item)
        self._set(line, tp.DONE, f"Đã đăng lúc {tp.show_time(self.clock())}" +
                  ("" if how == "posted" else " (bạn tự bấm Đăng)") + (f". Hashtag đã chọn: {tags}" if tags else "") + cover_note)
        with self.lock:
            left = sum(1 for i in self.data["rows"] if i["status"] == tp.WAIT)
            nxt = tp.upcoming(self.data["rows"])
        tail = (f"Còn {left} video chờ, kế tiếp lúc {tp.show_time(datetime.fromisoformat(nxt['when']))}." if nxt
                else "🏁 Đã đăng hết lịch.")
        used = (f"\n#️⃣ Hashtag đã chọn: {tags}" if tags else "") + (f"\n🖼{cover_note}" if cover_note else "")
        self.notify(f"✅ Đã đăng TikTok (dòng {line}) lúc {tp.show_time(self.clock())}\n{self._about(item)}{used}\n{tail}")
        return dict(message=f"Đã đăng dòng {line} lên TikTok.")

    def make(self, folder, start, times, tags="", privacy="", translate=True, limit=0, load=True):
        """Job 'Tạo lịch từ thư mục': đọc tiêu đề gốc của từng video, dịch sang tiếng Việt, xếp giờ đăng, ghi file
        Excel (tải về được) và nạp luôn vào bảng (chưa chạy) nếu lịch đang không chạy."""
        path = resolve(folder)
        out = FOLDER / "lich_tu_thu_muc.xlsx"
        with self.lock:
            if self.data["running"] or self.sheet.configured:     # lịch lấy từ Google Sheet: chỉ tạo file để dán vào
                load = False

        def fn(job):
            cfg = dict(folder=path, out=out, rel=relative, start=start, times=times, tags=tags, privacy=privacy,
                       translate=translate, limit=limit, known_file=config.APP_DIR / "hashtags.json",
                       api_key=os.environ.get("ANTHROPIC_API_KEY", ""), clock=self.clock(),
                       skip=set(self.store.history()))
            res = tp.make_plan(cfg, job.log, job.prog, job.stop)
            msg = f"Đã tạo lịch {res['count']} video ({res['first']} → {res['last']})."
            if load:
                self.load_excel(out, f"Tạo từ thư mục {relative(path)}")
                job.log("Đã nạp lịch vào bảng ở tab 8 (chưa chạy). Xem lại, sửa nếu cần rồi bấm 'Bắt đầu chạy lịch'.")
            else:
                job.log("Chưa nạp vào bảng (lịch đang chạy, hoặc lịch lấy từ Google Sheet): bấm 'Tải lịch vừa tạo' "
                        "lấy file Excel, chép các dòng vào Google Sheet.")
            return dict(message=msg)
        return self.jobs.start("Tạo lịch TikTok từ thư mục", fn)

    def telegram_test(self):
        """Nút 'Gửi thử Telegram': gửi một tin thử; thiếu chat id thì liệt kê các chat vừa nhắn cho bot."""
        state = self.bot.state()
        if state == "off":
            raise RuntimeError("Chưa cài bot Telegram: thêm TELEGRAM_BOT_TOKEN và TELEGRAM_CHAT_ID vào file .env trên "
                               "server rồi chạy lại 'docker compose up -d'.")
        if state == "no_chat":
            chats = self.bot.chats()
            if not chats:
                return (f"Bot @{self.bot.bot_name()} chưa nhận tin nào. Mở Telegram, nhắn /start cho bot (hoặc thêm bot "
                        f"vào nhóm rồi nhắn một câu), rồi bấm lại nút này.")
            return ("Đã thấy các chat sau. Ghi số của chat cần nhận tin vào TELEGRAM_CHAT_ID trong .env rồi chạy lại "
                    "'docker compose up -d': " + "; ".join(f"{cid} ({name})" for cid, name in chats))
        self.bot.send(f"🔔 Tin thử từ Douyin Tool (tab Đăng TikTok) lúc {tp.show_time(self.clock())}. Từ nay mỗi lần "
                      f"đăng xong / lỗi / lỡ giờ sẽ báo về đây.")
        return "Đã gửi tin thử. Mở Telegram xem đã nhận chưa."

    def _mark_login(self, ok, note):
        state = dict(ok=bool(ok), at=tp.show_time(self.clock()), note=note)
        with self.lock:
            self.login_state = state
            self.data["login"] = state
            self.store.save(self.data)

    def check_login(self):
        """Job 'Kiểm tra đăng nhập TikTok': mở TikTok Studio, vào được trang đăng video là đã đăng nhập. Không đăng gì.
        Mở xong để Chrome thêm 15 giây cho bạn xem qua 'Mở màn hình Chrome'."""
        def fn(job):
            job.log("Mở TikTok Studio để kiểm tra đăng nhập (không đăng gì)...")
            try:
                with self.Studio(self.profile, job.log, job.stop, channel=config.BROWSER_CHANNEL,
                                 dump_dir=FOLDER / "loi", login_wait=30) as s:
                    s.open_upload()
                    job.log("✅ ĐÃ ĐĂNG NHẬP: vào được trang đăng video. Chrome mở thêm 15 giây (bấm 'Mở màn hình Chrome' "
                            "để xem) rồi tự đóng.")
                    s.page.wait_for_timeout(15000)
            except tiktokpost.BrowserFatal:
                self._mark_login(False, "Chưa đăng nhập: bấm 'Đăng nhập TikTok'.")
                job.log("❌ CHƯA ĐĂNG NHẬP: TikTok không cho vào trang đăng video. Bấm 'Đăng nhập TikTok' rồi đăng nhập "
                        "trong 'Mở màn hình Chrome'.")
                return dict(message="Chưa đăng nhập TikTok trên server.")
            self._mark_login(True, "")
            return dict(message="Đã đăng nhập TikTok trên server.")
        return self.jobs.start("Kiểm tra đăng nhập TikTok", fn)

    def login(self):
        """Job mở Chrome tới TikTok Studio, chờ bạn đăng nhập qua 'Màn hình Chrome' (tối đa 10 phút)."""
        def fn(job):
            job.log("Mở Chrome tới TikTok Studio. Bấm 'Mở màn hình Chrome' để đăng nhập (chọn 'Use QR code' / "
                    "'Sử dụng mã QR' rồi quét bằng app TikTok).")
            with self.Studio(self.profile, job.log, job.stop, channel=config.BROWSER_CHANNEL,
                             dump_dir=FOLDER / "loi") as s:
                s.open_upload()
                job.log("Đã đăng nhập TikTok. Chrome sẽ đóng sau 3 giây.")
                self._mark_login(True, "")
                s.page.wait_for_timeout(3000)
            self.message = ""
            return dict(message="Đã đăng nhập TikTok trên server.")
        return self.jobs.start("Đăng nhập TikTok", fn)

    def loop(self):
        while True:
            try:
                self._auto_sync()
                self.tick()
            except Exception as e:                            # không để vòng lịch chết vì một lỗi lẻ
                self.message = f"Lỗi lịch: {e}"
            time.sleep(TICK)

    def start_thread(self):
        threading.Thread(target=self.loop, daemon=True, name="tiktok-lich").start()
        return self
