"""Phần hashtag và báo cáo dưới bảng danh sách ở tab 1. Chỉ là giao diện; việc làm do douyin_core."""
import tkinter as tk
from datetime import datetime
from tkinter import messagebox, ttk

from douyin_core import hashtags, report
from douyin_core.douyin import channel_dir


class ReportTools:
    def __init__(self, app):
        """app: root, log, prog, stop, call, start_worker, buttons, MainButton, known_file, open_file,
        result() -> dict danh sách hoặc None, shown() -> video đang hiện trong bảng (đúng thứ tự),
        picked() -> video đang bôi đen, downloaded() -> ID video đã tải, save_dir() -> thư mục lưu, by_channel(),
        changed() -> vẽ lại bảng sau khi bản dịch đổi."""
        self.app = app

    def known(self):
        return hashtags.load_known(self.app.known_file)

    def build(self, frame):
        """Hàng nút hashtag."""
        app = self.app
        ttk.Label(frame, text="Hashtag:", font=("Segoe UI", 9, "bold")).pack(side="left")
        b = app.MainButton(frame, text="Dịch sang tiếng Việt", command=self.translate)
        b.pack(side="left", padx=(8, 0))
        app.buttons.append(b)
        for text, command, gap in (("Sửa bản dịch...", self.edit, 8), ("Chép để tự dịch", self.copy_ask, 4),
                                   ("Dán bản dịch", self.paste, 4), ("Chép gốc", lambda: self.copy("tags"), 16),
                                   ("Chép tiếng Việt", lambda: self.copy("tags_vi"), 4)):
            ttk.Button(frame, text=text, command=command).pack(side="left", padx=(gap, 0))

    def tags_of(self, videos):
        return [r["tag"] for r in hashtags.count_tags(videos)]

    def need(self, videos):
        """Hashtag của các video, rỗng (đã báo) nếu không có."""
        tags = self.tags_of(videos)
        if not tags:
            messagebox.showwarning("Chưa có hashtag", "Bấm '1. Lấy danh sách video' trước." if not videos else
                                   "Các video này không có hashtag.")
        return tags

    def copy(self, key, videos=None):
        """Chép hashtag (key: tags = gốc, tags_vi = tiếng Việt) của các video bôi đen, không bôi đen thì cả bảng."""
        videos = videos or self.app.picked() or self.app.shown()
        known = self.known()
        found = dict.fromkeys(t for a in videos for t in report.video_row(a, known)[key].split())
        if not found:
            messagebox.showwarning("Không có gì để chép", "Chưa có hashtag (hoặc chưa dịch): bấm 'Dịch sang tiếng Việt' trước.")
            return
        self.app.root.clipboard_clear()
        self.app.root.clipboard_append(" ".join(found))
        self.app.log(f"Đã chép {len(found)} hashtag của {len(videos)} video (cách nhau bằng dấu cách).")

    def translate(self):
        tags = self.need(self.app.shown())
        if not tags:
            return
        app = self.app

        def work():
            hashtags.translate_tags(tags, app.known_file, app.log, app.prog, app.stop)
            app.call(app.changed)
            return None

        app.start_worker(work, show_timing=False)

    def copy_ask(self):
        """Chép các hashtag chưa dịch (hết rồi thì chép cả) kèm lời nhờ dịch."""
        tags = self.need(self.app.shown())
        if not tags:
            return
        known = self.known()
        tags = [t for t in tags if not known.get(t)] or tags
        self.app.root.clipboard_clear()
        self.app.root.clipboard_append(hashtags.ask_text(tags))
        self.app.log(f"Đã chép {len(tags)} hashtag kèm lời nhờ dịch. Dán vào trang dịch, chép kết quả rồi bấm 'Dán bản dịch'.")

    def paste(self):
        try:
            text = self.app.root.clipboard_get()
        except tk.TclError:
            text = ""
        n = hashtags.apply_pasted(text, self.tags_of(self.app.shown()), self.app.known_file)
        if not n:
            messagebox.showwarning("Không đọc được bản dịch", "Chép kết quả dịch trước, mỗi dòng dạng:\n\n聊斋 = Liêu Trai")
            return
        self.app.log(f"Đã nhận bản dịch của {n} hashtag.")
        self.app.changed()

    def edit(self, videos=None):
        """Cửa sổ sửa bản dịch hashtag của các video bôi đen (không bôi đen thì cả bảng), mỗi dòng "gốc = tiếng Việt"."""
        tags = self.need(videos or self.app.picked() or self.app.shown())
        if not tags:
            return
        app, known = self.app, self.known()
        win = tk.Toplevel(app.root)
        win.title("Sửa bản dịch hashtag")
        win.transient(app.root)
        ttk.Label(win, text="Mỗi dòng: hashtag gốc = tiếng Việt. Để trống bên phải là bỏ bản dịch.").pack(
            anchor="w", padx=10, pady=(10, 4))
        text = tk.Text(win, width=64, height=min(22, max(6, len(tags) + 1)), font=("Segoe UI", 10), undo=True)
        text.pack(fill="both", expand=True, padx=10)
        text.insert("1.0", "\n".join(f"{t} = {known.get(t, '')}" for t in tags))

        def save():
            hashtags.apply_pasted(text.get("1.0", "end"), tags, app.known_file, clear=True)
            win.destroy()
            app.log("Đã lưu bản dịch hashtag.")
            app.changed()

        row = ttk.Frame(win)
        row.pack(anchor="e", padx=10, pady=10)
        app.MainButton(row, text="Lưu", command=save).pack(side="left")
        ttk.Button(row, text="Hủy", command=win.destroy).pack(side="left", padx=(8, 0))
        text.focus_set()

    def export(self):
        """Xuất đúng những dòng đang hiện ra file Excel trong thư mục lưu rồi mở lên."""
        app = self.app
        videos, res = app.shown(), app.result()
        if not videos:
            messagebox.showwarning("Chưa có danh sách", "Bấm '1. Lấy danh sách video' trước (bảng phải có ít nhất 1 dòng).")
            return
        channel = res.get("channel")
        folder = app.save_dir()
        if app.by_channel() and channel and channel.get("id"):
            folder = channel_dir(folder, channel)
        try:
            path = report.write_xlsx(f"{folder}/bao_cao_{datetime.now():%Y%m%d_%H%M%S}.xlsx",
                                     report.report_sheets(videos, self.known(), app.downloaded(), channel))
        except (OSError, RuntimeError) as e:
            messagebox.showerror("Không xuất được báo cáo", str(e))
            return
        app.log(f"Đã xuất báo cáo {len(videos)} video: {path}")
        app.open_file(str(path))
