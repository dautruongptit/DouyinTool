"""Tab "8. Đăng TikTok" của bản web: lịch đăng từ file Excel, tới giờ thì đăng qua Chrome trên màn ảo (Xvfb).
Nghiệp vụ ở douyin_core.tiktokplan (đọc / kiểm tra lịch) và douyin_core.tiktokpost (thao tác TikTok Studio).
Mỗi lần đăng là một job của JobManager (log, tiến độ, Dừng như các việc khác); đang có việc nặng thì chờ tới lượt."""
import threading
import time
from datetime import datetime
from pathlib import Path

from douyin_core import telegram, tiktokplan as tp
from douyin_core import tiktokpost

from . import config, store
from .jobs import manager

FOLDER = config.APP_DIR / "tiktok"
PROFILE = config.DATA_DIR / "tiktok_profile"          # hồ sơ Chrome riêng cho TikTok (khác hồ sơ Douyin)
TICK = 20                                             # giây giữa hai lần xem lịch


def resolve(text):
    """Ô 'Thư mục video' -> đường dẫn trong /data/media (chặn thoát ra ngoài)."""
    text = str(text).strip().replace("\\", "/")
    base = str(config.MEDIA_DIR.resolve()).replace("\\", "/")
    if text.startswith(base):                         # chép cả đường dẫn đầy đủ trên server cũng nhận
        text = text[len(base):]
    return store.safe_media_path(text.lstrip("/"))


def relative(path):
    """Đường dẫn file trên server -> đường dẫn trong media (để hiện lên trang)."""
    try:
        return Path(path).resolve().relative_to(config.MEDIA_DIR.resolve()).as_posix()
    except ValueError:
        return str(path)


class Scheduler:
    def __init__(self, folder=FOLDER, profile=PROFILE, jobs=manager, clock=tp.now, studio=tiktokpost.Studio, bot=None):
        self.store = tp.Store(folder)
        self.profile, self.jobs, self.clock, self.Studio = profile, jobs, clock, studio
        self.lock = threading.Lock()
        self.data = self.store.load()
        self.message = ""
        self.bot = bot if bot is not None else telegram.Telegram.from_env()     # báo kết quả về Telegram (nếu cài)
        self.notify = telegram.notifier(self.bot, lambda m: setattr(self, "message", m))

    def _about(self, item):
        """Mấy dòng mô tả một video cho tin nhắn Telegram."""
        return (f"{item.get('caption', '')[:300]}\n🎬 {relative(item['video']) if item.get('video') else item['folder']}\n"
                f"👁 {tp.PRIVACY_NAME.get(item.get('privacy', ''), '')}")

    # ------------------------------------------------------------ đọc / xem lịch
    def load_excel(self, path, name):
        rows = tp.read_plan(path, resolve, self.store.history(), self.clock())
        with self.lock:
            self.data = dict(rows=rows, running=False, file=name, loaded=time.strftime("%H:%M %d/%m/%Y"))
            self.store.save(self.data)
        return self.snapshot()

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
                     (tp.WAIT, tp.DONE, tp.ERROR, tp.FAIL, tp.MISSED)}
            return dict(rows=rows, running=self.data["running"], file=self.data.get("file", ""), telegram=self.bot.state(),
                        loaded=self.data.get("loaded", ""), message=self.message, count=count,
                        next=tp.show_time(datetime.fromisoformat(nxt["when"])) if nxt else "",
                        now=tp.show_time(self.clock()), logged_in=self.profile.is_dir())

    def export(self, path):
        with self.lock:
            return tp.export(self.data["rows"], path)

    # ------------------------------------------------------------ chạy lịch
    def set_running(self, on):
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
            self.data = dict(rows=[], running=False)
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
            self.notify(f"⚠️ Lỡ giờ đăng TikTok (dòng {i['line']}, hẹn {tp.show_time(datetime.fromisoformat(i['when']))}): "
                        f"không tự đăng nữa, vào tab 8 bấm 'Đăng ngay' nếu vẫn muốn.\n{self._about(i)}")
        with self.lock:
            if not item or self.jobs.busy():
                return None
        try:
            return self.post(item["line"])
        except RuntimeError:                                  # vừa có việc khác chen vào: lần sau đăng
            return None

    def post(self, line, now_=False):
        """Bắt đầu job đăng dòng `line`. now_: bấm 'Đăng ngay' (không chờ giờ)."""
        with self.lock:
            item = next((i for i in self.data["rows"] if i["line"] == line), None)
            if not item or item["status"] not in ((tp.WAIT, tp.FAIL, tp.MISSED) if now_ else (tp.WAIT,)):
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
            for i in self.data["rows"]:
                if i["line"] == line:
                    i["status"], i["note"] = status, note
            self.store.save(self.data)

    def _run(self, job, line):
        item = next(i for i in self.data["rows"] if i["line"] == line)
        job.log(f"Dòng {line}: {item['caption'][:80]}")
        job.log(f"Video: {relative(item['video'])} | Ai được xem: {tp.PRIVACY_NAME.get(item['privacy'], '')}")
        shot = {"path": None}
        try:
            with self.Studio(self.profile, job.log, job.stop, channel=config.BROWSER_CHANNEL,
                             dump_dir=FOLDER / "loi", login_wait=30) as s:
                try:
                    how = s.post(item["video"], item["caption"], item["privacy"] or None, auto_post=True)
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
        self.store.remember(item["video"], item)
        self._set(line, tp.DONE, f"Đã đăng lúc {tp.show_time(self.clock())}" +
                  ("" if how == "posted" else " (bạn tự bấm Đăng)"))
        with self.lock:
            left = sum(1 for i in self.data["rows"] if i["status"] == tp.WAIT)
            nxt = tp.upcoming(self.data["rows"])
        tail = (f"Còn {left} video chờ, kế tiếp lúc {tp.show_time(datetime.fromisoformat(nxt['when']))}." if nxt
                else "🏁 Đã đăng hết lịch.")
        self.notify(f"✅ Đã đăng TikTok (dòng {line}) lúc {tp.show_time(self.clock())}\n{self._about(item)}\n{tail}")
        return dict(message=f"Đã đăng dòng {line} lên TikTok.")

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

    def login(self):
        """Job mở Chrome tới TikTok Studio, chờ bạn đăng nhập qua 'Màn hình Chrome' (tối đa 10 phút)."""
        def fn(job):
            job.log("Mở Chrome tới TikTok Studio. Bấm 'Mở màn hình Chrome' để đăng nhập (chọn 'Use QR code' / "
                    "'Sử dụng mã QR' rồi quét bằng app TikTok).")
            with self.Studio(self.profile, job.log, job.stop, channel=config.BROWSER_CHANNEL,
                             dump_dir=FOLDER / "loi") as s:
                s.open_upload()
                job.log("Đã đăng nhập TikTok. Chrome sẽ đóng sau 3 giây.")
                s.page.wait_for_timeout(3000)
            self.message = ""
            return dict(message="Đã đăng nhập TikTok trên server.")
        return self.jobs.start("Đăng nhập TikTok", fn)

    def loop(self):
        while True:
            try:
                self.tick()
            except Exception as e:                            # không để vòng lịch chết vì một lỗi lẻ
                self.message = f"Lỗi lịch: {e}"
            time.sleep(TICK)

    def start_thread(self):
        threading.Thread(target=self.loop, daemon=True, name="tiktok-lich").start()
        return self
