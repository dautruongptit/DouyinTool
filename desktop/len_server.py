"""Tab "5. Lên server" của bản máy tính. Chỉ là giao diện; việc gửi do douyin_core.upload / sshupload."""
import subprocess
import threading
from pathlib import Path
from tkinter import filedialog, messagebox
import tkinter as tk
from tkinter import ttk

from douyin_core import sshupload, upload
from douyin_core.cover import cover_stream, sidecar

AUTO_TEXT = "Tải xong tự gửi lên server (thiết lập ở tab '5. Lên server')"
METHODS = (("ssh", "SSH, cổng 22 (gõ IP server)"), ("web", "Qua trang web (mã tải lên)"))
HINTS = {
    "ssh": "Gửi video kèm ảnh bìa thẳng vào ổ đĩa server qua SSH; server không cần cài thêm gì. Lần đầu: gõ IP server, "
           "bấm 'Cài khóa SSH (lần đầu)', gõ mật khẩu server trong cửa sổ đen hiện ra, rồi bấm 'Kiểm tra kết nối'.",
    "web": "Gửi qua bản web. Lần đầu: gõ địa chỉ trang web, đăng nhập web bằng tài khoản quản trị, vào tab '1b. Video "
           "lẻ' mở mục 'Gửi video từ tool máy tính', chép mã rồi dán vào ô 'Mã tải lên' (không phải mật khẩu web).",
}


