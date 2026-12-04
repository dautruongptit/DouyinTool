"""Thẻ chữ Trung mở đầu (nền đen, chữ sáng): tự dò xuất hiện từ giây nào đến giây nào, và chuẩn bị ảnh thay thế.

Mỗi video đặt thẻ ở một chỗ khác nhau (ngay đầu, hoặc sau đoạn mở màn vài giây), nên phải dò:
  1. Giải mã 90 giây đầu ở cỡ rất nhỏ, tìm các đoạn gần như đen có chữ sáng.
  2. Đọc chữ (OCR) khung rõ nhất của từng đoạn; đoạn có nhiều chữ Trung nhất là thẻ chữ.
Việc đè ảnh lên đoạn đó do compile.run_compile làm (cfg["intro"]). Không có giao diện.
"""
import re
import shutil
import subprocess
import tempfile
from pathlib import Path

from .common import NO_WINDOW, Stopped, need, probe

CJK_RE = re.compile(r"[぀-ヿ㐀-鿿가-힯]")
SEARCH = 90.0                  # giây đầu video được dò
FPS = 30                       # dò từng khung để mốc cắt cảnh không lệch
SW, SH = 160, 90
MIN_LEN = 0.8                  # thẻ chữ hiện ít nhất từng này giây
MAX_GAP = 0.25                 # hở ngắn hơn (chữ chớp theo hiệu ứng) vẫn là một thẻ
MIN_CJK = 4                    # số chữ Trung tối thiểu để coi là thẻ chữ
MAX_FADE = 1.5


def _levels(video, search, stop):
    """-> (số đo từng khung: (tỉ lệ điểm tối, tỉ lệ điểm sáng, độ sáng của chữ), các khung xám cỡ nhỏ)."""
    import numpy as np
    proc = subprocess.Popen(["ffmpeg", "-nostdin", "-loglevel", "error", "-t", f"{search:.2f}", "-i", str(video), "-an",
                             "-vf", f"fps={FPS},scale={SW}:{SH}", "-pix_fmt", "gray", "-f", "rawvideo", "pipe:1"],
                            stdout=subprocess.PIPE, stderr=subprocess.DEVNULL, creationflags=NO_WINDOW)
    out, frames = [], []
    try:
        while True:
            if stop is not None and stop.is_set():
                raise Stopped()
            raw = proc.stdout.read(SW * SH)
            if len(raw) < SW * SH:
                break
            f = np.frombuffer(raw, np.uint8)
            frames.append(f.reshape(SH, SW))
            out.append((float((f < 40).mean()), float((f > 48).mean()), float(np.percentile(f, 99.5))))
    finally:
        proc.kill()
        proc.wait()
        proc.stdout.close()
    return out, frames


def candidate_runs(levels):
    """Các đoạn khung [đầu, cuối] (tính cả cuối) trông như thẻ chữ: nền gần đen, có một ít chữ sáng."""
    hit = [dark >= 0.80 and 0.008 <= ink <= 0.25 and peak >= 60 for dark, ink, peak in levels]
    runs = []
    for i, ok in enumerate(hit):
        if not ok:
            continue
        if runs and i - runs[-1][1] <= int(MAX_GAP * FPS) + 1:
            runs[-1][1] = i
        else:
            runs.append([i, i])

    def faint(i):                                           # chữ đang mờ vào / mờ ra trên nền đen
        dark, _, peak = levels[i]
        return dark >= 0.90 and peak > 24

    out = []
    for a, b in runs:
        while a > 0 and faint(a - 1):
            a -= 1
        while b + 1 < len(levels) and faint(b + 1):
            b += 1
        if (b - a + 1) / FPS >= MIN_LEN:
            out.append((a, b))
    return out


def _grow(mask, k):
    import numpy as np
    out = mask.copy()
    for dy in range(-k, k + 1):
        for dx in range(-k, k + 1):
            out |= np.roll(np.roll(mask, dy, 0), dx, 1)
    return out


def trim(frames, a, b):
    """Gọt đoạn a..b theo đúng chữ của thẻ: cảnh phim tối đang mờ đi trước thẻ (hoặc hiện ra sau thẻ) cũng "gần đen"
    nhưng không có chữ của thẻ. Trả (đầu, cuối, khung rõ nhất)."""
    import numpy as np

    def solid(i):                                  # chữ trắng trên nền đen: nhiều điểm rất sáng, ít điểm sáng lưng chừng
        very, lit = int((frames[i] > 150).sum()), int((frames[i] > 40).sum())
        return very * very / (lit + 1)

    ref = max(range(a, b + 1), key=lambda i: (round(solid(i) / 20), -abs(i - (a + b) / 2)))
    text = frames[ref] > 48
    if not text.any():
        return a, b, ref
    ring = _grow(text, 3) & ~_grow(text, 1)
    near = _grow(text, 2)
    contrast = lambda f: float(f[text].mean()) - float(f[ring].mean()) if ring.any() else float(f[text].mean())
    full = max(1.0, contrast(frames[ref]))

    def belongs(i):
        lit = frames[i] > 40
        n = int(lit.sum())
        if n < 60 or (lit & near).sum() >= 0.75 * n:                       # gần như đen, hoặc chỉ sáng ở chỗ có chữ
            return True
        return contrast(frames[i]) >= 0.2 * full                           # chữ còn thấy được trên cảnh đang chuyển

    def reach(step, limit):
        edge, miss, i = ref, 0, ref + step
        while (i - limit) * step <= 0:
            if belongs(i):
                edge, miss = i, 0
            else:
                miss += 1
                if miss > int(MAX_GAP * FPS):
                    break
            i += step
        return edge

    return reach(-1, a), reach(1, b), ref


