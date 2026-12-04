"""Đọc phụ đề CỨNG (chữ đã in sẵn trên hình) bằng OCR và ghép với mốc thời gian nghe từ giọng nói.

Vì sao cần: Whisper nghe giọng nói rồi tự cắt câu theo nhịp ngắt hơi, nên mốc thời gian lệch với dòng sub gốc
(sub gốc hiện cả câu một lúc, Whisper cắt đôi câu hoặc nghe sai chữ). Ở đây tool nhìn thẳng vào dòng sub trên hình:
chữ đổi lúc nào thì câu đổi lúc đó, và mặt chữ lấy từ OCR nên đúng như tác giả đã gõ.

Có hai cách dùng:
  - run_hardsub():      chỉ OCR (quét cả video) -> SRT theo đúng sub gốc.
  - merge_spans_ocr():  GHÉP với câu Whisper nghe được: lấy mọi câu đọc từ hình, câu nào Whisper nghe thấy mà OCR
                        không đọc được (bị che chữ, không có sub cứng) thì lấy chữ Whisper.

Bộ đọc chữ (reader) là hàm read(đường_dẫn_ảnh) -> [(4_điểm, chữ, độ_tin_cậy)]: PaddleOCR (GPU, PP-OCRv5 server)
nếu máy có, không thì RapidOCR (CPU). Không có giao diện: dùng chung cho bản máy tính và bản web.
"""
import difflib
import os
import re
import shutil
import subprocess
import tempfile
from collections import Counter
from pathlib import Path

from .common import NO_WINDOW, Stopped, fmt_duration, need, probe

CJK_RE = re.compile(r"[぀-ヿ㐀-鿿가-힯]")
MIN_SCORE = 0.6          # độ tin cậy tối thiểu của một ô chữ
SAME_TEXT = 0.6          # hai khung liền nhau giống nhau từ mức này thì coi là CÙNG một câu
MAX_FRAME_GAP = 2        # cho phép sót tối đa 1 khung giữa hai khung cùng câu (OCR đôi khi trượt)
MERGE_GAP = 0.6          # hai câu giống hệt, cách nhau dưới mức này (giây) thì nối làm một
UNCHANGED = 1.5          # khung gần như không đổi so với khung trước (độ lệch pixel trung bình) thì dùng lại kết quả


# ---------------------------------------------------------------------------------------- bộ đọc chữ
_PADDLE = None


def paddle_reader(log=None, device=None):
    """PaddleOCR (PP-OCRv5 server, mặt chữ Hán chuẩn hơn RapidOCR), chạy GPU nếu Paddle thấy card NVIDIA.
    Lần đầu tự tải model về ~/.paddlex. Ném ImportError nếu máy chưa cài paddleocr."""
    global _PADDLE
    if _PADDLE is None:
        os.environ.setdefault("PADDLE_PDX_DISABLE_MODEL_SOURCE_CHECK", "True")   # khỏi ping kiểm tra nguồn model
        from paddleocr import PaddleOCR
        if device is None:
            try:
                import paddle
                device = "gpu:0" if paddle.device.is_compiled_with_cuda() and paddle.device.cuda.device_count() else "cpu"
            except Exception:
                device = "cpu"
        if log:
            log(f"   Nạp PaddleOCR PP-OCRv5 server trên {'GPU' if device.startswith('gpu') else 'CPU'}...")
        _PADDLE = PaddleOCR(text_detection_model_name="PP-OCRv5_server_det",
                            text_recognition_model_name="PP-OCRv5_server_rec",
                            use_doc_orientation_classify=False, use_doc_unwarping=False,
                            use_textline_orientation=False, device=device)
    engine = _PADDLE

    def read(path):
        out = []
        for res in engine.predict(str(path)):
            for pts, text, score in zip(res["rec_polys"], res["rec_texts"], res["rec_scores"]):
                out.append((pts, text, float(score)))
        return out
    return read


def rapid_reader():
    """RapidOCR (CPU), bản chỉnh cho dải sub mỏng (nhanh hơn ~6,7 lần bản mặc định)."""
    from .compile import get_ocr_engine
    engine = get_ocr_engine(strip=True)
    return lambda path: engine(str(path))[0] or []


def paddle_has_gpu():
    try:
        import paddle
        return bool(paddle.device.is_compiled_with_cuda() and paddle.device.cuda.device_count())
    except Exception:
        return False


