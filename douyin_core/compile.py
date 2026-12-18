"""Ghép nhiều video thành 1 video tổng + watermark (chữ / logo PNG) di chuyển.
Không chứa giao diện: dùng chung cho bản máy tính (Tkinter) và bản web trên server."""
import difflib
import os
import random
import re
import shutil
import statistics
import struct
import subprocess
import tempfile
from pathlib import Path

from .common import NO_WINDOW, Stopped, default_font, need, probe
from .cover import keep_cover
from .hanzi import simplified
from .openfiles import finish_file, require_closed
from .phieu import write_sources

def build_title_ops(*a, **k):
    from .titles import build_title_ops as _b
    return _b(*a, **k)

def video_size(path):
    """(rộng, cao) của video, làm chẵn để mã hoá được."""
    r = subprocess.run(["ffprobe", "-v", "error", "-select_streams", "v:0", "-show_entries", "stream=width,height",
                        "-of", "csv=p=0", str(path)], capture_output=True, text=True, creationflags=NO_WINDOW)
    try:
        w, h = (int(x) for x in r.stdout.strip().split(",")[:2])
        return w // 2 * 2, h // 2 * 2
    except ValueError:
        return 1920, 1080

def source_videos(src):
    """Nguồn video là 1 thư mục hoặc đúng 1 file video. Thư mục: mọi .mp4 nằm thẳng trong đó, cộng video GỐC trong các
    thư mục riêng của từng video ngay bên trong (tab 1b, thư mục chung của tab Sub Douyin; bỏ video đã xuất _vi,
    _thuyetminh). Xếp theo tên file."""
    from .phieu import is_video_folder
    from .workspace import is_output
    p = Path(src).expanduser()
    if p.is_file():
        return [p]
    found = [f for f in p.glob("*.mp4") if not f.stem.endswith(".part")]                 # bỏ file đang ghi dở
    if p.is_dir():
        for d in p.iterdir():
            if d.is_dir() and is_video_folder(d):
                found += [f for f in d.glob("*.mp4") if not f.stem.endswith(".part") and not is_output(f)]
    return sorted(found, key=lambda f: f.name)

def list_clips(folder, order, seed=None):
    paths = source_videos(folder)
    if order == "newest":
        paths.reverse()
    elif order == "random":
        random.Random(seed).shuffle(paths)
    files = []
    skipped = []
    for p in paths:
        info = probe(p)
        if info:
            files.append((p, info[0], info[1]))
        else:
            skipped.append(p.name)
    return files, skipped

def pick_clips(files, target, tol):
    chosen, total = [], 0.0
    for f, dur, a in files:
        if total >= target:
            break
        if chosen and total + dur > target * (1 + tol):
            continue
        chosen.append((f, dur, a))
        total += dur
    return chosen, total

CJK_RE = re.compile(r"[\u3040-\u30ff\u3400-\u9fff\uac00-\ud7af]")
SRT_TIME = re.compile(r"(\d+):(\d+):(\d+)[,.](\d+)\s*-->\s*(\d+):(\d+):(\d+)[,.](\d+)")
# dấu trang trí trong sub (kéo dài giọng, nốt nhạc, tim, sao): bỏ khi chèn chữ lên video và khi đọc thuyết minh,
# file .srt của người dùng giữ nguyên
DECOR_RE = re.compile(r"[~～〜∼♪♫♬♩♡♥❤★☆✨]+")


def strip_decor(text):
    """Bỏ dấu trang trí, gọn khoảng trắng từng dòng, giữ xuống dòng: "thật~ thật~" -> "thật thật"."""
    lines = (" ".join(DECOR_RE.sub(" ", line).split()) for line in str(text).split("\n"))
    return "\n".join(line for line in lines if line)

def _font_names(font_path):
    """(họ, kiểu) đọc từ chính file font, vd ('Times New Roman', 'Bold'); không đọc được thì None."""
    try:
        from PIL import ImageFont
        return ImageFont.truetype(str(font_path), 12).getname()
    except Exception:
        return None

def font_family(font_path):
    """Tên họ font để libass chọn đúng file font đã chép vào thư mục tạm."""
    names = _font_names(font_path) if font_path else None
    if names and names[0]:
        return names[0]
    return "Arial" if font_path and Path(font_path).name.lower().startswith("arial") else "DejaVu Sans"

def font_is_bold(font_path):
    names = _font_names(font_path) if font_path else None
    return "bold" in (names[1] or "").lower() if names else True

def sub_fonts(extra=None):
    """Các font dùng được cho phụ đề tiếng Việt: {tên hiển thị: đường dẫn}, font mặc định đứng đầu.
    extra: thư mục font tự thêm (.ttf / .otf), xếp trước font của máy, Tahoma (nét thanh) đứng đầu nếu có."""
    if os.name == "nt":
        folder = Path(os.environ.get("WINDIR", "C:/Windows")) / "Fonts"
        found = [("Arial đậm", folder / "arialbd.ttf"), ("Arial", folder / "arial.ttf"),
                 ("Times New Roman đậm", folder / "timesbd.ttf"), ("Tahoma", folder / "tahoma.ttf"),
                 ("Tahoma đậm", folder / "tahomabd.ttf"),
                 ("Verdana đậm", folder / "verdanab.ttf"), ("Segoe UI đậm", folder / "segoeuib.ttf"),
                 ("Calibri đậm", folder / "calibrib.ttf")]
        user = Path(os.environ.get("LOCALAPPDATA", "")) / "Microsoft" / "Windows" / "Fonts"   # font cài riêng cho 1 người
        for name, file in (("Oswald đậm", "Oswald-Bold.ttf"), ("Barlow Condensed đậm", "BarlowCondensed-Bold.ttf"),
                           ("Barlow Condensed rất đậm", "BarlowCondensed-ExtraBold.ttf")):   # nét đậm, hẹp: kiểu sub TikTok
            found.append((name, folder / file if (folder / file).is_file() else user / file))
    else:
        folder = Path("/usr/share/fonts/truetype/dejavu")
        found = [("DejaVu Sans", folder / "DejaVuSans.ttf"), ("DejaVu Sans đậm", folder / "DejaVuSans-Bold.ttf"),
                 ("DejaVu Serif đậm", folder / "DejaVuSerif-Bold.ttf"), ("Arial đậm", Path("/Library/Fonts/Arial Bold.ttf"))]
    if extra and Path(extra).is_dir():
        known = {"tahoma.ttf": (0, "Tahoma"), "tahomabd.ttf": (1, "Tahoma đậm")}
        own = sorted((known.get(f.name.lower(), (2, f.stem)), f) for f in Path(extra).iterdir()
                     if f.suffix.lower() in (".ttf", ".otf"))
        found = [(name, f) for (_, name), f in own] + [(n, p) for n, p in found if n not in {x for (_, x), _ in own}]
    return {name: str(path) for name, path in found if path.is_file()}

def font_has_vietnamese(font_path):
    """Font có đủ chữ tiếng Việt không (chữ thiếu bị vẽ thành ô vuông)."""
    try:
        from PIL import ImageFont
        font = ImageFont.truetype(str(font_path), 32)
        missing = bytes(font.getmask("\U000e0fff"))             # chắc chắn không có -> hình của "ô thiếu chữ"
        return all(bytes(font.getmask(ch)) != missing and font.getmask(ch).getbbox() for ch in "ăâđêôơưệữợẵỷĐ")
    except Exception:
        return False

def sub_font(vsub):
    """Font phụ đề được chọn (vsub["font"]), không có hoặc mất file thì font mặc định."""
    chosen = (vsub or {}).get("font")
    return chosen if chosen and Path(chosen).is_file() else default_font()

def srt_mismatch(zh_cues, vi_cues, show=6):
    """So sub Trung với sub Việt. Bằng số câu -> None; lệch -> câu thông báo kèm vài mốc giây thiếu ở mỗi bên."""
    if len(zh_cues) == len(vi_cues):
        return None

    def alone(one, other):
        return [f"{a:.1f}" for a, b, _ in one if not any(min(b, y) - max(a, x) > 0.2 for x, y, _ in other)]

    text = f"Số câu lệch: sub Trung {len(zh_cues)} câu, sub Việt {len(vi_cues)} câu."
    for label, times in (("Thiếu bản Việt ở giây", alone(zh_cues, vi_cues)), ("Chỉ có ở bản Việt tại giây", alone(vi_cues, zh_cues))):
        if times:
            text += f" {label}: {', '.join(times[:show])}{'...' if len(times) > show else ''}."
    return text

def find_srt(folder, stem):
    """Tìm file phụ đề tiếng Việt của video: video kiểu mới thì <gốc>_subViet_<tên>.srt; rồi tên.vi.srt, tên.vie.srt,
    tên.srt."""
    from .workspace import name_for, parse_name
    d = Path(folder).expanduser()
    got = parse_name(stem)
    if got and got[1] == "videoGoc":
        p = d / name_for(Path(stem + ".mp4"), "subViet").name
        if p.is_file():
            return p
    for suf in (".vi.srt", ".vie.srt", ".srt"):
        p = d / (stem + suf)
        if p.is_file():
            return p
    return None

TAGS = re.compile(r"<[^>]*>|\{\\[^}]*\}")                # thẻ định dạng trong SRT: <i>...</i>, {\an8}


ENCODER_NAMES = {"h264_nvenc": "card NVIDIA (NVENC)", "h264_qsv": "chip đồ họa Intel (Quick Sync)",
                 "libx264": "CPU"}
QSV_MIN_PIXELS = 1280 * 720       # khung nhỏ hơn thì Quick Sync không nhanh hơn CPU mà file lại to hơn (đã đo)
_encoder_works = {}


def encoder_args(name, crf):
    """Tham số mã hoá hình của ffmpeg; chất lượng giữ tương đương libx264 ở `crf` đã chọn."""
    if name == "h264_nvenc":
        return ["-c:v", name, "-preset", "p5", "-tune", "hq", "-rc", "vbr", "-cq", str(int(crf) + 2), "-b:v", "0",
                "-pix_fmt", "yuv420p"]
    if name == "h264_qsv":
        return ["-c:v", name, "-preset", "veryfast", "-global_quality", str(int(crf) + 2), "-pix_fmt", "nv12"]
    return ["-c:v", "libx264", "-preset", "veryfast", "-crf", str(crf), "-pix_fmt", "yuv420p"]


def encoder_works(name):
    """Mã hoá thử một đoạn rất ngắn (có tên trong ffmpeg chưa chắc chạy được: thiếu card, driver cũ...)."""
    if name not in _encoder_works:
        try:
            r = subprocess.run(["ffmpeg", "-nostdin", "-hide_banner", "-loglevel", "error", "-f", "lavfi", "-i",
                                "color=s=640x360:d=0.2", *encoder_args(name, 23), "-f", "null", "-"],
                               capture_output=True, timeout=30, creationflags=NO_WINDOW)
            _encoder_works[name] = r.returncode == 0
        except (OSError, subprocess.SubprocessError):
            _encoder_works[name] = False
    return _encoder_works[name]


