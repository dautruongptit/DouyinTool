#!/usr/bin/env python3
"""
Douyin Tool - bản máy tính (giao diện Tkinter).
Toàn bộ nghiệp vụ nằm trong gói douyin_core (dùng chung với bản web trên server);
file này chỉ chứa giao diện. Số phiên bản: douyin_core.__version__ (xem docs/CHANGELOG.md).

Chạy: bấm icon "Douyin Tool" ngoài Desktop, hoặc  py -3.13 douyin_tool.py
"""
import json
import os
import platform
import re
import shutil
import subprocess
import sys
import tempfile
import threading
import time
import queue
import webbrowser
from types import SimpleNamespace
from datetime import datetime
from pathlib import Path

# Chạy bằng pythonw (icon Desktop) thì không có cửa sổ lệnh: sys.stdout/stderr là None,
# thư viện nào in tiến độ (tải model Whisper...) sẽ lỗi -> chuyển vào "hố đen".
for _name in ("stdout", "stderr"):
    if getattr(sys, _name) is None:
        setattr(sys, _name, open(os.devnull, "w", encoding="utf-8"))
os.environ.setdefault("HF_HUB_DISABLE_SYMLINKS_WARNING", "1")

# Lõi dùng chung nằm ở thư mục gốc repo (cha của desktop/): thêm vào đường dẫn import.
sys.path.insert(0, str(Path(__file__).resolve().parent.parent))

from douyin_core import (__version__)
from douyin_core.common import (Stopped, app_data_dir, fmt_duration, fmt_time)
from douyin_core.pipeline import SUB_STYLES, find_region, known_zh, style_fit_size, sub_outputs, sub_video, vsub_cfg, zh_sub
from douyin_core.compile import (detect_cn_region, ensure_rapidocr, list_clips, make_logo_png, pick_clips, preview_frame, source_videos, video_size,
                                   run_compile, read_srt, srt_mismatch, textless_cues, textless_report, number_ranges, has_text, sub_fonts, font_has_vietnamese, grab_frame)
from douyin_core import introcard
from soat_sub import ReviewWindow
from hang_loat import BatchTab
from bao_cao import ReportTools
from len_server import AUTO_TEXT, UploadTab
from douyin_core.voiceover import default_models_dir, list_voices, preview_voice, speakable
from douyin_core import openfiles, phieu, report, workspace, ytdl
from douyin_core.translate import backup, newer_edit, run_translate
from douyin_core.douyin import (channel_dir, channels_of, collect_list, download_items, downloaded_file, fetch_videos, is_downloaded,
                                  parse_channel_link,
                                  filter_items, format_count, parse_count, post_year, video_stats,
                                  parse_video_links)
from douyin_core.subtitles import has_nvidia, run_transcribe
from douyin_core.sheetdownload import DownloadSheet, saved_login
from douyin_core.music import tracks as music_tracks

DEFAULT_URL = "https://www.douyin.com/user/MS4wLjABAAAAqpNISE46Jp14stf1jE4MoIXaWtQ9Gq-NPmPB5fG7M_Fk7T_aocX0ZDml2SIdaZ09"

DEFAULT_OUT = "E:/MY PRO/Video AI/Download douyin/88951274316"
DEFAULT_YT_OUT = "E:/MY PRO/Video AI/Download youtube tiktok"

def settings_file():
    return app_data_dir() / "settings.json"

def load_settings():
    try:
        return json.loads(settings_file().read_text(encoding="utf-8"))
    except Exception:
        return {}

def save_settings(d):
    try:
        settings_file().write_text(json.dumps(d, ensure_ascii=False, indent=2), encoding="utf-8")
    except Exception:
        pass

DROP_VIDEO = (".mp4", ".mov", ".mkv", ".webm")      # video nhận được khi kéo thả