def default_reader(log=None):
    """Có card NVIDIA mà Paddle dùng được thì PaddleOCR trên GPU (chữ Hán chuẩn nhất); không thì RapidOCR trên CPU
    (PaddleOCR server chạy CPU rất chậm nên không dùng)."""
    if paddle_has_gpu():
        try:
            return paddle_reader(log)
        except Exception as e:                  # lỗi CUDA, tải model hỏng...
            if log:
                log(f"   Không dùng được PaddleOCR ({type(e).__name__}), chuyển sang RapidOCR (CPU, chậm hơn).")
    return rapid_reader()


# ---------------------------------------------------------------------------------------- đọc một khung
def _ascii_word(ch):
    return ch.isascii() and ch.isalnum()


def _join_lines(lines):
    """Nối các dòng của cùng một câu: chữ Hán dính liền, chữ Latinh cách nhau một dấu cách."""
    out = ""
    for line in lines:
        if out and _ascii_word(out[-1]) and line and _ascii_word(line[0]):
            out += " "
        out += line
    return out


def _frame_text(result):
    """Kết quả OCR của một khung -> chữ theo thứ tự đọc (trên xuống dưới, trái sang phải); rỗng nếu không có chữ Hán."""
    boxes = []
    for pts, text, score in (result or []):
        if float(score) < MIN_SCORE or not text.strip():
            continue
        ys = [float(p[1]) for p in pts]
        xs = [float(p[0]) for p in pts]
        boxes.append(((min(ys) + max(ys)) / 2, max(ys) - min(ys), min(xs), text.strip()))
    if not boxes:
        return ""
    boxes.sort()
    rows = []                                   # gom các ô cùng một dòng (tâm lệch nhau dưới nửa chiều cao chữ)
    for cy, h, x, text in boxes:
        if rows and abs(cy - rows[-1]["cy"]) < 0.6 * max(h, rows[-1]["h"]):
            rows[-1]["items"].append((x, text))
        else:
            rows.append(dict(cy=cy, h=h, items=[(x, text)]))
    lines = ["".join(t for _, t in sorted(r["items"])) for r in rows]
    text = _join_lines(lines)
    return text if CJK_RE.search(text) else ""


def _key(text):
    """Dạng để so sánh: bỏ dấu câu, khoảng trắng; OCR hay thêm bớt dấu phẩy nên không so cả chuỗi."""
    return "".join(ch for ch in text if ch.isalnum())


# ---------------------------------------------------------------------------------------- gom khung -> câu
def group_cues(frame_texts, fps, duration, min_frames=2):
    """frame_texts: chữ của từng khung (chuỗi rỗng = không có sub / không quét). Trả về [(bắt đầu, kết thúc, chữ)].
    Khung t chứa sub thì sub đã hiện trong khoảng (t - 0,5/fps .. t + 0,5/fps) nên lấy biên rộng nửa khung mỗi đầu."""
    segs = []
    for i, text in enumerate(frame_texts):
        key = _key(text)
        if not key:
            continue
        last = segs[-1] if segs else None
        if (last and i - last["b"] <= MAX_FRAME_GAP
                and difflib.SequenceMatcher(None, key, last["key"]).ratio() >= SAME_TEXT):
            last["b"], last["key"] = i, key
            last["votes"][text] += 1
            last["n"] += 1
        else:
            segs.append(dict(a=i, b=i, key=key, n=1, votes=Counter({text: 1})))
    half = 0.5 / fps
    cues = []
    for s in segs:
        if s["n"] < min_frames:
            continue                              # chữ chớp 1 khung: thường là nhiễu
        text = max(s["votes"].items(), key=lambda kv: (kv[1], len(kv[0])))[0]
        cues.append([max(0.0, s["a"] / fps - half), min(duration, s["b"] / fps + half), text])
    if duration > 12:                             # chữ cố định gần suốt video là logo/watermark chứ không phải sub
        cues = [c for c in cues if c[1] - c[0] < 0.8 * duration]
    merged = []
    for c in cues:                                # hai câu giống hệt sát nhau: nối lại (OCR trượt một khung)
        if merged and _key(c[2]) == _key(merged[-1][2]) and c[0] - merged[-1][1] <= MERGE_GAP:
            merged[-1][1] = c[1]
        else:
            merged.append(c)
    for prev, cur in zip(merged, merged[1:]):    # không cho hai câu chồng thời gian
        if cur[0] < prev[1]:
            mid = (cur[0] + prev[1]) / 2
            prev[1], cur[0] = mid, mid
    return [(round(a, 2), round(b, 2), t) for a, b, t in merged if b > a]