def pick_encoder(w, h, choice=None):
    """Bộ mã hoá cho khung w x h. choice (hoặc biến môi trường DOUYIN_ENCODER): "auto" | "cpu" | tên bộ mã hoá."""
    choice = choice or os.environ.get("DOUYIN_ENCODER") or "auto"
    if choice == "cpu":
        return "libx264"
    if choice != "auto":
        return choice if encoder_works(choice) else "libx264"
    if encoder_works("h264_nvenc"):
        return "h264_nvenc"
    if w * h >= QSV_MIN_PIXELS and encoder_works("h264_qsv"):
        return "h264_qsv"
    return "libx264"


def has_text(text):
    """Câu sub có chữ hoặc số không (chỉ có ♪, dấu câu, ký hiệu, thẻ định dạng hay bỏ trống thì không)."""
    return any(c.isalnum() for c in TAGS.sub("", text or ""))


def textless_cues(path):
    """Các câu không phải chữ trong file SRT -> ([(số thứ tự, bắt đầu, kết thúc, nội dung)], tổng số câu)."""
    cues = read_srt(path, keep_empty=True)
    return [(n, a, b, t) for n, (a, b, t) in enumerate(cues, 1) if not has_text(t)], len(cues)


def number_ranges(numbers):
    """[65, 66, 67, 70] -> "65–67, 70"."""
    spans = []
    for n in numbers:
        if spans and n == spans[-1][1] + 1:
            spans[-1][1] = n
        else:
            spans.append([n, n])
    return ", ".join(str(a) if a == b else f"{a}–{b}" for a, b in spans)


def textless_report(bad, total, limit=None):
    """Thông báo chi tiết về các câu không phải chữ (kết quả của textless_cues); không có câu nào thì None.
    limit: chỉ liệt kê từng ấy câu đầu (hộp thoại), None = liệt kê hết (nhật ký)."""
    if not bad:
        return None

    def clock(t):
        return f"{int(t) // 60}:{int(t) % 60:02d}"

    lines = [f"LỖI PHỤ ĐỀ: {len(bad)}/{total} câu trong file sub Việt không phải chữ (câu {number_ranges([n for n, *_ in bad])}).",
             "Các câu này KHÔNG được chèn phụ đề và KHÔNG thuyết minh; đoạn đó giữ nguyên hình và tiếng gốc."]
    shown = bad if limit is None else bad[:limit]
    for n, a, b, t in shown:
        content = " ".join(t.split())
        lines.append(f"   Câu {n}  ({clock(a)} → {clock(b)}): " + (f"\"{content[:40]}\"" if content else "(bỏ trống)"))
    if len(bad) > len(shown):
        lines.append(f"   ... và {len(bad) - len(shown)} câu nữa (xem đủ trong nhật ký).")
    lines.append("Cách sửa: mở file .vi.srt, ghi chữ vào các câu trên (giữ nguyên số thứ tự và mốc thời gian) rồi xuất lại.")
    return "\n".join(lines)


def read_srt(path, keep_empty=False):
    """Đọc SRT -> list (bắt đầu_s, kết_thúc_s, chữ). keep_empty: giữ cả câu bỏ trống (chữ = "")."""
    raw = Path(path).read_bytes()
    try:
        text = raw.decode("utf-8-sig")
    except UnicodeDecodeError:
        text = raw.decode("cp1258", errors="replace")
    cues = []
    for block in re.split(r"\n\s*\n", text.replace("\r\n", "\n").strip()):
        lines = [l for l in block.split("\n") if l.strip()]
        for i, l in enumerate(lines):
            m = SRT_TIME.search(l)
            if m:
                g = [int(x) for x in m.groups()]
                a = g[0] * 3600 + g[1] * 60 + g[2] + g[3] / 1000
                b = g[4] * 3600 + g[5] * 60 + g[6] + g[7] / 1000
                body = "\n".join(lines[i + 1:]).strip()
                if body or keep_empty:
                    cues.append((a, b, body))
                break
    return cues

def fmt_srt(t):
    t = max(0.0, t)
    ms = int(round(t * 1000))
    return f"{ms // 3600000:02d}:{ms // 60000 % 60:02d}:{ms // 1000 % 60:02d},{ms % 1000:03d}"

def merge_srts(chosen, folder, log=None):
    """Gộp phụ đề của từng video đã chọn thành 1 danh sách cue (bắt đầu, kết thúc, chữ), cộng dồn mốc thời gian
    theo thứ tự ghép. Trả về (list cue, số video có phụ đề)."""
    out, offset, found = [], 0.0, 0
    for f, dur, _ in chosen:
        p = find_srt(folder, f.stem)
        if p is None:
            if log:
                log(f"  Không thấy phụ đề tiếng Việt cho: {f.name}")
        else:
            cues = read_srt(p)
            cjk = sum(1 for _, _, t in cues if len(CJK_RE.findall(t)) > len(t) * 0.3)
            if cues and cjk > len(cues) * 0.5:
                if log:
                    log(f"  Bỏ qua {p.name}: là phụ đề tiếng Trung, không phải tiếng Việt")
            else:
                found += 1
                for a, b, t in cues:
                    t = strip_decor(t)                             # bỏ ~ ♪ ♡... trên chữ chèn lên video
                    if a < dur and has_text(t):                    # chỉ ♪ / ký hiệu: không chèn, không che
                        out.append((a + offset, min(b, dur) + offset, t))
        offset += dur
    return out, found

def ass_time(t):
    cs = int(round(max(0.0, t) * 100))
    return f"{cs // 360000}:{cs // 6000 % 60:02d}:{cs // 100 % 60:02d}.{cs % 100:02d}"

def text_measurer(font_path, fs):
    """Hàm đo chiều rộng chữ (px) bằng chính font sẽ dùng để vẽ phụ đề; không có Pillow thì ước lượng."""
    try:
        from PIL import ImageFont
        if font_path and Path(font_path).exists():
            f = ImageFont.truetype(str(font_path), fs)
            return lambda t: f.getlength(t) * 1.04
    except Exception:
        pass
    return lambda t: len(t) * fs * 0.6

def wrap_text(text, measure, max_w):
    """Ngắt dòng theo chiều rộng tối đa; giữ các dòng đã xuống dòng sẵn."""
    lines = []
    for para in text.replace("\r", "").split("\n"):
        cur = ""
        for word in para.split():
            trial = (cur + " " + word).strip()
            if cur and measure(trial) > max_w:
                lines.append(cur)
                cur = word
            else:
                cur = trial
        lines.append(cur)
    return [l for l in lines if l] or [""]

def join_lines(text):
    """Gộp các dòng đã xuống dòng sẵn trong 1 câu phụ đề thành 1 dòng (chữ Trung chỉ 1 dòng thì chữ Việt cũng vậy).
    Dòng trước kết thúc bằng chữ mà dòng sau viết hoa (2 câu) thì chêm dấu chấm cho dễ đọc."""
    out = ""
    for part in (p.strip() for p in str(text or "").replace("\r", "").split("\n")):
        if not part:
            continue
        if out and out[-1].isalnum() and part[:1].isupper():
            out += "."
        out = (out + " " + part).strip()
    return out

SPLIT_MARKS = ",.;:!?…"

def split_long(text, measure, max_w):
    """Câu dài quá 1 dòng -> tách thành các câu ngắn, mỗi câu vừa 1 dòng. Tách đôi chỗ hai nửa dài gần bằng nhau,
    ưu tiên ngay sau dấu câu (, . ? ! ...); nửa nào vẫn dài thì tách tiếp. Một từ dài hơn cả dòng thì để nguyên."""
    words = text.split()
    total = measure(text)
    if len(words) < 2 or total <= max_w:
        return [text]
    best = None
    for j in range(1, len(words)):
        left, right = " ".join(words[:j]), " ".join(words[j:])
        lw, rw = measure(left), measure(right)
        # hai nửa đều vừa 1 dòng và không nửa nào quá cụt: ưu tiên hết câu (. ? !), rồi dấu phẩy, rồi chỗ cân nhất
        ok = lw <= max_w and rw <= max_w and min(lw, rw) >= total * 0.25
        mark = words[j - 1][-1]
        tier = (0 if mark in ".!?…" else 1 if mark in SPLIT_MARKS else 2) if ok else 3
        key = (tier, max(lw, rw))
        if best is None or key < best[0]:
            best = (key, left, right)
    return split_long(best[1], measure, max_w) + split_long(best[2], measure, max_w)

def split_times(a, b, parts):
    """Chia mốc a..b của 1 câu cho các câu đã tách, theo số chữ của từng câu: câu cuối kết thúc đúng b (không quá
    thời gian sub gốc)."""
    weights = [max(1, len(p.replace(" ", ""))) for p in parts]
    total, out, t = sum(weights), [], a
    for i, wgt in enumerate(weights):
        end = b if i == len(parts) - 1 else t + (b - a) * wgt / total
        out.append((t, end))
        t = end
    return out

def padded_times(spans, pad):
    """Kéo dài mỗi mốc (a, b) sớm/trễ `pad` giây. Hai câu liền nhau chia đôi khoảng hở giữa chúng
    (khung nối liền, chữ không chồng lên nhau)."""
    out = []
    n = len(spans)
    for i, (a, b) in enumerate(spans):
        ta, tb = max(0.0, a - pad), b + pad
        if i > 0 and a - spans[i - 1][1] < 2 * pad:
            ta = max(ta, min(a, (spans[i - 1][1] + a) / 2))
        if i + 1 < n and spans[i + 1][0] - b < 2 * pad:
            tb = min(tb, max(b, (b + spans[i + 1][0]) / 2))
        out.append((ta, tb))
    return out

REGION_PAD = 0.012     # dò chữ Trung: nới vùng thêm chừng này (phần chiều cao khung hình) mỗi đầu cho chắc
PLATE_PAD = 0.15       # nền đen sau chữ Việt: cao hơn các dòng chữ chừng này lần cỡ chữ (trước 0.35: dư nhiều)
SIZE_MIN, SIZE_MAX = 3.0, 10.0   # cỡ chữ Việt tự chọn (% chiều cao) nằm trong khoảng này
BLUR_LINE = 1.0                  # dải mờ / hộp che bám câu cao chừng này lần ô 1 dòng chữ Trung (ô máy dò đã lớn hơn nét chữ ~20%)
FEATHER_LINE = 0.05              # mép mềm của dải mờ (sigma) theo 1 dòng chữ Trung: mỏng, không làm dải cao thêm nhiều
CAP_TO_LINE = 0.62               # tự chọn cỡ chữ: chữ HOA tiếng Việt cao chừng này lần ô 1 dòng chữ Trung (máy dò)
BLUR_CONTEXT = 1.5               # làm mờ: lấy thêm cảnh trên/dưới dải chừng này lần chiều cao dải để trộn màu
BLUR_RADIUS = 0.6                # bán kính làm mờ theo chiều cao dải (lớn: chữ Trung tan hẳn vào màu cảnh)
FIT_SHRINK = 0.9                # câu Việt chỉ hơi dài: thu nhỏ nhẹ (tới chừng này lần cỡ chữ) cho vừa 1 dòng;
                                 # dài hơn nữa thì tách thành 2 câu nối tiếp nhau trong mốc thời gian của câu gốc