def run_gui():
    import tkinter as tk
    from tkinter import filedialog, messagebox, ttk

    settings = load_settings()
    root = tk.Tk()
    root.title(f"Douyin Tool v{__version__}")
    style = ttk.Style(root)  # giữ theme mặc định của Windows (giao diện như v2.4)
    BAR_COLOR = "#2f9e44"

    def image_left(layout):
        """Đổi bố cục tiêu đề cột Treeview: ô hình (ô tích) đứng TRƯỚC chữ."""
        out = []
        for name, opts in layout:
            opts = dict(opts)
            if name.endswith("image"):
                opts["side"] = "left"
            if "children" in opts:
                opts["children"] = image_left(opts["children"])
            out.append((name, opts))
        return out

    try:
        style.layout("Treeview.Heading", image_left(style.layout("Treeview.Heading")))
    except tk.TclError:
        pass

    def fit_window():
        """Cửa sổ nằm gọn trên màn hình (không chui xuống dưới thanh taskbar); mở lại đúng cỡ, đúng chỗ lần trước."""
        sw, sh = root.winfo_screenwidth(), root.winfo_screenheight()
        w, h = min(1000, sw - 40), min(940, sh - 120)
        x, y = max(0, (sw - w) // 2), 10
        old = re.fullmatch(r"(\d+)x(\d+)\+(-?\d+)\+(-?\d+)", str(settings.get("win", "")))
        if old:
            ow, oh, ox, oy = map(int, old.groups())
            if ow <= sw and oh <= sh and -20 <= ox <= sw - 100 and 0 <= oy <= sh - 100:
                w, h, x, y = ow, oh, ox, oy
        root.geometry(f"{w}x{h}+{x}+{y}")
        root.minsize(min(900, sw - 40), min(600, sh - 120))
        if settings.get("zoomed"):
            try:
                root.state("zoomed")
            except tk.TclError:
                pass

    fit_window()
    ACCENT = "#6f42c1"                                   # tím của thanh tab, dùng cho nút chính

    class MainButton(tk.Button):
        """Nút chính của mỗi tab: nền tím chữ trắng, bị khóa thì nhạt đi (theme Windows không tô màu được nút ttk)."""
        def __init__(self, parent, **kw):
            super().__init__(parent, bg=ACCENT, fg="#ffffff", activebackground="#5a32a3", activeforeground="#ffffff",
                             disabledforeground="#ffffff", relief="flat", bd=0, padx=16, pady=3, cursor="hand2",
                             font=("Segoe UI", 10, "bold"))
            self.configure(**kw)

        def configure(self, cnf=None, **kw):
            if "state" in kw:
                off = str(kw["state"]) == "disabled"
                kw.update(bg="#bdb5cc" if off else ACCENT, cursor="arrow" if off else "hand2")
            return super().configure(cnf, **kw)

        config = configure

    def hint(parent, text):
        """Dòng chú thích xám, tự xuống hàng theo bề rộng cửa sổ (đặt bằng sticky="ew" / fill="x")."""
        label = ttk.Label(parent, text=text, foreground="#666", justify="left", wraplength=600)
        label.bind("<Configure>", lambda e: label.configure(wraplength=max(200, e.width - 4)))
        return label

    q = queue.Queue()
    stop = threading.Event()
    user_go = threading.Event()
    state = {"busy": False}

    # ---- hàng đợi thông điệp từ thread nền về giao diện
    def log(msg):
        q.put(("log", (time.strftime("%H:%M:%S"), msg)))

    def prog(v, mx):
        q.put(("prog", (v, mx)))

    def log_level(msg):
        m = msg.lower()
        if m.startswith("lỗi") or "thất bại" in m:
            return "err"
        if msg.startswith("---") or msg.startswith("==="):
            return "head"
        if any(k in m for k in ("xong", "hoàn tất", "thành công", "đã tải", "đã lưu", "tuyệt")):
            return "ok"
        if any(k in m for k in ("chưa", "thiếu", "bỏ qua", "cảnh báo", "chờ", "đăng nhập", "captcha")):
            return "warn"
        if any(k in m for k in ("đang", "bắt đầu", "mở", "nạp", "tải")):
            return "info"
        return "norm"

    def pump():
        try:
            while True:
                kind, val = q.get_nowait()
                if kind == "log":
                    ts, msg = val
                    txt.configure(state="normal")
                    txt.insert("end", f"[{ts}] ", "time")
                    txt.insert("end", msg + "\n", log_level(msg))
                    txt.see("end")
                    txt.configure(state="disabled")
                elif kind == "prog":
                    v, mx = val
                    set_bar(v, mx)
                elif kind == "done":
                    set_busy(False)
                    for gb in (go_btn, go_btn2):
                        gb.configure(state="disabled")
                    if val:
                        messagebox.showinfo("Douyin Tool", val)
                elif kind == "fail":
                    set_busy(False)
                    for gb in (go_btn, go_btn2):
                        gb.configure(state="disabled")
                    log("LỖI: " + val)
                    messagebox.showerror("Có lỗi", val)
                elif kind == "waiting":
                    for gb in (go_btn, go_btn2):
                        gb.configure(state="normal")
                elif kind == "call":
                    val()
        except queue.Empty:
            pass
        fit_pages()
        root.after(100, pump)

    all_buttons = []

    def set_busy(b):
        state["busy"] = b
        for btn in all_buttons:
            btn.configure(state="disabled" if b else "normal")
        stop_btn.configure(state="normal" if b else "disabled")
        try:
            dl_btn.configure(state="disabled" if b or not listed["res"] or not checked else "normal")
        except NameError:
            pass
        if not b:
            end_bar()  # xong việc: giữ nguyên % cuối, tắt vạch chạy và đồng hồ

    def start_worker(fn, done_msg=None, show_timing=True):
        if state["busy"]:
            return
        stop.clear()
        user_go.clear()
        set_busy(True)
        begin_bar()

        t_start = time.time()
        if show_timing:
            log(f"--- Bắt đầu lúc {datetime.now():%H:%M:%S %d/%m/%Y} ---")

        def timing():
            return (f"Bắt đầu: {datetime.fromtimestamp(t_start):%H:%M:%S}  |  "
                    f"Kết thúc: {datetime.now():%H:%M:%S}  |  "
                    f"Thời gian thực hiện: {fmt_duration(time.time() - t_start)}")

        def target():
            try:
                res = fn()
                q.put(("prog", (1, 1)))                  # xong việc thì thanh phải đầy
                msg = done_msg(res) if callable(done_msg) else done_msg
                if show_timing:
                    tm = timing()
                    log("--- " + tm + " ---")
                    q.put(("done", (msg + "\n\n" + tm.replace("  |  ", "\n")) if msg else None))
                else:
                    q.put(("done", msg))
            except Stopped:
                log("Đã dừng." + (" " + timing() if show_timing else ""))
                q.put(("done", None))
            except Exception as e:
                if show_timing:
                    log("--- " + timing() + " ---")
                q.put(("fail", str(e)))

        threading.Thread(target=target, daemon=True).start()

    def ask_main(fn):
        """Gọi từ thread nền: chạy `fn` (hộp hỏi) ở luồng giao diện rồi chờ trả lời. Lỗi thì coi như hủy (False)."""
        done, box = threading.Event(), {}

        def run():
            try:
                box["value"] = fn()
            except Exception as e:
                log(f"LỖI khi hỏi: {e}")
            finally:
                done.set()

        q.put(("call", run))
        while not done.wait(0.2):
            if stop.is_set():
                raise Stopped()
        return box.get("value", False)

    def row(parent, r, label, widget_factory, span=1):
        ttk.Label(parent, text=label).grid(row=r, column=0, sticky="w", padx=(0, 8), pady=3)
        w = widget_factory(parent)
        w.grid(row=r, column=1, columnspan=span, sticky="ew", pady=3)
        return w

    def open_path(var_or_path):
        p = var_or_path.get() if hasattr(var_or_path, "get") else var_or_path
        p = Path(str(p).strip() or ".").expanduser()
        try:
            if p.is_file():
                if platform.system() == "Windows":
                    subprocess.Popen(["explorer", "/select,", str(p.resolve())])
                    return
                p = p.parent
            elif not p.exists():
                if p.suffix:  # là đường dẫn file chưa tạo -> mở thư mục chứa nó
                    p = p.parent
                p.mkdir(parents=True, exist_ok=True)
            if platform.system() == "Windows":
                os.startfile(str(p.resolve()))
            elif platform.system() == "Darwin":
                subprocess.Popen(["open", str(p)])
            else:
                subprocess.Popen(["xdg-open", str(p)])
        except Exception as e:
            messagebox.showerror("Không mở được", str(e))

    def browse_dir(var):
        d = filedialog.askdirectory(initialdir=var.get() or ".")
        if d:
            var.set(d)

    def browse_file(var, types, save=False):
        f = (filedialog.asksaveasfilename if save else filedialog.askopenfilename)(
            filetypes=types, **({"defaultextension": types[0][1].replace("*", "")} if save else {}))
        if f:
            var.set(f)

    # Thanh tab tự vẽ (theme Windows không cho đổi màu tab của ttk.Notebook)
    # Bố cục: thanh tab / nội dung tab (giãn theo cửa sổ) / tiến độ + nhật ký
    root.columnconfigure(0, weight=1)
    root.rowconfigure(1, weight=1)
    tabbar = tk.Frame(root)
    tabbar.grid(row=0, column=0, sticky="ew", padx=10, pady=(8, 0))
    style.layout("Plain.TNotebook.Tab", [])  # ẩn tab gốc
    nb = ttk.Notebook(root, style="Plain.TNotebook")
    nb.grid(row=1, column=0, sticky="nsew", padx=10, pady=(6, 4))
    pages = []

    def new_tab(title):
        """Thêm một tab, trả về khung để đặt nội dung. Cửa sổ thấp hơn nội dung thì tab có thanh cuộn."""
        outer = ttk.Frame(nb)
        nb.add(outer, text=title)
        canvas = tk.Canvas(outer, highlightthickness=0, bd=0, bg=style.lookup("TFrame", "background") or root.cget("bg"))
        vbar = ttk.Scrollbar(outer, orient="vertical", command=canvas.yview)
        canvas.configure(yscrollcommand=vbar.set, yscrollincrement=30)
        canvas.pack(side="left", fill="both", expand=True)
        inner = ttk.Frame(canvas, padding=(12, 10))
        item = canvas.create_window(0, 0, window=inner, anchor="nw")
        pages.append(dict(outer=outer, canvas=canvas, vbar=vbar, inner=inner, item=item, size=None, scroll=False))
        canvas.bind("<Configure>", lambda e: fit_pages())
        inner.outer = outer
        return inner

    def fit_pages():
        """Nội dung mỗi tab rộng bằng cửa sổ, cao ít nhất bằng chỗ đang có (gọi lại đều đặn vì nội dung có thể đổi)."""
        for page in pages:
            canvas = page["canvas"]
            size = (canvas.winfo_width(), canvas.winfo_height(), page["inner"].winfo_reqheight())
            if size[0] <= 1 or size == page["size"]:
                continue
            page["size"] = size
            width, height, need = size
            canvas.itemconfigure(page["item"], width=width, height=max(height, need))
            canvas.configure(scrollregion=(0, 0, width, max(height, need)))
            page["scroll"] = need > height
            if page["scroll"]:
                page["vbar"].pack(side="right", fill="y", before=canvas)
            else:
                page["vbar"].pack_forget()
                canvas.yview_moveto(0)

    def on_wheel(e):
        try:
            if e.widget.winfo_toplevel() is not root or e.widget.winfo_class() in ("Text", "Treeview", "Listbox",
                                                                                  "TCombobox", "TSpinbox"):
                return                                   # các ô này tự cuộn lấy
        except (AttributeError, KeyError, tk.TclError):
            return
        for page in pages:
            if page["scroll"] and str(page["outer"]) == nb.select():
                page["canvas"].yview_scroll(int(-e.delta / 60), "units")

    root.bind_all("<MouseWheel>", on_wheel, add="+")

    # ======================= TAB 1: TẢI DOUYIN =======================
    t1 = new_tab("1. Tải kênh Douyin")
    t1.columnconfigure(1, weight=1)
    v_url = tk.StringVar(value=settings.get("url", DEFAULT_URL))
    v_out = tk.StringVar(value=settings.get("out", DEFAULT_OUT))
    v_limit = tk.IntVar(value=0)
    v_channel = tk.StringVar(value="chrome")
    v_sleep = tk.DoubleVar(value=2.0)
    v_upauto = tk.BooleanVar(value=bool(settings.get("up_auto", False)))   # tải xong tự gửi lên server (tab 1, 1b, 5)
    v_hidden = tk.BooleanVar(value=True)
    v_bych = tk.BooleanVar(value=bool(settings.get("by_channel", True)))   # dùng chung tab 1 và 1b
    v_mute = tk.BooleanVar(value=bool(settings.get("mute", False)))        # tải không có âm thanh (tab 1 và 1b)
    MUTE_TEXT = "Tải không có âm thanh (bỏ tiếng gốc, file chỉ có hình; tab 3 sẽ không nghe được lời để làm sub)"
    # nhạc thay tiếng gốc (tab 1b, khi tích "Tải không có âm thanh"): chọn trong thư mục nhac/ hoặc chọn file bất kỳ
    MUSIC_DIR = Path(__file__).resolve().parent.parent / "nhac"
    NO_MUSIC = "(không nhạc: video im lặng)"
    v_music = tk.StringVar(value=settings.get("music_track", ""))              # đường dẫn bài nhạc; trống = không nhạc
    v_music_vol = tk.IntVar(value=int(settings.get("music_volume", 100)))
    v_music_name = tk.StringVar(value=NO_MUSIC)
    v_music_dir = tk.StringVar(value=str(MUSIC_DIR))
    music_files, music_widgets = {}, []            # music_widgets: [(widget, ô tích bật nó)]; tab 1b bật theo v_mute, tab 4 theo v_bt_music
    v_bt_music = tk.BooleanVar(value=bool(settings.get("batch_music", False)))   # tab 4: thay tiếng bằng nhạc khi xuất

    def refresh_music():
        """Dựng lại danh sách bài: các file nhạc trong thư mục nhac/ + bài đang chọn nếu nằm ở nơi khác."""
        try:
            MUSIC_DIR.mkdir(exist_ok=True)
        except OSError:
            pass
        files = {t.name: str(t) for t in music_tracks(MUSIC_DIR)}
        chosen = v_music.get().strip()
        if chosen and not Path(chosen).is_file():
            chosen = ""                                                        # bài đã bị xoá / dời: về "không nhạc"
            v_music.set("")
        if chosen:
            files.setdefault(Path(chosen).name, chosen)
        music_files.clear()
        music_files.update(files)
        for widget, _ in music_widgets:
            if isinstance(widget, ttk.Combobox):
                widget.configure(values=[NO_MUSIC] + list(files))
        v_music_name.set(Path(chosen).name if chosen else NO_MUSIC)

    def pick_music(_=None):
        v_music.set(music_files.get(v_music_name.get(), ""))

    def browse_music():
        found = filedialog.askopenfilename(title="Chọn bài nhạc", initialdir=str(MUSIC_DIR),
                                           filetypes=[("Nhạc", "*.mp3 *.m4a *.aac *.wav *.ogg *.flac *.opus"), ("Mọi file", "*.*")])
        if found:
            v_music.set(str(Path(found)))
            refresh_music()

    def music_row(parent, gate=v_mute):
        """Hàng chọn nhạc (dùng chung bài đã chọn giữa các tab); chỉ bấm được khi ô `gate` được tích."""
        row = ttk.Frame(parent)
        ttk.Label(row, text="Nhạc thay tiếng gốc:").pack(side="left")
        box = ttk.Combobox(row, textvariable=v_music_name, width=34, state="readonly")
        box.pack(side="left", padx=(6, 6))
        box.bind("<<ComboboxSelected>>", pick_music)
        buttons = [ttk.Button(row, text="Chọn file...", command=browse_music),
                   ttk.Button(row, text="Mở thư mục nhạc", command=lambda: (MUSIC_DIR.mkdir(exist_ok=True), open_path(v_music_dir)))]
        for b in buttons:
            b.pack(side="left", padx=(0, 6))
        ttk.Label(row, text="Âm lượng:").pack(side="left", padx=(6, 2))
        spin = ttk.Spinbox(row, from_=0, to=200, increment=10, width=5, textvariable=v_music_vol)
        spin.pack(side="left")
        ttk.Label(row, text="%").pack(side="left", padx=(2, 0))
        music_widgets.extend((w, gate) for w in [box, spin] + buttons)
        sync_music_state()
        return row

    def sync_music_state(*_):
        """Chỉ chọn được nhạc khi đang tích 'Tải không có âm thanh'."""
        for widget, gate in music_widgets:
            widget.configure(state=("readonly" if isinstance(widget, ttk.Combobox) else "normal") if gate.get() else "disabled")

    def music_cfg(gate=v_mute):
        path = v_music.get().strip() if gate.get() else ""
        try:
            volume = max(0, min(200, int(v_music_vol.get())))
        except (tk.TclError, ValueError):
            volume = 100
        return dict(music=path or None, music_volume=volume)

    # báo cáo Google Sheet sau khi tải từng link (chỉ tab 1b, tải cả kênh ở tab 1 không báo cáo): đã nhập trong tool thì dùng, chưa thì lấy bản cài sẵn (bao_cao_sheet.json)
    seed_url, seed_secret = saved_login(app_data_dir())
    has_own = bool(settings.get("dl_sheet_url"))
    v_sheet_url = tk.StringVar(value=settings.get("dl_sheet_url", "") if has_own else seed_url)
    v_sheet_secret = tk.StringVar(value=settings.get("dl_sheet_secret", "") if has_own else seed_secret)
    sheet_labels = []

    def make_sheet():
        return DownloadSheet(v_sheet_url.get(), v_sheet_secret.get(), via="tool")

    def refresh_sheet_labels():
        text = {"on": "Báo cáo Google Sheet: ĐANG BẬT (tải xong tự ghi từng video vào Sheet)",
                "no_secret": "Báo cáo Google Sheet: còn thiếu mã bí mật",
                "off": "Báo cáo Google Sheet: chưa cài"}[make_sheet().state()]
        for label in sheet_labels:
            label.configure(text=text, foreground="#0a7a2f" if make_sheet().configured else "#666")

    def sheet_dialog():
        win = tk.Toplevel(root)
        win.title("Báo cáo Google Sheet")
        win.transient(root)
        win.resizable(False, False)
        body = ttk.Frame(win, padding=12)
        body.pack(fill="both", expand=True)
        ttk.Label(body, justify="left", wraplength=520, foreground="#444",
                  text="Sau mỗi lần tải, tool ghi từng video (tiêu đề, kênh, link, trạng thái...) vào trang 'douyin' của Google "
                       "Sheet. Cài một lần: dán file douyin_core/apps_script_bao_cao_tai.gs vào Sheet (Tiện ích mở rộng -> "
                       "Apps Script), đổi SECRET, Triển khai thành 'Ứng dụng web' (Thực thi: Tôi, Truy cập: Bất kỳ ai), rồi "
                       "dán đường link /exec và mã SECRET vào đây. Để trống = không báo cáo.").grid(row=0, column=0, columnspan=2, sticky="w")
        url_var, secret_var = tk.StringVar(value=v_sheet_url.get()), tk.StringVar(value=v_sheet_secret.get())
        ttk.Label(body, text="Đường link (/exec):").grid(row=1, column=0, sticky="w", pady=(10, 2))
        ttk.Entry(body, textvariable=url_var, width=62).grid(row=1, column=1, sticky="ew", pady=(10, 2))
        ttk.Label(body, text="Mã bí mật:").grid(row=2, column=0, sticky="w", pady=2)
        ttk.Entry(body, textvariable=secret_var, width=62, show="•").grid(row=2, column=1, sticky="ew", pady=2)
        result = ttk.Label(body, text="", justify="left", wraplength=520)
        result.grid(row=4, column=0, columnspan=2, sticky="w", pady=(8, 0))

        def current():
            return DownloadSheet(url_var.get(), secret_var.get(), via="tool")

        def test():
            sheet = current()
            if not sheet.configured:
                result.configure(text="Điền đủ đường link và mã bí mật rồi thử.", foreground="#c92a2a")
                return
            result.configure(text="Đang thử kết nối...", foreground="#666")

            def work():
                try:
                    name, rows, lack = sheet.ping()
                    text = f"Kết nối được: trang '{name}', đang có {rows} dòng." + (
                        f" Còn thiếu cột: {', '.join(lack)}." if lack else " Đủ các cột.")
                    ok = True
                except Exception as e:
                    text, ok = str(e), False
                root.after(0, lambda: result.configure(text=text, foreground="#0a7a2f" if ok else "#c92a2a"))
            threading.Thread(target=work, daemon=True).start()

        def save():
            url = url_var.get().strip()
            if url and not url.startswith("https://script.google.com/"):
                result.configure(text="Đường link phải bắt đầu bằng https://script.google.com/ và kết thúc bằng /exec.",
                                 foreground="#c92a2a")
                return
            v_sheet_url.set(url)
            v_sheet_secret.set(secret_var.get().strip() if url else "")
            refresh_sheet_labels()
            win.destroy()

        buttons = ttk.Frame(body)
        buttons.grid(row=3, column=0, columnspan=2, sticky="e", pady=(10, 0))
        ttk.Button(buttons, text="Thử kết nối", command=test).pack(side="left", padx=(0, 6))
        ttk.Button(buttons, text="Lưu", command=save).pack(side="left", padx=(0, 6))
        ttk.Button(buttons, text="Đóng", command=win.destroy).pack(side="left")
        body.columnconfigure(1, weight=1)
        win.grab_set()

    def sheet_row(parent):
        row = ttk.Frame(parent)
        ttk.Button(row, text="Báo cáo Google Sheet...", command=sheet_dialog).pack(side="left")
        label = ttk.Label(row, text="")
        label.pack(side="left", padx=8)
        sheet_labels.append(label)
        return row
    BYCH_TEXT = "Lưu vào thư mục con của từng kênh (Tên kênh_ID kênh_username)"
    listed = {"res": None, "url": None}

    def used_folder(res, out):
        """Thư mục vừa tải vào: đúng một thư mục kênh thì lấy nó (cho tab 2 ghép video), không thì thư mục lưu."""
        inner = [f for f in res.get("folders", []) if Path(f) != Path(out).expanduser()]
        return inner[0] if len(inner) == 1 else out

    row(t1, 0, "Link kênh Douyin:", lambda p: ttk.Entry(p, textvariable=v_url))
    f = ttk.Frame(t1)
    ttk.Entry(f, textvariable=v_out).pack(side="left", fill="x", expand=True)
    ttk.Button(f, text="Chọn...", command=lambda: browse_dir(v_out)).pack(side="left", padx=(6, 0))
    ttk.Button(f, text="Mở", width=5, command=lambda: open_path(v_out)).pack(side="left", padx=(4, 0))
    ttk.Label(t1, text="Lưu vào thư mục:").grid(row=1, column=0, sticky="w", pady=3)
    f.grid(row=1, column=1, sticky="ew", pady=3)
    f2 = ttk.Frame(t1)
    ttk.Label(f2, text="Số video tối đa (0 = tất cả):").pack(side="left")
    ttk.Spinbox(f2, from_=0, to=9999, width=6, textvariable=v_limit).pack(side="left", padx=6)
    ttk.Label(f2, text="Trình duyệt:").pack(side="left", padx=(12, 0))
    ttk.Combobox(f2, values=["chrome", "msedge"], width=8, textvariable=v_channel,
                 state="readonly").pack(side="left", padx=6)
    ttk.Label(f2, text="Nghỉ giữa video (s):").pack(side="left", padx=(12, 0))
    ttk.Spinbox(f2, from_=0, to=30, increment=0.5, width=5, textvariable=v_sleep).pack(side="left", padx=6)
    f2.grid(row=2, column=0, columnspan=2, sticky="w", pady=3)
    ttk.Checkbutton(t1, text=AUTO_TEXT, variable=v_upauto).grid(row=3, column=0, columnspan=2, sticky="w", pady=2)
    ttk.Checkbutton(t1, text="Chạy ẩn Chrome (chỉ hiện ra khi Douyin bắt đăng nhập / captcha)",
                    variable=v_hidden).grid(row=4, column=0, columnspan=2, sticky="w", pady=2)
    opts = ttk.Frame(t1)
    opts.grid(row=5, column=0, columnspan=2, sticky="w", pady=2)
    ttk.Checkbutton(opts, text=BYCH_TEXT, variable=v_bych).pack(anchor="w")
    ttk.Checkbutton(opts, text=MUTE_TEXT, variable=v_mute).pack(anchor="w", pady=(2, 0))

    def downloaded_videos(out, res):
        """File video trên máy của các video vừa tải (kể cả video đã có từ trước)."""
        return [f for f in (downloaded_file(out, a) for a in res["items"]) if f]

    def make_cfg(url, short):
        out = v_out.get().strip()
        return dict(url=url, short=short, out=out, profile=str(app_data_dir() / "browser_profile"),
                    channel=v_channel.get(), limit=int(v_limit.get()), sleep=float(v_sleep.get()),
                    thumbs=True, hidden=v_hidden.get(), by_channel=v_bych.get(),     # luôn giữ ảnh bìa gốc
                    mute=v_mute.get())                                              # tải cả kênh: không báo cáo Google Sheet

    checked = set()  # iid (= aweme_id) đang được tích

    def box_img(on, partial=False):
        """Vẽ ô tích 16x16 bằng hình (không phụ thuộc font). partial = chọn một phần (dấu gạch)."""
        im = tk.PhotoImage(width=16, height=16)
        im.put("#ffffff", to=(2, 2, 14, 14))
        for i in range(2, 14):
            for x, y in ((i, 2), (i, 13), (2, i), (13, i)):
                im.put("#2b6cb0" if (on or partial) else "#888888", (x, y))
        if partial:
            im.put("#2b6cb0", to=(3, 3, 13, 13))
            im.put("#ffffff", to=(5, 7, 11, 9))
        elif on:
            im.put("#2b6cb0", to=(3, 3, 13, 13))
            for x, y in ((5, 8), (6, 9), (7, 10), (8, 9), (9, 8), (10, 7), (11, 6),
                         (5, 7), (6, 8), (7, 9), (8, 8), (9, 7), (10, 6), (11, 5)):
                im.put("#ffffff", (x, y))
        return im

    IMG_ON, IMG_OFF, IMG_PART = box_img(True), box_img(False), box_img(False, partial=True)

    def update_header():
        n = len(tree.get_children())
        k = len(checked)
        img = IMG_OFF if k == 0 or n == 0 else (IMG_ON if k == n else IMG_PART)
        tree.heading("#0", image=img)

    def header_click():
        n = len(tree.get_children())
        if n:
            check_all(len(checked) < n)  # chưa tích hết -> tích hết; đã tích hết -> bỏ hết

    def refresh_status():
        res = listed["res"]
        if not res:
            return
        update_header()
        n = len(res["items"])
        total = f"/{res['total']}" if res.get("total") else ""
        ch = res.get("channel")
        name = f"Kênh {ch['name']}  •  " if ch else ""
        shown = len(tree.get_children())
        part = f"  •  Đang hiện {shown}" if shown < n else ""
        status.configure(text=f"{name}Đã lấy {n}{total} video{part}  •  Đang chọn {len(checked)} video để tải.",
                         foreground="#0a7a2f")
        if not state["busy"]:
            dl_btn.configure(state="normal" if checked else "disabled")

    def set_checked(iids, value):
        for iid in iids:
            if value:
                checked.add(iid)
            else:
                checked.discard(iid)
            tree.item(iid, image=IMG_ON if value else IMG_OFF)
        refresh_status()

    ALL = "Tất cả"
    rows = []                                            # mọi dòng của danh sách, kể cả dòng đang bị lọc ẩn
    filt = {"match": None}                               # None = không lọc; còn lại: tập ID khớp điều kiện
    v_year, v_like = tk.StringVar(value=ALL), tk.StringVar(value=ALL)
    v_only = tk.BooleanVar(value=True)

    def clear_rows():
        if rows:
            tree.delete(*rows)
        rows.clear()
        filt["match"] = None
        sumline.configure(text="")

    def cell(key, n, r, done):
        """Chữ hiện trong một ô của bảng. r: report.video_row."""
        if key == "n":
            return n
        if key == "state":
            return "Đã tải" if done else ""
        if key in ("like", "comment", "collect", "share"):
            return format_count(r[key])
        if key == "view":
            return "ẩn" if r["view"] is None else format_count(r["view"])
        if key == "seconds":
            return "-" if not r[key] else f"{r[key] // 60}:{r[key] % 60:02d}"
        return r[key][:300] if key == "title" else r[key]

    def fill_list(res):
        clear_rows()
        checked.clear()
        out = v_out.get().strip()
        known = reports.known()
        has_view = False
        for i, a in enumerate(res["items"], 1):
            r = report.video_row(a, known)
            done = is_downloaded(out, a)
            has_view = has_view or r["view"] is not None
            iid = r["id"]
            tree.insert("", "end", iid=iid, image=IMG_OFF, values=[cell(k, i, r, done) for k in COLUMNS])
            rows.append(iid)
            if not done:
                checked.add(iid)  # mặc định: tích sẵn các video chưa tải
                tree.item(iid, image=IMG_ON)
        # Douyin hầu như không trả số view: không video nào có thì ẩn luôn cột đó
        tree.configure(displaycolumns=[k for k in COLUMNS if k != "view" or has_view])
        sort_state.update(key=None, reverse=False)
        paint_headings()
        found = {y for y in map(post_year, res["items"]) if y}
        cb_year.config(values=[ALL] + [str(y) for y in sorted(found | {2025, 2026, 2027}, reverse=True)])
        if v_year.get() != ALL or v_like.get() != ALL:      # đang đặt sẵn điều kiện thì áp luôn cho danh sách mới
            apply_filter()
        refresh_status()
        update_summary()

    def shown_videos(iids=None):
        """Video của các dòng đang hiện trong bảng (đúng thứ tự); iids: chỉ lấy các dòng này."""
        items = {a["aweme_id"]: a for a in (listed["res"] or {}).get("items", [])}
        return [items[i] for i in tree.get_children() if i in items and (iids is None or i in iids)]

    def update_summary():
        sumline.configure(text=report.summary_text(shown_videos(), reports.known()))

    def redraw_tags():
        """Bản dịch hashtag vừa đổi: vẽ lại cột tiếng Việt và dòng tổng hợp."""
        known = reports.known()
        for a in (listed["res"] or {}).get("items", []):
            if tree.exists(a["aweme_id"]):
                tree.set(a["aweme_id"], "tags_vi", report.video_row(a, known)["tags_vi"])
        update_summary()

    COLUMNS = ("n", "date", "state", "like", "comment", "collect", "share", "view", "seconds", "title", "tags", "tags_vi")
    HEADINGS = {"n": "#", "date": "Ngày đăng", "state": "Trạng thái", "like": "Like", "comment": "Bình luận",
                "collect": "Lưu", "share": "Chia sẻ", "view": "View", "seconds": "Dài", "title": "Tiêu đề",
                "tags": "Hashtag gốc", "tags_vi": "Hashtag tiếng Việt"}
    WIDTHS = {"n": 36, "date": 78, "state": 66, "like": 58, "comment": 64, "collect": 52, "share": 58, "view": 52,
              "seconds": 44, "title": 250, "tags": 240, "tags_vi": 280}
    SORTABLE = ("n", "date", "like", "comment", "collect", "share", "view", "seconds")
    sort_state = {"key": None, "reverse": False}

    def paint_headings():
        for key in COLUMNS:
            arrow = ("  ▼" if sort_state["reverse"] else "  ▲") if key == sort_state["key"] else ""
            tree.heading(key, text=HEADINGS[key] + arrow)

    def refresh_rows():
        """Xếp lại và ẩn / hiện các dòng theo cột đang sắp xếp và điều kiện lọc."""
        res = listed["res"]
        if not res:
            return
        items = {a["aweme_id"]: (n, a) for n, a in enumerate(res["items"])}
        key = sort_state["key"] or "n"

        def value(iid):
            n, a = items[iid]
            if key == "n":
                return n
            if key == "date":
                return a.get("create_time", 0)
            found = report.video_seconds(a) if key == "seconds" else report.video_numbers(a)[key]
            return -1 if found is None else found

        order = sorted(rows, key=value, reverse=sort_state["reverse"])
        if filt["match"] is not None and v_only.get():
            order = [i for i in order if i in filt["match"]]
        tree.set_children("", *order)
        tree.yview_moveto(0)
        refresh_status()
        update_summary()

    def sort_by(key):
        """Bấm tiêu đề cột để sắp xếp; bấm lần nữa thì đảo chiều. Cột số liệu bấm lần đầu là từ cao xuống thấp."""
        if not listed["res"]:
            return
        reverse = not sort_state["reverse"] if sort_state["key"] == key else key not in ("n", "date")
        sort_state.update(key=key, reverse=reverse)
        paint_headings()
        refresh_rows()

    def conditions():
        """(năm đăng, số like tối thiểu) đang đặt, None = không xét. Số like gõ sai thì báo và trả None."""
        year = None if v_year.get() == ALL else int(v_year.get())
        text = v_like.get().replace("≥", "").replace(">", "").strip()
        minimum = None
        if text and text != ALL:
            minimum = parse_count(text)
            if minimum is None:
                messagebox.showwarning("Sai số", "Nhập số like, ví dụ 5000, 5k hoặc 1,5k.")
                return None
        return year, minimum

    def apply_filter(tick=True):
        """Áp điều kiện năm đăng + mức like. tick: tích đúng các video khớp (bỏ qua video đã tải)."""
        res = listed["res"]
        found = conditions()
        if not res or not found:
            return
        year, minimum = found
        filtering = year is not None or minimum is not None
        filt["match"] = set(filter_items(res["items"], year, minimum)) if filtering else None
        refresh_rows()
        if not tick:
            return
        match = filt["match"] if filtering else set(rows)
        done = {i for i in match if tree.set(i, "state") == "Đã tải"}
        set_checked([i for i in rows if i not in match - done], False)
        set_checked([i for i in rows if i in match - done], True)
        if filtering:
            what = " và ".join(([f"đăng năm {year}"] if year else []) +
                               ([f"từ {format_count(minimum)} like"] if minimum is not None else []))
            note = f"Có {len(match)} video {what}; đã tích {len(match - done)}"
            note += f" ({len(done)} video đã tải nên không tích)." if done else "."
            if minimum is not None and any(video_stats(a)[0] is None for a in res["items"]):
                note += " Một số video không có số like (Douyin không trả) nên không được tính."
            log(note)

    def set_like(text):
        v_like.set(text)
        apply_filter()

    def clear_filter():
        v_year.set(ALL)
        v_like.set(ALL)
        apply_filter()

    def video_of(iid):
        return next((a for a in (listed["res"] or {}).get("items", []) if a["aweme_id"] == iid), None)

    def copy_text(text, note):
        root.clipboard_clear()
        root.clipboard_append(text)
        log(note)

    def copy_titles(iids):
        titles = [" ".join((video_of(i).get("desc") or "").split()) for i in iids if video_of(i)]
        if titles:
            shown = titles[0][:60] + ("…" if len(titles[0]) > 60 else "")
            copy_text("\n".join(titles), f"Đã chép tiêu đề: {shown}" if len(titles) == 1 else
                      f"Đã chép {len(titles)} tiêu đề, mỗi tiêu đề một dòng.")

    def copy_links(iids):
        links = [f"https://www.douyin.com/video/{i}" for i in iids]
        if links:
            copy_text("\n".join(links), f"Đã chép {len(links)} link video.")

    def on_tree_click(ev):
        region, column = tree.identify_region(ev.x, ev.y), tree.identify_column(ev.x)
        iid = tree.identify_row(ev.y)
        if region in ("cell", "tree") and column == "#0":
            if iid:
                set_checked([iid], iid not in checked)
                return "break"
        elif region == "cell" and iid and not ev.state & 0x5:    # giữ Shift/Ctrl thì chỉ bôi đen
            key = str(tree.column(column, "id"))
            if key == "title":                                    # bấm vào tiêu đề / ô hashtag là chép
                copy_titles([iid])
            elif key in ("tags", "tags_vi") and tree.set(iid, key):
                copy_text(tree.set(iid, key), f"Đã chép {HEADINGS[key].lower()} của video.")

    def on_tree_menu(ev):
        iid = tree.identify_row(ev.y)
        if not iid:
            return
        if iid not in tree.selection():
            tree.selection_set(iid)
        chosen = list(tree.selection())
        many = f" ({len(chosen)} dòng)" if len(chosen) > 1 else ""
        menu = tk.Menu(root, tearoff=False)
        menu.add_command(label=f"Chép tiêu đề{many}", command=lambda: copy_titles(chosen))
        menu.add_command(label=f"Chép link video{many}", command=lambda: copy_links(chosen))
        videos = shown_videos(set(chosen))
        menu.add_command(label=f"Chép hashtag gốc{many}", command=lambda: reports.copy("tags", videos))
        menu.add_command(label=f"Chép hashtag tiếng Việt{many}", command=lambda: reports.copy("tags_vi", videos))
        menu.add_command(label=f"Sửa bản dịch hashtag{many}...", command=lambda: reports.edit(videos))
        menu.add_command(label="Mở video trên trình duyệt",
                         command=lambda: webbrowser.open(f"https://www.douyin.com/video/{iid}"))
        menu.tk_popup(ev.x_root, ev.y_root)

    def toggle_selected(_=None):
        sel = tree.selection()
        if sel:
            set_checked(sel, not all(i in checked for i in sel))
        return "break"

    def check_all(value):
        set_checked(tree.get_children(), value)

    def check_not_downloaded():
        out = v_out.get().strip()
        items = {a["aweme_id"]: a for a in (listed["res"] or {}).get("items", [])}
        for iid in tree.get_children():
            done = is_downloaded(out, items[iid])
            tree.set(iid, "state", "Đã tải" if done else "")
            set_checked([iid], not done)

    def do_list():
        url, short = parse_channel_link(v_url.get())
        if url:
            v_url.set(url)
            log(f"Đã nhận dạng link kênh: {url}")
        elif not short:
            if re.search(r"douyin\.com/video/\d+", v_url.get()):
                messagebox.showwarning("Link video", "Đây là link của MỘT video. Bấm vào tên tác giả để vào trang kênh, "
                                       "rồi copy link trang kênh (có dạng douyin.com/user/MS4wLjAB...).")
            else:
                messagebox.showwarning("Không nhận ra link", "Dán link trang kênh Douyin (douyin.com/user/MS4wLjAB...) "
                                       "hoặc link chia sẻ v.douyin.com/...")
            return
        found = conditions()
        if not found:
            return
        cfg = dict(make_cfg(url, short), year=found[0], min_like=found[1])
        listed["res"], listed["url"] = None, None
        dl_btn.configure(state="disabled")
        clear_rows()
        status.configure(text="Đang lấy danh sách video...", foreground="#666")

        def wait_user(ready=None):
            q.put(("waiting", None))
            while not user_go.is_set():
                if stop.is_set() or (ready and ready()):
                    break
                time.sleep(0.3)
            q.put(("call", lambda: go_btn.configure(state="disabled")))

        def work():
            res = collect_list(cfg, log, prog, wait_user, stop)
            if not res["items"]:
                raise RuntimeError("Không lấy được video nào. Thử bỏ tick 'Chạy ẩn Chrome' rồi lấy lại.")
            listed["res"], listed["url"] = res, cfg["url"]
            ch = res.get("channel")
            if cfg["by_channel"]:
                log(f"Video của kênh này sẽ lưu vào: {channel_dir(cfg['out'], ch)}" if ch and ch["id"] else
                    "Không lấy được ID kênh nên video sẽ lưu thẳng vào thư mục lưu.")
            q.put(("call", lambda: fill_list(res)))
            return None

        start_worker(work, show_timing=False)

    def do_download():
        res = listed["res"]
        if not res:
            messagebox.showwarning("Chưa có danh sách", "Bấm '1. Lấy danh sách video' trước.")
            return
        url, _ = parse_channel_link(v_url.get())
        if url and url != listed["url"]:
            messagebox.showwarning("Link đã đổi", "Link kênh đã thay đổi, hãy lấy danh sách lại.")
            return
        sel = [a for a in res["items"] if a["aweme_id"] in checked]
        if not sel:
            messagebox.showwarning("Chưa chọn video", "Tích chọn ít nhất 1 video trong danh sách.")
            return
        cfg = make_cfg(listed["url"], None)
        res_sel = dict(res, items=sel)
        send = up_tab.after_download()
        if not send:
            return

        def work():
            r = download_items(cfg, res_sel, log, prog, stop)
            folder = used_folder(res_sel, cfg["out"])
            q.put(("call", lambda: v_cmp_folder.set(folder)))
            q.put(("call", check_marks))
            return r + send(downloaded_videos(cfg["out"], res_sel))

        def check_marks():  # cập nhật cột "Đã tải" sau khi tải xong, giữ nguyên các ô tích
            items = {a["aweme_id"]: a for a in res["items"]}
            for iid in tree.get_children():
                if is_downloaded(cfg["out"], items[iid]):
                    tree.set(iid, "state", "Đã tải")
                    set_checked([iid], False)

        start_worker(work, lambda r: r)

    pick = ttk.Frame(t1)
    pick.grid(row=6, column=0, columnspan=2, sticky="w", pady=(6, 0))
    ttk.Label(pick, text="Điều kiện lấy:", font=("Segoe UI", 9, "bold")).pack(side="left")
    ttk.Label(pick, text="Năm đăng:").pack(side="left", padx=(8, 0))
    cb_year = ttk.Combobox(pick, textvariable=v_year, values=[ALL, "2027", "2026", "2025"], width=7, state="readonly")
    cb_year.pack(side="left", padx=(4, 0))
    cb_year.bind("<<ComboboxSelected>>", lambda e: apply_filter())
    ttk.Label(pick, text="Like:").pack(side="left", padx=(12, 0))
    for text in ("≥ 5k", "≥ 10k", "≥ 20k"):
        b = ttk.Button(pick, text=text, width=6, command=lambda t=text: set_like(t))
        b.pack(side="left", padx=(4, 0))
        all_buttons.append(b)
    cb_like = ttk.Combobox(pick, textvariable=v_like, width=8,
                           values=[ALL, "≥ 5k", "≥ 10k", "≥ 20k", "≥ 50k", "≥ 100k", "≥ 500k"])
    cb_like.pack(side="left", padx=(6, 0))
    cb_like.bind("<<ComboboxSelected>>", lambda e: apply_filter())
    cb_like.bind("<Return>", lambda e: apply_filter())
    ttk.Checkbutton(pick, text="Chỉ hiện video khớp", variable=v_only,
                    command=lambda: apply_filter(tick=False)).pack(side="left", padx=(10, 0))
    b = ttk.Button(pick, text="Bỏ lọc", width=7, command=clear_filter)
    b.pack(side="left", padx=(8, 0))
    all_buttons.append(b)
    bf = ttk.Frame(t1)
    bf.grid(row=7, column=0, columnspan=2, sticky="w", pady=(8, 0))
    b = MainButton(bf, text="1. Lấy danh sách video", command=do_list)
    b.pack(side="left")
    all_buttons.append(b)
    ttk.Button(bf, text="Chỉ chọn video chưa tải", command=check_not_downloaded).pack(side="left", padx=8)
    go_btn = ttk.Button(bf, text="Đã đăng nhập xong - Tiếp tục", state="disabled",
                        command=lambda: (user_go.set(), go_btn.configure(state="disabled")))
    go_btn.pack(side="left", padx=8)
    status = ttk.Label(t1, text="Chưa có danh sách. Dán link kênh rồi bấm '1. Lấy danh sách video'.",
                       foreground="#666")
    status.grid(row=8, column=0, columnspan=2, sticky="w", pady=(6, 2))
    tf = ttk.Frame(t1)
    tf.grid(row=9, column=0, columnspan=2, sticky="nsew")
    t1.rowconfigure(9, weight=1)                         # danh sách video cao theo cửa sổ
    tf.columnconfigure(0, weight=1)
    tf.rowconfigure(0, weight=1)
    tree = ttk.Treeview(tf, columns=COLUMNS, show="tree headings", height=7)
    tree.heading("#0", text=" Chọn", image=IMG_OFF, anchor="w", command=header_click)
    for key in COLUMNS:
        tree.heading(key, text=HEADINGS[key], **({"command": lambda k=key: sort_by(k)} if key in SORTABLE else {}))
    tree.column("#0", width=60, anchor="w", stretch=False)
    for key in COLUMNS:
        anchor = "e" if key in ("n", "like", "comment", "collect", "share", "view", "seconds") else "w"
        tree.column(key, width=WIDTHS[key], minwidth=WIDTHS[key], anchor="center" if key == "state" else anchor,
                    stretch=key in ("title", "tags", "tags_vi"))
    tsb = ttk.Scrollbar(tf, command=tree.yview)
    txb = ttk.Scrollbar(tf, orient="horizontal", command=tree.xview)
    tree.configure(yscrollcommand=tsb.set, xscrollcommand=txb.set)
    tree.grid(row=0, column=0, sticky="nsew")
    tsb.grid(row=0, column=1, sticky="ns")
    txb.grid(row=1, column=0, sticky="ew")
    tree.bind("<Shift-MouseWheel>", lambda e: (tree.xview_scroll(-e.delta // 3, "units"), "break")[1])
    tree.bind("<Button-1>", on_tree_click)
    tree.bind("<space>", toggle_selected)
    tree.bind("<Button-3>", on_tree_menu)
    tree.bind("<Control-c>", lambda e: copy_titles(tree.selection()))
    sumline = hint(t1, "")
    sumline.configure(foreground="#333")
    sumline.grid(row=10, column=0, columnspan=2, sticky="ew", pady=(4, 0))
    cf = ttk.Frame(t1)
    cf.grid(row=11, column=0, columnspan=2, sticky="w", pady=(4, 0))
    dl_btn = MainButton(cf, text="2. Tải video đã chọn", state="disabled", command=do_download)
    dl_btn.pack(side="left")
    ttk.Button(cf, text="Đảo chọn dòng đang bôi đen (Space)", command=toggle_selected).pack(side="left", padx=6)
    reports = ReportTools(SimpleNamespace(
        root=root, log=log, prog=prog, stop=stop, call=lambda fn: q.put(("call", fn)), start_worker=start_worker,
        buttons=all_buttons, MainButton=MainButton, known_file=app_data_dir() / "hashtags.json",
        open_file=lambda p: os.startfile(p) if hasattr(os, "startfile") else open_path(p),
        result=lambda: listed["res"], shown=shown_videos, picked=lambda: shown_videos(set(tree.selection())),
        downloaded=lambda: {i for i in tree.get_children() if tree.set(i, "state") == "Đã tải"},
        save_dir=lambda: v_out.get().strip(), by_channel=v_bych.get, changed=redraw_tags))
    MainButton(cf, text="Xuất báo cáo Excel", command=reports.export).pack(side="left", padx=(10, 0))
    hf = ttk.Frame(t1)
    hf.grid(row=12, column=0, columnspan=2, sticky="w", pady=(6, 0))
    reports.build(hf)
    hint(t1, "Bấm tiêu đề hoặc ô hashtag để chép; chuột phải để chép link, sửa bản dịch. Bấm tên cột để sắp xếp. Kéo "
             "thanh ngang (hoặc Shift + lăn chuột) để xem hết cột. Tích ô đầu dòng để chọn; có điều kiện lấy thì 'Số video "
             "tối đa' đếm video khớp. Dịch hashtag dùng Google (hashtag được gửi lên Google), bị chặn thì 'Chép để tự dịch' "
             "rồi 'Dán bản dịch'.").grid(row=13, column=0, columnspan=2, sticky="ew", pady=(4, 0))

    # ======================= TAB 1b: TẢI VIDEO TỪ LINK =======================
    t1b = new_tab("1b. Tải video từ link")
    t1b.columnconfigure(1, weight=1)
    v_lk_out = tk.StringVar(value=settings.get("link_out", DEFAULT_OUT))
    ttk.Label(t1b, text="Link video (mỗi dòng một link):").grid(row=0, column=0, columnspan=2, sticky="w")
    lk_txt = tk.Text(t1b, height=12, wrap="none", font=("Consolas", 9))
    lk_txt.grid(row=1, column=0, columnspan=2, sticky="ew", pady=(2, 4))
    lk_txt.insert("1.0", settings.get("link_text", ""))
    hint(t1b, "Nhận: douyin.com/video/<id>, link có modal_id=<id> (ví dụ trang user/self?...&modal_id=...), link chia sẻ "
              "v.douyin.com/..., hoặc chỉ số ID.").grid(row=2, column=0, columnspan=2, sticky="ew")
    lf_ = ttk.Frame(t1b)
    ttk.Entry(lf_, textvariable=v_lk_out).pack(side="left", fill="x", expand=True)
    ttk.Button(lf_, text="Chọn...", command=lambda: browse_dir(v_lk_out)).pack(side="left", padx=(6, 0))
    ttk.Button(lf_, text="Mở", width=5, command=lambda: open_path(v_lk_out)).pack(side="left", padx=(4, 0))
    ttk.Label(t1b, text="Lưu vào thư mục:").grid(row=3, column=0, sticky="w", pady=3)
    lf_.grid(row=3, column=1, sticky="ew", pady=3)
    hint(t1b, "Video tải về là bản KHÔNG có watermark Douyin (link phát gốc), luôn kèm ảnh bìa gốc. Dùng chung trình duyệt "
              "và 'Chạy ẩn Chrome' với tab 1.").grid(row=4, column=0, columnspan=2, sticky="ew")
    lk_status = ttk.Label(t1b, text="Dán link rồi bấm 'Tải video'.", foreground="#666")

    def lk_count(_=None):
        ids, shorts = parse_video_links(lk_txt.get("1.0", "end"))
        n = len(ids) + len(shorts)
        lk_status.configure(text=f"Nhận ra {n} video." if n else "Chưa nhận ra link video nào.",
                            foreground="#0a7a2f" if n else "#666")
    lk_txt.bind("<KeyRelease>", lk_count)
    lk_txt.bind("<<Paste>>", lambda e: root.after(50, lk_count))

    def lk_cfg():
        """Cấu hình tải từ link, hoặc None (đã báo) nếu chưa dán link nào."""
        text = lk_txt.get("1.0", "end")
        ids, shorts = parse_video_links(text)
        if not ids and not shorts:
            messagebox.showwarning("Chưa có link", "Dán ít nhất 1 link video Douyin.")
            return None
        return dict(text=text, profile=str(app_data_dir() / "browser_profile"), channel=v_channel.get(),
                    hidden=v_hidden.get(), thumbs=True, info=False, sleep=float(v_sleep.get()), mute=v_mute.get(),
                    report=make_sheet(), **music_cfg())

    def lk_wait_user(ready=None):
        q.put(("waiting", None))
        while not user_go.is_set():
            if stop.is_set() or (ready and ready()):
                break
            time.sleep(0.3)

    def lk_fetch(cfg):
        """(thread nền) Lấy thông tin video và hiện kênh đăng video lên tab."""
        res = fetch_videos(cfg, log, prog, lk_wait_user, stop)
        if not res["items"]:
            raise RuntimeError("Không lấy được video nào từ các link này.")
        channels = channels_of(res["items"])
        q.put(("call", lambda: show_channels(channels)))
        return res, channels

    def do_link_download():
        cfg = lk_cfg()
        if not cfg:
            return
        out = v_lk_out.get().strip()
        if not out:
            messagebox.showwarning("Chưa chọn thư mục", "Chọn thư mục lưu video.")
            return
        cfg.update(out=out, per_video=True, by_channel=False)    # mỗi video một thư mục riêng (kèm phiếu thong_tin.txt)
        send = up_tab.after_download()
        if not send:
            return
        show_channels(None)

        def work():
            res, _ = lk_fetch(cfg)
            r = download_items(cfg, res, log, prog, stop)
            if res["failed"]:
                r += f"\nKhông lấy được {len(res['failed'])} video: " + ", ".join(res["failed"][:10])
            folders = res.get("folders", [])
            if len(folders) == 1:                             # tải 1 video: tab 2 lấy luôn thư mục của video đó
                q.put(("call", lambda: v_cmp_folder.set(folders[0])))
            if folders:
                r += f"\n\nMỗi video một thư mục trong {out}:\n" + "\n".join(Path(f).name for f in folders[:15]) + \
                     ("\n..." if len(folders) > 15 else "")
            return r + send(downloaded_videos(out, res))

        start_worker(work, lambda r: r)

    def do_tidy():
        """Sắp xếp lại thư mục có sẵn: đổi file trong thư mục riêng của từng video sang tên mới, đặt ảnh bìa thư mục."""
        out = v_lk_out.get().strip()
        if not out or not Path(out).is_dir():
            messagebox.showwarning("Chưa chọn thư mục", "Chọn thư mục lưu video có sẵn.")
            return
        if not messagebox.askyesno(
                "Sắp xếp lại thư mục",
                f"Trong {out} (và các thư mục kênh bên trong):\n\n"
                "• Thư mục riêng của từng video: đổi video và file đi kèm sang tên mới "
                "<ngày>_<ID>_<loại>_<tên> (videoGoc, sub, subViet, thumbnail, vi_thuyetminh...). "
                "File bạn tự đặt tên giữ nguyên; có file đang mở thì thư mục đó không đổi gì.\n"
                "• Lấy ảnh bìa video làm ảnh của thư mục video / thư mục kênh.\n\n"
                "Nội dung file không bị sửa. Làm luôn?"):
            return

        def work():
            r = workspace.tidy_folders(out, log)
            return (f"Đã đổi tên {r['renamed']} thư mục video, đặt ảnh bìa cho {r['covered']} thư mục"
                    + (f", bỏ qua {r['skipped']}" if r["skipped"] else "") + ".\n\n"
                    "Explorer đang mở thư mục đó thì bấm F5 (hoặc mở lại) để thấy ảnh bìa mới.")

        start_worker(work, lambda r: r)

    def do_link_channel():
        """Chỉ xem kênh của video trong link, không tải gì."""
        cfg = lk_cfg()
        if not cfg:
            return
        show_channels(None)

        def work():
            lk_fetch(cfg)
            return None

        start_worker(work, show_timing=False)

    def use_channel(ch):
        v_url.set(ch["url"])
        if v_bych.get() and v_lk_out.get().strip():
            v_out.set(v_lk_out.get().strip())                # tab 1 tự tạo / dùng lại đúng thư mục kênh trong đó
        nb.select(t1.outer)
        log(f"Đã điền link kênh {ch['name']} vào tab 1, lưu vào: {v_out.get()}. Bấm '1. Lấy danh sách video' "
            f"(chỉ tải kênh đã được tác giả đồng ý).")

    def copy_link(ch):
        root.clipboard_clear()
        root.clipboard_append(ch["url"])
        log(f"Đã chép link kênh: {ch['url']}")

    def show_channels(channels):
        """None = ẩn khung; [] = video không có thông tin kênh; còn lại: mỗi kênh một khối."""
        for w in lk_chan.winfo_children():
            w.destroy()
        if channels is None:
            lk_chan.grid_remove()
            return
        if not channels:
            ttk.Label(lk_chan, text="Không lấy được tên kênh (Douyin không trả đủ dữ liệu cho video này).",
                      foreground="#666").pack(anchor="w")
        for n, ch in enumerate(channels):
            box = ttk.Frame(lk_chan)
            box.pack(fill="x", pady=(8 if n else 0, 0))
            ttk.Label(box, text=f"{ch['name']}", font=("Segoe UI", 11, "bold")).pack(anchor="w")
            ttk.Label(box, text=f"ID kênh: {ch['id'] or '?'}   •   Username: {ch['username'] or '?'}   •   "
                                f"{ch['count']} video trong các link đã dán", foreground="#666").pack(anchor="w")
            if not ch["url"]:
                continue
            link = ttk.Label(box, text=ch["url"], foreground="#1a56b0", cursor="hand2", wraplength=800, justify="left")
            link.pack(anchor="w", pady=(2, 4))
            link.bind("<Button-1>", lambda e, c=ch: webbrowser.open(c["url"]))
            row_ = ttk.Frame(box)
            row_.pack(anchor="w")
            MainButton(row_, text="Tải cả kênh này", command=lambda c=ch: use_channel(c)).pack(side="left")
            ttk.Button(row_, text="Chép link kênh", command=lambda c=ch: copy_link(c)).pack(side="left", padx=8)
            ttk.Button(row_, text="Mở trang kênh", command=lambda c=ch: webbrowser.open(c["url"])).pack(side="left")
        lk_chan.grid()

    checks = ttk.Frame(t1b)
    checks.grid(row=5, column=0, columnspan=2, sticky="w", pady=(6, 0))
    ttk.Label(checks, foreground="#555", justify="left", wraplength=900,
              text="Mỗi video tải về là MỘT thư mục riêng trong thư mục lưu: <ngày>_<giờ phút tải>_<kênh>_<tên>_<6 số cuối ID> "
                   "(vd 20261212_1842_古卷残灯_水莽鬼_355750), ảnh bìa video làm ảnh thư mục. File bên trong đặt tên "
                   "<ngày>_<ID>_<loại>_<tên>: videoGoc, thumbnail, tieuDe, sub, subViet, vi_thuyetminh...; phiếu thong_tin.txt "
                   "ghi kênh, link, giờ tải và nhật ký đã làm gì. Tab 3 làm sub, xuất video ngay trong thư mục đó. "
                   "Video đã tải rồi thì không tải lại. 'Sắp xếp lại thư mục': đổi thư mục cũ sang tên mới + ảnh bìa.").pack(anchor="w")
    ttk.Checkbutton(checks, text=AUTO_TEXT, variable=v_upauto).pack(anchor="w", pady=(4, 0))
    ttk.Checkbutton(checks, text=MUTE_TEXT, variable=v_mute).pack(anchor="w", pady=(2, 0))
    music_row(checks).pack(anchor="w", pady=(2, 0), padx=(22, 0))
    refresh_music()
    v_mute.trace_add("write", sync_music_state)
    v_bt_music.trace_add("write", sync_music_state)
    sync_music_state()
    sheet_row(checks).pack(anchor="w", pady=(4, 0))
    refresh_sheet_labels()
    lb_ = ttk.Frame(t1b)
    lb_.grid(row=6, column=0, columnspan=2, sticky="w", pady=(6, 0))
    b = MainButton(lb_, text="Tải video", command=do_link_download)
    b.pack(side="left")
    all_buttons.append(b)
    b = ttk.Button(lb_, text="Xem tên kênh", command=do_link_channel)
    b.pack(side="left", padx=(8, 0))
    all_buttons.append(b)
    b = ttk.Button(lb_, text="Sắp xếp lại thư mục", command=do_tidy)
    b.pack(side="left", padx=(8, 0))
    all_buttons.append(b)
    go_btn2 = ttk.Button(lb_, text="Đã đăng nhập xong - Tiếp tục", state="disabled",
                         command=lambda: (user_go.set(), go_btn2.configure(state="disabled")))
    go_btn2.pack(side="left", padx=8)
    lk_status.grid(row=7, column=0, columnspan=2, sticky="w", pady=(6, 2))
    lk_chan = ttk.LabelFrame(t1b, text="Kênh đăng video", padding=8)
    lk_chan.grid(row=8, column=0, columnspan=2, sticky="ew", pady=(4, 0))
    lk_chan.grid_remove()
    lk_count()

    # ======================= TAB 2: GHÉP VIDEO =======================
    t2 = new_tab("2. Ghép video + watermark")
    t2.columnconfigure(1, weight=1)
    v_cmp_folder = tk.StringVar(value=settings.get("cmp_folder", DEFAULT_OUT))
    v_cmp_out = tk.StringVar(value=settings.get("cmp_out", str(Path(DEFAULT_OUT).parent / "tong_10p.mp4")))
    v_target = tk.DoubleVar(value=10.0)
    v_order = tk.StringVar(value="oldest")
    v_size = tk.StringVar(value="1920x1080")
    v_fps = tk.IntVar(value=30)
    v_exact = tk.BooleanVar(value=False)
    v_mode = tk.StringVar(value="text")
    v_text = tk.StringVar(value="nimokids")
    v_logo = tk.StringVar(value="")
    v_fsize = tk.IntVar(value=44)
    v_logoh = tk.IntVar(value=110)
    v_op = tk.DoubleVar(value=0.35)
    v_speed = tk.DoubleVar(value=0.15)
    v_crf = tk.IntVar(value=21)
    v_wm_on = tk.BooleanVar(value=True)
    v_cover = tk.BooleanVar(value=False)
    v_cover_style = tk.StringVar(value="Làm mờ")
    v_cover_top = tk.DoubleVar(value=88.0)
    v_cover_h = tk.DoubleVar(value=9.0)
    v_cover_w = tk.DoubleVar(value=100.0)
    v_cover_fit = tk.BooleanVar(value=True)
    v_cover_pad = tk.DoubleVar(value=0.5)
    v_vsub = tk.BooleanVar(value=False)
    v_vsub_dir = tk.StringVar(value=settings.get("cmp_vsub", str(Path(DEFAULT_OUT) / "subtitles")))
    v_vsub_size = tk.DoubleVar(value=5.0)

    def path_row(parent, r, label, var, chooser):
        ttk.Label(parent, text=label).grid(row=r, column=0, sticky="w", pady=3)
        fr = ttk.Frame(parent)
        ttk.Entry(fr, textvariable=var).pack(side="left", fill="x", expand=True)
        if isinstance(chooser, (list, tuple)):
            for name, cmd in chooser:
                ttk.Button(fr, text=name, command=cmd).pack(side="left", padx=(6, 0))
        else:
            ttk.Button(fr, text="Chọn...", command=chooser).pack(side="left", padx=(6, 0))
        ttk.Button(fr, text="Mở", width=5, command=lambda: open_path(var)).pack(side="left", padx=(4, 0))
        fr.grid(row=r, column=1, sticky="ew", pady=3)

    path_row(t2, 0, "Thư mục video nguồn:", v_cmp_folder, lambda: browse_dir(v_cmp_folder))
    path_row(t2, 1, "File video xuất ra:", v_cmp_out,
             lambda: browse_file(v_cmp_out, [("MP4", "*.mp4")], save=True))
    g = ttk.Frame(t2)
    ttk.Label(g, text="Thời lượng (phút):").pack(side="left")
    ttk.Spinbox(g, from_=1, to=120, increment=1, width=5, textvariable=v_target).pack(side="left", padx=6)
    ttk.Label(g, text="Thứ tự:").pack(side="left", padx=(12, 0))
    ttk.Combobox(g, values=["oldest", "newest", "random"], width=8, textvariable=v_order,
                 state="readonly").pack(side="left", padx=6)
    ttk.Label(g, text="Khung hình:").pack(side="left", padx=(12, 0))
    ttk.Combobox(g, values=["1920x1080", "1280x720", "1080x1920"], width=10, textvariable=v_size).pack(side="left", padx=6)
    ttk.Label(g, text="FPS:").pack(side="left", padx=(12, 0))
    ttk.Spinbox(g, from_=15, to=60, width=4, textvariable=v_fps).pack(side="left", padx=6)
    g.grid(row=2, column=0, columnspan=2, sticky="w", pady=3)
    g2 = ttk.Frame(t2)
    ttk.Checkbutton(g2, text="Cắt đúng bằng thời lượng (có thể cắt ngang video cuối)", variable=v_exact).pack(side="left")
    ttk.Label(g2, text="Chất lượng CRF (nhỏ = nét hơn, nặng hơn):").pack(side="left", padx=(24, 0))
    ttk.Spinbox(g2, from_=16, to=30, width=4, textvariable=v_crf).pack(side="left", padx=6)
    g2.grid(row=3, column=0, columnspan=2, sticky="w")

    wm_head = ttk.Checkbutton(t2, text="Chèn watermark di chuyển", variable=v_wm_on)
    lf = ttk.LabelFrame(t2, labelwidget=wm_head, padding=8)
    lf.grid(row=4, column=0, columnspan=2, sticky="ew", pady=6)
    lf.columnconfigure(2, weight=1)
    ttk.Radiobutton(lf, text="Chữ", variable=v_mode, value="text").grid(row=0, column=0, sticky="w")
    ttk.Entry(lf, textvariable=v_text, width=20).grid(row=0, column=1, sticky="w", padx=6)
    fs = ttk.Frame(lf)
    ttk.Label(fs, text="Cỡ chữ:").pack(side="left")
    ttk.Spinbox(fs, from_=12, to=200, width=5, textvariable=v_fsize).pack(side="left", padx=6)
    fs.grid(row=0, column=2, sticky="w")
    ttk.Radiobutton(lf, text="Logo PNG", variable=v_mode, value="logo").grid(row=1, column=0, sticky="w", pady=4)
    ttk.Entry(lf, textvariable=v_logo).grid(row=1, column=1, columnspan=2, sticky="ew", padx=6)
    lb = ttk.Frame(lf)
    ttk.Button(lb, text="Chọn...", command=lambda: browse_file(v_logo, [("PNG", "*.png")])).pack(side="left")

    def gen_logo():
        try:
            im, _ = make_logo_png(None, 800)
            dst = filedialog.asksaveasfilename(defaultextension=".png", initialfile="nimokids_logo.png",
                                               filetypes=[("PNG", "*.png")])
            if dst:
                im.save(dst)
                v_logo.set(dst)
                v_mode.set("logo")
                log(f"Đã tạo logo: {dst}")
        except ImportError:
            messagebox.showwarning("Thiếu Pillow", "Chạy: python -m pip install pillow")

    ttk.Button(lb, text="Tạo logo Nimo Kids", command=gen_logo).pack(side="left", padx=6)
    lb.grid(row=1, column=3, sticky="e")
    fs2 = ttk.Frame(lf)
    ttk.Label(fs2, text="Chiều cao logo (px):").pack(side="left")
    ttk.Spinbox(fs2, from_=30, to=500, width=5, textvariable=v_logoh).pack(side="left", padx=6)
    ttk.Label(fs2, text="Độ đậm (0-1):").pack(side="left", padx=(12, 0))
    ttk.Spinbox(fs2, from_=0.1, to=1.0, increment=0.05, width=5, textvariable=v_op).pack(side="left", padx=6)
    ttk.Label(fs2, text="Tốc độ (nhỏ = chậm):").pack(side="left", padx=(12, 0))
    ttk.Spinbox(fs2, from_=0.03, to=1.0, increment=0.01, width=5, textvariable=v_speed).pack(side="left", padx=6)
    fs2.grid(row=2, column=0, columnspan=4, sticky="w", pady=(4, 0))

    cf2 = ttk.LabelFrame(t2, text="Chữ trong video", padding=8)
    cf2.grid(row=5, column=0, columnspan=2, sticky="ew", pady=(0, 8))
    cf2.columnconfigure(1, weight=1)
    c1 = ttk.Frame(cf2)
    ttk.Checkbutton(c1, text="Che phụ đề cũ (chữ Trung)", variable=v_cover).pack(side="left")
    ttk.Label(c1, text="Kiểu:").pack(side="left", padx=(12, 0))
    ttk.Combobox(c1, values=["Làm mờ", "Hộp đen"], width=9, textvariable=v_cover_style,
                 state="readonly").pack(side="left", padx=6)
    ttk.Label(c1, text="Từ mép trên (%):").pack(side="left", padx=(12, 0))
    ttk.Spinbox(c1, from_=0, to=99, increment=1, width=5, textvariable=v_cover_top).pack(side="left", padx=6)
    ttk.Label(c1, text="Cao (%):").pack(side="left", padx=(12, 0))
    ttk.Spinbox(c1, from_=2, to=40, increment=1, width=5, textvariable=v_cover_h).pack(side="left", padx=6)
    ttk.Label(c1, text="Rộng (%):").pack(side="left", padx=(12, 0))
    ttk.Spinbox(c1, from_=10, to=100, increment=1, width=5, textvariable=v_cover_w).pack(side="left", padx=6)
    c1.grid(row=0, column=0, columnspan=3, sticky="w")
    c1b = ttk.Frame(cf2)
    ttk.Checkbutton(c1b, text="Khung che bám theo chữ phụ đề Việt (đổi theo từng câu)",
                    variable=v_cover_fit).pack(side="left", padx=(0, 6))
    ttk.Label(c1b, text="Che sớm/trễ thêm (giây):").pack(side="left")
    ttk.Spinbox(c1b, from_=0, to=3, increment=0.1, width=5, textvariable=v_cover_pad).pack(side="left", padx=6)
    c1b.grid(row=1, column=0, columnspan=3, sticky="w", pady=(6, 0))
    c2 = ttk.Frame(cf2)
    ttk.Checkbutton(c2, text="Chèn phụ đề tiếng Việt (file SRT)", variable=v_vsub).pack(side="left")
    ttk.Label(c2, text="Cỡ chữ (% chiều cao):").pack(side="left", padx=(12, 0))
    ttk.Spinbox(c2, from_=2, to=15, increment=0.5, width=5, textvariable=v_vsub_size).pack(side="left", padx=6)
    c2.grid(row=2, column=0, columnspan=3, sticky="w", pady=(6, 0))
    ttk.Label(cf2, text="Thư mục SRT tiếng Việt:").grid(row=3, column=0, sticky="w", pady=(6, 0), padx=(0, 6))
    cf3 = ttk.Frame(cf2)
    ttk.Entry(cf3, textvariable=v_vsub_dir).pack(side="left", fill="x", expand=True)
    ttk.Button(cf3, text="Chọn...", command=lambda: browse_dir(v_vsub_dir)).pack(side="left", padx=(6, 0))
    ttk.Button(cf3, text="Mở", width=5, command=lambda: open_path(v_vsub_dir)).pack(side="left", padx=(4, 0))
    cf3.grid(row=3, column=1, sticky="ew", pady=(6, 0))
    c4 = ttk.Frame(cf2)
    b_det = ttk.Button(c4, text="Tự dò vị trí chữ Trung", command=lambda: do_detect())
    b_det.pack(side="left")
    b_pv = ttk.Button(c4, text="Xem thử 1 khung hình", command=lambda: do_preview())
    b_pv.pack(side="left", padx=8)
    all_buttons.extend([b_det, b_pv])
    c4.grid(row=4, column=0, columnspan=3, sticky="w", pady=(6, 0))
    hint(cf2, "Khung che tự rộng hơn cả chữ Trung lẫn dòng phụ đề Việt dài nhất. Tên file SRT khớp tên video: "
              "'tên_video.vi.srt' (ưu tiên) hoặc 'tên_video.srt'; tool tự gộp phụ đề các video theo đúng thứ tự ghép, bỏ qua "
              "file SRT tiếng Trung. Che chữ cũ ở vị trí nào thì phụ đề Việt nằm đúng dải đó.").grid(
        row=5, column=0, columnspan=3, sticky="ew", pady=(4, 0))

    def cmp_cfg():
        mode = v_mode.get() if v_wm_on.get() else "none"
        return dict(
            folder=v_cmp_folder.get().strip(), out=v_cmp_out.get().strip(),
            target=float(v_target.get()) * 60, tol=0.15, order=v_order.get(),
            size=v_size.get().strip(), fps=int(v_fps.get()), exact=v_exact.get(), crf=int(v_crf.get()),
            wm=dict(mode=mode, text=v_text.get() or "nimokids", font=None, fontsize=int(v_fsize.get()),
                    logo=v_logo.get().strip(), logo_h=int(v_logoh.get()),
                    opacity=round(float(v_op.get()), 2), speed=float(v_speed.get()), margin=30),
            cover=dict(top=float(v_cover_top.get()), height=float(v_cover_h.get()), width=float(v_cover_w.get()),
                       style="box" if v_cover_style.get() == "Hộp đen" else "blur",
                       fit=bool(v_cover_fit.get()), pad=float(v_cover_pad.get())) if v_cover.get() else None,
            vsub=dict(folder=v_vsub_dir.get().strip(), size=float(v_vsub_size.get())) if v_vsub.get() else None)

    def do_detect():
        src = v_cmp_folder.get().strip()
        vids = source_videos(src) if src else []
        if not vids:
            messagebox.showwarning("Thiếu video", "Chọn 1 video hoặc thư mục có file .mp4 trước.")
            return

        def work():
            if not ensure_rapidocr(log):
                raise RuntimeError("Cài thư viện nhận dạng chữ thất bại. Mở PowerShell chạy: "
                                   "py -3.13 -m pip install rapidocr-onnxruntime")
            log(f"Đang dò chữ Trung ở nửa dưới video (lấy mẫu trong {min(3, len(vids))} video)...")
            r = detect_cn_region(vids, log, stop)
            if not r:
                raise RuntimeError("Không thấy dòng phụ đề chữ Trung nào. Có thể video không có phụ đề cứng, "
                                   "hoặc chữ quá mờ: hãy đặt vị trí bằng tay rồi bấm 'Xem thử 1 khung hình'.")

            def apply():
                v_cover_top.set(r["top"])
                v_cover_h.set(r["height"])
                v_cover_w.set(r["width"])
                v_cover.set(True)
            q.put(("call", apply))
            log(f"Đã dò xong: chữ Trung ở {r['top']}% → {r['top'] + r['height']:.1f}% chiều cao, rộng {r['width']}% khung "
                f"(thấy ở {r['seen']}/{r['frames']} khung hình). Đã điền vào các ô; bấm 'Xem thử' để kiểm tra.")
            return None

        start_worker(work, show_timing=False)

    def show_preview(path):
        win = tk.Toplevel(root)
        win.title("Xem thử 1 khung hình")
        try:
            from PIL import Image, ImageTk
            im = Image.open(path)
            im.thumbnail((960, 600))
            ph = ImageTk.PhotoImage(im)
            lbl = ttk.Label(win, image=ph)
            lbl.image = ph
            lbl.pack(padx=8, pady=8)
        except Exception:
            ttk.Label(win, text=f"Ảnh xem thử đã lưu ở:\n{path}").pack(padx=20, pady=20)

    def do_preview():
        if not v_cover.get() and not v_vsub.get():
            messagebox.showwarning("Chưa bật", "Tích 'Che phụ đề cũ' hoặc 'Chèn phụ đề tiếng Việt' để xem thử.")
            return
        dest = Path(tempfile.gettempdir()) / "douyin_tool_preview.png"

        def work():
            p = preview_frame(cmp_cfg(), log, dest)
            q.put(("call", lambda: show_preview(p)))
            log("Đã dựng khung hình xem thử.")
            return None

        start_worker(work, show_timing=False)

    bt = ttk.Frame(t2)
    bt.grid(row=8, column=0, columnspan=2, sticky="w", pady=(10, 0))
    b1 = ttk.Button(bt, text="Xem danh sách sẽ ghép",
                    command=lambda: start_worker(lambda: run_compile(cmp_cfg(), log, prog, stop, dry=True)))
    b2 = MainButton(bt, text="Render video tổng",
                    command=lambda: start_worker(lambda: run_compile(cmp_cfg(), log, prog, stop),
                                                 lambda r: f"Đã tạo xong:\n{r}"))
    b2.pack(side="left")
    b1.pack(side="left", padx=8)
    all_buttons += [b1, b2]

    # ======================= TAB SUB DOUYIN: trọn gói 1 video =======================
    t5 = new_tab("3. Sub Douyin")
    t5.columnconfigure(0, weight=1)
    v_sd_video = tk.StringVar(value=settings.get("sd_video", ""))
    v_sd_top = tk.DoubleVar(value=88.0)
    v_sd_h = tk.DoubleVar(value=9.0)
    v_sd_size = tk.DoubleVar(value=7.0)
    v_sd_bg = tk.IntVar(value=100)                    # độ đậm nền đen bo góc sau chữ Việt (%), 0 = không nền
    v_sd_blur = tk.BooleanVar(value=False)            # làm mờ chữ Trung (mặc định tắt vì đã có nền đen)
    v_sd_wm = tk.BooleanVar(value=False)
    v_sd_auto = tk.BooleanVar(value=True)             # luôn tự dò vị trí chữ Trung; chỉ tắt khi người dùng tự sửa hai ô số
    v_sd_autosize = tk.BooleanVar(value=True)         # cỡ chữ sub tự chọn vừa dòng chữ Trung (theo ô "Cao")
    v_sd_style = tk.StringVar(value=SUB_STYLES["den"])    # kiểu sub: trắng nền đen / vàng viền đen + làm mờ chữ Trung
    # tool đang tự điền hai ô số; dòng chữ Trung vừa dò (%): bề ngang, chiều cao thật 1 dòng, tâm dọc, tâm ngang
    sd_region = {"filling": False, "zh_width": None, "line": None, "mid": None, "cx": None}
    SD_DOT = ("zh_width", "line", "mid", "cx")

    def sd_style():
        return next((k for k, v in SUB_STYLES.items() if v == v_sd_style.get()), "den")

    def sd_fit_size(*_):
        """Tự chọn cỡ chữ đang bật: điền cỡ chữ vừa dòng chữ Trung (theo ô Cao) vào ô cỡ chữ cho thấy."""
        if v_sd_autosize.get():
            try:
                v_sd_size.set(style_fit_size(float(v_sd_h.get()), sd_style(), sd_region["line"],
                                             sd_fonts.get(v_sd_font.get())))
            except (tk.TclError, ValueError):
                pass

    def sd_fill_region(found):
        sd_region["filling"] = True
        try:
            v_sd_top.set(found["top"])
            v_sd_h.set(found["height"])
            for k in SD_DOT:
                sd_region[k] = found.get(k)
        finally:
            sd_region["filling"] = False
        sd_fit_size()

    def sd_region_typed(*_):
        if not sd_region["filling"]:
            v_sd_auto.set(False)
            for k in SD_DOT:                                 # bạn tự đặt vùng: bỏ số đo của lần dò trước
                sd_region[k] = None
            sd_fit_size()

    v_sd_top.trace_add("write", sd_region_typed)
    v_sd_h.trace_add("write", sd_region_typed)
    sd_fonts = sub_fonts()                            # {tên: file}; font đầu tiên là mặc định
    v_sd_font = tk.StringVar(value=next((n for n in ("Tahoma", "Arial") if n in sd_fonts), next(iter(sd_fonts), "")))
    v_sd_font.trace_add("write", sd_fit_size)             # font khác cao khác: tự chọn cỡ chữ tính lại
    v_sd_wmtext = tk.StringVar(value="nimokids")

    def sd_short(name, limit=52):
        """Tên file dài (có cả tiêu đề tiếng Trung) thì cắt giữa cho gọn một dòng, giữ đầu và đuôi."""
        return name if len(name) <= limit else f"{name[:limit - 27]}…{name[-26:]}"

    def sd_files(video):
        """(sub Trung, sub Việt, video xuất "chỉ sub") của một video; đã gom vào thư mục riêng thì tất cả cạnh video."""
        p = workspace.places(video)
        return p["zh"], p["vi"], sub_outputs(video, p["out_dir"])["sub"]

    def sd_paths():
        video = Path(v_sd_video.get().strip() or "_")
        if not video.is_file():
            messagebox.showwarning("Thiếu video", "Bấm 'Chọn video...' trước.")
            return None
        return (video,) + sd_files(video)

    def sd_refresh(*_):
        video = Path(v_sd_video.get().strip() or "_")
        if not video.is_file():
            sd_state.config(text="Chưa chọn video.", foreground="#666")
            sd_show_srt(None)
            sd_show_videos(None)
            sd_show_folder(None)
            sd_card_show()
            return
        zh, vi = ("đã có" if p.is_file() else "chưa có" for p in sd_files(video)[:2])
        done = [VIDEO_KINDS[k] for k, f in sub_outputs(video, workspace.places(video)["out_dir"]).items() if f.is_file()]
        sd_state.config(text=f"Sub tiếng Trung: {zh}   |   Sub tiếng Việt: {vi}   |   Video đã xuất: {', '.join(done) or 'chưa có'}",
                        foreground="#0a7a2f")
        sd_show_srt(video)
        sd_show_videos(video)
        sd_show_folder(video)
        sd_card_show()

    VIDEO_KINDS = {"both": "sub + thuyết minh", "sub": "chỉ sub", "dub": "chỉ thuyết minh"}

    def sd_show_videos(video):
        """Tên các video đã xuất ngay dưới hàng nút Bước 2; bấm vào tên để mở thư mục chứa file."""
        outs = sub_outputs(video, workspace.places(video)["out_dir"]) if video else {}
        for kind, label in sd_video_lbls.items():
            label.pack_forget()
            f = outs.get(kind)
            if not f or not f.is_file():
                continue
            new = sd_fresh.get("video") == f
            label.config(text=f"{'✔ Vừa xuất' if new else 'Video'} ({VIDEO_KINDS[kind]}): {sd_short(f.name)}  "
                              f"({f.stat().st_size / 1e6:.1f} MB, {datetime.fromtimestamp(f.stat().st_mtime):%H:%M %d/%m})",
                         foreground="#0a7a2f" if new else "#1a56b0", cursor="hand2")
            label.bind("<Button-1>", lambda e, path=f: open_path(str(path)))
            label.pack(anchor="w")

    def sd_exported(path):
        sd_fresh["video"] = path
        sd_refresh()

    sd_fresh = {"path": None}                            # file sub vừa tạo trong lần mở này (để ghi "Vừa tạo")

    def sd_show_srt(video):
        """Tên file sub (tiếng Trung và tiếng Việt) ngay dưới hàng nút Bước 1; bấm vào tên để mở thư mục chứa file."""
        zh_file, vi_file = sd_files(video)[:2] if video else (None, None)
        for label, bin_btn, f, name in ((sd_zh_lbl, b_sd_del_zh, zh_file, "Sub tiếng Trung"), (sd_vi_lbl, b_sd_del, vi_file, "Sub tiếng Việt")):
            if not f or not f.is_file():
                label.config(text=f"{name}: chưa có file.", foreground="#666", cursor="")
                label.unbind("<Button-1>")
                bin_btn.pack_forget()
                continue
            bin_btn.pack(side="left", padx=(0, 6), before=label)       # icon xóa ngay trước tên file
            new = sd_fresh["path"] == f
            when = datetime.fromtimestamp(f.stat().st_mtime)
            label.config(text=f"{'✔ Vừa tạo' if new else name}: {sd_short(f.name)}  ({len(read_srt(f))} câu, {when:%H:%M %d/%m})",
                         foreground="#0a7a2f" if new else "#1a56b0", cursor="hand2")
            label.bind("<Button-1>", lambda e, path=f: open_path(str(path)))
        warning = sd_mismatch(video) if video else None
        bad = textless_cues(vi_file)[0] if vi_file and vi_file.is_file() else []
        if bad:
            note = (f"{len(bad)} câu sub Việt không phải chữ (câu {number_ranges([n for n, *_ in bad])}): "
                    f"sẽ không chèn sub, không thuyết minh.")
            warning = f"{warning}\n⚠ {note}" if warning else note
        if warning:
            sd_warn_lbl.config(text="⚠ " + warning)
            sd_warn_lbl.pack(anchor="w", pady=(2, 0))
        else:
            sd_warn_lbl.pack_forget()

    def sd_mismatch(video):
        """Câu cảnh báo nếu sub Trung và sub Việt của video không bằng số câu, không thì None."""
        zh_file, vi_file = sd_files(video)[:2]
        if not (zh_file.is_file() and vi_file.is_file()):
            return None
        return srt_mismatch(read_srt(zh_file), read_srt(vi_file))

    def sd_created(path):
        sd_fresh["path"] = path
        sd_refresh()

    def sd_pick_video():
        cur = Path(v_sd_video.get().strip() or DEFAULT_OUT)
        start = cur.parent if cur.suffix else cur
        if cur.suffix and workspace.in_project(cur):         # đang ở thư mục riêng của video trước: mở ra thư mục chứa nó
            start = start.parent
        f = filedialog.askopenfilename(initialdir=str(start), filetypes=[("Video MP4", "*.mp4"), ("Mọi file", "*.*")])
        if f:
            v_sd_video.set(f)

    def sd_open_dir(index):
        p = sd_paths()
        if p:
            folder = p[index].parent
            open_path(str(folder if folder.is_dir() else p[0].parent))

    def sd_organize(video):
        """Gom video và các file của nó vào thư mục riêng (đã gom thì thôi). Trả đường dẫn video mới, None nếu không được."""
        try:
            new, moved = workspace.organize(video, log)
        except (OSError, RuntimeError) as e:
            log(f"LỖI: {e}")
            messagebox.showerror("Không gom được file", str(e))
            return None
        if new != video:
            image = v_sd_card.get().strip()
            sd_card["video"] = str(new)                      # vẫn video đó, chỉ đổi chỗ: giữ ảnh và số giây đã điền
            if sd_card["scanned"] == str(video):
                sd_card["scanned"] = str(new)
            sd_fresh["path"] = moved.get(sd_fresh["path"], sd_fresh["path"])
            v_sd_video.set(str(new))
            if image and Path(image) in moved:
                v_sd_card.set(str(moved[Path(image)]))
            follow_video(video, new)
        return new

    def sd_shorten():
        p = sd_paths()
        if p and sd_organize(p[0]) == p[0]:
            messagebox.showwarning("Chưa đổi được tên", "Xem nhật ký bên dưới. Thường do video đang mở trong chương trình "
                                                        "khác: đóng lại rồi bấm lại.")

    def follow_video(old, new):
        """Video vừa đổi chỗ hoặc đổi tên: các danh sách và cửa sổ soát đang trỏ tới nó phải theo."""
        for tab in (hang_loat, up_tab):
            if old in tab.videos:
                tab.videos[tab.videos.index(old)] = new
                if old in getattr(tab, "notes", {}):
                    tab.notes[new] = tab.notes.pop(old)
                tab.refresh()
        for key, window in list(reviews.items()):
            if window.video == old:
                at = workspace.places(new)
                window.video, window.zh, window.vi = new, at["zh"], at["vi"]
                reviews[at["vi"]] = reviews.pop(key)

    def sd_show_folder(video):
        """Dòng cho biết thư mục riêng của video (bấm để mở), hoặc tên thư mục sẽ tạo."""
        if video is None:
            sd_dir_lbl.pack_forget()
            sd_short_btn.pack_forget()
            return
        long_name = workspace.short_name(video.stem) != video.stem
        if workspace.in_project(video):
            sd_dir_lbl.config(text=f"Thư mục của video: {video.parent.name}   (bấm để mở)", foreground="#1a56b0",
                              cursor="hand2")
        else:
            sd_dir_lbl.config(text="Khi tạo sub, chọn file .vi.srt hoặc xuất, video sẽ được chuyển vào thư mục mới: "
                                   f"{workspace.folder_name(video)}", foreground="#666", cursor="")
        sd_dir_lbl.pack(anchor="w", pady=(2, 0))
        if long_name and workspace.in_project(video):
            sd_short_btn.pack(anchor="w", pady=(3, 0))
        else:
            sd_short_btn.pack_forget()

    def sd_choose_vi():
        p = sd_paths()
        if not p:
            return
        f = filedialog.askopenfilename(initialdir=str(p[2].parent if p[2].parent.is_dir() else p[0].parent),
                                       filetypes=[("Phụ đề SRT", "*.srt")])
        if f:
            sd_use_vi(f)

    def sd_use_vi(f):
        """Dùng file .srt `f` làm sub Việt của video đang chọn (chép vào thư mục của video thành <tên video>.vi.srt,
        bản cũ giữ .bak)."""
        p = sd_paths()
        if not p:
            return
        src = Path(f)
        if src.suffix.lower() != ".srt" or not src.is_file():
            messagebox.showwarning("Không phải file phụ đề", f"Cần một file .srt:\n{src.name}")
            return
        cues = read_srt(src)
        count = len(cues)
        if not count:
            messagebox.showwarning("File trống", f"Không đọc được câu nào trong file:\n{src.name}")
            return
        if not any(speakable(t) for _, _, t in cues) and not messagebox.askyesno(
                "Có vẻ chưa dịch", f"{src.name}\n\nFile này toàn chữ Trung (hoặc không có chữ để đọc).\n"
                                   f"Vẫn dùng làm sub tiếng Việt?"):
            return
        data = src.read_bytes()                              # đọc trước: file này có thể được chuyển chỗ khi gom
        src_time = src.stat().st_mtime
        lost = newer_edit(p[2], data, src_time)
        if lost and not messagebox.askyesno(
                "Ghi đè bản đã sửa?",
                f"Sub tiếng Việt đang dùng:\n{p[2].name}\nđược sửa lúc {time.strftime('%H:%M %d/%m', time.localtime(lost[0]))}, "
                f"MỚI HƠN file bạn chọn:\n{src.name}\n(sửa lúc {time.strftime('%H:%M %d/%m', time.localtime(lost[1]))}).\n\n"
                f"Dùng file đã chọn sẽ ghi đè những chỗ bạn đã sửa (bản đang dùng vẫn được giữ .bak).\n\n"
                f"Vẫn ghi đè?\n(Chọn 'No' để giữ bản đang dùng; muốn dùng file kia thì sửa trong file đó trước.)",
                icon="warning", default="no"):
            log(f"Giữ sub Việt đang dùng (đã sửa sau {src.name}), không ghi đè.")
            return
        video = sd_organize(p[0])
        if not video:
            return
        p = (video,) + sd_files(video)
        if not (p[2].is_file() and p[2].read_bytes() == data):
            p[2].parent.mkdir(exist_ok=True)
            backup(p[2])
            p[2].write_bytes(data)
            phieu.note(p[2], f"Dùng sub tiếng Việt từ file {src.name} ({count} câu): {p[2].name}")
        log(f"Phụ đề tiếng Việt dùng cho video này ({count} câu, lấy từ {src.name}): {p[2]}")
        sd_refresh()
        warning = sd_mismatch(p[0])
        if warning:
            log(f"CẢNH BÁO: {warning}")
            messagebox.showwarning("Lệch số câu", warning + "\n\nHai file nên bằng số câu. Hãy kiểm tra lại bản dịch.")
        bad, total = textless_cues(p[2])
        if bad:
            log(textless_report(bad, total))
            messagebox.showerror("Sub có câu không phải chữ", textless_report(bad, total, 12))

    def sd_delete(index, name):
        """Xóa file sub (1 = tiếng Trung, 2 = tiếng Việt) của video đang chọn, có hỏi lại và giữ bản .bak."""
        p = sd_paths()
        if not p:
            return
        f = p[index]
        if not f.is_file():
            messagebox.showinfo("Chưa có file", f"Video này chưa có file {name}.")
            return
        if not messagebox.askyesno(f"Xóa {name}?", f"Xóa file:\n{f.name}\n\nMột bản sao .bak vẫn được giữ trong cùng "
                                                   f"thư mục, cần thì lấy lại được."):
            return
        old = backup(f)
        f.unlink()
        log(f"Đã xóa {name}: {f.name} (bản sao giữ ở {old.name if old else '?'}).")
        sd_refresh()

    row = ttk.Frame(t5)
    row.grid(row=0, column=0, sticky="ew")
    ttk.Label(row, text="Video:").pack(side="left")
    ttk.Entry(row, textvariable=v_sd_video).pack(side="left", fill="x", expand=True, padx=6)
    ttk.Button(row, text="Chọn video...", command=sd_pick_video).pack(side="left")
    ttk.Button(row, text="Mở", width=5, command=lambda: open_path(v_sd_video)).pack(side="left", padx=(4, 0))
    state_row = ttk.Frame(t5)
    state_row.grid(row=1, column=0, sticky="ew", pady=(3, 4))
    sd_state = ttk.Label(state_row, text="")
    sd_state.pack(anchor="w")
    sd_dir_lbl = ttk.Label(state_row, wraplength=850, justify="left")
    sd_short_btn = ttk.Button(state_row, text="Rút gọn tên video, sub và ảnh", command=lambda: sd_shorten())

    def sd_open_folder(_=None):
        video = Path(v_sd_video.get().strip() or "_")
        if video.is_file() and workspace.in_project(video):
            open_path(str(video))

    sd_dir_lbl.bind("<Button-1>", sd_open_folder)

    # --- bước 1
    s1 = ttk.LabelFrame(t5, text="Bước 1: Phụ đề (tạo sub tiếng Trung, dịch, rồi chọn file tiếng Việt)", padding=8)
    s1.grid(row=2, column=0, sticky="ew", pady=(0, 8))

    def sd_transcribe():
        p = sd_paths()
        if not p:
            return
        video, zh = p[0], p[1]
        if zh.exists() and not messagebox.askyesno("Tạo lại?", "Đã có phụ đề tiếng Trung. Tạo lại (bản cũ giữ .bak)?"):
            return
        video = sd_organize(video)
        if not video:
            return
        zh = sd_files(video)[0]
        model = "large-v3" if has_nvidia() else "medium"

        def work():
            backup(zh)
            run_transcribe(dict(src=str(video), model=model, lang="zh", task="transcribe", device="auto",
                                skip=False, txt=False, out_dir=str(zh.parent)), log, prog, stop)
            log(f"File sub vừa tạo: {zh}")
            q.put(("call", lambda: sd_created(zh)))
            sd_scan_card(video)                              # dò luôn thẻ chữ mở đầu cho tiện
            return f"Đã tạo phụ đề tiếng Trung:\n{zh.name}\n\nBấm 'Dịch sang tiếng Việt (Google)', hoặc tự dịch rồi 'Chọn file .vi.srt...'."

        start_worker(work, lambda r: r)

    def sd_hybrid():
        p = sd_paths()
        if not p:
            return
        video, zh = p[0], p[1]
        if zh.exists() and not messagebox.askyesno("Tạo lại?", "Đã có phụ đề tiếng Trung. Tạo lại (bản cũ giữ .bak)?"):
            return
        video = sd_organize(video)
        if not video:
            return
        zh = sd_files(video)[0]
        model = "large-v3" if has_nvidia() else "medium"

        def work():
            # only_screen: câu chỉ nghe được mà trên hình không có chữ (lời hát, nhạc nền) thì không đưa vào sub
            out, msg = zh_sub(dict(video=str(video), model=model, out=str(zh), only_screen=True), log, prog, stop)
            log(f"File sub vừa tạo: {out}")
            q.put(("call", lambda: sd_created(out)))
            sd_scan_card(video)                              # dò luôn thẻ chữ mở đầu cho tiện
            return msg

        start_worker(work, lambda r: r)

    def sd_translate():
        """Dịch sub tiếng Trung của video sang tiếng Việt bằng Google (miễn phí), ghi thẳng thành <tên>.vi.srt."""
        p = sd_paths()
        if not p:
            return
        if not p[1].is_file():
            messagebox.showwarning("Chưa có sub tiếng Trung", "Tạo phụ đề tiếng Trung trước rồi mới dịch được.")
            return
        if p[2].is_file() and not messagebox.askyesno(
                "Dịch lại?", "Video này đã có sub tiếng Việt. Dịch lại sẽ ghi đè (bản cũ giữ .bak)?"):
            return
        video = sd_organize(p[0])
        if not video:
            return
        zh, vi = sd_files(video)[:2]

        def work():
            run_translate(dict(src=str(zh), dst=str(vi), method="google"), log, prog, stop)
            q.put(("call", lambda: sd_created(vi)))
            cues = read_srt(vi)
            raw = [n for n, (_, _, t) in enumerate(cues, 1) if has_text(t) and not speakable(t)]   # còn nguyên chữ Trung
            bad, total = textless_cues(vi)
            notes = []
            if raw:
                notes.append(f"{len(raw)} câu Google chưa dịch, còn chữ Trung (câu {number_ranges(raw)}).")
            if bad:
                log(textless_report(bad, total))
                notes.append(f"{len(bad)} câu không phải chữ (câu {number_ranges([n for n, *_ in bad])}) sẽ bị bỏ qua khi xuất.")
            for note in notes:
                log(f"CẢNH BÁO: {note}")
            return "\n\n".join([f"Đã dịch {len(cues)} câu bằng Google:\n{sd_short(vi.name)}", *notes,
                                "Bản dịch máy: nên mở file soát lại trước khi xuất video."])

        start_worker(work, lambda r: r)

    reviews = {}                                         # cửa sổ soát sub đang mở: {đường dẫn .vi.srt: ReviewWindow}

    def open_review(video):
        """Mở cửa sổ soát sub của một video đã gom thư mục."""
        zh, vi = sd_files(video)[:2]
        if not (zh.is_file() or vi.is_file()):
            messagebox.showwarning("Chưa có phụ đề", "Tạo phụ đề tiếng Trung (hoặc chọn file .vi.srt) trước rồi mới soát.")
            return
        window = reviews.get(vi)
        if window and window.alive():
            window.win.lift()
            return

        def saved(_):
            sd_refresh()
            hang_loat.refresh()

        reviews[vi] = ReviewWindow(root, video, zh, vi, log, saved)

    def sd_review():
        p = sd_paths()
        if not p:
            return
        if not (p[1].is_file() or p[2].is_file()):
            open_review(p[0])                            # chỉ để báo chưa có phụ đề, không chuyển file
            return
        video = sd_organize(p[0])
        if video:
            open_review(video)

    s1a = ttk.Frame(s1)                                  # hàng 1: tạo sub tiếng Trung
    s1a.pack(fill="x")
    s1b = ttk.Frame(s1)                                  # hàng 2: có sub tiếng Việt
    s1b.pack(fill="x", pady=(6, 0))
    b_sd1 = ttk.Button(s1a, text="Tạo sub tiếng Trung", command=sd_transcribe)
    b_sd1.pack(side="left")
    b_sd1h = ttk.Button(s1a, text="Tạo sub khớp sub gốc (Whisper + OCR)", command=sd_hybrid)
    b_sd1h.pack(side="left", padx=(8, 0))
    ttk.Button(s1a, text="Mở thư mục video", command=lambda: sd_open_dir(1)).pack(side="left", padx=8)
    b_sd_tr = ttk.Button(s1b, text="Dịch sang tiếng Việt (Google)", command=sd_translate)
    b_sd_tr.pack(side="left")
    ttk.Label(s1b, text="hoặc tự dịch rồi", foreground="#666").pack(side="left", padx=8)
    b_sd_file = ttk.Button(s1b, text="Chọn file .vi.srt...", command=sd_choose_vi)
    b_sd_file.pack(side="left")
    b_sd_review = ttk.Button(s1b, text="Soát sub...", command=sd_review)
    b_sd_review.pack(side="left", padx=8)
    ttk.Label(s1b, text="(Google: lời thoại gửi lên Google)", foreground="#666").pack(side="left")
    srt_box = ttk.Frame(s1)                              # tên file sub, nằm ngay dưới hàng nút

    def srt_line(index, name):
        """Một dòng tên file sub, kèm icon xóa (chỉ hiện khi có file)."""
        line = ttk.Frame(srt_box)
        line.pack(anchor="w", fill="x")
        label = ttk.Label(line, wraplength=750, justify="left")
        label.pack(side="left")
        bin_btn = tk.Button(line, text="✕", command=lambda: sd_delete(index, name), foreground="#c92a2a",
                            activeforeground="#c92a2a", font=("Segoe UI", 9, "bold"), relief="flat", bd=0, padx=4,
                            cursor="hand2")
        return label, bin_btn

    sd_zh_lbl, b_sd_del_zh = srt_line(1, "sub tiếng Trung")
    sd_vi_lbl, b_sd_del = srt_line(2, "sub tiếng Việt")
    sd_warn_lbl = ttk.Label(srt_box, foreground="#c92a2a", wraplength=780, justify="left")
    srt_box.pack(anchor="w", fill="x", pady=(8, 0))

    # --- bước 2: tùy chỉnh, chia 3 thẻ cho đỡ rối
    s2 = ttk.LabelFrame(t5, text="Bước 2: Tùy chỉnh (để mặc định cũng được)", padding=8)
    s2.grid(row=3, column=0, sticky="ew", pady=(0, 8))
    opts_bar = tk.Frame(s2)                               # nút chọn thẻ con, tô tím khi đang chọn như thanh tab trên
    opts_bar.pack(fill="x", pady=(0, 6))
    opts = ttk.Notebook(s2, style="Plain.TNotebook")      # ẩn tab gốc (theme Windows không tô màu được), dùng nút tự vẽ
    opts.pack(fill="x")
    box_sub, box_card, box_tts = (ttk.Frame(opts, padding=10) for _ in range(3))
    opt_btns = {}
    for box, title in ((box_sub, "Phụ đề Việt"), (box_card, "Thẻ chữ mở đầu"), (box_tts, "Thuyết minh")):
        opts.add(box, text=title)
        btn = tk.Button(opts_bar, text=title, font=("Segoe UI", 9, "bold"), relief="solid", bd=1, padx=10, pady=3,
                        cursor="hand2", command=lambda b=box: opts.select(b))
        btn.pack(side="left", padx=(0, 4))
        opt_btns[str(box)] = btn

    def paint_opts(_=None):
        cur = opts.select()
        for tid, btn in opt_btns.items():
            bg, fg = (ACCENT, "#ffffff") if tid == cur else ("#e1e1e1", "#000000")
            btn.config(bg=bg, fg=fg, activebackground=bg, activeforeground=fg)

    opts.bind("<<NotebookTabChanged>>", paint_opts)
    paint_opts()
    # --- bước 3: xuất video tiếng Việt (chèn sub và/hoặc thuyết minh)
    s3 = ttk.LabelFrame(t5, text="Bước 3: Xuất video tiếng Việt", padding=8)
    s3.grid(row=4, column=0, sticky="ew")
    # tab này chỉ nhớ đường dẫn video; các lựa chọn khác mở lại là về mặc định
    v_sd_voice = tk.StringVar(value="ngochuyennew")
    v_sd_ttsdir = tk.StringVar(value=str(default_models_dir()))
    v_sd_duck = tk.IntVar(value=20)

    def sd_detect():
        p = sd_paths()
        if not p:
            return
        video = p[0]

        def work():
            r = find_region(video, log, stop)
            if not r:
                raise RuntimeError("Không thấy dòng chữ Trung nào. Hãy đặt vị trí bằng tay rồi bấm 'Xem thử'.")
            q.put(("call", lambda: (sd_fill_region(r), v_sd_auto.set(True))))
            log("Đã điền vị trí vào ô.")
            return None

        start_worker(work, show_timing=False)

    def sd_cfg():
        p = sd_paths()
        if not p:
            return None
        if not p[2].is_file():
            messagebox.showwarning("Thiếu phụ đề", "Chưa có phụ đề tiếng Việt. Bấm 'Chọn file .vi.srt...' ở Bước 1.")
            return None
        return vsub_cfg(p[0], p[3], p[2].parent, float(v_sd_top.get()), float(v_sd_h.get()), float(v_sd_size.get()),
                        v_sd_wmtext.get().strip() if v_sd_wm.get() else "", sd_fonts.get(v_sd_font.get()),
                        v_sd_bg.get(), v_sd_blur.get(), v_sd_autosize.get(), sd_style(), sd_region["zh_width"],
                        sd_region["line"], sd_region["mid"], sd_region["cx"])

    def sd_preview():
        cfg = sd_cfg()
        if not cfg:
            return
        dest = Path(tempfile.gettempdir()) / "douyin_tool_preview.png"
        auto, autosize, style, font = v_sd_auto.get(), v_sd_autosize.get(), sd_style(), sd_fonts.get(v_sd_font.get())

        def work():
            if auto:
                found = find_region(cfg["folder"], log, stop)
                if found:
                    cfg["cover"].update(top=found["top"], height=found["height"])
                    if found.get("line") and found.get("mid"):     # dòng chữ Trung thật: nền / dải mờ che đúng dòng đó
                        cfg["cover"].update(line=found["line"], mid=found["mid"], cx=found.get("cx") or 50)
                        cfg["vsub"]["zh"] = known_zh(cfg["folder"])
                    if cfg["cover"]["style"] == "blur" and found.get("zh_width"):
                        cfg["cover"]["min_width"] = found["zh_width"]
                    if autosize:
                        cfg["vsub"]["size"] = style_fit_size(found["height"], style, found.get("line"), font)
                    q.put(("call", lambda: sd_fill_region(found)))
            png = preview_frame(cfg, log, dest)
            q.put(("call", lambda: show_preview(png)))
            return None

        start_worker(work, show_timing=False)

    # -- thẻ "Phụ đề Việt"
    s3b = ttk.Frame(box_sub)
    s3b.pack(fill="x")
    ttk.Label(s3b, text="Cỡ chữ sub (% chiều cao):").pack(side="left")
    sp_size = ttk.Spinbox(s3b, from_=2, to=15, increment=0.5, width=5, textvariable=v_sd_size)
    sp_size.pack(side="left", padx=6)

    def sd_autosize_changed(*_):
        sp_size.config(state="disabled" if v_sd_autosize.get() else "normal")
        sd_fit_size()

    ttk.Checkbutton(s3b, text="Tự chọn vừa chữ Trung", variable=v_sd_autosize).pack(side="left")
    v_sd_autosize.trace_add("write", sd_autosize_changed)
    sd_autosize_changed()
    ttk.Label(s3b, text="Font chữ sub:").pack(side="left", padx=(12, 0))
    cb_font = ttk.Combobox(s3b, textvariable=v_sd_font, values=list(sd_fonts), width=24, state="readonly")
    cb_font.pack(side="left", padx=6)

    def sd_pick_font():
        f = filedialog.askopenfilename(filetypes=[("File font", "*.ttf *.otf")])
        if not f:
            return
        if not font_has_vietnamese(f):
            messagebox.showwarning("Font thiếu chữ", f"{Path(f).name}\n\nFont này không đủ chữ tiếng Việt (sẽ hiện ô "
                                                     f"vuông). Hãy chọn font khác.")
            return
        name = Path(f).stem
        sd_fonts[name] = f
        cb_font.config(values=list(sd_fonts))
        v_sd_font.set(name)

    ttk.Button(s3b, text="Chọn file font...", command=sd_pick_font).pack(side="left")
    s3s = ttk.Frame(box_sub)
    s3s.pack(fill="x", pady=(8, 0))
    ttk.Label(s3s, text="Kiểu sub:").pack(side="left")
    ttk.Combobox(s3s, textvariable=v_sd_style, values=list(SUB_STYLES.values()), width=36,
                 state="readonly").pack(side="left", padx=6)
    s3c = ttk.Frame(box_sub)
    s3c.pack(fill="x", pady=(8, 0))
    ttk.Label(s3c, text="Nền đen sau chữ (%):").pack(side="left")
    sp_bg = ttk.Spinbox(s3c, from_=0, to=100, increment=5, width=5, textvariable=v_sd_bg)
    sp_bg.pack(side="left", padx=6)
    cb_blur = ttk.Checkbutton(s3c, text="Làm mờ chữ Trung", variable=v_sd_blur)
    cb_blur.pack(side="left", padx=(12, 0))

    def sd_style_changed(*_):
        yellow = sd_style() == "vang"
        for w in (sp_bg, cb_blur):                            # kiểu vàng: không nền, luôn làm mờ chữ Trung
            w.config(state="disabled" if yellow else "normal")
        if yellow and v_sd_font.get() in ("Tahoma", "Arial", "Tahoma đậm", "Arial đậm"):
            narrow = next((n for n in ("Oswald đậm", "Barlow Condensed đậm") if n in sd_fonts), None)
            if narrow:                                        # font đậm, hẹp như sub TikTok
                v_sd_font.set(narrow)
        sd_fit_size()

    v_sd_style.trace_add("write", sd_style_changed)
    ttk.Checkbutton(s3c, text="Watermark chữ:", variable=v_sd_wm).pack(side="left", padx=(16, 0))
    ttk.Entry(s3c, textvariable=v_sd_wmtext, width=14).pack(side="left", padx=6)
    s3a = ttk.Frame(box_sub)
    s3a.pack(fill="x", pady=(8, 0))
    ttk.Label(s3a, text="Vị trí chữ Trung: từ mép trên (%):").pack(side="left")
    sp_top = ttk.Spinbox(s3a, from_=0, to=99, increment=1, width=5, textvariable=v_sd_top)
    sp_top.pack(side="left", padx=6)
    ttk.Label(s3a, text="Cao (%):").pack(side="left", padx=(8, 0))
    sp_h = ttk.Spinbox(s3a, from_=2, to=40, increment=1, width=5, textvariable=v_sd_h)
    sp_h.pack(side="left", padx=6)

    lb_region = ttk.Label(s3a, foreground="#666")
    lb_region.pack(side="left", padx=(8, 0))

    def sd_auto_changed(*_):
        lb_region.config(text="tool tự dò khi xem thử / xuất (sửa số nếu dò sai)" if v_sd_auto.get() else
                              "đang dùng số bạn sửa (bấm 'Tự dò vị trí chữ Trung' để tự dò lại)")

    v_sd_auto.trace_add("write", sd_auto_changed)
    sd_auto_changed()
    s3d = ttk.Frame(box_sub)
    s3d.pack(fill="x", pady=(8, 0))
    b_sd_pv = ttk.Button(s3d, text="Xem thử 1 khung hình", command=sd_preview)
    b_sd_pv.pack(side="left")
    b_sd_det = ttk.Button(s3d, text="Tự dò vị trí chữ Trung", command=sd_detect)
    b_sd_det.pack(side="left", padx=8)

    # -- thẻ chữ Trung mở đầu: thay bằng ảnh tiếng Việt
    v_sd_card = tk.StringVar()
    v_sd_card_from = tk.StringVar()
    v_sd_card_to = tk.StringVar()
    sd_card = {"video": v_sd_video.get(), "found": None, "scanned": ""}   # ảnh và số giây đi theo từng video
    IMAGE_TYPES = [("Ảnh", "*.jpg *.jpeg *.png *.webp"), ("Mọi file", "*.*")]

    hint(box_card, "Không bắt buộc. Thay đoạn giới thiệu nền đen chữ Trung (tên truyện, tác giả) bằng ảnh tiếng Việt của bạn. "
                   "Khi dò ra thẻ, tool cắt sẵn ảnh thẻ gốc (…_the_goc.png) vào thư mục của video; ảnh bạn chọn thay thế được chép "
                   "vào đó thành …_the_vi.").pack(
        fill="x", pady=(0, 8))

    def sd_card_png(video):
        """Ảnh thẻ chữ gốc đã cắt của một video."""
        return workspace.places(video)["card"]

    def sd_card_dir():
        video = Path(v_sd_video.get().strip() or "_")
        folder = sd_card_png(video).parent
        return str(folder if folder.is_dir() else video.parent)

    def sd_save_card(video, found):
        """Cắt ảnh thẻ chữ gốc để bạn dịch rồi cập nhật các dòng báo."""
        dest = introcard.save_card(video, sd_card_png(video), found, log)
        if dest:
            q.put(("call", sd_card_show))
        return dest

    def sd_card_result(video, found):
        """(luồng giao diện) Ghi nhận kết quả dò thẻ của `video`: điền giây, cập nhật các dòng báo."""
        if Path(v_sd_video.get().strip() or "_") != video:       # người dùng đã đổi video thì thôi
            return
        sd_card.update(scanned=str(video), found=found)
        if found:
            v_sd_card_from.set(f"{found['start']:g}")
            v_sd_card_to.set(f"{found['end']:g}")
        sd_card_show()

    def sd_card_state(video):
        """(có thẻ chữ mở đầu, thông tin vừa dò). Có thẻ: True / False (đã dò, không có) / None (chưa biết)."""
        same = sd_card["video"] == v_sd_video.get()
        if same and sd_card["found"]:
            return True, sd_card["found"]
        if same and sd_card["scanned"] == str(video):
            return False, None
        return (True if sd_card_png(video).is_file() else None), None

    s5b = ttk.Frame(box_card)                                 # dòng 1: giây của thẻ chữ
    s5b.pack(fill="x")
    s5a = ttk.Frame(box_card)                                 # dòng 2: ảnh thay thế
    s5a.pack(fill="x", pady=(6, 0))
    ttk.Label(s5a, text="Ảnh thay thế:").pack(side="left")
    ttk.Entry(s5a, textvariable=v_sd_card).pack(side="left", fill="x", expand=True, padx=6)

    def sd_card_use(f):
        """Dùng ảnh `f` làm ảnh thay thế; video đã gom thì chép ảnh vào thư mục của video."""
        video = Path(v_sd_video.get().strip() or "_")
        if video.is_file():
            try:
                f = workspace.keep_card_image(video, f)
            except OSError as e:
                log(f"Không chép được ảnh vào thư mục video: {e}")
        v_sd_card.set(str(f))

    def sd_card_autofill():
        """Thư mục video đã có ảnh dịch (…_the_vi) thì chọn sẵn."""
        video = Path(v_sd_video.get().strip() or "_")
        image = workspace.card_image(video) if video.is_file() else None
        if image:
            v_sd_card.set(str(image))
            log(f"Đã chọn sẵn ảnh dịch có trong thư mục video: {image.name} (bấm 'Bỏ' nếu không muốn thay).")

    def sd_card_pick():
        f = filedialog.askopenfilename(initialdir=sd_card_dir(), filetypes=IMAGE_TYPES)
        if f:
            sd_card_use(f)

    def sd_card_clear():
        for var in (v_sd_card, v_sd_card_from, v_sd_card_to):
            var.set("")
        sd_card.update(found=None, scanned="")
        sd_card_show()

    ttk.Button(s5a, text="Chọn ảnh...", command=sd_card_pick).pack(side="left")
    ttk.Button(s5a, text="Bỏ", width=5, command=sd_card_clear).pack(side="left", padx=(4, 0))
    ttk.Label(s5b, text="Thẻ chữ từ giây:").pack(side="left")
    ttk.Entry(s5b, textvariable=v_sd_card_from, width=7).pack(side="left", padx=6)
    ttk.Label(s5b, text="đến giây:").pack(side="left")
    ttk.Entry(s5b, textvariable=v_sd_card_to, width=7).pack(side="left", padx=6)

    def sd_card_find():
        p = sd_paths()
        if not p:
            return
        video = sd_organize(p[0])
        if not video:
            return

        def work():
            found = introcard.find_card(video, log, stop)
            q.put(("call", lambda: sd_card_result(video, found)))
            if not found:
                raise RuntimeError(f"Không thấy thẻ chữ Trung nền đen trong {introcard.SEARCH:.0f} giây đầu. "
                                   "Hãy điền giây bắt đầu và kết thúc bằng tay.")
            log(f"Thẻ chữ Trung: từ giây {found['start']:g} đến giây {found['end']:g}. Đã điền vào ô.")
            sd_save_card(video, found)                           # cắt ảnh thẻ gốc để dịch
            png = Path(tempfile.gettempdir()) / "douyin_tool_the_chu.png"
            if grab_frame(video, found["time"], png, max_w=960):
                q.put(("call", lambda: show_preview(png)))
            return None

        start_worker(work, show_timing=False)

    b_sd_card = ttk.Button(s5b, text="Tự dò giây + cắt ảnh thẻ", command=sd_card_find)
    b_sd_card.pack(side="left", padx=(8, 0))
    ttk.Label(s5b, text="(để trống = tự dò khi xuất)", foreground="#666").pack(side="left", padx=(8, 0))
    sd_png_lbls = [ttk.Label(parent, foreground="#1a56b0", cursor="hand2", wraplength=750, justify="left")
                   for parent in (srt_box, box_card)]            # đường dẫn ảnh thẻ đã lưu: ở Bước 1 và ở thẻ này
    for label in sd_png_lbls:
        label.bind("<Button-1>", lambda e: open_path(str(sd_card_png(Path(v_sd_video.get().strip())))))

    def sd_scan_card(video):
        """(thread nền) Dò thẻ chữ Trung mở đầu, điền sẵn giây, cắt ảnh thẻ. Trả thông tin thẻ hoặc None."""
        try:
            found = introcard.find_card(video, log, stop)
        except Stopped:
            raise
        except Exception as e:                               # lỗi dò thẻ KHÔNG được làm hỏng việc đang làm
            log(f"Bỏ qua dò thẻ chữ mở đầu: {e}")
            return None
        q.put(("call", lambda: sd_card_result(video, found)))
        if found:
            log(f"Thẻ chữ Trung mở đầu ở giây {found['start']:g} → {found['end']:g}; đã điền sẵn vào thẻ 'Thẻ chữ mở đầu'.")
            sd_save_card(video, found)                       # cắt sẵn ảnh thẻ gốc để bạn dịch
        else:
            log("Không thấy thẻ chữ Trung mở đầu (nền đen) trong video này.")
        return found

    def sd_card_show():
        """Cập nhật dấu ✔, dòng báo cạnh nút xuất và đường dẫn ảnh thẻ đã lưu."""
        video = Path(v_sd_video.get().strip() or "_")
        ok = video.is_file()
        image = v_sd_card.get().strip()
        has, found = sd_card_state(video) if ok else (None, None)
        opt_btns[str(box_card)].config(text="Thẻ chữ mở đầu ✔" if image else "Thẻ chữ mở đầu")
        if image:
            sd_card_note.config(text=f"✔ Sẽ thay thẻ chữ mở đầu bằng ảnh: {sd_short(Path(image).name)}", foreground=ACCENT,
                                cursor="")
        elif has:
            when = f" (giây {found['start']:g} → {found['end']:g})" if found else ""
            sd_card_note.config(text=f"⚠ Video này có thẻ chữ Trung mở đầu{when}, chưa chọn ảnh thay thế "
                                     f"(bấm vào đây để chọn). Khi xuất tool sẽ hỏi.", foreground="#d9480f", cursor="hand2")
        if image or has:
            sd_card_note.pack(anchor="w", pady=(6, 0), after=act)
        else:
            sd_card_note.pack_forget()
        png = sd_card_png(video) if ok else None
        for label in sd_png_lbls:
            if png and png.is_file():
                label.config(text=f"Ảnh thẻ gốc đã lưu: {sd_short(png.name, 40)}  (trong {png.parent.name}, bấm để mở)")
                label.pack(anchor="w", pady=(4, 0))
            else:
                label.pack_forget()

    def sd_card_video_changed(*_):
        if v_sd_video.get() == sd_card["video"]:
            return
        sd_card["video"] = v_sd_video.get()
        v_sd_auto.set(True)                              # video khác: lại tự dò vị trí chữ Trung
        for k in SD_DOT:
            sd_region[k] = None
        if v_sd_card.get() or v_sd_card_from.get() or v_sd_card_to.get():
            log("Đã đổi video nên bỏ ảnh thay thẻ chữ của video trước.")
        sd_card_clear()
        sd_card_autofill()

    v_sd_video.trace_add("write", sd_card_video_changed)

    def sd_card_cfg():
        """None = không thay thẻ chữ; False = ô nhập sai (đã báo); còn lại: dict cho sub_video."""
        image = v_sd_card.get().strip()
        if not image:
            return None
        if not Path(image).is_file():
            messagebox.showwarning("Không thấy ảnh", f"Không thấy file ảnh:\n{image}")
            return False
        texts = [v.get().strip().replace(",", ".") for v in (v_sd_card_from, v_sd_card_to)]
        try:
            start, end = (float(t) if t else None for t in texts)
        except ValueError:
            messagebox.showwarning("Sai số", "Ô giây của thẻ chữ phải là số, ví dụ 7.8")
            return False
        if (start is None) != (end is None):
            messagebox.showwarning("Thiếu số", "Điền cả hai ô giây của thẻ chữ, hoặc để trống cả hai cho tool tự dò.")
            return False
        card = dict(image=image, start=start, end=end)             # dấu ✦ ở góc ảnh luôn được xóa (mặc định của lõi)
        found = sd_card["found"]
        if found and (found["start"], found["end"]) == (start, end):    # đúng số vừa dò: giữ hiệu ứng mờ vào / mờ ra
            card.update(fade_in=found["fade_in"], fade_out=found["fade_out"])
        return card

    def sd_card_ask(video, found):
        """Hỏi có thay thẻ chữ mở đầu không (chạy ở luồng giao diện).
        -> None: giữ thẻ gốc; False: chưa xuất; dict: thay bằng ảnh vừa chọn."""
        when = f" (giây {found['start']:g} → {found['end']:g})" if found else ""
        answer = messagebox.askyesnocancel(
            "Video có thẻ chữ mở đầu",
            f"Video này có thẻ chữ Trung mở đầu{when}.\n\nBạn có muốn thay bằng ảnh tiếng Việt không?\n\n"
            f"Yes: chọn ảnh rồi xuất\nNo: xuất luôn, giữ nguyên thẻ chữ Trung\nCancel: chưa xuất")
        if not answer:
            return False if answer is None else None
        f = filedialog.askopenfilename(title="Chọn ảnh tiếng Việt thay thẻ chữ mở đầu", initialdir=sd_card_dir(),
                                       filetypes=IMAGE_TYPES)
        if not f:
            return False
        if found and not (v_sd_card_from.get().strip() or v_sd_card_to.get().strip()):
            sd_card_result(video, found)
        sd_card_use(f)
        return sd_card_cfg()

    # -- thẻ "Thuyết minh"
    hint(box_tts, "Giọng đọc chạy ngay trên máy, không cần mạng.").pack(fill="x", pady=(0, 8))
    s4a = ttk.Frame(box_tts)
    s4a.pack(fill="x")
    ttk.Label(s4a, text="Giọng:").pack(side="left")
    cb_voice = ttk.Combobox(s4a, textvariable=v_sd_voice, width=16, state="readonly")
    cb_voice.pack(side="left", padx=6)
    ttk.Label(s4a, text="Giữ lại tiếng gốc khi đang đọc (%):").pack(side="left", padx=(8, 0))
    ttk.Spinbox(s4a, from_=0, to=100, increment=5, width=5, textvariable=v_sd_duck).pack(side="left", padx=6)
    s4b = ttk.Frame(box_tts)
    s4b.pack(fill="x", pady=(8, 0))
    ttk.Label(s4b, text="Thư mục giọng:").pack(side="left")
    ttk.Entry(s4b, textvariable=v_sd_ttsdir).pack(side="left", fill="x", expand=True, padx=6)
    ttk.Button(s4b, text="...", width=3, command=lambda: browse_dir(v_sd_ttsdir)).pack(side="left")

    def sd_voices(*_):
        names = list_voices(v_sd_ttsdir.get().strip() or None)
        cb_voice.config(values=names)
        if v_sd_voice.get() not in names:
            v_sd_voice.set("ngochuyennew" if "ngochuyennew" in names else (names[0] if names else ""))

    def sd_has_voice():
        sd_voices()
        if v_sd_voice.get():
            return True
        messagebox.showwarning("Chưa có giọng", f"Không thấy giọng nào trong:\n{v_sd_ttsdir.get()}\n\nMỗi giọng cần 2 file "
                                                f"<tên>.onnx và <tên>.onnx.json. Bấm '...' để chọn đúng thư mục.")
        return False

    def sd_listen():
        if not sd_has_voice():
            return
        text = "Xin chào, đây là giọng đọc thử."
        video = Path(v_sd_video.get().strip() or "_")
        if video.is_file() and sd_files(video)[1].is_file():      # đọc thử chính vài câu đầu của sub Việt
            lines = [speakable(t) for _, _, t in read_srt(sd_files(video)[1])]
            text = " ".join([l for l in lines if l][:3]) or text
        voice, folder = v_sd_voice.get(), v_sd_ttsdir.get().strip() or None
        dest = Path(tempfile.gettempdir()) / f"douyin_tool_giong_{int(time.time())}.wav"

        def work():
            preview_voice(voice, text, dest, folder, log)
            log(f"Đang phát đoạn đọc thử bằng giọng '{voice}'.")
            # phát luôn bằng trình nghe nhạc của máy (open_path chỉ mở thư mục và bôi chọn file)
            q.put(("call", lambda: os.startfile(str(dest)) if hasattr(os, "startfile") else open_path(str(dest))))
            return None

        start_worker(work, show_timing=False)

    def sd_export(burn, dub):
        """burn: chèn sub; dub: lồng thuyết minh."""
        p = sd_paths()
        if not p:
            return
        video, zh, vi, burned = p
        if not vi.is_file():
            messagebox.showwarning("Thiếu phụ đề", "Chưa có phụ đề tiếng Việt. Bấm 'Chọn file .vi.srt...' ở Bước 1.")
            return
        if dub and not sd_has_voice():
            return
        video = sd_organize(video)                           # mọi file của video về chung một thư mục
        if not video:
            return
        zh, vi, burned = sd_files(video)
        card = sd_card_cfg()
        if card is False:
            return
        if card:
            sd_card_use(card["image"])
            card["image"] = v_sd_card.get()
        scan_first = False
        if card is None:                                     # chưa chọn ảnh: video có thẻ chữ mở đầu thì hỏi
            has, found = sd_card_state(video)
            if has:
                card = sd_card_ask(video, found)
                if card is False:
                    return
            else:
                scan_first = has is None
        warning = sd_mismatch(video)
        if warning and not messagebox.askyesno("Sub lệch?", warning + "\n\nVẫn xuất theo sub Việt này?", icon="warning"):
            return
        out = sub_outputs(video, burned.parent)["both" if burn and dub else ("sub" if burn else "dub")]
        if out.exists():
            holders = openfiles.users(out) if openfiles.is_open(out) else []
            others = sorted({u.name for u in holders if u.exe not in openfiles.PLAYERS})
            if others:                                       # không phải trình xem video: người dùng tự đóng
                messagebox.showwarning("File đang mở", f"Video cũ đang mở trong {', '.join(others)}:\n{out.name}\n\n"
                                                       f"Hãy đóng chương trình đó rồi bấm xuất lại.")
                return
            players = ", ".join(sorted({u.name for u in holders}))
            note = f"\n\nVideo này đang mở trong {players}: tool sẽ đóng chương trình đó rồi ghi đè." if players else ""
            if not messagebox.askyesno("Xuất lại?", f"Đã có file:\n{out.name}{note}\n\nGhi đè?"):
                return
        try:
            cfg = dict(video=str(video), srt=str(vi), out_dir=str(out.parent), burn=burn, dub=dub, auto_region=v_sd_auto.get(),
                       top=float(v_sd_top.get()), height=float(v_sd_h.get()), size=float(v_sd_size.get()),
                       auto_size=v_sd_autosize.get(), sub_style=sd_style(),
                       **{k: sd_region[k] for k in SD_DOT},
                       wm_text=v_sd_wmtext.get().strip() if v_sd_wm.get() else "", voice=v_sd_voice.get(),
                       font=sd_fonts.get(v_sd_font.get()), bg=int(v_sd_bg.get()), blur=v_sd_blur.get(),
                       models=v_sd_ttsdir.get().strip() or None, duck=min(100, max(0, int(v_sd_duck.get()))) / 100, intro=card)
        except (tk.TclError, ValueError):
            messagebox.showwarning("Sai số", "Kiểm tra lại các ô số (vị trí, cỡ chữ, tiếng gốc).")
            return

        def work():
            if scan_first:                                       # chưa dò video này lần nào: dò rồi hỏi trước khi xuất
                found = sd_scan_card(video)
                if found:
                    chosen = ask_main(lambda: sd_card_ask(video, found))
                    if chosen is False:
                        log("Chưa xuất (bạn chọn hủy).")
                        raise Stopped()
                    cfg["intro"] = chosen
            if burn and cfg["auto_region"]:                      # dò vị trí chữ Trung và điền số vào ô cho thấy
                found = find_region(video, log, stop)
                if found:
                    cfg.update(found)
                    q.put(("call", lambda: sd_fill_region(found)))
                cfg["auto_region"] = False
            bad, total = textless_cues(vi)
            made = sub_video(cfg, log, prog, stop)[-1]
            log(f"Video vừa xuất: {made}")
            q.put(("call", lambda: sd_exported(made)))
            if bad:
                q.put(("call", lambda: messagebox.showerror("Sub có câu không phải chữ", textless_report(bad, total, 12))))
            return f"Đã tạo xong:\n{made.name}"

        start_worker(work, lambda r: r)

    b_sd_listen = ttk.Button(s4a, text="Nghe thử giọng", command=sd_listen)
    b_sd_listen.pack(side="left", after=cb_voice, padx=(0, 6))

    # -- hàng nút xuất
    act = ttk.Frame(s3)
    act.pack(fill="x")
    b_sd_both = MainButton(act, text="Xuất sub + thuyết minh", command=lambda: sd_export(True, True))
    b_sd_both.pack(side="left")
    b_sd_out = ttk.Button(act, text="Chỉ sub", command=lambda: sd_export(True, False))
    b_sd_out.pack(side="left", padx=8)
    b_sd_dub = ttk.Button(act, text="Chỉ thuyết minh", command=lambda: sd_export(False, True))
    b_sd_dub.pack(side="left")
    ttk.Button(act, text="Mở thư mục video xuất", command=lambda: sd_open_dir(3)).pack(side="right")
    sd_card_note = ttk.Label(s3, wraplength=780, justify="left")
    sd_card_note.bind("<Button-1>", lambda e: None if v_sd_card.get().strip() or state["busy"] else sd_card_pick())
    v_sd_card.trace_add("write", lambda *_: sd_card_show())
    hint(s3, "Chỉ thuyết minh giữ nguyên hình gốc (không che chữ, không watermark) nên nhanh nhất; có ảnh thay thẻ chữ "
             "thì hình phải dựng lại.").pack(fill="x", pady=(6, 0))
    video_box = ttk.Frame(s3)                            # tên các video đã xuất, bấm để mở thư mục
    video_box.pack(fill="x", pady=(4, 0))
    sd_video_lbls = {kind: ttk.Label(video_box, wraplength=780, justify="left") for kind in ("both", "sub", "dub")}
    v_sd_ttsdir.trace_add("write", sd_voices)
    sd_voices()

    all_buttons.extend([sd_short_btn, b_sd1, b_sd1h, b_sd_tr, b_sd_review, b_sd_file, b_sd_del, b_sd_del_zh, b_sd_det, b_sd_pv, b_sd_card, b_sd_both, b_sd_out, b_sd_dub, b_sd_listen])
    v_sd_video.trace_add("write", sd_refresh)
    sd_refresh()
    sd_card_autofill()

    # ======================= TAB 4: LÀM HÀNG LOẠT =======================
    t6 = new_tab("4. Làm hàng loạt")

    def batch_options():
        """Tùy chọn xuất lấy theo tab 3; ô số nhập sai thì báo và trả None."""
        try:
            return dict(auto_region=True, top=float(v_sd_top.get()), height=float(v_sd_h.get()),
                        size=float(v_sd_size.get()), auto_size=v_sd_autosize.get(), sub_style=sd_style(),
                        wm_text=v_sd_wmtext.get().strip() if v_sd_wm.get() else "", voice=v_sd_voice.get(), font=sd_fonts.get(v_sd_font.get()), bg=int(v_sd_bg.get()),
                        blur=v_sd_blur.get(), models=v_sd_ttsdir.get().strip() or None,
                        duck=min(100, max(0, int(v_sd_duck.get()))) / 100)
        except (tk.TclError, ValueError):
            messagebox.showwarning("Sai số", "Kiểm tra lại các ô số ở tab 3 (vị trí, cỡ chữ, tiếng gốc).")
            return None

    def open_in_tab3(video):
        v_sd_video.set(str(video))
        nb.select(t5.outer)

    def batch_moved(old, new):
        if Path(v_sd_video.get().strip() or "_") == old:     # tab 3 đang chọn video vừa được chuyển vào thư mục riêng
            v_sd_video.set(str(new))
        follow_video(old, new)

    hang_loat = BatchTab(t6, SimpleNamespace(
        root=root, log=log, prog=prog, stop=stop, call=lambda fn: q.put(("call", fn)), start_worker=start_worker,
        buttons=all_buttons, MainButton=MainButton, hint=hint, options=batch_options, has_voice=sd_has_voice,
        music_gate=v_bt_music, music_path=v_music, music_row=lambda parent: music_row(parent, v_bt_music),
        music_cfg=lambda: music_cfg(v_bt_music), refresh_music=refresh_music,
        review=open_review, open_path=open_path, open_in_tab3=open_in_tab3, moved=batch_moved))
    hang_loat.add(settings.get("batch", []))

    # ======================= TAB 5: GỬI LÊN SERVER =======================
    t7 = new_tab("5. Lên server")
    up_tab = UploadTab(t7, SimpleNamespace(
        log=log, prog=prog, stop=stop, call=lambda fn: q.put(("call", fn)), start_worker=start_worker,
        buttons=all_buttons, MainButton=MainButton, hint=hint, open_path=open_path, auto=v_upauto), settings)

    # ======================= TAB 6: TẢI YOUTUBE / TIKTOK =======================
    t8 = new_tab("6. YouTube / TikTok")
    t8.columnconfigure(1, weight=1)
    v_yt_out = tk.StringVar(value=settings.get("yt_out", DEFAULT_YT_OUT))
    v_yt_quality = tk.StringVar(value=settings.get("yt_quality", ytdl.DEFAULT_QUALITY))
    v_yt_bych = tk.BooleanVar(value=bool(settings.get("yt_bych", False)))
    ttk.Label(t8, text="Link video YouTube / TikTok (mỗi dòng một link):").grid(row=0, column=0, columnspan=2, sticky="w")
    yt_txt = tk.Text(t8, height=10, wrap="none", font=("Consolas", 9))
    yt_txt.grid(row=1, column=0, columnspan=2, sticky="ew", pady=(2, 4))
    yt_txt.insert("1.0", settings.get("yt_text", ""))
    hint(t8, "Nhận: youtube.com/watch?v=..., youtu.be/..., youtube.com/shorts/..., tiktok.com/@kênh/video/..., "
             "vm.tiktok.com/... (link chia sẻ). Dán từng video, không phải link kênh hay danh sách phát. Chỉ tải video "
             "của bạn hoặc đã được tác giả đồng ý.").grid(row=2, column=0, columnspan=2, sticky="ew")
    yf = ttk.Frame(t8)
    ttk.Entry(yf, textvariable=v_yt_out).pack(side="left", fill="x", expand=True)
    ttk.Button(yf, text="Chọn...", command=lambda: browse_dir(v_yt_out)).pack(side="left", padx=(6, 0))
    ttk.Button(yf, text="Mở", width=5, command=lambda: open_path(v_yt_out)).pack(side="left", padx=(4, 0))
    ttk.Label(t8, text="Lưu vào thư mục:").grid(row=3, column=0, sticky="w", pady=3)
    yf.grid(row=3, column=1, sticky="ew", pady=3)
    yq = ttk.Frame(t8)
    yq.grid(row=4, column=0, columnspan=2, sticky="w", pady=3)
    ttk.Label(yq, text="Chất lượng:").pack(side="left")
    ttk.Combobox(yq, textvariable=v_yt_quality, values=list(ytdl.QUALITIES), width=14,
                 state="readonly").pack(side="left", padx=6)
    ttk.Label(yq, text="(file .mp4, kèm ảnh bìa gốc; video đã có thì bỏ qua)", foreground="#666").pack(side="left", padx=6)
    ttk.Checkbutton(t8, text="Lưu vào thư mục con của từng kênh (tên kênh)", variable=v_yt_bych).grid(
        row=5, column=0, columnspan=2, sticky="w", pady=2)
    ttk.Checkbutton(t8, text=AUTO_TEXT, variable=v_upauto).grid(row=6, column=0, columnspan=2, sticky="w", pady=2)
    yt_status = ttk.Label(t8, text="", foreground="#666")

    def yt_count(_=None):
        got = ytdl.parse_links(yt_txt.get("1.0", "end"))["links"]
        n_yt = sum(1 for l in got if l["site"] == "youtube")
        yt_status.configure(text=f"Nhận ra {len(got)} video ({n_yt} YouTube, {len(got) - n_yt} TikTok)." if got
                            else "Chưa nhận ra link video nào.", foreground="#0a7a2f" if got else "#666")

    yt_txt.bind("<KeyRelease>", yt_count)
    yt_txt.bind("<<Paste>>", lambda e: root.after(50, yt_count))

    def do_yt_download():
        text = yt_txt.get("1.0", "end")
        if not ytdl.parse_links(text)["links"]:
            messagebox.showwarning("Chưa có link", "Dán ít nhất 1 link video YouTube hoặc TikTok.")
            return
        out = v_yt_out.get().strip()
        if not out:
            messagebox.showwarning("Chưa chọn thư mục", "Chọn thư mục lưu video.")
            return
        cfg = dict(text=text, out=out, quality=v_yt_quality.get(), by_channel=v_yt_bych.get())
        send = up_tab.after_download()
        if not send:
            return

        def work():
            res = ytdl.run_download(cfg, log, prog, stop)
            if not res["files"]:
                raise RuntimeError("Không tải được video nào. Xem nhật ký bên dưới; nếu YouTube / TikTok vừa đổi cách phát "
                                   "video thì bấm 'Cập nhật yt-dlp' rồi tải lại.")
            videos = [f for f in res["files"] if f.suffix.lower() in workspace.VIDEO_EXT]
            return res["summary"] + send(videos)

        start_worker(work, lambda r: r)

    def do_yt_update():
        start_worker(lambda: ytdl.update_ytdlp(log), lambda v: f"yt-dlp đã ở bản {v}.", show_timing=False)

    yb = ttk.Frame(t8)
    yb.grid(row=7, column=0, columnspan=2, sticky="w", pady=(6, 0))
    b = MainButton(yb, text="Tải video", command=do_yt_download)
    b.pack(side="left")
    all_buttons.append(b)
    b = ttk.Button(yb, text="Cập nhật yt-dlp", command=do_yt_update)
    b.pack(side="left", padx=(8, 0))
    all_buttons.append(b)
    hint(t8, "Lần đầu tool tự cài yt-dlp (vài chục giây). YouTube / TikTok hay đổi cách phát video làm tải lỗi: bấm "
             "'Cập nhật yt-dlp' rồi thử lại.").grid(row=8, column=0, columnspan=2, sticky="ew", pady=(6, 0))
    yt_status.grid(row=9, column=0, columnspan=2, sticky="w", pady=(6, 2))
    yt_count()

    # nút tab: tab đang chọn nền tím chữ trắng, còn lại nền xám chữ đen
    tab_buttons = {}
    for tab_id in nb.tabs():
        btn = tk.Button(tabbar, text=nb.tab(tab_id, "text"), font=("Segoe UI", 10, "bold"), relief="solid", bd=1,
                        padx=9, pady=6, cursor="hand2", command=lambda t=tab_id: nb.select(t))
        btn.pack(side="left", padx=(0, 4))                   # cửa sổ nhỏ nhất được nới ra vừa mọi nút tab
        tab_buttons[tab_id] = btn

    def paint_tabs(_event=None):
        current = nb.select()
        for tab_id, btn in tab_buttons.items():
            bg, fg = ("#6f42c1", "#ffffff") if tab_id == current else ("#e1e1e1", "#000000")
            btn.config(bg=bg, fg=fg, activebackground=bg, activeforeground=fg)

    nb.bind("<<NotebookTabChanged>>", paint_tabs)
    try:
        nb.select(nb.tabs()[int(settings.get("tab", 0))])      # mở lại đúng tab dùng lần trước
    except (IndexError, ValueError, TypeError, tk.TclError):
        pass
    paint_tabs()
    root.update_idletasks()                                  # đủ chỗ cho mọi nút tab, cửa sổ không thu hẹp hơn
    root.minsize(max(root.minsize()[0], tabbar.winfo_reqwidth() + 24), root.minsize()[1])

    # ======================= DƯỚI: tiến độ + nhật ký =======================
    bottom = ttk.Frame(root)
    bottom.grid(row=2, column=0, sticky="ew", padx=10, pady=(0, 10))
    top = ttk.Frame(bottom)
    top.pack(fill="x")
    bar = tk.Canvas(top, height=24, highlightthickness=1, highlightbackground="#b5b5b5", bg="#ececec")
    bar.pack(side="left", fill="x", expand=True)
    prog_state = {"v": 0, "mx": 1, "show": False, "busy": False, "t0": 0.0, "phase": 0}

    def draw_bar(_=None):
        bar.delete("all")
        w, h = bar.winfo_width(), bar.winfo_height()
        ps = prog_state
        frac = min(1.0, max(0.0, ps["v"] / max(1, ps["mx"])))
        elapsed = fmt_time(time.time() - ps["t0"]) if ps["busy"] else ""
        if ps["show"]:
            if frac > 0:
                bar.create_rectangle(0, 0, int(w * frac), h, fill=BAR_COLOR, width=0)
            text = f"{frac * 100:.0f}%" + (f"   •   {elapsed}" if ps["busy"] else "")
        elif ps["busy"]:
            # chưa biết % -> vạch chạy qua lại cho biết tool đang làm việc
            seg = max(40, w // 5)
            pos = (ps["phase"] % (2 * (w - seg))) if w > seg else 0
            x = pos if pos <= w - seg else 2 * (w - seg) - pos
            bar.create_rectangle(x, 0, x + seg, h, fill="#8fd19e", width=0)
            text = f"Đang chạy...   {elapsed}"
        else:
            text = ""
        if text:
            bar.create_text(w // 2, h // 2, text=text, font=("Segoe UI", 10, "bold"),
                            fill="#ffffff" if ps["show"] and frac >= 0.55 else "#1b1b1b")

    def set_bar(v, mx):
        prog_state.update(v=v, mx=mx, show=v > 0)
        draw_bar()

    def tick_bar():
        if prog_state["busy"]:
            prog_state["phase"] += 8
            draw_bar()
            root.after(50, tick_bar)

    def begin_bar():
        prog_state.update(v=0, mx=1, show=False, busy=True, t0=time.time(), phase=0)
        tick_bar()

    def end_bar():
        prog_state["busy"] = False
        draw_bar()

    bar.bind("<Configure>", draw_bar)
    stop_btn = ttk.Button(top, text="Dừng", state="disabled", width=10,
                          command=lambda: (stop.set(), user_go.set()))
    stop_btn.pack(side="left", padx=(8, 0))

    def clear_log():
        txt.configure(state="normal")
        txt.delete("1.0", "end")
        txt.configure(state="disabled")
        if not state["busy"]:                            # không còn việc đang chạy thì dọn luôn thanh %
            set_bar(0, 1)

    ttk.Button(top, text="Xóa nhật ký", command=clear_log).pack(side="left", padx=(8, 0))
    log_big = {"on": False}

    def toggle_log():
        log_big["on"] = not log_big["on"]
        txt.configure(height=26 if log_big["on"] else 11)
        b_log.configure(text="Thu nhỏ nhật ký" if log_big["on"] else "Phóng to nhật ký")
        txt.see("end")

    b_log = ttk.Button(top, text="Phóng to nhật ký", width=17, command=toggle_log)
    b_log.pack(side="left", padx=(4, 0))
    txt = tk.Text(bottom, height=11, state="disabled", wrap="word", font=("Consolas", 9))
    txt.tag_configure("time", foreground="#868e96")
    txt.tag_configure("err", foreground="#e03131")
    txt.tag_configure("ok", foreground="#2b8a3e")
    txt.tag_configure("warn", foreground="#e67700")
    txt.tag_configure("info", foreground="#1971c2")
    txt.tag_configure("head", foreground="#7048e8")
    txt.tag_configure("norm", foreground="#212529")
    sb = ttk.Scrollbar(bottom, command=txt.yview)
    txt.configure(yscrollcommand=sb.set)
    sb.pack(side="right", fill="y", pady=(6, 0))
    txt.pack(fill="both", expand=True, pady=(6, 0))

    log(f"Douyin Tool v{__version__} - Python {platform.python_version()}")
    log("Sẵn sàng. " + ("ffmpeg OK." if shutil.which("ffmpeg") else
                         "CHƯA thấy ffmpeg (tab 2, 3 cần): winget install Gyan.FFmpeg"))
    pump()
    def on_close():
        if not all(window.confirm_close() for window in reviews.values()):
            return
        zoomed = root.state() == "zoomed"
        save_settings(dict(url=v_url.get(), out=v_out.get(), cmp_folder=v_cmp_folder.get(),
                           tab=nb.index(nb.select()), zoomed=zoomed,
                           win=settings.get("win", "") if zoomed else root.geometry(),
                           link_out=v_lk_out.get(), link_text=lk_txt.get("1.0", "end").strip(),
                           by_channel=v_bych.get(), mute=v_mute.get(), music_track=v_music.get(), music_volume=v_music_vol.get(),
                           batch_music=v_bt_music.get(),
                           dl_sheet_url=v_sheet_url.get(),
                           dl_sheet_secret=v_sheet_secret.get(), batch=[str(v) for v in hang_loat.videos],
                           cmp_out=v_cmp_out.get(), up_url=up_tab.url.get().strip(), up_token=up_tab.saved_token(),
                           up_folder=up_tab.folder.get(), up_auto=v_upauto.get(), up_method=up_tab.method.get(),
                           up_user=up_tab.user.get().strip(), up_root=up_tab.root.get().strip(),
                           cmp_vsub=v_vsub_dir.get(), sd_video=v_sd_video.get(),
                           yt_out=v_yt_out.get(), yt_quality=v_yt_quality.get(), yt_bych=v_yt_bych.get(),
                           yt_text=yt_txt.get("1.0", "end").strip()))
        root.destroy()

    # ======================= KÉO THẢ FILE VÀO CỬA SỔ (video / .srt) =======================
    def take_files(paths):
        videos = [f for f in paths if f.suffix.lower() in DROP_VIDEO]
        subs = [f for f in paths if f.suffix.lower() == ".srt"]
        if not videos and not subs:
            log("Kéo thả chỉ nhận video (.mp4 .mov .mkv .webm) hoặc file phụ đề .srt.")
            return
        if state["busy"]:
            log("Đang chạy việc khác, chờ xong rồi kéo thả lại.")
            return
        if nb.select() == str(t6.outer) and videos:      # đang ở tab hàng loạt: thả nhiều video vào danh sách
            log(f"Đã thêm {hang_loat.add(videos)} video vào danh sách làm hàng loạt.")
            return
        if nb.select() == str(t7.outer) and videos:      # đang ở tab gửi server: thả video vào danh sách gửi
            log(f"Đã thêm {up_tab.add(videos)} video vào danh sách gửi lên server.")
            return
        nb.select(t5.outer)                              # kéo thả là việc của tab Sub Douyin
        if videos:
            v_sd_video.set(str(videos[0]))
            log(f"Đã chọn video: {videos[0].name}")
        if subs:
            sd_use_vi(subs[0])                           # thả cả video lẫn .srt một lượt cũng được
        if len(videos) > 1 or len(subs) > 1:
            log("Thả nhiều file cùng loại: chỉ lấy file đầu tiên.")

    def on_drop(event):
        paths = [Path(f) for f in root.tk.splitlist(event.data)]
        root.after(50, lambda: take_files(paths))        # trả lời ngay cho Explorer, hộp thoại (nếu có) hiện sau
        return event.action

    def enable_drop():
        try:
            from tkinterdnd2 import DND_FILES, TkinterDnD
            TkinterDnD.require(root)
        except Exception as e:
            log(f"Chưa bật được kéo thả file ({type(e).__name__}). Cài thêm: py -3.13 -m pip install --user tkinterdnd2")
            return

        def widgets(w):
            for child in w.winfo_children():
                yield child
                yield from widgets(child)

        for w in widgets(root):                          # đăng ký mọi ô để thả vào đâu trong cửa sổ cũng nhận
            if hasattr(w, "drop_target_register"):
                w.drop_target_register(DND_FILES)
                w.dnd_bind("<<Drop>>", on_drop)
        log("Kéo thả được: thả video hoặc file .srt vào cửa sổ (dùng cho tab Sub Douyin).")

    enable_drop()
    root.protocol("WM_DELETE_WINDOW", on_close)
    root.mainloop()


if __name__ == "__main__":
    try:
        run_gui()
    except Exception:
        # chạy bằng icon (không có cửa sổ lệnh) thì ghi lỗi ra file để còn biết lỗi gì
        import traceback
        err = traceback.format_exc()
        log_file = Path(__file__).with_name("douyin_tool_error.log")
        log_file.write_text(err, encoding="utf-8")
        try:
            import tkinter as tk
            from tkinter import messagebox
            r = tk.Tk()
            r.withdraw()
            messagebox.showerror("Douyin Tool", f"Tool bị lỗi khi mở:\n\n{err[-600:]}\n\nChi tiết: {log_file}")
        except Exception:
            pass
