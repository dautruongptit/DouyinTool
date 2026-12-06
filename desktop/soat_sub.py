"""Cửa sổ soát phụ đề của bản máy tính: bảng Trung / Việt từng câu, sửa tại chỗ, khung hình của câu đang chọn (lưu,
sao chép được), lưu .vi.srt. Chỉ là giao diện; đọc / kiểm / ghi file do douyin_core.review làm."""
import io
import os
import sys
import tempfile
import threading
import tkinter as tk
from pathlib import Path
from tkinter import messagebox, ttk

from douyin_core import review
from douyin_core.compile import grab_frame


def clock(t):
    return f"{int(t) // 60}:{t % 60:04.1f}"


def one_line(text):
    return " / ".join((text or "").splitlines())


def copy_image(path, widget):
    """Đưa ảnh vào bộ nhớ tạm của Windows để dán (Ctrl+V) vào Zalo, Paint, Photoshop... Tkinter chỉ chép được chữ nên
    phải gọi thẳng Windows (dạng ảnh DIB)."""
    if sys.platform != "win32":
        raise RuntimeError("Chỉ sao chép ảnh được trên Windows.")
    import ctypes
    from ctypes import wintypes
    from PIL import Image
    buffer = io.BytesIO()
    with Image.open(path) as im:
        im.convert("RGB").save(buffer, "BMP")
    data = buffer.getvalue()[14:]                              # bỏ phần đầu của file .bmp, còn lại đúng dạng DIB
    kernel, user = ctypes.WinDLL("kernel32"), ctypes.WinDLL("user32")
    kernel.GlobalAlloc.restype, kernel.GlobalAlloc.argtypes = wintypes.HGLOBAL, [wintypes.UINT, ctypes.c_size_t]
    kernel.GlobalLock.restype, kernel.GlobalLock.argtypes = ctypes.c_void_p, [wintypes.HGLOBAL]
    kernel.GlobalUnlock.argtypes = kernel.GlobalFree.argtypes = [wintypes.HGLOBAL]
    user.OpenClipboard.argtypes = [wintypes.HWND]
    user.SetClipboardData.restype, user.SetClipboardData.argtypes = wintypes.HANDLE, [wintypes.UINT, wintypes.HANDLE]
    handle = kernel.GlobalAlloc(0x0002, len(data))            # GMEM_MOVEABLE
    if not handle:
        raise RuntimeError("Không đủ bộ nhớ để sao chép ảnh.")
    ctypes.memmove(kernel.GlobalLock(handle), data, len(data))
    kernel.GlobalUnlock(handle)
    if not user.OpenClipboard(widget.winfo_id()):
        kernel.GlobalFree(handle)
        raise RuntimeError("Bộ nhớ tạm đang bị chương trình khác giữ. Thử lại.")
    try:
        user.EmptyClipboard()
        if not user.SetClipboardData(8, handle):                 # CF_DIB; thành công thì Windows giữ luôn vùng nhớ
            kernel.GlobalFree(handle)
            raise RuntimeError("Windows không nhận ảnh vào bộ nhớ tạm.")
    finally:
        user.CloseClipboard()


