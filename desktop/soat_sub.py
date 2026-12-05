"""Cửa sổ soát phụ đề của bản máy tính: bảng Trung / Việt từng câu, sửa tại chỗ, xem khung hình, lưu .vi.srt.
Chỉ là giao diện; đọc / kiểm / ghi file do douyin_core.review làm."""
import tempfile
import tkinter as tk
from pathlib import Path
from tkinter import messagebox, ttk

from douyin_core import review
from douyin_core.compile import grab_frame


def clock(t):
    return f"{int(t) // 60}:{t % 60:04.1f}"


def one_line(text):
    return " / ".join((text or "").splitlines())


class ReviewWindow:
    def __init__(self, root, video, zh, vi, log, on_saved):
        self.video, self.zh, self.vi = Path(video), Path(zh), Path(vi)
        self.log, self.on_saved = log, on_saved
        self.rows = review.load_rows(self.zh, self.vi)
        self.stamp = self._stamp()
        self.current, self.dirty, self.photo = None, False, None

        w = self.win = tk.Toplevel(root)
        w.title(f"Soát phụ đề - {self.video.parent.name}")
        height = min(760, w.winfo_screenheight() - 120)
        w.geometry(f"1000x{height}+{max(0, (w.winfo_screenwidth() - 1000) // 2)}+20")
        w.columnconfigure(0, weight=1)
        w.rowconfigure(1, weight=1)
        w.protocol("WM_DELETE_WINDOW", self.close)

        head = ttk.Frame(w, padding=(10, 8))
        head.grid(row=0, column=0, sticky="ew")
        self.summary = ttk.Label(head)
        self.summary.pack(side="left")
        self.only_bad = tk.BooleanVar(w, value=False)
        ttk.Checkbutton(head, text="Chỉ hiện câu có vấn đề", variable=self.only_bad,
                        command=self.refill).pack(side="right")

        box = ttk.Frame(w, padding=(10, 0))
        box.grid(row=1, column=0, sticky="nsew")
        box.columnconfigure(0, weight=1)
        box.rowconfigure(0, weight=1)
        columns = (("n", "#", 40), ("time", "Giờ", 110), ("zh", "Tiếng Trung", 280), ("vi", "Tiếng Việt", 380),
                   ("note", "Vấn đề", 130))
        self.tree = ttk.Treeview(box, columns=[c[0] for c in columns], show="headings", selectmode="browse")
        for key, title, width in columns:
            self.tree.heading(key, text=title)
            self.tree.column(key, width=width, stretch=key in ("zh", "vi"))
        self.tree.tag_configure("bad", foreground="#c92a2a")
        bar = ttk.Scrollbar(box, command=self.tree.yview)
        self.tree.configure(yscrollcommand=bar.set)
        self.tree.grid(row=0, column=0, sticky="nsew")
        bar.grid(row=0, column=1, sticky="ns")
        self.tree.bind("<<TreeviewSelect>>", self.on_select)
        self.tree.bind("<Double-1>", lambda e: self.show_frame())

        edit = ttk.Frame(w, padding=10)
        edit.grid(row=2, column=0, sticky="ew")
        edit.columnconfigure(0, weight=1)
        self.source = ttk.Label(edit, wraplength=480, justify="left")
        self.source.grid(row=0, column=0, sticky="w")
        self.text = tk.Text(edit, height=3, wrap="word", font=("Segoe UI", 11), undo=True)
        self.text.grid(row=1, column=0, sticky="ew", pady=6)
        nav = ttk.Frame(edit)
        nav.grid(row=2, column=0, sticky="w")
        ttk.Button(nav, text="◀ Câu trước", command=lambda: self.step(-1)).pack(side="left")
        ttk.Button(nav, text="Câu sau ▶", command=lambda: self.step(1)).pack(side="left", padx=6)
        ttk.Button(nav, text="Xem khung hình", command=self.show_frame).pack(side="left")
        ttk.Label(edit, text="Sửa xong chuyển câu là được ghi nhận. Ctrl+Enter: sang câu sau. Ctrl+S: lưu file.",
                  foreground="#666").grid(row=3, column=0, sticky="w", pady=(6, 0))
        self.picture = ttk.Label(edit, text="(bấm 'Xem khung hình')", anchor="center", width=40)
        self.picture.grid(row=0, column=1, rowspan=4, sticky="nsew", padx=(10, 0))

        foot = ttk.Frame(w, padding=(10, 0, 10, 10))
        foot.grid(row=3, column=0, sticky="ew")
        tk.Button(foot, text="Lưu file", command=self.save, bg="#6f42c1", fg="#ffffff", activebackground="#5a32a3",
                  activeforeground="#ffffff", relief="flat", padx=18, pady=3, font=("Segoe UI", 10, "bold"),
                  cursor="hand2").pack(side="left")
        ttk.Button(foot, text="Đóng", command=self.close).pack(side="left", padx=8)
        self.status = ttk.Label(foot, foreground="#666")
        self.status.pack(side="left", padx=8)

        self.text.bind("<Control-Return>", lambda e: (self.step(1), "break")[1])
        w.bind("<Control-s>", lambda e: self.save())
        self.refill()

    def alive(self):
        return bool(self.win.winfo_exists())

    def _stamp(self):
        return self.vi.stat().st_mtime_ns if self.vi.is_file() else 0

    def _values(self, i):
        r = self.rows[i]
        return (i + 1, f"{clock(r['start'])} → {clock(r['end'])}", one_line(r["zh"]), one_line(r["vi"]), review.problem(r))

    def count(self):
        bad = sum(1 for r in self.rows if review.problem(r))
        self.summary.config(text=f"{len(self.rows)} câu   •   {bad} câu có vấn đề")

    def refill(self):
        self.commit()
        keep = self.current
        self.current = None
        self.tree.delete(*self.tree.get_children())
        for i, r in enumerate(self.rows):
            bad = bool(review.problem(r))
            if bad or not self.only_bad.get():
                self.tree.insert("", "end", iid=str(i), values=self._values(i), tags=("bad",) if bad else ())
        shown = self.tree.get_children()
        if shown:
            self.select(str(keep) if keep is not None and str(keep) in shown else shown[0])
        else:
            self.source.config(text="Không có câu nào cần sửa." if self.rows else "Chưa có câu nào.")
            self.text.delete("1.0", "end")
        self.count()

    def select(self, iid):
        self.tree.selection_set(iid)
        self.tree.see(iid)
        self.load(int(iid))

    def on_select(self, _=None):
        chosen = self.tree.selection()
        if chosen and int(chosen[0]) != self.current:
            self.commit()
            self.load(int(chosen[0]))

    def load(self, i):
        self.current = i
        r = self.rows[i]
        self.source.config(text=f"Câu {i + 1}  ({clock(r['start'])}):  {one_line(r['zh']) or '(không có câu Trung)'}")
        self.text.delete("1.0", "end")
        self.text.insert("1.0", r["vi"] or "")
        self.text.edit_reset()

    def commit(self):
        """Ghi chữ đang sửa vào câu đang chọn (chưa ghi ra file)."""
        i = self.current
        if i is None:
            return
        old, new = self.rows[i]["vi"], self.text.get("1.0", "end-1c").strip()
        if old is None and not new:
            return
        if new == (old or "").strip() and old is not None:
            return
        self.rows[i]["vi"] = new
        self.dirty = True
        if self.tree.exists(str(i)):
            self.tree.item(str(i), values=self._values(i), tags=("bad",) if review.problem(self.rows[i]) else ())
        self.status.config(text="Có thay đổi chưa lưu.", foreground="#d9480f")
        self.count()

    def step(self, direction):
        self.commit()
        shown = self.tree.get_children()
        if not shown:
            return
        at = shown.index(str(self.current)) if str(self.current) in shown else 0
        self.select(shown[max(0, min(len(shown) - 1, at + direction))])
        self.text.focus_set()

    def show_frame(self):
        if self.current is None:
            return
        r = self.rows[self.current]
        png = Path(tempfile.gettempdir()) / "douyin_tool_soat.png"
        try:
            from PIL import Image, ImageTk
            if not grab_frame(self.video, (r["start"] + r["end"]) / 2, png, max_w=480):
                raise RuntimeError("không lấy được khung hình")
            with Image.open(png) as im:
                im.thumbnail((440, 250))
                self.photo = ImageTk.PhotoImage(im, master=self.win)
            self.picture.config(image=self.photo, text="", width=0)
        except Exception as e:
            self.picture.config(image="", text=f"Không xem được khung hình: {e}")

    def save(self):
        """Ghi file .vi.srt. Trả True nếu đã lưu."""
        self.commit()
        if self._stamp() != self.stamp and not messagebox.askyesno(
                "File đã thay đổi", "File sub Việt đã bị thay đổi từ lúc mở cửa sổ này.\n\nVẫn ghi đè? (bản đó giữ .bak)",
                parent=self.win):
            return False
        try:
            count = review.save_rows(self.vi, self.rows)
        except (OSError, RuntimeError) as e:
            messagebox.showerror("Không lưu được", str(e), parent=self.win)
            return False
        self.dirty, self.stamp = False, self._stamp()
        self.status.config(text=f"Đã lưu {count} câu.", foreground="#0a7a2f")
        self.log(f"Soát sub: đã lưu {count} câu vào {self.vi.name}")
        self.on_saved(self.vi)
        return True

    def confirm_close(self):
        """Hỏi lưu nếu còn thay đổi. Trả True nếu được phép đóng."""
        if not self.alive():
            return True
        self.commit()
        if not self.dirty:
            return True
        answer = messagebox.askyesnocancel("Lưu thay đổi?", f"Lưu các câu vừa sửa vào {self.vi.name[-40:]}?",
                                           parent=self.win)
        if answer is None:
            return False
        return self.save() if answer else True

    def close(self):
        if self.confirm_close() and self.alive():
            self.win.destroy()
