"""Tab "4. Làm hàng loạt" của bản máy tính. Chỉ là giao diện; việc làm do douyin_core.batch."""
from pathlib import Path
from tkinter import filedialog, messagebox
import tkinter as tk
from tkinter import ttk

from douyin_core import batch, workspace
from douyin_core.subtitles import has_nvidia

KINDS = {"Sub + thuyết minh": (True, True), "Chỉ sub": (True, False), "Chỉ thuyết minh": (False, True)}
OUTPUT_NAMES = {"both": "sub+TM", "sub": "sub", "dub": "TM"}


class BatchTab:
    def __init__(self, frame, app):
        """app: đối tượng có root, log, prog, stop, call (chạy ở luồng giao diện), start_worker, busy(), buttons,
        MainButton, hint, options() (tùy chọn của tab 3, None nếu sai), has_voice(), review(video), open_path,
        open_in_tab3(video), moved(old, new), music_gate (BooleanVar), music_path (StringVar), music_row(parent), music_cfg(), refresh_music()."""
        self.app = app
        self.videos, self.notes = [], {}
        frame.columnconfigure(0, weight=1)
        frame.rowconfigure(2, weight=1)

        app.hint(frame, "Chọn nhiều video, bấm 'Chuẩn bị' (gom thư mục, tạo sub tiếng Trung, cắt ảnh thẻ, dịch), soát lại "
                        "sub, rồi 'Xuất tất cả'. Font, cỡ chữ, giọng đọc... lấy theo tab 3. Video có ảnh thẻ đã dịch "
                        "(…_the_vi) trong thư mục thì được chèn tự động.").grid(row=0, column=0, sticky="ew")
        bar = ttk.Frame(frame)
        bar.grid(row=1, column=0, sticky="w", pady=(6, 4))
        for text, command in (("Thêm video...", self.pick_files), ("Thêm cả thư mục...", self.pick_folder),
                              ("Bỏ dòng chọn", self.remove), ("Xóa danh sách", self.clear)):
            b = ttk.Button(bar, text=text, command=command)
            b.pack(side="left", padx=(0, 6))
            app.buttons.append(b)

        box = ttk.Frame(frame)
        box.grid(row=2, column=0, sticky="nsew")
        box.columnconfigure(0, weight=1)
        box.rowconfigure(0, weight=1)
        columns = (("name", "Video", 220), ("zh", "Sub Trung", 70), ("vi", "Sub Việt", 100), ("card", "Thẻ mở đầu", 90),
                   ("out", "Đã xuất", 70), ("note", "Kết quả", 280))
        tree = self.tree = ttk.Treeview(box, columns=[c[0] for c in columns], show="headings", height=7)
        for key, title, width in columns:
            tree.heading(key, text=title)
            tree.column(key, width=width, stretch=key in ("name", "note"))
        tree.tag_configure("err", foreground="#c92a2a")
        scroll = ttk.Scrollbar(box, command=tree.yview)
        tree.configure(yscrollcommand=scroll.set)
        tree.grid(row=0, column=0, sticky="nsew")
        scroll.grid(row=0, column=1, sticky="ns")
        tree.bind("<Double-1>", lambda e: self.with_selected(app.review))

        row = ttk.Frame(frame)
        row.grid(row=3, column=0, sticky="w", pady=(6, 0))
        for text, action in (("Soát sub dòng chọn", app.review), ("Mở thư mục", lambda v: app.open_path(str(v))),
                             ("Mở ở tab 3", app.open_in_tab3)):
            b = ttk.Button(row, text=text, command=lambda a=action: self.with_selected(a))
            b.pack(side="left", padx=(0, 6))
            app.buttons.append(b)

        first = ttk.Frame(frame)
        first.grid(row=4, column=0, sticky="w", pady=(10, 0))
        b = app.MainButton(first, text="1. Chuẩn bị tất cả", command=self.prepare)
        b.pack(side="left")
        app.buttons.append(b)
        self.translate = tk.BooleanVar(frame, value=True)
        ttk.Checkbutton(first, text="Dịch bằng Google (lời thoại gửi lên Google)",
                        variable=self.translate).pack(side="left", padx=12)

        second = ttk.Frame(frame)
        second.grid(row=5, column=0, sticky="w", pady=(8, 0))
        b = app.MainButton(second, text="2. Xuất tất cả", command=self.export)
        b.pack(side="left")
        app.buttons.append(b)
        self.kind = tk.StringVar(frame, value="Sub + thuyết minh")
        ttk.Combobox(second, textvariable=self.kind, values=list(KINDS), width=20, state="readonly").pack(side="left", padx=12)
        self.overwrite = tk.BooleanVar(frame, value=False)
        ttk.Checkbutton(second, text="Xuất lại cả video đã có", variable=self.overwrite).pack(side="left")

        # bước 3: tắt tiếng + thay nhạc, tách riêng với sub / thuyết minh (video gốc giữ nguyên, bản mới vào video_nhac/)
        third = ttk.Frame(frame)
        third.grid(row=6, column=0, sticky="w", pady=(10, 0))
        ttk.Checkbutton(third, text="Tắt âm thanh gốc, thay bằng nhạc (việc riêng, không dính tới sub / thuyết minh)",
                        variable=app.music_gate).pack(anchor="w")
        app.music_row(third).pack(anchor="w", pady=(2, 0), padx=(22, 0))
        app.refresh_music()
        go = ttk.Frame(frame)
        go.grid(row=7, column=0, sticky="w", pady=(6, 0))
        self.music_btn = app.MainButton(go, text="3. Thay nhạc, xuất video", command=self.export_music)
        self.music_btn.pack(side="left")
        self.music_hint = ttk.Label(go, text="", foreground="#666")
        self.music_hint.pack(side="left", padx=12)
        for var in (app.music_gate, app.music_path):
            var.trace_add("write", lambda *_: self.sync_music())
        self.sync_music()

    # ------------------------------------------------------------------ danh sách
    def add(self, paths):
        added = 0
        for p in map(Path, paths):
            if p.is_file() and p.suffix.lower() in workspace.VIDEO_EXT and p not in self.videos:
                self.videos.append(p)
                added += 1
        self.refresh()
        return added

    def pick_files(self):
        found = filedialog.askopenfilenames(filetypes=[("Video", "*.mp4 *.mov *.mkv *.webm"), ("Mọi file", "*.*")])
        if found:
            self.app.log(f"Đã thêm {self.add(found)} video vào danh sách.")

    def pick_folder(self):
        folder = filedialog.askdirectory()
        if folder:
            try:
                found = batch.find_videos(folder)
            except OSError as e:
                messagebox.showerror("Không đọc được thư mục", str(e))
                return
            self.app.log(f"Thư mục có {len(found)} video, thêm mới {self.add(found)}.")

    def selected(self):
        return [self.videos[int(i)] for i in self.tree.selection()]

    def with_selected(self, action):
        chosen = self.selected()
        if not chosen:
            messagebox.showwarning("Chưa chọn", "Bấm chọn một video trong danh sách trước.")
            return
        action(chosen[0])
        self.refresh()

    def remove(self):
        gone = set(self.selected())
        self.videos = [v for v in self.videos if v not in gone]
        self.tree.selection_set(())
        self.refresh()

    def clear(self):
        self.videos, self.notes = [], {}
        self.tree.selection_set(())
        self.refresh()

    def refresh(self):
        chosen = set(self.tree.selection())
        self.tree.delete(*self.tree.get_children())
        for i, video in enumerate(self.videos):
            s = batch.state(video)
            note = self.notes.get(video, "" if s["exists"] else "không thấy file")
            vi = ("có" + (f", {s['bad']} câu cần soát" if s["bad"] else "")) if s["vi"] else "chưa"
            card = "đã dịch" if s["card_vi"] else ("chưa dịch" if s["card"] else "-")
            name = workspace.story_title(video.stem) or video.stem
            if video.parent.name != name and workspace.in_project(video):
                name = video.parent.name
            self.tree.insert("", "end", iid=str(i), tags=("err",) if note.startswith(("LỖI", "không thấy")) else (),
                             values=(name, "có" if s["zh"] else "chưa", vi, card,
                                     ", ".join(OUTPUT_NAMES[k] for k in s["outputs"]) or "-", note))
        self.tree.selection_set([i for i in chosen if self.tree.exists(i)])

    # ------------------------------------------------------------------ chạy
    def _start(self, title, one, opts, organize=True):
        videos = list(self.videos)
        if not videos:
            messagebox.showwarning("Danh sách trống", "Thêm video vào danh sách trước.")
            return
        app = self.app

        def done_one(i, old, result):
            def show():
                new = result["video"]
                if new != old and old in self.videos:
                    self.videos[self.videos.index(old)] = new
                    app.moved(old, new)
                self.notes.pop(old, None)
                self.notes[new] = result["note"]
                self.refresh()
            app.call(show)

        def work():
            results = batch.run(videos, one, opts, app.log, app.prog, app.stop, on_item=done_one, organize=organize)
            text = f"{title}: {batch.summary(results)}"
            app.log(text)
            return text + "\n\nXem cột 'Kết quả' của từng video."

        app.start_worker(work, lambda r: r)

    def prepare(self):
        self._start("Chuẩn bị", batch.prepare_one,
                    dict(model="large-v3" if has_nvidia() else "medium", translate=self.translate.get(),
                         only_screen=True))

    def export(self):
        burn, dub = KINDS[self.kind.get()]
        if dub and not self.app.has_voice():
            return
        options = self.app.options()
        if options is None:
            return
        if self.overwrite.get() and not messagebox.askyesno("Xuất lại?", "Ghi đè các video đã xuất trước đó?"):
            return
        self._start("Xuất", batch.export_one, dict(options, burn=burn, dub=dub, overwrite=self.overwrite.get()))

    # ------------------------------------------------------------------ thay nhạc (bước 3)
    def sync_music(self):
        """Nút 3 chỉ bấm được khi đã tích 'Tắt âm thanh gốc, thay bằng nhạc' VÀ đã chọn một bài nhạc có thật."""
        music = self.app.music_cfg()["music"]
        ready = bool(music) and Path(music).is_file()
        self.music_btn.configure(state="normal" if ready else "disabled")
        self.music_hint.configure(text="" if ready else
                                  ("Chọn một bài nhạc để xuất." if self.app.music_gate.get() else "Tích ô trên và chọn nhạc để xuất."))

    def export_music(self):
        music = self.app.music_cfg()
        if not music["music"]:
            return
        self._start("Thay nhạc", batch.music_one, dict(music, overwrite=self.overwrite.get()), organize=False)