class ReviewWindow:
    def __init__(self, root, video, zh, vi, log, on_saved):
        self.video, self.zh, self.vi = Path(video), Path(zh), Path(vi)
        self.log, self.on_saved = log, on_saved
        self.rows = review.load_rows(self.zh, self.vi)
        self.stamp = self._stamp()
        self.current, self.dirty, self.photo = None, False, None
        self.cleared = []                                    # câu đã bỏ đánh dấu nghi ngờ, chờ lưu
        self.shown_frame, self.pending = None, None          # câu đang có khung hình; lịch lấy khung hình

        w = self.win = tk.Toplevel(root)
        w.title(f"Soát phụ đề - {self.video.parent.name}")
        sw, sh = w.winfo_screenwidth(), w.winfo_screenheight()
        width, height = min(1320, sw - 40), min(920, sh - 110)
        w.geometry(f"{width}x{height}+{max(0, (sw - width) // 2)}+10")
        # khung hình to theo màn hình (16:9)
        self.frame_w, self.frame_h = (640, 360) if width >= 1250 and height >= 800 else (480, 270)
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
        self.tree.tag_configure("fast", foreground="#d9480f")
        self.tree.tag_configure("doubt", foreground="#6f42c1")
        bar = ttk.Scrollbar(box, command=self.tree.yview)
        self.tree.configure(yscrollcommand=bar.set)
        self.tree.grid(row=0, column=0, sticky="nsew")
        bar.grid(row=0, column=1, sticky="ns")
        self.tree.bind("<<TreeviewSelect>>", self.on_select)
        self.tree.bind("<Double-1>", lambda e: self.zoom() if self.tree.identify_row(e.y) else None)
        self.tree.bind("<Control-c>", lambda e: self.copy("zh"))
        self.menu = tk.Menu(w, tearoff=False)
        self.menu.add_command(label="Chép tiếng Trung (câu này)", command=lambda: self.copy("zh"))
        self.menu.add_command(label="Chép tiếng Việt (câu này)", command=lambda: self.copy("vi"))
        self.menu.add_command(label="Chép tiếng Trung của mọi câu đang hiện", command=lambda: self.copy("zh", True))
        self.tree.bind("<Button-3>", self.popup)

        edit = ttk.Frame(w, padding=10)
        edit.grid(row=2, column=0, sticky="ew")
        edit.columnconfigure(0, weight=1)
        left = ttk.Frame(edit)
        left.grid(row=0, column=0, sticky="nsew")
        left.columnconfigure(0, weight=1)
        self.title = ttk.Label(left, font=("Segoe UI", 10, "bold"))
        self.title.grid(row=0, column=0, columnspan=2, sticky="w")
        ttk.Label(left, text="Tiếng Trung (tool đọc sai thì sửa ngay ở đây; bôi đen rồi Ctrl+C):", foreground="#666").grid(
            row=1, column=0, columnspan=2, sticky="w", pady=(6, 0))
        self.chinese = tk.StringVar(w)
        self.source = ttk.Entry(left, textvariable=self.chinese, state="readonly", font=("Segoe UI", 13))
        self.source.grid(row=2, column=0, sticky="ew", pady=2)
        ttk.Button(left, text="Chép", width=7, command=lambda: self.copy("zh")).grid(row=2, column=1, padx=(6, 0))
        ttk.Label(left, text="Tiếng Việt:", foreground="#666").grid(row=3, column=0, sticky="w", pady=(6, 0))
        self.text = tk.Text(left, height=3, width=30, wrap="word", font=("Segoe UI", 13), undo=True)
        self.text.grid(row=4, column=0, columnspan=2, sticky="ew", pady=2)
        self.why = ttk.Label(left, wraplength=500, justify="left")
        self.why.grid(row=5, column=0, columnspan=2, sticky="ew", pady=(4, 6))
        self.why.bind("<Configure>", lambda e: self.why.configure(wraplength=max(200, e.width - 4)))
        nav = ttk.Frame(left)
        nav.grid(row=6, column=0, columnspan=2, sticky="w")
        ttk.Button(nav, text="◀ Câu trước", command=lambda: self.step(-1)).pack(side="left")
        ttk.Button(nav, text="Câu sau ▶", command=lambda: self.step(1)).pack(side="left", padx=6)
        self.dismiss_btn = ttk.Button(nav, text="Bỏ đánh dấu", command=self.dismiss, state="disabled")
        self.dismiss_btn.pack(side="left")
        ttk.Label(left, text="Sửa xong chuyển câu là được ghi nhận. Ctrl+Enter: sang câu sau. Ctrl+S: lưu file. "
                             "Ảnh: bấm để phóng to, chuột phải để lưu hoặc sao chép.", wraplength=560, justify="left",
                  foreground="#666").grid(row=7, column=0, columnspan=2, sticky="w", pady=(6, 0))
        holder = tk.Frame(edit, width=self.frame_w, height=self.frame_h, bg="#222222")
        holder.grid(row=0, column=1, sticky="n", padx=(10, 0))
        holder.pack_propagate(False)                          # khung giữ nguyên cỡ, bố cục không nhảy
        self.picture = tk.Label(holder, text="Đang lấy khung hình...", bg="#222222", fg="#dddddd", cursor="hand2")
        self.picture.pack(fill="both", expand=True)
        self.picture.bind("<Button-1>", lambda e: self.zoom())
        self.picture.bind("<Button-3>", lambda e: self.picture_menu(e, self.current, self.win))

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

    def _tags(self, i):
        issue = review.problem(self.rows[i])
        return () if not issue else (({"Chữ hiện nhanh": "fast", review.DOUBT: "doubt"}.get(issue, "bad"),))

    def count(self):
        bad = sum(1 for r in self.rows if review.problem(r))
        self.summary.config(text=f"{len(self.rows)} câu   •   {bad} câu có vấn đề")

    def refill(self):
        self.commit()
        keep = self.current
        self.current = None
        self.tree.delete(*self.tree.get_children())
        for i, r in enumerate(self.rows):
            if review.problem(r) or not self.only_bad.get():
                self.tree.insert("", "end", iid=str(i), values=self._values(i), tags=self._tags(i))
        shown = self.tree.get_children()
        if shown:
            self.select(str(keep) if keep is not None and str(keep) in shown else shown[0])
        else:
            self.title.config(text="Không có câu nào cần sửa." if self.rows else "Chưa có câu nào.")
            self.chinese.set("")
            self.source.config(state="readonly")
            self.why.config(text="")
            self.dismiss_btn.config(state="disabled")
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
        self.title.config(text=f"Câu {i + 1}   ({clock(r['start'])} → {clock(r['end'])})")
        self.chinese.set(one_line(r["zh"]))
        self.source.config(state="normal" if review.editable_zh(r) else "readonly")
        self.text.delete("1.0", "end")
        self.text.insert("1.0", r["vi"] or "")
        self.text.edit_reset()
        self.explain()
        if self.shown_frame != i:                            # chọn câu nào hiện khung hình câu đó
            if self.pending:
                self.win.after_cancel(self.pending)
            self.pending = self.win.after(150, self.show_frame)      # lướt nhanh qua nhiều câu thì chỉ lấy câu dừng lại

    def explain(self):
        r = self.rows[self.current]
        issue = review.problem(r)
        color = {"": "#666", "Chữ hiện nhanh": "#d9480f", review.DOUBT: "#6f42c1"}.get(issue, "#c92a2a")
        self.why.config(text=(f"{issue}. " if issue else "") + review.explain(r), foreground=color)
        self.dismiss_btn.config(state="normal" if r.get("doubt") else "disabled")

    def popup(self, event):
        row = self.tree.identify_row(event.y)
        if row:
            self.select(row)
        self.menu.tk_popup(event.x_root, event.y_root)

    def copy(self, key, everything=False):
        """Chép tiếng Trung / tiếng Việt của câu đang chọn (hoặc mọi câu đang hiện, mỗi câu một dòng)."""
        self.commit()
        if everything:
            chosen = [int(i) for i in self.tree.get_children()]
        else:
            chosen = [] if self.current is None else [self.current]
        text = "\n".join(one_line(self.rows[i][key]) for i in chosen if self.rows[i][key])
        if not text:
            self.status.config(text="Không có chữ để chép.", foreground="#666")
            return
        self.win.clipboard_clear()
        self.win.clipboard_append(text)
        self.status.config(text=f"Đã chép {len(text.splitlines())} câu vào bộ nhớ tạm.", foreground="#0a7a2f")

    def commit(self):
        """Ghi chữ đang sửa vào câu đang chọn (chưa ghi ra file)."""
        i = self.current
        if i is None:
            return
        row = self.rows[i]
        zh, vi = self.chinese.get().strip(), self.text.get("1.0", "end-1c").strip()
        new_zh = review.editable_zh(row) and zh and zh != one_line(row["zh"]).strip()
        new_vi = vi != (row["vi"] or "").strip() if row["vi"] is not None else bool(vi)
        if not (new_zh or new_vi):
            return
        self._clear_doubt(i)                                 # đã sửa câu này tức là đã xem
        if new_zh:
            row["zh"] = zh.replace(" / ", "\n")
        if new_vi:
            row["vi"] = vi
        self._changed(i)

    def dismiss(self):
        """Người dùng xem rồi, chữ đọc đúng: bỏ đánh dấu nghi ngờ của câu đang chọn."""
        self.commit()
        i = self.current
        if i is not None and self.rows[i].get("doubt"):
            self._clear_doubt(i)
            self._changed(i)

    def _clear_doubt(self, i):
        if self.rows[i].pop("doubt", None):
            self.cleared.append(dict(self.rows[i]))          # giữ chữ Trung lúc đang đánh dấu

    def _changed(self, i):
        self.dirty = True
        if self.tree.exists(str(i)):
            self.tree.item(str(i), values=self._values(i), tags=self._tags(i))
        if i == self.current:
            self.explain()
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

    def _grab(self, row, max_w):
        """Khung hình của câu ra một file tạm riêng; người gọi dùng xong thì xóa."""
        handle, name = tempfile.mkstemp(prefix="douyin_tool_soat_", suffix=".png")
        os.close(handle)
        if not grab_frame(self.video, review.frame_time(row), name, max_w=max_w):
            Path(name).unlink(missing_ok=True)
            raise RuntimeError("không lấy được khung hình")
        return Path(name)

    def show_frame(self):
        """Lấy khung hình của câu đang chọn (chạy nền) rồi hiện vào khung bên phải."""
        self.pending = None
        i = self.current
        if i is None:
            return
        row, result = dict(self.rows[i]), {}

        def work():                                          # luồng nền: không đụng tới giao diện
            try:
                from PIL import Image
                png = self._grab(row, self.frame_w * 2)
                try:
                    with Image.open(png) as im:
                        k = min(self.frame_w / im.width, self.frame_h / im.height)
                        result["image"] = im.resize((round(im.width * k), round(im.height * k)), Image.LANCZOS)
                finally:
                    png.unlink(missing_ok=True)
            except Exception as e:
                result["error"] = str(e)

        thread = threading.Thread(target=work, daemon=True)
        thread.start()
        self._wait_frame(thread, i, result)

    def _wait_frame(self, thread, i, result):
        if not self.alive():
            return
        if thread.is_alive():
            self.win.after(30, self._wait_frame, thread, i, result)
            return
        if i != self.current:                                # đã sang câu khác trong lúc chờ
            return
        if "image" in result:
            from PIL import ImageTk
            self.photo = ImageTk.PhotoImage(result["image"], master=self.win)
            self.picture.config(image=self.photo, text="")
            self.shown_frame = i
        else:
            self.picture.config(image="", text=f"Không xem được khung hình: {result.get('error')}")
            self.shown_frame = None

    def picture_menu(self, event, i, parent):
        """Chuột phải vào ảnh: lưu vào thư mục video, sao chép, phóng to."""
        if i is None:
            return None
        menu = tk.Menu(parent, tearoff=False)
        menu.add_command(label="Lưu ảnh vào thư mục video", command=lambda: self.save_picture(i, parent))
        menu.add_command(label="Sao chép ảnh (dán bằng Ctrl+V)", command=lambda: self.copy_picture(i, parent))
        if parent is self.win:
            menu.add_separator()
            menu.add_command(label="Phóng to", command=self.zoom)
        menu.tk_popup(event.x_root, event.y_root)
        return menu

    def save_picture(self, i, parent=None):
        try:
            dest = review.save_frame(self.video, self.rows[i])
        except (OSError, RuntimeError) as e:
            messagebox.showerror("Không lưu được ảnh", str(e), parent=parent or self.win)
            return None
        self._done(f"Đã lưu ảnh vào thư mục video: {dest.name}", parent)
        self.log(f"Đã lưu ảnh: {dest}")
        return dest

    def copy_picture(self, i, parent=None):
        try:
            png = self._grab(self.rows[i], None)             # đúng độ phân giải video
            try:
                copy_image(png, self.win)
            finally:
                png.unlink(missing_ok=True)
        except Exception as e:
            messagebox.showerror("Không sao chép được ảnh", str(e), parent=parent or self.win)
            return False
        self._done(f"Đã sao chép ảnh câu {i + 1}. Dán bằng Ctrl+V.", parent)
        return True

    def _done(self, text, parent):
        self.status.config(text=text, foreground="#0a7a2f")
        if parent not in (None, self.win):                   # đang ở cửa sổ phóng to: báo luôn trên tiêu đề của nó
            parent.title(text)

    def zoom(self):
        """Mở khung hình của câu đang chọn thật to (gần hết màn hình)."""
        if self.current is None:
            return
        try:
            from PIL import Image, ImageTk
            top = tk.Toplevel(self.win)
            top.title(f"Câu {self.current + 1} - bấm vào hình hoặc Esc để đóng, chuột phải để lưu / sao chép")
            i = self.current
            png = self._grab(self.rows[i], None)
            try:
                with Image.open(png) as im:
                    im = im.convert("RGB")
                    im.thumbnail((top.winfo_screenwidth() - 80, top.winfo_screenheight() - 160), Image.LANCZOS)
                    photo = ImageTk.PhotoImage(im, master=top)
            finally:
                png.unlink(missing_ok=True)
            label = ttk.Label(top, image=photo, cursor="hand2")
            label.image = photo
            label.pack()
            label.bind("<Button-1>", lambda e: top.destroy())
            label.bind("<Button-3>", lambda e: self.picture_menu(e, i, top))
            top.bind("<Escape>", lambda e: top.destroy())
            top.geometry(f"+40+20")
            top.focus_set()
        except Exception as e:
            messagebox.showerror("Không xem được khung hình", str(e), parent=self.win)

    def save(self):
        """Ghi file .vi.srt (và sub Trung nếu có sửa chữ Trung). Trả True nếu đã lưu."""
        self.commit()
        if not self.dirty and not any(r["vi"] is not None for r in self.rows):
            self.status.config(text="Không có gì cần lưu.", foreground="#666")
            return True
        if self._stamp() != self.stamp and not messagebox.askyesno(
                "File đã thay đổi", "File sub Việt đã bị thay đổi từ lúc mở cửa sổ này.\n\nVẫn ghi đè? (bản đó giữ .bak)",
                parent=self.win):
            return False
        try:
            fixed = review.save_zh(self.zh, self.rows)
            translated = any(r["vi"] is not None for r in self.rows)
            count = review.save_rows(self.vi, self.rows) if translated or not (fixed or self.cleared) else 0
            if self.cleared:
                review.clear_doubts(self.zh, self.cleared)
                self.cleared = []
        except (OSError, RuntimeError) as e:
            messagebox.showerror("Không lưu được", str(e), parent=self.win)
            return False
        self.dirty, self.stamp = False, self._stamp()
        done = ([f"{count} câu tiếng Việt"] if count else []) + ([f"{fixed} câu tiếng Trung đã sửa"] if fixed else [])
        text = "Đã lưu " + (" và ".join(done) or "dấu đã bỏ") + "."
        self.status.config(text=text, foreground="#0a7a2f")
        self.log(f"Soát sub: {text} ({self.video.name})")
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