def fades(levels, a, b):
    """(giây mờ vào, giây mờ ra) của đoạn a..b, theo độ sáng của chữ so với lúc rõ nhất."""
    import numpy as np
    peaks = [levels[i][2] for i in range(a, b + 1)]
    full = float(np.percentile(peaks, 90))
    bright = [i for i, p in enumerate(peaks) if p >= 0.9 * full]
    fade_in, fade_out = bright[0] / FPS, (len(peaks) - 1 - bright[-1]) / FPS
    return tuple(round(min(MAX_FADE, v), 2) if v > 2.5 / FPS else 0.0 for v in (fade_in, fade_out))


def _read_text(video, t, engine, folder):
    from .compile import grab_frame
    img = folder / "the.png"
    img.unlink(missing_ok=True)
    if not grab_frame(video, t, img, max_w=960):
        return ""
    res, _ = engine(str(img))
    return " ".join(text for _, text, score in (res or []) if float(score) >= 0.5)


def find_card(video, log, stop, search=SEARCH):
    """Dò thẻ chữ Trung trong `search` giây đầu -> dict(start, end, fade_in, fade_out, time (khung rõ nhất), text)
    hoặc None nếu không thấy."""
    need("ffmpeg")
    need("ffprobe")
    from .compile import ensure_rapidocr, get_ocr_engine
    info = probe(video)
    if not info:
        raise RuntimeError("Không đọc được video.")
    search = min(search, info[0])
    log(f"Dò thẻ chữ Trung trong {search:.0f} giây đầu...")
    levels, frames = _levels(video, search, stop)
    runs = candidate_runs(levels)
    if not runs:
        return None
    if not ensure_rapidocr(log):
        raise RuntimeError("Chưa cài được thư viện đọc chữ, hãy điền giây bắt đầu / kết thúc bằng tay.")
    engine = get_ocr_engine()
    best, best_count = None, MIN_CJK - 1
    folder = Path(tempfile.mkdtemp(prefix="douyin_tool_the_"))
    try:
        for a, b in runs:
            if stop is not None and stop.is_set():
                raise Stopped()
            a, b, ref = trim(frames, a, b)
            if (b - a + 1) / FPS < MIN_LEN:
                continue
            t = ref / FPS
            text = _read_text(video, t, engine, folder)
            count = len(CJK_RE.findall(text))
            if count > best_count:
                fade_in, fade_out = fades(levels, a, b)
                best, best_count = dict(start=round(a / FPS, 2), end=round((b + 1) / FPS, 2), fade_in=fade_in,
                                        fade_out=fade_out, time=round(t, 2), text=text), count
    finally:
        shutil.rmtree(folder, ignore_errors=True)
    return best


def prepare_image(src, w, h, dest):
    """Đưa ảnh bất kỳ về đúng khung w x h (giữ tỉ lệ, thừa thì viền đen) -> file PNG."""
    from PIL import Image, ImageOps
    try:
        with Image.open(src) as raw:
            im = ImageOps.exif_transpose(raw).convert("RGB")
    except Exception:
        raise RuntimeError("Không đọc được ảnh thay thế. Dùng file .jpg, .png hoặc .webp.")
    k = min(w / im.width, h / im.height)
    im = im.resize((max(1, round(im.width * k)), max(1, round(im.height * k))), Image.LANCZOS)
    canvas = Image.new("RGB", (w, h), (0, 0, 0))
    canvas.paste(im, ((w - im.width) // 2, (h - im.height) // 2))
    canvas.save(dest)
    return Path(dest)


def resolve_card(video, intro, log, stop):
    """intro: dict(image, start, end, fade_in, fade_out). Bỏ trống start / end thì tự dò.
    Trả dict đủ thông tin cho compile.run_compile(cfg["intro"]); không dò được thì báo lỗi (không âm thầm bỏ qua)."""
    image = Path(intro.get("image") or "")
    if not image.is_file():
        raise RuntimeError("Không thấy ảnh thay thế thẻ chữ.")
    folder = Path(tempfile.mkdtemp(prefix="douyin_tool_anh_"))
    try:
        prepare_image(image, 64, 36, folder / "thu.png")          # ảnh hỏng thì báo NGAY, đừng để xử lý nửa chừng mới biết
    finally:
        shutil.rmtree(folder, ignore_errors=True)
    start, end = intro.get("start"), intro.get("end")
    if start is None and end is None:
        found = find_card(video, log, stop)
        if not found:
            raise RuntimeError(f"Không tự tìm thấy thẻ chữ Trung nền đen trong {SEARCH:.0f} giây đầu. "
                               "Hãy điền 'Từ giây' và 'Đến giây' bằng tay.")
        start, end = found["start"], found["end"]
        fade_in, fade_out = found["fade_in"], found["fade_out"]
    else:
        if start is None or end is None:
            raise RuntimeError("Điền cả 'Từ giây' và 'Đến giây', hoặc để trống cả hai cho tool tự dò.")
        fade_in, fade_out = float(intro.get("fade_in") or 0), float(intro.get("fade_out") or 0)
    info = probe(video)
    start, end = max(0.0, float(start)), float(end)
    if info:
        end = min(end, info[0])
    if end - start < 0.2:
        raise RuntimeError("'Đến giây' phải lớn hơn 'Từ giây' và nằm trong video.")
    log(f"Thay thẻ chữ bằng ảnh {image.name}: từ giây {start:g} đến giây {end:g}.")
    length = end - start
    return dict(image=str(image), start=start, end=end, fade_in=min(fade_in, length / 2), fade_out=min(fade_out, length / 2))