EDGE = 0.012                     # chữ / nền luôn cách mép trên, dưới khung hình ít nhất chừng này (phần chiều cao)


def cap_ratio(font_path):
    """Chiều cao chữ hoa libass vẽ ra / cỡ chữ ASS của font (Tahoma ~0,60, Oswald ~0,48). Không đọc được thì 0,62."""
    try:
        from PIL import ImageFont
        box = ImageFont.truetype(str(font_path), 1000).getbbox("H")
        return (box[3] - box[1]) / 1000 * ass_scale(font_path)
    except Exception:
        return 0.62


def line_fit_size(line, font_path):
    """Cỡ chữ Việt (% chiều cao) theo chiều cao THẬT của 1 dòng chữ Trung (`line`, %): chữ hoa Việt cao CAP_TO_LINE
    lần dòng chữ Trung, tính theo đúng font đang dùng (font hẹp như Oswald cần cỡ lớn hơn mới cao bằng)."""
    return round(min(SIZE_MAX, max(SIZE_MIN, CAP_TO_LINE * float(line) / cap_ratio(font_path))), 1)


def fit_size(height, scale=1.0):
    """Cỡ chữ Việt (% chiều cao khung hình) để nền đen 1 dòng cao VỪA ĐÚNG dòng chữ Trung.
    height: chiều cao vùng chữ Trung (%, như tool dò ra: đã nới REGION_PAD mỗi đầu); scale: phóng thêm (font hẹp)."""
    core = float(height) - 2 * REGION_PAD * 100
    return round(min(SIZE_MAX, max(SIZE_MIN, core / (1 + PLATE_PAD) * scale)), 1)


def ass_scale(font_path):
    """libass coi cỡ chữ ASS là chiều cao cả dòng (winAscent + winDescent trong bảng OS/2), còn Pillow coi là cỡ em.
    Trả về hệ số quy đổi bề rộng đo bằng Pillow -> bề rộng chữ libass vẽ ra; không đọc được font thì 1."""
    try:
        data = Path(font_path).read_bytes()
        base = struct.unpack_from(">I", data, 12)[0] if data[:4] == b"ttcf" else 0
        tables = {}
        for i in range(struct.unpack_from(">H", data, base + 4)[0]):
            tag, _, off, _ = struct.unpack_from(">4sIII", data, base + 12 + 16 * i)
            tables[tag] = off
        upm = struct.unpack_from(">H", data, tables[b"head"] + 18)[0]
        asc, desc = struct.unpack_from(">HH", data, tables[b"OS/2"] + 74)
        return upm / (asc + desc)
    except Exception:
        return 1.0

def zh_line_width(text, line_px):
    """Ước bề ngang dòng chữ Trung trên hình (px) từ lời của nó: chữ Hán vuông, rộng ~0,86 lần chiều cao ô 1 dòng
    (máy dò); số / chữ Latin ~0,46; dấu cách ~0,4. Đo trên 2 video thật: lệch dưới 6%."""
    t = str(text or "").strip()
    cjk = len(CJK_RE.findall(t))
    spaces = sum(1 for ch in t if ch.isspace())
    return line_px * (0.86 * cjk + 0.46 * (len(t) - cjk - spaces) + 0.4 * spaces)


def plan_layout(w, h, cover, vsub, cues, font_path):
    """Tính khung che (band) và chỗ đặt phụ đề Việt.
    Khung che luôn phủ hết vùng chữ Trung đã dò/đặt VÀ dài, cao hơn cả dòng phụ đề Việt dài nhất.
    vsub["bg"] (0..1): độ đậm nền đen bo góc ôm sát chữ Việt (plates), 0/không có = không vẽ nền."""
    fs = max(10, int(h * vsub["size"] / 100)) if vsub else 0
    measure = text_measurer(font_path, fs) if vsub else None
    wrapped, sizes, src, vw, vl = [], [], [], 0, 1    # src[i]: câu gốc (chỉ số trong cues) của dòng phụ đề i
    if vsub:
        max_w = w * 0.92
        k = ass_scale(font_path)                         # libass vẽ chữ hẹp hơn số Pillow đo: không quy đổi thì
        mk = lambda s: measure(s) * k                    # xuống hàng sớm dù trên hình còn thừa chỗ
        for n, (a, b, t) in enumerate(cues):
            if cover:
                # sub thay dòng chữ Trung (1 dòng): bỏ xuống dòng có sẵn trong file; câu chỉ hơi dài thì thu nhỏ nhẹ
                # cho vừa 1 dòng, dài hơn thì tách thành nhiều câu 1 dòng hiện nối tiếp nhau trong đúng mốc a..b
                t = join_lines(t)
                parts = split_long(t, mk, max_w / FIT_SHRINK)      # mỗi phần thu nhỏ nhẹ là vừa 1 dòng
                items = [(ta, tb, [p], max(10, min(fs, int(fs * max_w / mk(p)))))
                         for (ta, tb), p in zip(split_times(a, b, parts), parts)]
            else:
                items = [(a, b, wrap_text(t, mk, max_w), fs)]
            for ta, tb, lines, fi in items:
                wrapped.append((ta, tb, lines))
                sizes.append(fi)
                src.append(n)
                vw = max(vw, max(measure(l) for l in lines) * fi / fs)
                vl = max(vl, len(lines))
    # lời chữ Trung (sub Trung đã có) + cỡ thật 1 dòng: nền / dải mờ rộng ít nhất bằng câu chữ Trung đang hiện,
    # để câu Việt ngắn hơn câu Trung không làm ló chữ Trung hai bên
    zh = (vsub or {}).get("zh") or []
    line_px = h * cover["line"] / 100 if cover and cover.get("line") else 0
    off = abs(float(cover.get("cx") or 50) - 50) / 100 * w if cover else 0    # chữ Trung lệch khỏi giữa (px)

    zb = (vsub or {}).get("zh_boxes") or []                       # ô chữ Trung đo được của từng câu (cùng thứ tự cues)

    def zh_rect(i):
        """Ô chữ Trung thật của dòng phụ đề i (px: x0, x1, y0, y1) hoặc None. Câu đã tách dùng ô của câu gốc."""
        n = src[i] if i < len(src) else i
        r = zb[n] if n < len(zb) else None
        return (r[0] * w, r[1] * w, r[2] * h, r[3] * h) if r else None

    def zh_width(a, b):
        """Bề ngang nền tối thiểu (đặt giữa khung) để phủ câu chữ Trung đang hiện, kể cả khi dòng chữ Trung lệch."""
        found = [zh_line_width(t, line_px) for za, zb, t in zh if za < b and zb > a] if line_px else []
        return min(w, max(found) + 2 * off + fs * 0.6) if found else 0

    band = None
    cy = h * 0.92
    if cover:
        cw = min(w, w * cover.get("width", 100) / 100)
        y0, ch = h * cover["top"] / 100, h * cover["height"] / 100
        bw, bh = cw, ch
        if vsub:
            bw = max(bw, vw + fs * 1.2)
            bh = max(bh, vl * fs * 1.25 + fs * 0.5)
        bw, bh = min(w, bw), min(h, bh)
        cy = y0 + ch / 2
        bx = (w - bw) / 2
        by = min(max(0, cy - bh / 2), h - bh)
        band = tuple(int(round(v / 2)) * 2 for v in (bx, by, bw, bh))
        cy = band[1] + band[3] / 2
    boxes = []
    if cover and vsub and cover.get("fit") and wrapped:
        # Khung che bám theo từng câu phụ đề: rộng/cao vừa chữ Việt của câu đó, chỉ hiện đúng lúc câu hiện.
        # Chiều cao tối thiểu = chiều cao dòng chữ Trung (để che hết chữ Trung theo chiều dọc).
        cy_c = h * cover["mid"] / 100 if cover.get("mid") else h * cover["top"] / 100 + h * cover["height"] / 100 / 2
        min_h = h * cover["line"] / 100 if cover.get("line") else h * cover["height"] / 100
        min_w = w * cover.get("min_width", 0) / 100
        # Khung che hiện SỚM và tắt TRỄ hơn câu phụ đề `pad` giây mỗi đầu, để không lộ chữ Trung cũ
        # khi mốc phụ đề Việt lệch/ngắn hơn mốc chữ Trung (hai khung liền nhau tự nối vào nhau)
        pad = max(0.0, float(cover.get("pad", 0.5)))
        # Chữ Việt dùng CHÍNH mốc đã kéo dài này, nên khung che và chữ xuất hiện / biến mất cùng một lúc
        times = padded_times([(a, b) for a, b, _ in wrapped], pad)
        wrapped = [(ta, tb, lines) for (ta, tb), (_, _, lines) in zip(times, wrapped)]
        for i, (a, b, lines) in enumerate(wrapped):
            tw = max(measure(l) for l in lines) * sizes[i] / fs
            r = zh_rect(i)
            if r:                     # đo được ô chữ Trung thật: dải che vừa khít ô đó (không theo câu Việt)
                x0, x1, y0, y1 = r
                fw = min(w, (x1 - x0) + (y1 - y0) * 0.3)
                fh = min(h, (y1 - y0) * BLUR_LINE)
                fx = min(max(0, (x0 + x1) / 2 - fw / 2), w - fw)
                fy = min(max(0, (y0 + y1) / 2 - fh / 2), h - fh)
                boxes.append((a, b) + tuple(int(round(v / 2)) * 2 for v in (fx, fy, fw, fh)))
                continue
            # chưa đo được: theo câu chữ Trung ước (sub Trung) hoặc dòng chữ Trung dài nhất; chỉ khi không biết gì về
            # chữ Trung mới theo câu Việt
            known = zh_width(a, b) or (min_w if line_px else 0)
            fw = min(w, known if known else max(tw + fs * 1.2, min_w))
            # biết cỡ thật 1 dòng chữ Trung: khung chỉ cần che dòng đó (vừa hoặc nhỉnh hơn chút), KHÔNG theo cỡ chữ
            # Việt (chữ Việt có viền đen, đọc rõ dù nằm ngoài dải mờ)
            fh = min(h, line_px * BLUR_LINE if line_px else max(len(lines) * fs * 1.25 + fs * 0.5, min_h))
            fx = (w - fw) / 2
            fy = min(max(0, cy_c - fh / 2), h - fh)
            boxes.append((a, b) + tuple(int(round(v / 2)) * 2 for v in (fx, fy, fw, fh)))
        x0, y0 = min(bx for _, _, bx, _, _, _ in boxes), min(by for _, _, _, by, _, _ in boxes)
        x1 = max(bx + bw for _, _, bx, _, bw, _ in boxes)
        y1 = max(by + bh for _, _, _, by, _, bh in boxes)
        band = tuple(int(round(v / 2)) * 2 for v in (x0, y0, x1 - x0, y1 - y0))  # vùng làm mờ (hợp của mọi khung)
        cy = cy_c
    # tâm chữ Việt từng câu: giữa dòng chữ Trung, nhưng khối chữ (kể cả nền) KHÔNG được lọt ra ngoài khung hình -
    # chữ Trung sát đáy mà câu Việt 2 dòng thì đẩy khối chữ lên
    edge = h * EDGE
    ys = []
    for (a, b, lines), fi in zip(wrapped, sizes):
        half = min(h / 2 - edge, (len(lines) * fi + fi * PLATE_PAD) / 2)
        ys.append(min(max(cy, half + edge), h - half - edge))
    plates = []
    opacity = min(1.0, max(0.0, float(vsub.get("bg") or 0))) if vsub else 0.0
    if opacity and wrapped:
        k = ass_scale(font_path)
        # nền cao ít nhất bằng dòng chữ Trung: cỡ thật 1 dòng nếu đã dò (`line`); không thì vùng đặt tay, KHÔNG tính
        # phần nới thêm lúc dò (nới vậy nền dư nhiều trên/dưới chữ Việt)
        min_h = (h * cover["line"] / 100 if cover.get("line") else
                 max(0.0, h * (cover["height"] / 100 - 2 * REGION_PAD))) if cover else 0
        for i, (a, b, lines) in enumerate(wrapped):             # wrapped đã mang mốc thời gian cuối cùng
            fi = sizes[i]
            pw = min(w, max(max(measure(l) for l in lines) * fi / fs / 1.04 * k + fi * 0.9, zh_width(a, b)))
            ph = len(lines) * fi + fi * PLATE_PAD
            py = ys[i] - ph / 2
            # vẫn phủ hết dòng chữ Trung (cao min_h quanh tâm cy) kể cả khi khối chữ Việt đã bị đẩy lên
            top, bottom = min(py, cy - min_h / 2), max(py + ph, cy + min_h / 2)
            r = zh_rect(i)
            if r:                     # nền (đặt giữa khung) phủ hết ô chữ Trung thật của câu này
                x0, x1, y0, y1 = r
                pad = (y1 - y0) * 0.1
                pw = min(w, max(pw, 2 * max(w / 2 - x0, x1 - w / 2) + 2 * pad))
                top, bottom = min(top, y0 - pad), max(bottom, y1 + pad)
            py, ph = max(0, top), min(h, bottom) - max(0, top)
            px = (w - pw) / 2
            plates.append((a, b) + tuple(int(round(v / 2)) * 2 for v in (px, py, pw, ph)))
    return dict(fs=fs, band=band, cx=w / 2, cy=cy, wrapped=wrapped, vw=vw, lines=vl, boxes=boxes, ys=ys, sizes=sizes,
                cover_style=(cover or {}).get("style"), plates=plates, plate_opacity=opacity,
                text_color=(vsub or {}).get("color"), outline=(vsub or {}).get("outline"),
                feather=max(2, round(line_px * FEATHER_LINE)) if line_px and boxes else None)