# ---------------------------------------------------------------------------------------- ghép Whisper + OCR
def merge_spans_ocr(spans, cues, cover=0.5, min_len=0.2):
    """Ghép câu Whisper nghe được (spans) với câu đọc từ hình (cues); cả hai là [(bắt đầu, kết thúc, chữ)].
    - Mọi câu đọc từ hình được giữ nguyên (mốc + chữ lấy từ sub gốc).
    - Câu Whisper mà OCR phủ dưới `cover` thời lượng (bị che chữ, hoặc video không có sub cứng) thì dùng chữ Whisper.
    Trả về [(bắt đầu, kết thúc, chữ, nguồn)] theo thời gian, nguồn là 'ocr' hoặc 'whisper', không chồng thời gian."""
    items = [[a, b, t, "ocr"] for a, b, t in cues]
    for s, e, text in spans:
        dur = max(1e-6, e - s)
        covered = sum(max(0.0, min(e, b) - max(s, a)) for a, b, _ in cues)
        if covered / dur < cover:
            items.append([s, e, text, "whisper"])
    items.sort(key=lambda it: (it[0], it[1]))
    out = []
    for cur in items:
        while out and cur[0] < out[-1][1]:       # chồng thời gian: bên Whisper nhường bên OCR
            prev = out[-1]
            if cur[3] == "whisper" and prev[3] == "ocr":
                cur[0] = prev[1]
            elif prev[3] == "whisper":
                prev[1] = cur[0]
                if prev[1] - prev[0] < min_len:
                    out.pop()
                    continue
            else:
                mid = (cur[0] + prev[1]) / 2
                prev[1], cur[0] = mid, mid
            break
        if cur[1] - cur[0] >= min_len:
            out.append(cur)
    return [(round(a, 2), round(b, 2), t, src) for a, b, t, src in out]


# ---------------------------------------------------------------------------------------- quét video
def _extract_frames(video, dest, fps, region, max_w=1280, start=0.0, length=None):
    """Tách các khung của riêng dải chứa sub (đã cắt, thu nhỏ) ra thư mục dest: f000001.jpg ...
    start/length (giây): chỉ lấy một đoạn của video."""
    top = max(0.0, region["top"] / 100 - 0.01)
    height = min(1.0 - top, region["height"] / 100 + 0.02)
    width = min(1.0, region["width"] / 100 + 0.02)
    left = (1.0 - width) / 2
    vf = (f"fps={fps},crop=iw*{width:.4f}:ih*{height:.4f}:iw*{left:.4f}:ih*{top:.4f},"
          f"scale='min({max_w},iw)':-2")
    cut = (["-ss", f"{start:.3f}"] if start else []) + (["-t", f"{length:.3f}"] if length else [])
    cmd = ["ffmpeg", "-y", "-loglevel", "error", "-nostdin", *cut, "-i", str(video), "-an", "-sn", "-vf", vf,
           "-q:v", "3", str(Path(dest) / "f%06d.jpg")]
    r = subprocess.run(cmd, capture_output=True, creationflags=NO_WINDOW)
    if r.returncode != 0:
        raise RuntimeError("ffmpeg không tách được khung hình: " + r.stderr.decode("utf-8", "replace")[-300:])
    return sorted(Path(dest).glob("f*.jpg"))