class UploadTab:
    def __init__(self, frame, app, settings):
        """app: đối tượng có log, prog, stop, call (chạy ở luồng giao diện), start_worker, buttons, MainButton, hint,
        open_path, auto (ô tích "tự gửi", dùng chung với tab 1 và 1b)."""
        self.app = app
        self.videos = []
        self.method = tk.StringVar(frame, value=settings.get("up_method") or "ssh")
        self.url = tk.StringVar(frame, value=settings.get("up_url", ""))
        self.user = tk.StringVar(frame, value=settings.get("up_user") or sshupload.DEFAULT_USER)
        self.root = tk.StringVar(frame, value=settings.get("up_root") or sshupload.DEFAULT_ROOT)
        self.token = tk.StringVar(frame, value=settings.get("up_token", ""))
        self.folder = tk.StringVar(frame, value=settings.get("up_folder") or upload.DEFAULT_FOLDER)
        self.auto = app.auto
        frame.columnconfigure(1, weight=1)
        frame.rowconfigure(10, weight=1)

        self.help = app.hint(frame, "")
        self.help.grid(row=0, column=0, columnspan=2, sticky="ew")

        def field(row, text):
            """Một hàng "nhãn: khung" -> (nhãn, khung), để ẩn / hiện theo cách gửi."""
            label = ttk.Label(frame, text=text)
            label.grid(row=row, column=0, sticky="w", padx=(0, 8), pady=3)
            line = ttk.Frame(frame)
            line.grid(row=row, column=1, sticky="ew", pady=3)
            return label, line

        _, line = field(1, "Cách gửi:")
        for value, text in METHODS:
            b = ttk.Radiobutton(line, text=text, value=value, variable=self.method, command=self.show_method)
            b.pack(side="left", padx=(0, 14))
            app.buttons.append(b)

        _, line = field(2, "Địa chỉ server:")
        ttk.Entry(line, textvariable=self.url).pack(side="left", fill="x", expand=True)
        b = ttk.Button(line, text="Kiểm tra kết nối", command=self.check)
        b.pack(side="left", padx=(6, 0))
        app.buttons.append(b)

        user = field(3, "Tài khoản SSH:")
        ttk.Entry(user[1], textvariable=self.user, width=18).pack(side="left")
        b = ttk.Button(user[1], text="Cài khóa SSH (lần đầu)", command=self.setup_key)
        b.pack(side="left", padx=(8, 0))
        app.buttons.append(b)
        root = field(4, "Ổ video trên server:")
        ttk.Entry(root[1], textvariable=self.root).pack(side="left", fill="x", expand=True)
        token = field(5, "Mã tải lên:")
        ttk.Entry(token[1], textvariable=self.token, show="•").pack(side="left", fill="x", expand=True)
        self.rows = dict(ssh=user + root, web=token)

        _, line = field(6, "Thư mục trên server:")
        self.folders = ttk.Combobox(line, textvariable=self.folder, values=[upload.DEFAULT_FOLDER], width=28,
                                    state="readonly")
        self.folders.pack(side="left")
        ttk.Label(line, text="(mặc định video_le; bấm 'Kiểm tra kết nối' để thấy các thư mục khác)",
                  foreground="#666").pack(side="left", padx=8)

        self.status = ttk.Label(frame, text="", foreground="#666")
        self.status.grid(row=7, column=0, columnspan=2, sticky="w")
        ttk.Checkbutton(frame, text="Tải xong ở tab 1 / 1b thì tự gửi lên server",
                        variable=self.auto).grid(row=8, column=0, columnspan=2, sticky="w", pady=(2, 6))
        self.show_method()

        bar = ttk.Frame(frame)
        bar.grid(row=9, column=0, columnspan=2, sticky="w", pady=(0, 4))
        for text, command in (("Thêm video...", self.pick_files), ("Thêm cả thư mục...", self.pick_folder),
                              ("Bỏ dòng chọn", self.remove), ("Xóa danh sách", self.clear)):
            b = ttk.Button(bar, text=text, command=command)
            b.pack(side="left", padx=(0, 6))
            app.buttons.append(b)

        box = ttk.Frame(frame)
        box.grid(row=10, column=0, columnspan=2, sticky="nsew")
        box.columnconfigure(0, weight=1)
        box.rowconfigure(0, weight=1)
        columns = (("name", "Video", 360), ("cover", "Ảnh bìa", 90), ("size", "Dung lượng", 90), ("dir", "Thư mục", 320))
        tree = self.tree = ttk.Treeview(box, columns=[c[0] for c in columns], show="headings", height=4)
        for key, title, width in columns:
            tree.heading(key, text=title)
            tree.column(key, width=width, stretch=key in ("name", "dir"))
        scroll = ttk.Scrollbar(box, command=tree.yview)
        tree.configure(yscrollcommand=scroll.set)
        tree.grid(row=0, column=0, sticky="nsew")
        scroll.grid(row=0, column=1, sticky="ns")
        tree.bind("<Double-1>", lambda e: self.open_selected())

        row = ttk.Frame(frame)
        row.grid(row=11, column=0, columnspan=2, sticky="w", pady=(8, 0))
        b = app.MainButton(row, text="Gửi lên server", command=self.send)
        b.pack(side="left")
        app.buttons.append(b)
        self.count = ttk.Label(row, text="", foreground="#666")
        self.count.pack(side="left", padx=12)
        self.covers = {}                                     # video -> chữ ở cột "Ảnh bìa" (khỏi gọi ffprobe lại)
        self.refresh()

    # ------------------------------------------------------------------ danh sách
    def add(self, paths):
        added = 0
        for p in map(Path, paths):
            if p.is_file() and p.suffix.lower() in upload.VIDEO_EXT and p not in self.videos:
                self.videos.append(p)
                added += 1
        self.refresh()
        return added

    def pick_files(self):
        found = filedialog.askopenfilenames(filetypes=[("Video", "*.mp4 *.mov *.mkv *.webm"), ("Mọi file", "*.*")])
        if found:
            self.app.log(f"Đã thêm {self.add(found)} video vào danh sách gửi.")

    def pick_folder(self):
        folder = filedialog.askdirectory()
        if folder:
            try:
                found = upload.find_videos(folder)
            except OSError as e:
                messagebox.showerror("Không đọc được thư mục", str(e))
                return
            self.app.log(f"Thư mục có {len(found)} video, thêm mới {self.add(found)}.")

    def selected(self):
        return [self.videos[int(i)] for i in self.tree.selection()]

    def open_selected(self):
        chosen = self.selected()
        if chosen:
            self.app.open_path(str(chosen[0]))

    def remove(self):
        gone = set(self.selected())
        self.videos = [v for v in self.videos if v not in gone]
        self.tree.selection_set(())
        self.refresh()

    def clear(self):
        self.videos = []
        self.refresh()

    def find_covers(self, videos):
        """(luồng nền) Điền cột "Ảnh bìa": hỏi ffprobe từng file, danh sách dài mà làm ở luồng giao diện thì đơ."""
        for v in videos:
            try:
                text = "có" if sidecar(v) or cover_stream(v) is not None else "không có"
            except Exception:                                # thiếu ffmpeg / file hỏng: chỉ là cột thông tin
                text = "?"
            self.app.call(lambda v=v, text=text: self.show_cover(v, text))

    def show_cover(self, video, text):
        self.covers[video] = text
        if video in self.videos:
            self.tree.set(str(self.videos.index(video)), "cover", text)

    def refresh(self):
        self.tree.delete(*self.tree.get_children())
        unknown = [v for v in self.videos if v not in self.covers]
        total = 0
        for i, v in enumerate(self.videos):
            size = v.stat().st_size if v.is_file() else 0
            total += size
            self.tree.insert("", "end", iid=str(i), values=(
                v.name, self.covers.get(v, "..."), f"{size / 1048576:.1f} MB" if size else "mất file", v.parent.name))
        self.count.configure(text=f"{len(self.videos)} video, {total / 1048576:.1f} MB" if self.videos else
                                  "Chưa có video. Bấm 'Thêm video...' hoặc kéo thả file vào cửa sổ.")
        if unknown:
            self.covers.update(dict.fromkeys(unknown, "..."))
            threading.Thread(target=self.find_covers, args=(unknown,), daemon=True).start()

    # ------------------------------------------------------------------ gửi
    def show_method(self):
        method = self.method.get()
        self.help.configure(text=HINTS.get(method, ""))
        for kind, widgets in self.rows.items():
            for w in widgets:
                if kind == method:
                    w.grid()
                else:
                    w.grid_remove()
        self.status.configure(text="")

    def setup_key(self):
        try:
            command, folder = sshupload.key_setup_command(dict(url=self.url.get(), user=self.user.get().strip()))
            subprocess.Popen(command, cwd=folder, creationflags=getattr(subprocess, "CREATE_NEW_CONSOLE", 0))
        except (RuntimeError, OSError) as e:
            messagebox.showwarning("Cài khóa SSH", str(e))
            return
        self.app.log("Đã mở cửa sổ cài khóa SSH: làm theo hướng dẫn trong đó, xong bấm 'Kiểm tra kết nối'.")

    def config(self, videos):
        """Cấu hình gửi (đọc ô nhập ở luồng giao diện), hoặc None (đã báo) nếu thiếu thông tin."""
        cfg = dict(method=self.method.get(), url=self.url.get().strip(), user=self.user.get().strip(),
                   root=self.root.get().strip(), token=self.token.get().strip(),
                   folder=self.folder.get() or upload.DEFAULT_FOLDER, videos=list(videos))
        need = "url", "user" if cfg["method"] == "ssh" else "token"
        if not all(cfg[k] for k in need):
            messagebox.showwarning("Chưa thiết lập server", "Vào tab '5. Lên server', điền địa chỉ server và "
                                   + ("tài khoản SSH" if cfg["method"] == "ssh" else "mã tải lên")
                                   + ", rồi bấm 'Kiểm tra kết nối'. Chưa muốn gửi lên server thì bỏ tích 'Tải xong tự "
                                     "gửi lên server'.")
            return None
        try:
            if cfg["method"] == "ssh":
                sshupload.SshLink(cfg)                       # chỉ kiểm tra chữ đã nhập, chưa nối mạng
            else:
                upload.server_url(cfg["url"])
        except RuntimeError as e:
            messagebox.showwarning("Thông tin server", str(e))
            return None
        return cfg

    def check(self):
        cfg = self.config([])
        if not cfg:
            return
        self.status.configure(text="Đang thử kết nối...", foreground="#666")

        def work():
            try:
                info = upload.check(cfg)
            except RuntimeError as e:
                text = str(e)                                # `e` bị xóa khi ra khỏi except: giữ lại chữ
                self.app.call(lambda: self.status.configure(text="Không kết nối được.", foreground="#c92a2a"))
                raise RuntimeError(text)
            self.app.call(lambda: self.connected(info))
            return None

        self.app.start_worker(work, show_timing=False)

    def saved_token(self):
        """Chỉ lưu thứ đúng là mã tải lên: lỡ gõ mật khẩu vào ô đó thì không ghi ra đĩa."""
        text = self.token.get().strip()
        return text if upload.is_token(text) else ""

    def connected(self, info):
        found = info.get("folders") or [upload.DEFAULT_FOLDER]
        self.folders.configure(values=found)
        if self.folder.get() not in found:
            self.folder.set(found[0])
        how = f"bản web v{info['version']}" if info.get("version") else "đăng nhập SSH được, có quyền ghi"
        text = f"Kết nối được: {how}, {len(found)} thư mục."
        self.status.configure(text=text, foreground="#0a7a2f")
        self.app.log(text)

    def send(self):
        if not self.videos:
            messagebox.showwarning("Chưa có video", "Bấm 'Thêm video...' để chọn video cần gửi.")
            return
        cfg = self.config(self.videos)
        if not cfg:
            return
        app = self.app
        app.start_worker(lambda: upload.run_upload(cfg, app.log, app.prog, app.stop), lambda r: r)

    def after_download(self):
        """Gọi trước khi tải (ở luồng giao diện). Không bật tự gửi -> hàm không làm gì; bật mà thiếu thiết lập -> None
        (đã báo, đừng tải); còn lại -> hàm chạy ở luồng nền nhận danh sách file vừa tải, trả về dòng kết quả."""
        if not self.auto.get():
            return lambda videos: ""
        cfg = self.config([])
        if not cfg:
            return None
        app = self.app

        def run(videos):
            if not videos:
                return ""
            app.call(lambda: self.add(videos))               # gửi lỗi thì file vẫn nằm sẵn ở tab 5 để gửi lại
            try:
                return "\n" + upload.run_upload(dict(cfg, videos=videos), app.log, app.prog, app.stop)
            except RuntimeError as e:
                raise RuntimeError(f"Video đã tải xong, nhưng chưa gửi được lên server:\n{e}\n\n"
                                   "Video đã nằm sẵn ở tab '5. Lên server', bấm 'Gửi lên server' để gửi lại.")
        return run