def ass_rect(a, b, x, y, w, h, color="&H000000&", alpha="&H00&", layer=0):
    """Một câu ASS vẽ hình chữ nhật (x, y, w, h) trong khoảng thời gian a..b."""
    return (f"Dialogue: {layer},{ass_time(a)},{ass_time(b)},Vi,,0,0,0,,"
            f"{{\\an7\\pos(0,0)\\p1\\bord0\\shad0\\1c{color}\\1a{alpha}}}"
            f"m {x} {y} l {x + w} {y} {x + w} {y + h} {x} {y + h}{{\\p0}}")

def ass_round_rect(a, b, x, y, w, h, r, opacity, layer=0):
    """Một câu ASS vẽ hình chữ nhật ĐEN bo góc (bán kính r), độ đậm 0..1, trong khoảng thời gian a..b."""
    r = max(0, min(r, w // 2, h // 2))
    c = int(round(r * 0.45))                              # tay đòn đường cong Bézier cho góc gần tròn
    x1, y1 = x + w, y + h
    path = (f"m {x + r} {y} l {x1 - r} {y} b {x1 - c} {y} {x1} {y + c} {x1} {y + r} "
            f"l {x1} {y1 - r} b {x1} {y1 - c} {x1 - c} {y1} {x1 - r} {y1} "
            f"l {x + r} {y1} b {x + c} {y1} {x} {y1 - c} {x} {y1 - r} "
            f"l {x} {y + r} b {x} {y + c} {x + c} {y} {x + r} {y}")
    return (f"Dialogue: {layer},{ass_time(a)},{ass_time(b)},Vi,,0,0,0,,"
            f"{{\\an7\\pos(0,0)\\p1\\bord0\\shad0\\1c&H000000&\\1a&H{int(round((1 - opacity) * 255)):02X}&}}{path}{{\\p0}}")

def shift_layout(lay, t):
    """Dịch mốc thời gian lùi t giây (dùng cho xem thử 1 khung hình)."""
    return dict(lay, wrapped=[(a - t, b - t, ln) for a, b, ln in lay["wrapped"]],
                boxes=[(a - t, b - t) + tuple(r) for a, b, *r in lay.get("boxes", [])],
                plates=[(a - t, b - t) + tuple(r) for a, b, *r in lay.get("plates", [])])

def make_ass(w, h, lay, family, bold=True):
    fs = lay["fs"]
    head = ("[Script Info]\nScriptType: v4.00+\nPlayResX: %d\nPlayResY: %d\nWrapStyle: 2\nScaledBorderAndShadow: yes\n\n"
            "[V4+ Styles]\nFormat: Name,Fontname,Fontsize,PrimaryColour,SecondaryColour,OutlineColour,BackColour,Bold,"
            "Italic,Underline,StrikeOut,ScaleX,ScaleY,Spacing,Angle,BorderStyle,Outline,Shadow,Alignment,MarginL,MarginR,"
            "MarginV,Encoding\nStyle: Vi,%s,%d,%s,&H00FFFFFF,&H00000000,&H64000000,%d,0,0,0,100,100,0,0,1,%d,1,5,0,0,0,1"
            "\n\n[Events]\nFormat: Layer,Start,End,Style,Name,MarginL,MarginR,MarginV,Effect,Text\n"
            % (w, h, family, fs, lay.get("text_color") or "&H00FFFFFF", 1 if bold else 0,
               max(2, round(fs * lay["outline"])) if lay.get("outline") else max(2, fs // 14)))
    rows = []
    if lay.get("boxes") and lay.get("cover_style") == "box":
        # Hộp đen bám câu: vẽ ngay trong file phụ đề, dưới lớp chữ (Layer 0 < Layer 1)
        rows += [ass_rect(a, b, x, y, bw, bh, "&H000000&", "&H14&", 0) for a, b, x, y, bw, bh in lay["boxes"]]
    rows += [ass_round_rect(a, b, x, y, pw, ph, int(fs * 0.32), lay["plate_opacity"])
             for a, b, x, y, pw, ph in lay.get("plates", [])]
    ys, sizes = lay.get("ys") or [], lay.get("sizes") or []
    for i, (a, b, lines) in enumerate(lay["wrapped"]):
        txt = "\\N".join(l.replace("{", "(").replace("}", ")") for l in lines)
        y = ys[i] if i < len(ys) else lay["cy"]
        fi = sizes[i] if i < len(sizes) else fs
        tag = ""
        if fi != fs:                  # câu này thu nhỏ cho vừa 1 dòng: viền theo cỡ mới
            tag = "\\fs%d\\bord%d" % (fi, max(2, round(fi * lay["outline"])) if lay.get("outline") else max(2, fi // 14))
        rows.append(f"Dialogue: 1,{ass_time(a)},{ass_time(b)},Vi,,0,0,0,,{{\\an5\\pos({lay['cx']:.0f},{y:.0f}){tag}}}{txt}")
    return head + "\n".join(rows) + "\n"

def feather_sigma(h):
    """Độ mềm của mép vùng làm mờ (sigma Gauss, tính theo chiều cao khung hình)."""
    return max(3, int(round(h * 0.012)))

def make_mask_ass(w, h, lay, family):
    """File ASS vẽ các khung màu trắng (nền đen) - dùng làm mặt nạ để chỉ làm mờ trong khung của từng câu."""
    base = make_ass(w, h, dict(lay, wrapped=[], boxes=[], plates=[], cover_style=None), family)
    # nới khung để sau khi làm mềm mép, chữ cũ bên trong vẫn được che hẳn (đã biết dòng chữ Trung: nới ít, dải không cao thêm)
    # nới 2 lần độ mềm: tại mép ô chữ Trung dải đã phủ ~98% (nới 1 lần chỉ ~84%, đỉnh nét chữ Trung ló thành chấm)
    m = 2 * (lay["feather"] if lay.get("feather") else feather_sigma(h))
    return base + chr(10).join(ass_rect(a, b, x - m, y - m, bw + 2 * m, bh + 2 * m, "&HFFFFFF&", "&H00&", 0)
                              for a, b, x, y, bw, bh in lay["boxes"]) + chr(10)

# kiểu "chìm" (từ khoá wm-chim): chữ đứng yên giữa phía dưới, mờ, màu chuyển từ xanh sang vàng
STATIC_Y = 0.91                                   # tâm chữ nằm ở 91% chiều cao
STATIC_COLORS = ((92, 176, 214), (214, 190, 112))  # trái -> phải
STATIC_ALPHA = 0.7

def make_text_mark(text, fontsize, path, font_path, max_width):
    """Vẽ chữ chuyển màu, bán trong suốt, có bóng nhẹ ra PNG nền trong (ffmpeg không tự tô chuyển màu được)."""
    from PIL import Image, ImageDraw, ImageFilter, ImageFont
    def load(size):
        return ImageFont.truetype(str(font_path), size) if font_path and Path(font_path).exists() else ImageFont.load_default(size)
    font = load(fontsize)
    width = font.getbbox(text)[2] - font.getbbox(text)[0]
    if width > max_width:                          # chữ dài quá thì thu nhỏ cho vừa khung
        fontsize = max(10, int(fontsize * max_width / width))
        font = load(fontsize)
    left, top, right, bottom = font.getbbox(text)
    pad = max(4, fontsize // 6)
    size = (right - left + 2 * pad, bottom - top + 2 * pad)
    mask = Image.new("L", size, 0)
    ImageDraw.Draw(mask).text((pad - left, pad - top), text, font=font, fill=255)
    grad = Image.new("RGB", (size[0], 1))
    (r1, g1, b1), (r2, g2, b2) = STATIC_COLORS
    for x in range(size[0]):
        k = x / max(1, size[0] - 1)
        grad.putpixel((x, 0), (round(r1 + (r2 - r1) * k), round(g1 + (g2 - g1) * k), round(b1 + (b2 - b1) * k)))
    shadow = Image.new("RGBA", size, (0, 0, 0, 0))
    shadow.paste((0, 0, 0, 150), (max(1, fontsize // 20), max(1, fontsize // 20)), mask)
    shadow = shadow.filter(ImageFilter.GaussianBlur(max(1, fontsize // 22)))
    letters = grad.resize(size).convert("RGBA")
    letters.putalpha(mask.point(lambda v: int(v * STATIC_ALPHA)))
    shadow.alpha_composite(letters)
    shadow.save(path)
    return size

def build_filter(chosen, w, h, fps, wm, cover=None, lay=None, audio=True, tops=None, bg=None, intro=None):
    """wm: dict(mode='text'|'logo'|'none', text, font, fontsize, opacity, speed, margin, logo_h)
    intro: dict(start, end, fade_in, fade_out) — ảnh thay thẻ chữ mở đầu, là input cuối cùng, đã đúng cỡ w x h."""
    parts = []
    n = len(chosen)
    for i, (_, dur, has_a) in enumerate(chosen):
        parts.append(
            f"[{i}:v]scale={w}:{h}:force_original_aspect_ratio=decrease,"
            f"pad={w}:{h}:(ow-iw)/2:(oh-ih)/2:black,setsar=1,fps={fps},format=yuv420p[v{i}]")
        if not audio:
            continue
        if has_a:
            parts.append(f"[{i}:a]aresample=44100,aformat=channel_layouts=stereo[a{i}]")
        else:
            parts.append(f"anullsrc=r=44100:cl=stereo,atrim=duration={dur:.3f},asetpts=PTS-STARTPTS[a{i}]")
    if audio:
        labels = "".join(f"[v{i}][a{i}]" for i in range(n))
        parts.append(f"{labels}concat=n={n}:v=1:a=1[vc][a]")
    else:
        parts.append("".join(f"[v{i}]" for i in range(n)) + f"concat=n={n}:v=1:a=0[vc]")

    cur = "vc"
    if tops:
        from .titles import title_filters
        parts.append(title_filters(tops, cur, "vtit"))
        cur = "vtit"
    band = lay["band"] if lay else None
    if cover and band and cover["style"] == "box":
        if not lay.get("boxes"):  # hộp đen bám câu đã vẽ sẵn trong sub_vi.ass
            bx, by, bw, bh = band
            parts.append(f"[{cur}]drawbox=x={bx}:y={by}:w={bw}:h={bh}:color=black@0.92:t=fill[vcov]")
            cur = "vcov"
    elif cover and band and cover["style"] != "none":          # "none": không làm mờ, chỉ có nền sau chữ (nếu bật)
        # Làm mờ MÉP MỀM: làm mờ một lần vùng chứa mọi khung, rồi dùng mặt nạ (trắng = trong khung, mép đã làm mềm)
        # làm kênh alpha để lớp mờ tan dần vào hình gốc. Không làm tối nền.
        # (Không dùng maskedmerge: mặt nạ gray bị trộn sai ở các lớp màu.)
        bx, by, bw, bh = band
        sig = lay.get("feather") or feather_sigma(h)
        m = 2 * sig                                   # = lề mặt nạ (make_mask_ass)
        # vùng xử lý rộng hơn khung 2*m mỗi phía (m để nới khung, m cho đuôi mép mềm); theo chiều dọc lấy thêm cảnh
        # trên/dưới (BLUR_CONTEXT lần chiều cao dải) để làm mờ trộn màu chữ Trung với màu cảnh: dải mờ mang màu của
        # hình như sub TikTok, không thành vệt màu chữ Trung (chữ vàng -> vệt vàng olive)
        ctx = max(2 * m, int(bh * BLUR_CONTEXT))
        rx, ry = max(0, bx - 2 * m) // 2 * 2, max(0, by - ctx) // 2 * 2
        rw = (min(w, bx + bw + 2 * m) - rx) // 2 * 2
        rh = (min(h, by + bh + ctx) - ry) // 2 * 2
        rad = max(1, min(int(bh * BLUR_RADIUS), rh // 2 - 1, rw // 2 - 1))
        crad = max(1, min(rad // 2, rh // 4 - 1, rw // 4 - 1))   # lớp màu chỉ nửa kích thước: cùng tầm như lớp sáng
        # trước khi làm mờ: tô lại dải bằng màu nội suy từ cảnh quanh dải (delogo), chữ Trung mất hẳn, dải mang màu
        # của hình; delogo cần ô nằm trong vùng, cách mép ít nhất 1 px
        # nới ô ra ngoài dải (cả phần mép mềm): mép ô lấy màu ở cảnh sạch, nét chữ Trung chạm mép không thành chấm
        e = m + max(2, int(bh * 0.25))
        dx, dy = max(1, bx - e - rx), max(1, by - e - ry)
        dw, dh = min(bx + bw + e - rx, rw - 1) - dx, min(by + bh + e - ry, rh - 1) - dy
        refill = f"delogo=x={dx}:y={dy}:w={dw}:h={dh}," if dw > 2 and dh > 2 else ""
        dur = sum(d for _, d, _ in chosen) + 3
        if lay.get("boxes"):  # bám theo từng câu phụ đề
            shape = "ass=cover_mask.ass:fontsdir=fonts"
        else:  # khung cố định
            mx, my = max(0, bx - m), max(0, by - m)
            shape = (f"drawbox=x={mx}:y={my}:w={min(w, bx + bw + m) - mx}:h={min(h, by + bh + m) - my}:"
                     f"color=white:t=fill")
        parts.append(f"[{cur}]split=2[cf1][cf2];[cf2]crop={rw}:{rh}:{rx}:{ry},{refill}"
                     f"boxblur=luma_radius={rad}:luma_power=3:chroma_radius={crad}:chroma_power=3[cvb];"
                     f"color=c=black:s={w}x{h}:r={fps}:d={dur:.3f},{shape},"
                     f"crop={rw}:{rh}:{rx}:{ry},format=gray,"
                     f"lut=c0='clip((val-24)*255/200,0,255)',gblur=sigma={sig}[cmask];"
                     f"[cvb][cmask]alphamerge[cva];[cf1][cva]overlay={rx}:{ry}:format=auto:shortest=1[vcov]")
        cur = "vcov"
    if lay and lay["wrapped"]:
        parts.append(f"[{cur}]ass=sub_vi.ass:fontsdir=fonts[vsub]")
        cur = "vsub"
    if intro:                      # ảnh đè kín khung trong lúc thẻ chữ hiện (che luôn sub); watermark vẫn nằm trên
        k = n + (1 if wm.get("mode", "text") in ("logo", "static") else 0) + (1 if bg else 0)
        a, b, fade = intro["start"], intro["end"], ""
        if intro.get("fade_in", 0) >= 0.05:
            fade += f",fade=t=in:st={a:.3f}:d={intro['fade_in']:.3f}"
        if intro.get("fade_out", 0) >= 0.05:
            fade += f",fade=t=out:st={b - intro['fade_out']:.3f}:d={intro['fade_out']:.3f}"
        parts.append(f"[{k}:v]setsar=1,format=yuv420p{fade}[card]")
        # lùi 8ms: mốc đã làm tròn 2 số lẻ, không để lọt thêm một khung của cảnh sau
        parts.append(f"[{cur}][card]overlay=0:0:eof_action=pass:enable='gte(t,{a - 0.008:.3f})*lt(t,{b - 0.008:.3f})'[vcard]")
        cur = "vcard"

    m, sp, op = wm.get("margin", 30), wm.get("speed", 0.15), wm.get("opacity", 0.35)
    mode = wm.get("mode", "text")
    if bg:
        # Video nền NẰM PHÍA SAU: nền phủ kín khung và làm tối theo độ đậm, video chính thu nhỏ đặt giữa.
        op_bg, scale = bg["opacity"], bg["scale"]
        crop = f"crop={bg['crop'][0]}:{bg['crop'][1]}," if bg.get("crop") else ""  # bỏ viền đen đã đệm
        cw, ch = bg.get("crop") or (w, h)
        fw, fh = int(cw * scale) // 2 * 2, int(ch * scale) // 2 * 2
        idx = n + (1 if mode in ("logo", "static") else 0)
        parts.append(f"[{idx}:v]scale={w}:{h}:force_original_aspect_ratio=increase,crop={w}:{h},setsar=1,fps={fps},"
                     f"format=gbrp,colorchannelmixer=rr={op_bg}:gg={op_bg}:bb={op_bg},format=yuv420p[bgv]")
        parts.append(f"[{cur}]{crop}scale={fw}:{fh},setsar=1[fgv]")
        parts.append("[bgv][fgv]overlay=(W-w)/2:(H-h)/2:shortest=1[vbg]")
        cur = "vbg"
    if mode == "text":
        clean = re.sub(r"[':\\%]", "", wm["text"])
        font_opt = f"fontfile='{wm['font']}':" if wm.get("font") else ""
        x = f"{m}+(w-text_w-{2 * m})*(0.5+0.5*sin(t*{sp}))"
        y = f"{m}+(h-text_h-{2 * m})*(0.5+0.5*sin(t*{sp * 0.69:.4f}+1.3))"
        parts.append(
            f"[{cur}]drawtext={font_opt}text='{clean}':fontsize={wm['fontsize']}:"
            f"fontcolor=white@{op}:borderw=2:bordercolor=black@{op * 0.6:.2f}:"
            f"shadowcolor=black@0.4:shadowx=2:shadowy=2:x='{x}':y='{y}'[vout]")
    elif mode == "logo":
        # logo là input thứ n (sau các clip)
        parts.append(f"[{n}:v]scale=-1:{wm['logo_h']},format=rgba,colorchannelmixer=aa={op}[lg]")
        x = f"{m}+(W-w-{2 * m})*(0.5+0.5*sin(t*{sp}))"
        y = f"{m}+(H-h-{2 * m})*(0.5+0.5*sin(t*{sp * 0.69:.4f}+1.3))"
        parts.append(f"[{cur}][lg]overlay=x='{x}':y='{y}':shortest=1:format=auto[vout]")
    elif mode == "static":
        # chữ chìm đứng yên (ảnh PNG đã vẽ sẵn, là input thứ n như logo)
        parts.append(f"[{cur}][{n}:v]overlay=x=(W-w)/2:y=H*{STATIC_Y}-h/2:shortest=1:format=auto[vout]")
    else:
        parts.append(f"[{cur}]null[vout]")
    return ";".join(parts)

def run_compile(cfg, log, prog, stop, dry=False):
    need("ffmpeg")
    need("ffprobe")
    m = re.fullmatch(r"(\d+)x(\d+)", cfg["size"])
    if not m:
        raise RuntimeError("Kích thước phải có dạng 1920x1080")
    w, h = int(m.group(1)), int(m.group(2))

    log("Đang đọc thông tin các video...")
    files, skipped = list_clips(cfg["folder"], cfg["order"], cfg.get("seed"))
    for s in skipped:
        log(f"Bỏ qua file lỗi/không đọc được: {s}")
    if not files:
        raise RuntimeError("Không có video .mp4 nào dùng được trong thư mục này.")
    chosen, total = pick_clips(files, cfg["target"], cfg["tol"])
    one = Path(cfg["folder"]).expanduser().is_file()
    log(f"Xử lý 1 video, dài {total / 60:.1f} phút:" if one else
        f"Sẽ ghép {len(chosen)} video, tổng {total / 60:.1f} phút (mục tiêu {cfg['target'] / 60:.1f} phút):")
    for i, (f, d, a) in enumerate(chosen, 1):
        log(f"  {i:>3}. {d:6.1f}s {'' if a else '[không có tiếng] '}{f.name}")
    if total < cfg["target"] * 0.7 and not Path(cfg["folder"]).expanduser().is_file():
        log(f"Lưu ý: tổng chỉ {total / 60:.1f} phút, ít hơn mục tiêu. Cần thêm video hoặc giảm thời lượng mục tiêu.")
    if len(chosen) > 80:
        raise RuntimeError("Quá nhiều video trong một lần ghép (>80). Giảm thời lượng mục tiêu.")
    cover = cfg.get("cover")
    vs = cfg.get("vsub")
    cues = []
    if vs:
        log("Đang tìm phụ đề tiếng Việt...")
        cues, found = merge_srts(chosen, vs["folder"], log)
        if not cues:
            raise RuntimeError("Không tìm thấy file phụ đề tiếng Việt nào khớp với các video "
                               "(đặt tên 'tên_video.vi.srt' trong thư mục phụ đề).")
        log(f"Có phụ đề tiếng Việt cho {found}/{len(chosen)} video.")
    if dry:
        return None

    wm = dict(cfg["wm"])
    tmp = Path(tempfile.mkdtemp(prefix="douyin_tool_"))
    try:
        if wm["mode"] == "text":
            font = wm.get("font") or default_font()
            if font and Path(font).exists():
                lf = tmp / ("wmfont" + Path(font).suffix)  # tên đơn giản, tránh lỗi "C:" trong drawtext
                shutil.copyfile(font, lf)
                wm["font"] = lf.name
            else:
                wm["font"] = None
                log("Không tìm thấy font, ffmpeg sẽ dùng font mặc định (có thể lỗi).")
        elif wm["mode"] == "logo":
            if not wm.get("logo") or not Path(wm["logo"]).exists():
                raise RuntimeError("Chưa chọn file logo PNG.")
        elif wm["mode"] == "static":
            mark = tmp / "wm_static.png"
            make_text_mark(wm["text"], wm["fontsize"], mark, wm.get("font") or default_font(), int(w * 0.9))
            wm["logo"] = str(mark)

        sf = sub_font(vs)
        if vs and cover and cover.get("fit") and one and cues:    # 1 video, khung bám câu: đo ô chữ Trung từng câu
            log(f"Đo chữ Trung của từng câu ({len(cues)} câu) để làm mờ / nền che vừa khít...")
            try:
                vs = dict(vs, zh_boxes=measure_zh_boxes(chosen[0][0], cues, cover, log, stop))
            except Stopped:
                raise
            except Exception as e:                            # thiếu thư viện đọc chữ...: vẫn xuất theo vị trí ước
                log(f"Không đo được chữ Trung từng câu ({type(e).__name__}): che theo vị trí ước.")
        lay = plan_layout(w, h, cover, vs, cues, sf)
        if vs:
            (tmp / "sub_vi.ass").write_text(make_ass(w, h, lay, font_family(sf), font_is_bold(sf)), encoding="utf-8")
            if lay["boxes"]:
                (tmp / "cover_mask.ass").write_text(make_mask_ass(w, h, lay, font_family(sf)), encoding="utf-8")
            (tmp / "fonts").mkdir(exist_ok=True)
            if sf and Path(sf).exists():
                shutil.copyfile(sf, tmp / "fonts" / ("subfont" + Path(sf).suffix))
        if cover and cover["style"] == "none":
            log("Không làm mờ chữ Trung" + ("." if lay["plates"] else " và không có nền: chữ Trung (nếu có) sẽ lộ sau sub Việt."))
        elif cover and lay["band"]:
            bx, by, bw, bh = lay["band"]
            if lay["boxes"]:
                log(f"Khung che bám theo từng câu phụ đề ({len(lay['boxes'])} câu, che sớm/trễ thêm {cover.get('pad', 0.5):g}s): rộng nhất {bw}px "
                    f"({bw * 100 // w}% khung hình), cao nhất {bh}px, kiểu {'hộp đen' if cover['style'] == 'box' else 'làm mờ'}")
            else:
                log(f"Khung che chữ cũ: rộng {bw}px ({bw * 100 // w}% khung hình), cao {bh}px"
                + (f"; dòng phụ đề Việt dài nhất {int(lay['vw'])}px, tối đa {lay['lines']} dòng" if vs else ""))
        if lay["plates"]:
            log(f"Nền đen bo góc sau chữ Việt: đậm {lay['plate_opacity']:.0%}.")
        tops = []
        tt = cfg.get("titles")
        if tt:
            tops = build_title_ops(chosen, w, h, tt["folder"], tt["lang"], sf, tmp, log)
            log(f"Chữ tiêu đề: sẽ che và viết lại {len(tops)} chữ.")
            if tops and sf and Path(sf).exists():
                shutil.copyfile(sf, tmp / "titlefont.ttf")
        bg = cfg.get("bg")
        if bg:
            if not Path(bg["video"]).is_file():
                raise RuntimeError("Không tìm thấy video nền.")
            bg = dict(video=bg["video"], opacity=min(1.0, max(0.05, float(bg.get("opacity", 0.35)))),
                      scale=min(1.0, max(0.3, float(bg.get("scale", 0.85)))))
            if len(chosen) == 1:  # 1 video: chỉ lấy phần hình thật, để nền lộ ra cả hai bên khi khác tỉ lệ
                vw, vh = video_size(chosen[0][0])
                k = min(w / vw, h / vh)
                bg["crop"] = (min(w, int(vw * k) // 2 * 2), min(h, int(vh * k) // 2 * 2))
            log(f"Video nền phía sau: độ đậm {bg['opacity']:.0%}, video chính thu còn {bg['scale']:.0%}.")
        card = cfg.get("intro")
        if card:
            from .introcard import prepare_image
            prepare_image(card["image"], w, h, tmp / "intro.png", clean=card.get("clean", False), log=log)
        fc = build_filter(chosen, w, h, cfg["fps"], wm, cover, lay, tops=tops, bg=bg, intro=card)
        total_dur = cfg["target"] if cfg["exact"] else total
        out = Path(cfg["out"]).expanduser().resolve()
        out.parent.mkdir(parents=True, exist_ok=True)
        require_closed(out, log)                                 # file cũ đang mở: đóng trình xem video trước đã
        part = out.with_name(out.stem + ".part" + out.suffix)    # ghi ra file tạm, xong mới thay file cũ

        cmd = ["ffmpeg", "-y", "-hide_banner", "-loglevel", "warning", "-nostats", "-progress", "pipe:1"]
        for f, _, _ in chosen:
            cmd += ["-i", str(f.resolve())]
        if wm["mode"] in ("logo", "static"):
            cmd += ["-loop", "1", "-t", f"{total + 5:.1f}", "-i", str(Path(wm["logo"]).resolve())]
        if bg:  # lặp video nền cho đủ độ dài; chỉ lấy hình, không lấy tiếng
            cmd += ["-stream_loop", "-1", "-i", str(Path(bg["video"]).resolve())]
        if card:  # ảnh chỉ cần phát tới hết đoạn thẻ chữ
            cmd += ["-loop", "1", "-framerate", str(cfg["fps"]), "-t", f"{card['end'] + 1:.2f}", "-i", str((tmp / "intro.png").resolve())]
        head = cmd + ["-filter_complex", fc, "-map", "[vout]", "-map", "[a]"]
        tail = ["-c:a", "aac", "-b:a", "160k", "-movflags", "+faststart", "-shortest"]
        if cfg["exact"]:
            tail += ["-t", str(cfg["target"])]
        tail += [str(part)]

        def render(encoder):
            prog(0, 1000)
            proc = subprocess.Popen(head + encoder_args(encoder, cfg["crf"]) + tail, cwd=str(tmp), stdout=subprocess.PIPE,
                                    stderr=subprocess.STDOUT, text=True, encoding="utf-8", errors="replace",
                                    creationflags=NO_WINDOW)
            errors = []
            for line in proc.stdout:
                line = line.strip()
                if stop.is_set():
                    proc.terminate()
                    proc.wait()
                    part.unlink(missing_ok=True)
                    raise Stopped()
                if line.startswith("out_time_ms="):
                    try:
                        done = int(line.split("=")[1]) / 1e6
                        prog(min(1000, int(1000 * done / max(1, total_dur))), 1000)
                    except ValueError:
                        pass
                elif "=" not in line and line:
                    errors.append(line)
            return proc.wait(), errors

        encoder = pick_encoder(w, h, cfg.get("encoder"))
        log(f"Đang render, mã hoá bằng {ENCODER_NAMES.get(encoder, encoder)}... (có thể mất vài phút, đừng đóng cửa sổ)")
        rc, errors = render(encoder)
        if rc != 0 and encoder != "libx264":
            log(f"Mã hoá bằng {ENCODER_NAMES.get(encoder, encoder)} bị lỗi, làm lại bằng CPU...")
            _encoder_works[encoder] = False                  # các video sau khỏi thử lại
            part.unlink(missing_ok=True)
            rc, errors = render("libx264")
        if rc != 0:
            part.unlink(missing_ok=True)
            raise RuntimeError("ffmpeg lỗi:\n" + "\n".join(errors[-8:]))
        prog(1000, 1000)
        finish_file(part, out, log, stop)
        if len(chosen) == 1:                                 # xử lý đúng 1 video: giữ ảnh bìa của video gốc
            keep_cover(chosen[0][0], out, log, stop)
        else:                                                # video ghép: ghi lại đã dùng video gốc nào
            listed = write_sources(out, [f for f, _, _ in chosen])
            if listed:
                log(f"Danh sách video gốc đã dùng: {listed.name}")
        log(f"XONG: {out}")
        return out
    finally:
        shutil.rmtree(tmp, ignore_errors=True)

def ensure_rapidocr(log):
    """Cài thư viện nhận dạng chữ (chỉ lần đầu, ~50-100MB)."""
    try:
        import rapidocr_onnxruntime  # noqa: F401
        return True
    except ImportError:
        pass
    from .subtitles import pip_install
    log("Đang cài thư viện nhận dạng chữ (chỉ lần đầu, vài phút)...")
    return pip_install(["rapidocr-onnxruntime"], log)

_OCR_ENGINES = {}

def get_ocr_engine(strip=False):
    """Bộ đọc chữ RapidOCR (CPU) dùng chung của cả tiến trình, tạo một lần cho mỗi kiểu.
    strip=True: cho DẢI sub mỏng (rộng gấp 6-15 lần cao). Mặc định RapidOCR phóng cạnh ngắn lên 736px nên dải mỏng bị
    phóng thành ảnh khổng lồ (~1,2 giây/khung); giới hạn cạnh DÀI 960px thì nhanh gấp ~6,7 lần mà đọc vẫn đúng."""
    if strip not in _OCR_ENGINES:
        from rapidocr_onnxruntime import RapidOCR
        _OCR_ENGINES[strip] = (RapidOCR(det_model_path=None, det_limit_side_len=960, det_limit_type="max")
                               if strip else RapidOCR())
    return _OCR_ENGINES[strip]

def grab_frame(video, t, dest, crop_bottom=None, max_w=None):
    """Lấy 1 khung hình ở giây t ra file ảnh (có thể chỉ lấy phần dưới / thu nhỏ)."""
    vf = []
    if crop_bottom:
        vf.append(f"crop=iw:ih*{crop_bottom}:0:ih*{1 - crop_bottom}")
    if max_w:
        vf.append(f"scale='min({max_w},iw)':-2")
    cmd = ["ffmpeg", "-y", "-loglevel", "error", "-ss", f"{t:.2f}", "-i", str(video), "-frames:v", "1"]
    if vf:
        cmd += ["-vf", ",".join(vf)]
    r = subprocess.run(cmd + [str(dest)], capture_output=True, creationflags=NO_WINDOW)
    return r.returncode == 0 and Path(dest).exists()

MEASURE_AT = (0.3, 0.7)          # đo ô chữ Trung của mỗi câu ở 2 lúc trong câu (phần thời lượng)
MEASURE_MARGIN = 0.03            # dải đọc chữ = vùng chữ Trung đã dò ± chừng này (phần chiều cao khung)


def _video_fps(video):
    r = subprocess.run(["ffprobe", "-v", "error", "-select_streams", "v:0", "-show_entries", "stream=avg_frame_rate",
                        "-of", "csv=p=0", str(video)], capture_output=True, text=True, creationflags=NO_WINDOW)
    try:
        num, den = (r.stdout.strip().split("/") + ["1"])[:2]
        fps = float(num) / float(den or 1)
        return fps if 1 <= fps <= 240 else 30.0
    except (ValueError, ZeroDivisionError):
        return 30.0


def measure_zh_boxes(video, cues, cover, log=None, stop=None, only=None, ocr=None):
    """Đo ô chữ Trung THẬT trên hình của từng câu phụ đề (đọc chữ ở MEASURE_AT trong câu, chỉ trong dải quanh vùng chữ
    Trung đã dò). -> danh sách cùng thứ tự `cues`: (x0, x1, y0, y1) theo tỉ lệ khung hình (hợp các ô chữ Hán), hoặc None
    nếu câu đó không đọc ra chữ Trung. only: tập chỉ số câu cần đo (xem thử chỉ đo 1 câu).
    Lấy mọi khung cần đo trong MỘT lượt ffmpeg (select theo số khung): tua từng khung mất ~0,8 giây/khung."""
    from PIL import Image
    if ocr is None:
        engine = get_ocr_engine(strip=True)
        ocr = lambda p: engine(p)[0]                       # noqa: E731
    y0 = max(0.0, cover["top"] / 100 - MEASURE_MARGIN)
    y1 = min(1.0, (cover["top"] + cover["height"]) / 100 + MEASURE_MARGIN)
    todo = [i for i in range(len(cues)) if only is None or i in only]
    fps = _video_fps(video)
    want = {}                                              # số khung -> [chỉ số câu]
    for i in todo:
        a, b, _ = cues[i]
        for f in MEASURE_AT:
            want.setdefault(max(0, int(round((a + f * (b - a)) * fps))), []).append(i)
    rects = {i: [] for i in todo}
    tmp = Path(tempfile.mkdtemp(prefix="douyin_tool_do_"))
    try:
        frames = sorted(want)
        for start in range(0, len(frames), 400):           # chia lượt để dòng lệnh không quá dài
            part = frames[start:start + 400]
            if stop is not None and stop.is_set():
                raise Stopped()
            for old in tmp.glob("*.png"):
                old.unlink()
            pick = "+".join(f"eq(n,{n})" for n in part)
            cmd = ["ffmpeg", "-y", "-loglevel", "error", "-i", str(video), "-an", "-vf",
                   f"select='{pick}',crop=iw:ih*{y1 - y0:.4f}:0:ih*{y0:.4f},scale='min(1280,iw)':-2",
                   "-fps_mode", "passthrough", "-frames:v", str(len(part)), str(tmp / "%05d.png")]
            subprocess.run(cmd, capture_output=True, creationflags=NO_WINDOW)
            for k, n in enumerate(part, 1):
                img = tmp / f"{k:05d}.png"
                if not img.exists():
                    continue
                if stop is not None and stop.is_set():
                    raise Stopped()
                with Image.open(img) as pic:
                    W, H = pic.size
                    # dải quá mỏng (rộng > 8 lần cao) thì RapidOCR coi cả ảnh là MỘT dòng chữ, không tìm ô chữ: đệm đen
                    # trên dưới cho rộng chỉ ~5 lần cao
                    off = max(0, (W // 5 - H) // 2)
                    if off:
                        canvas = Image.new("RGB", (W, H + 2 * off))
                        canvas.paste(pic.convert("RGB"), (0, off))
                        canvas.save(img)
                found = []
                for pts, text, score in (ocr(str(img)) or []):
                    if CJK_RE.search(text) and float(score) >= 0.5:
                        xs, ys = [q[0] for q in pts], [min(H, max(0, q[1] - off)) for q in pts]
                        found.append((min(xs) / W, max(xs) / W, y0 + min(ys) / H * (y1 - y0), y0 + max(ys) / H * (y1 - y0)))
                for i in want[n]:
                    rects[i] += found
            if log and len(frames) > 40:
                log(f"   đo chữ Trung từng câu: {min(len(frames), start + 400)}/{len(frames)} khung")
    finally:
        shutil.rmtree(tmp, ignore_errors=True)
    out = [None] * len(cues)
    for i in todo:
        r = rects[i]
        if r:
            out[i] = (min(x[0] for x in r), max(x[1] for x in r), min(x[2] for x in r), max(x[3] for x in r))
    if log and len(todo) > 1:
        miss = sum(1 for i in todo if out[i] is None)
        log(f"Đo chữ Trung từng câu: {len(todo) - miss}/{len(todo)} câu đọc ra chữ Trung"
            + (f", {miss} câu dùng vị trí ước" if miss else "") + ".")
    return out


def detect_cn_region(videos, log, stop, n_frames=12, max_videos=3, bottom=0.5, ocr=None, hints=None):
    """Tự dò vị trí dòng phụ đề chữ Trung cứng trong video bằng OCR (RapidOCR, chạy CPU).
    Lấy ~n_frames khung hình mỗi video, chỉ xét nửa dưới, giữ ô chữ có ký tự Hán xuất hiện ở nhiều khung.
    hints: [(bắt đầu, kết thúc, lời)] của video (giọng đọc Whisper nghe được, hoặc sub Trung đã có). Có thì trước hết
    lấy khung ngay lúc có lời và tìm chữ trên hình khớp lời đó: video ngắn, sub chỉ hiện vài lúc vẫn dò ra, chữ cố
    định (logo, watermark) không bị nhận nhầm. Không khớp đủ thì dò rải đều như thường.
    Trả về dict(top, height, width) tính bằng % khung hình (đã chừa lề), hoặc None nếu không thấy."""
    if ocr is None:                                 # mặc định RapidOCR (CPU); có thể truyền bộ đọc khác (PaddleOCR GPU)
        try:
            engine = get_ocr_engine()
        except ImportError:
            raise RuntimeError("Thiếu thư viện nhận dạng chữ. Chạy: py -3.13 -m pip install rapidocr-onnxruntime")
        ocr = lambda p: engine(p)[0]
    need("ffmpeg")
    videos = list(videos)
    if hints and len(videos) == 1:
        found = _region_at_speech(videos[0], hints, log, stop, bottom, ocr)
        if found:
            return found
    if len(videos) > max_videos:
        idx = sorted({round(i * (len(videos) - 1) / (max_videos - 1)) for i in range(max_videos)})
        videos = [videos[i] for i in idx]
    tmp = Path(tempfile.mkdtemp(prefix="douyin_tool_ocr_"))
    boxes, frames = [], 0
    try:
        for vp in videos:
            info = probe(vp)
            if not info:
                continue
            dur = info[0]
            for k in range(n_frames):
                if stop.is_set():
                    raise Stopped()
                found = _scan_frame(vp, dur * (0.08 + 0.84 * k / max(1, n_frames - 1)), tmp, bottom, ocr)
                if found is None:
                    continue
                frames += 1
                boxes += [(frames, *box) for box, _ in found]
            log(f"  Đã quét {vp.name} ({frames} khung hình, thấy {len(boxes)} ô chữ Trung)")
    finally:
        shutil.rmtree(tmp, ignore_errors=True)
    if not boxes or not frames:
        return None
    return _main_row(boxes, frames, max(2, 0.3 * frames))


def _scan_frame(video, t, tmp, bottom, ocr):
    """Ô chữ Trung ở nửa dưới khung hình tại giây t: [((x0, x1, y0, y1) theo tỉ lệ cả khung, chữ)]; None nếu không lấy
    được khung."""
    from PIL import Image
    img = tmp / "f.png"
    if img.exists():
        img.unlink()
    if not grab_frame(video, t, img, crop_bottom=bottom, max_w=1280):
        return None
    with Image.open(img) as picture:
        W, H = picture.size
    out = []
    for pts, text, score in (ocr(str(img)) or []):
        if not CJK_RE.search(text) or float(score) < 0.5:
            continue
        xs = [pt[0] for pt in pts]
        ys = [pt[1] for pt in pts]
        out.append(((min(xs) / W, max(xs) / W, (1 - bottom) + min(ys) / H * bottom, (1 - bottom) + max(ys) / H * bottom),
                    text))
    return out


def says_the_same(shown, heard):
    """Chữ đọc trên hình có phải là lời vừa nghe không (cho phép nghe sai vài chữ đồng âm, hình chỉ chứa một phần câu)."""
    shown = simplified("".join(CJK_RE.findall(shown)))
    heard = simplified("".join(CJK_RE.findall(heard)))
    if len(shown) < 2 or len(heard) < 2:
        return False
    common = sum(m.size for m in difflib.SequenceMatcher(None, shown, heard, autojunk=False).get_matching_blocks())
    return common >= max(2, 0.6 * min(len(shown), len(heard)))


def _region_at_speech(video, hints, log, stop, bottom, ocr, limit=16):
    """Dò dải sub tại những lúc có lời: chỉ tính ô chữ khớp với lời. Cần ít nhất 2 khung khớp, nếu không trả None."""
    lines = [(a, b, t) for a, b, t in hints if len(CJK_RE.findall(t)) >= 3]
    if len(lines) > limit:                                       # lấy rải đều cả video
        lines = [lines[round(i * (len(lines) - 1) / (limit - 1))] for i in range(limit)]
    if len(lines) < 2:
        return None
    tmp = Path(tempfile.mkdtemp(prefix="douyin_tool_ocr_"))
    boxes, frames = [], 0
    try:
        for a, b, heard in lines:
            if stop.is_set():
                raise Stopped()
            found = _scan_frame(video, (a + b) / 2, tmp, bottom, ocr)
            if found is None:
                continue
            frames += 1
            boxes += [(frames, *box) for box, text in found if says_the_same(text, heard)]
    finally:
        shutil.rmtree(tmp, ignore_errors=True)
    region = _main_row(boxes, frames, 2) if boxes else None
    if region:
        log(f"  Chữ trên hình khớp lời nói ở {region['seen']}/{frames} lúc xem thử.")
    return region


def _main_row(boxes, frames, need_seen):
    """boxes: [(số khung, x0, x1, y0, y1)] -> dải chứa dòng chữ có mặt ở nhiều khung nhất (dict %), None nếu quá ít."""
    # gom các ô chữ theo độ cao (cùng một dòng phụ đề), chọn dòng xuất hiện ở nhiều khung nhất
    boxes.sort(key=lambda b: (b[3] + b[4]) / 2)
    clusters = []
    for b in boxes:
        cyb = (b[3] + b[4]) / 2
        if clusters and abs(cyb - clusters[-1]["cy"]) < 0.04:
            clusters[-1]["items"].append(b)
            clusters[-1]["cy"] = sum((i[3] + i[4]) / 2 for i in clusters[-1]["items"]) / len(clusters[-1]["items"])
        else:
            clusters.append(dict(cy=cyb, items=[b]))
    best = max(clusters, key=lambda c: len({i[0] for i in c["items"]}))
    seen = len({i[0] for i in best["items"]})
    if seen < need_seen:
        return None
    it = best["items"]
    x0, x1 = min(i[1] for i in it), max(i[2] for i in it)
    y0, y1 = min(i[3] for i in it), max(i[4] for i in it)
    half = max(abs(x1 - 0.5), abs(0.5 - x0))
    pad_y = REGION_PAD
    top = max(0.0, y0 - pad_y)
    height = min(1 - top, (y1 - y0) + 2 * pad_y)
    width = min(1.0, 2 * half + 0.03)
    # cỡ thật của MỘT dòng chữ Trung: trung vị các ô chữ (vùng gộp top/height ở trên cao gấp rưỡi, gấp đôi vì chữ xê
    # dịch giữa các khung + phần nới), và tâm dòng
    line = statistics.median(i[4] - i[3] for i in it)
    mid = statistics.median((i[3] + i[4]) / 2 for i in it)
    cx = statistics.median((i[1] + i[2]) / 2 for i in it)              # tâm ngang (sub Trung hay lệch khỏi giữa)
    return dict(top=round(top * 100, 1), height=round(height * 100, 1), width=round(width * 100, 1),
                line=round(line * 100, 2), mid=round(mid * 100, 2), cx=round(cx * 100, 2), seen=seen, frames=frames)


def preview_frame(cfg, log, dest):
    """Dựng thử 1 khung hình (video đầu tiên) với đúng khung che, phụ đề Việt và watermark đang chọn."""
    need("ffmpeg")
    need("ffprobe")
    m = re.fullmatch(r"(\d+)x(\d+)", cfg["size"])
    if not m:
        raise RuntimeError("Kích thước phải có dạng 1920x1080")
    w, h = int(m.group(1)), int(m.group(2))
    files, _ = list_clips(cfg["folder"], cfg["order"], cfg.get("seed"))
    if not files:
        raise RuntimeError("Không có video .mp4 nào dùng được trong thư mục này.")
    chosen = files[:1]
    cover, vs = cfg.get("cover"), cfg.get("vsub")
    tt = cfg.get("titles")
    cues, t = [], chosen[0][1] * 0.4
    t_title = None
    if tt:  # xem thử ở video đầu tiên đã dò chữ, đúng lúc chữ đầu tiên đang hiện
        import json
        for f in files:
            jf = Path(tt["folder"]) / f"{f[0].stem}.titles.json"
            if jf.exists():
                its = json.loads(jf.read_text(encoding="utf-8")).get("items", [])
                if its:
                    chosen, t_title = [f], (its[0]["start"] + its[0]["end"]) / 2
                    t = t_title
                    break
        if t_title is None:
            log("Chưa có video nào được dò chữ: bấm 'Dò chữ' trước.")
    if vs:
        cues, _ = merge_srts(chosen, vs["folder"], log)
        if cues and t_title is None:
            longest = max(cues, key=lambda c: len(c[2]))  # chọn câu dài nhất để kiểm tra khung đủ rộng
            t = (longest[0] + longest[1]) / 2
        else:
            log("Video đầu tiên chưa có phụ đề tiếng Việt khớp tên, xem thử chỉ có khung che.")
    wm = dict(cfg["wm"])
    tmp = Path(tempfile.mkdtemp(prefix="douyin_tool_pv_"))
    try:
        if wm["mode"] == "text":
            font = wm.get("font") or default_font()
            if font and Path(font).exists():
                lf = tmp / ("wmfont" + Path(font).suffix)
                shutil.copyfile(font, lf)
                wm["font"] = lf.name
            else:
                wm["font"] = None
        elif wm["mode"] == "logo" and not (wm.get("logo") and Path(wm["logo"]).exists()):
            wm["mode"] = "none"
        sf = sub_font(vs)
        if cues and cover and cover.get("fit") and len(chosen) == 1:   # xem thử: chỉ đo câu đang xem
            at = next((i for i, (a, b, _) in enumerate(cues) if a <= t <= b), None)
            if at is not None:
                try:
                    vs = dict(vs, zh_boxes=measure_zh_boxes(chosen[0][0], cues, cover, None, None, only={at}))
                except Exception:
                    pass                                      # không đo được: xem thử theo vị trí ước
        lay = plan_layout(w, h, cover, vs if cues else None, cues, sf)
        if cues:
            (tmp / "fonts").mkdir(exist_ok=True)
            if sf and Path(sf).exists():
                shutil.copyfile(sf, tmp / "fonts" / ("subfont" + Path(sf).suffix))
        tops = []
        if tt and t_title is not None:
            tops = build_title_ops(chosen, w, h, tt["folder"], tt["lang"], sf, tmp, log, t_shift=t)
            if tops and sf and Path(sf).exists():
                shutil.copyfile(sf, tmp / "titlefont.ttf")
        fc = build_filter(chosen, w, h, cfg["fps"], wm, cover, lay, audio=False, tops=tops)
        cmd = ["ffmpeg", "-y", "-loglevel", "error", "-ss", f"{max(0.0, t - 0.0):.2f}", "-i", str(chosen[0][0].resolve())]
        if wm["mode"] == "logo":
            cmd += ["-loop", "1", "-t", "30", "-i", str(Path(wm["logo"]).resolve())]
        # -ss đặt trước -i làm mốc thời gian về 0, nên dịch mốc phụ đề lùi đúng t giây rồi mới dựng khung
        if cues:
            lay2 = shift_layout(lay, t)
            (tmp / "sub_vi.ass").write_text(make_ass(w, h, lay2, font_family(sf), font_is_bold(sf)), encoding="utf-8")
            if lay2["boxes"]:
                (tmp / "cover_mask.ass").write_text(make_mask_ass(w, h, lay2, font_family(sf)), encoding="utf-8")
        cmd += ["-filter_complex", fc, "-map", "[vout]", "-frames:v", "1", str(Path(dest).resolve())]
        r = subprocess.run(cmd, cwd=str(tmp), capture_output=True, text=True, encoding="utf-8", errors="replace",
                           creationflags=NO_WINDOW)
        if r.returncode != 0 or not Path(dest).exists():
            raise RuntimeError("ffmpeg lỗi:\n" + "\n".join(r.stderr.strip().splitlines()[-6:]))
        return Path(dest)
    finally:
        shutil.rmtree(tmp, ignore_errors=True)

def make_logo_png(path, size=800):
    """Vẽ logo Nimo Kids (mặt cười + 2 tai) thành PNG nền trong suốt bằng Pillow."""
    from PIL import Image, ImageDraw
    S = 4
    N = size * S
    k = N / 120.0
    im = Image.new("RGBA", (N, N), (0, 0, 0, 0))
    d = ImageDraw.Draw(im)

    def circ(cx, cy, r, fill):
        d.ellipse([(cx - r) * k, (cy - r) * k, (cx + r) * k, (cy + r) * k], fill=fill)

    coral, yellow, navy = (255, 107, 90, 255), (255, 201, 60, 255), (30, 42, 82, 255)
    circ(26, 26, 17, coral)
    circ(94, 26, 17, coral)
    circ(60, 64, 50, yellow)
    circ(43, 58, 6, navy)
    circ(77, 58, 6, navy)
    circ(34, 76, 7, (255, 107, 90, 140))
    circ(86, 76, 7, (255, 107, 90, 140))
    pts = []
    for i in range(41):
        u = i / 40
        x = (1 - u) ** 2 * 44 + 2 * (1 - u) * u * 60 + u ** 2 * 76
        y = (1 - u) ** 2 * 78 + 2 * (1 - u) * u * 94 + u ** 2 * 78
        pts.append((x, y))
    for x, y in pts:
        circ(x, y, 3, navy)
    return im.resize((size, size), Image.LANCZOS), path