def ocr_cues(video, region, log, prog, stop, fps=5.0, read=None, windows=None, start=0.0, length=None):
    """Đọc dải sub của video, trả về [(bắt đầu, kết thúc, chữ)]. region: dict(top, height, width) tính bằng %.
    windows: danh sách (từ_giây, đến_giây) chỉ quét trong đó (None = quét cả video). read: bộ đọc chữ.
    start/length (giây): chỉ đọc một đoạn; mốc trả về vẫn tính theo video gốc (windows thì tính trong đoạn)."""
    try:
        import numpy as np
        from PIL import Image
        read = read or default_reader(log)
    except ImportError:
        raise RuntimeError("Thiếu thư viện nhận dạng chữ. Chạy: py -3.13 -m pip install rapidocr-onnxruntime")
    need("ffmpeg")
    info = probe(video)
    duration = info[0] if info else 0.0
    tmp = Path(tempfile.mkdtemp(prefix="douyin_tool_hs_"))
    try:
        frames = _extract_frames(video, tmp, fps, region, start=start, length=length)
        if not frames:
            raise RuntimeError("Không tách được khung hình nào từ video.")
        if length:                                  # chỉ đọc một đoạn
            duration = min(length, max(0.0, duration - start)) if duration else length
        elif not duration:
            duration = len(frames) / fps
        want = [True] * len(frames)
        if windows is not None:
            want = [any(a <= i / fps <= b for a, b in windows) for i in range(len(frames))]
        todo = sum(want)
        log(f"   Đọc chữ trên {todo}/{len(frames)} khung hình ({fps:g} khung/giây"
            + (", chỉ trong khoảng có tiếng nói)..." if windows is not None else ")..."))
        texts, prev_small, prev_text, reused, done = [], None, "", 0, 0
        for i, fp in enumerate(frames):
            if stop.is_set():
                raise Stopped()
            if not want[i]:
                texts.append("")
                prev_small = None
                continue
            small = np.asarray(Image.open(fp).convert("L").resize((64, 16)), dtype=np.float32)
            if prev_small is not None and float(np.abs(small - prev_small).mean()) < UNCHANGED:
                text, reused = prev_text, reused + 1       # hình gần như đứng yên: không cần đọc lại
            else:
                text = _frame_text(read(fp))
            texts.append(text)
            prev_small, prev_text = small, text
            done += 1
            if done % 10 == 0:
                prog(done, max(1, todo))
        prog(todo, max(1, todo))
        log(f"   (dùng lại kết quả cho {reused} khung hình không đổi)")
        cues = group_cues(texts, fps, duration)
        return [(round(a + start, 2), round(b + start, 2), t) for a, b, t in cues] if start else cues
    finally:
        shutil.rmtree(tmp, ignore_errors=True)


def run_hardsub(cfg, log, prog, stop):
    """cfg: src (video hoặc thư mục), out (file .srt đích; bỏ trống = subtitles/<tên>.srt cạnh video, chỉ khi src là
    1 video), region (dict top/height/width %, bỏ trống = tự dò), fps (mặc định 5), skip (bỏ qua video đã có .srt)."""
    import time
    from .compile import detect_cn_region, ensure_rapidocr
    from .subtitles import collect_media, write_srt

    files = collect_media(cfg["src"])
    if not files:
        raise RuntimeError("Không tìm thấy video nào.")
    try:
        read = default_reader(log)
    except ImportError:
        if not ensure_rapidocr(log):
            raise RuntimeError("Cài thư viện nhận dạng chữ thất bại.")
        read = default_reader(log)
    done = 0
    for idx, f in enumerate(files, 1):
        if stop.is_set():
            raise Stopped()
        srt = Path(cfg["out"]) if cfg.get("out") and len(files) == 1 else f.parent / "subtitles" / (f.stem + ".srt")
        if cfg.get("skip") and srt.exists():
            log(f"[{idx}/{len(files)}] bỏ qua (đã có phụ đề): {f.name}")
            continue
        log(f"[{idx}/{len(files)}] Đọc sub cứng trên hình: {f.name}")
        t0 = time.time()
        region = cfg.get("region")
        if not region:
            region = detect_cn_region([f], log, stop, ocr=read)
            if not region:
                raise RuntimeError("Không thấy dòng sub chữ Trung in sẵn trên hình. Video này không có sub cứng thì "
                                   "hãy dùng 'Tạo sub tiếng Trung' (nghe giọng nói).")
            log(f"   Sub nằm ở {region['top']}% → {region['top'] + region['height']:.1f}% chiều cao khung hình.")
        cues = ocr_cues(f, region, log, prog, stop, fps=float(cfg.get("fps") or 5.0), read=read)
        if not cues:
            raise RuntimeError("Dò thấy vị trí sub nhưng không đọc được câu nào. Thử nâng số khung/giây hoặc nghe giọng nói.")
        srt.parent.mkdir(parents=True, exist_ok=True)
        write_srt(cues, srt)
        log(f"   -> {srt.name} ({len(cues)} câu, mất {fmt_duration(time.time() - t0)})")
        done += 1
    return f"Xong {done} file phụ đề (mốc thời gian theo sub gốc trên hình)."
