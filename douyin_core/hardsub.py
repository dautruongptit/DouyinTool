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
from .hanzi import simplified

CJK_RE = re.compile(r"[぀-ヿ㐀-鿿가-힯]")
MIN_SCORE = 0.6          # độ tin cậy tối thiểu của một ô chữ
SAME_TEXT = 0.6          # hai khung liền nhau giống nhau từ mức này thì coi là CÙNG một câu
MAX_FRAME_GAP = 2        # cho phép sót tối đa 1 khung giữa hai khung cùng câu (OCR đôi khi trượt)
MERGE_GAP = 0.6          # hai câu giống hệt, cách nhau dưới mức này (giây) thì nối làm một
UNCHANGED = 1.5          # khung gần như không đổi so với khung trước (độ lệch pixel trung bình) thì dùng lại kết quả
WIDE = 0.92              # bề ngang dải đọc chữ: dòng sub dài rộng hơn hẳn bề ngang dò được trên vài khung mẫu
ECHO_GAP = 1.0           # câu Whisper cách câu trên hình dưới mức này (giây) mới xét là nghe trùng
SURE = 0.8               # nơi không có sub: Whisper chắc dưới mức này...
QUIET = 0.3              # ...và bộ nhận tiếng người thấy giọng dưới mức này thì coi là nhạc/tiếng ồn
SEEN = 1e-6              # chữ khác có xác suất từ mức này mới ghi lại
LIKELY = 1e-4            # ...từ mức này, mà giọng đọc nghe ra đúng chữ đó và hai chữ đọc khác âm, thì lấy chữ đó
UNSURE = 0.7             # bộ đọc chữ chắc dưới mức này: đánh dấu để người dùng soát
MIXED = 0.1              # chữ phồn thể chiếm tới mức này thì coi là lẫn vào sub giản thể; nhiều hơn là video chữ phồn thể
# Cặp chữ đã biết là phông chữ trang trí hay làm OCR đọc nhầm: chữ OCR -> (chữ đúng, các chữ Whisper nghe được thì
# chấp nhận). Dùng thêm bên cạnh xác suất của bộ đọc chữ (RapidOCR không có xác suất). Chỉ sửa khi giọng đọc xác nhận.
LOOKALIKE = {"八": ("儿", "儿兒"), "贝": ("见", "见見"), "貝": ("見", "见見"), "只": ("兄", "兄"), "天": ("无", "无無"),
             "柳": ("棚", "棚"), "次": ("况", "况況"), "遺": ("遣", "遣")}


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
    chars = _watch_chars(engine)

    def read(path):
        out = []
        for res in engine.predict(str(path)):
            for pts, text, score in zip(res["rec_polys"], res["rec_texts"], res["rec_scores"]):
                out.append((pts, text, float(score)))
        return out
    if chars is not None:
        read.chars = chars                      # {dòng chữ: [(độ chắc, {chữ khác: xác suất})] cho từng ký tự}
    return read


def note_chars(store, probs, texts, alphabet):
    """Ghi lại, cho từng ký tự của từng dòng vừa đọc, bộ đọc chắc bao nhiêu và còn nghiêng về chữ nào khác.
    probs: (số dòng, số bước, số ký tự) xác suất của bộ nhận chữ kiểu CTC (ô 0 là trống); texts: chữ giải mã ra;
    alphabet: danh sách ký tự. Cùng một dòng đọc nhiều lần thì giữ độ chắc thấp nhất, xác suất chữ khác cao nhất."""
    import numpy as np
    for row, text in enumerate(texts):
        if not isinstance(text, str) or not CJK_RE.search(text):
            continue
        ids = probs[row].argmax(-1)
        steps = [i for i in range(len(ids)) if ids[i] and (not i or ids[i] != ids[i - 1])]
        if len(steps) != len(text):
            continue
        found = []
        for i in steps:
            window = probs[row][max(0, i - 1):i + 2].max(0)
            top = min(7, len(window))                       # bảng chữ thật hơn 18.000 ô: không sắp xếp cả bảng
            near = np.argpartition(window, -top)[-top:]
            found.append((float(window[ids[i]]),
                          {alphabet[j]: float(window[j]) for j in near if j and j != ids[i] and window[j] >= SEEN}))
        key = text.strip()
        found = found[len(text) - len(text.lstrip()):][:len(key)]
        old = store.get(key)
        if old:
            found = [(min(a, b), {c: max(x.get(c, 0), y.get(c, 0)) for c in {*x, *y}}) for (a, x), (b, y) in zip(old, found)]
        store[key] = found


def _watch_chars(engine):
    """Nghe lén bước giải mã của PaddleOCR để lấy xác suất từng ký tự (kết quả đọc không đổi). Trả về kho ghi, hoặc
    None nếu bản PaddleOCR này tổ chức khác (khi đó chỉ sửa chữ theo danh sách LOOKALIKE)."""
    try:
        pipeline = getattr(engine.paddlex_pipeline, "_pipeline", engine.paddlex_pipeline)
        model = pipeline.text_rec_model
        post = model.post_op
    except AttributeError:
        return None
    if hasattr(post, "chars"):
        return post.chars

    class Watch:
        def __init__(self):
            self.chars = {}

        def __call__(self, pred, *args, **kwargs):
            out = post(pred, *args, **kwargs)
            try:
                import numpy as np
                note_chars(self.chars, np.asarray(pred[0]), out[0], post.character)
            except Exception:
                pass                            # chỉ là thông tin thêm: hỏng thì thôi, đừng làm hỏng việc đọc chữ
            return out

        def __getattr__(self, name):
            return getattr(post, name)

    model.post_op = watch = Watch()
    return watch.chars


def cue_chars(text, store):
    """Thông tin từng ký tự của một câu sub, ghép từ các dòng đã đọc: {vị trí: (độ chắc, {chữ khác: xác suất})}."""
    out = {}
    for line, chars in store.items():
        at = text.find(line) if line else -1
        if at >= 0:
            for i, info in enumerate(chars):
                if at + i not in out or len(line) > out[at + i][2]:
                    out[at + i] = (info[0], info[1], len(line))
    return {i: (sure, other) for i, (sure, other, _) in out.items()}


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


def _centered(items, width):
    """items: [(x trái, x phải, chiều cao, chữ, tâm y)] của một dòng -> chỉ giữ cụm chữ nằm giữa khung. Sub luôn canh giữa;
    chữ lẻ ngoài rìa (watermark, tên kênh) cách xa cụm giữa, hoặc chữ trang trí lệch hẳn cao độ so với ô chữ dài nhất
    (chữ to bay cạnh nhân vật) thì bỏ."""
    main = max(items, key=lambda i: i[1] - i[0])
    groups = []
    for it in sorted(i for i in items if abs(i[4] - main[4]) <= 0.25 * main[2]):
        if groups and it[0] - max(i[1] for i in groups[-1]) <= 2.0 * it[2]:
            groups[-1].append(it)
        else:
            groups.append([it])
    return [i for g in groups if min(i[0] for i in g) < 0.6 * width and max(i[1] for i in g) > 0.4 * width for i in g]


def _frame_text(result, width=None):
    """Kết quả OCR của một khung -> chữ theo thứ tự đọc (trên xuống dưới, trái sang phải); rỗng nếu không có chữ Hán.
    width (bề ngang ảnh, điểm ảnh): có thì bỏ chữ nằm ngoài rìa, không thuộc dòng sub ở giữa."""
    boxes = []
    for pts, text, score in (result or []):
        if float(score) < MIN_SCORE or not text.strip():
            continue
        ys = [float(p[1]) for p in pts]
        xs = [float(p[0]) for p in pts]
        boxes.append(((min(ys) + max(ys)) / 2, max(ys) - min(ys), min(xs), max(xs), text.strip()))
    if not boxes:
        return ""
    boxes.sort()
    rows = []                                   # gom các ô cùng một dòng (tâm lệch nhau dưới nửa chiều cao chữ)
    for cy, h, x, right, text in boxes:
        if rows and abs(cy - rows[-1]["cy"]) < 0.6 * max(h, rows[-1]["h"]):
            rows[-1]["items"].append((x, right, h, text, cy))
        else:
            rows.append(dict(cy=cy, h=h, items=[(x, right, h, text, cy)]))
    lines = ["".join(i[3] for i in sorted(_centered(r["items"], width) if width else r["items"])) for r in rows]
    text = _join_lines([line for line in lines if line])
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


# ---------------------------------------------------------------------------------------- đối chiếu giọng đọc với chữ
def _han(text):
    return "".join(ch for ch in text if CJK_RE.match(ch))


def _aligned(seen, heard):
    """So chữ đọc trên hình với chữ nghe được: (vị trí được giọng đọc xác nhận, {vị trí: chữ nghe được khác đi})."""
    confirmed, other = set(), {}
    for tag, i1, i2, j1, j2 in difflib.SequenceMatcher(None, simplified(seen), simplified(heard), autojunk=False).get_opcodes():
        n = i2 - i1
        if tag == "equal":
            confirmed.update(range(i1, i2))
        if tag != "replace":
            continue
        if j2 - j1 != n:                         # đầu/cuối câu: phần nghe dài hơn vì lẫn lời câu bên cạnh
            if j2 - j1 < n:
                continue
            if i1 == 0 and i2 < len(seen):
                j1 = j2 - n                      # canh theo đoạn trùng ở bên phải
            elif i1 > 0 and i2 == len(seen):
                j2 = j1 + n                      # canh theo đoạn trùng ở bên trái
            else:
                continue
        other.update((i1 + k, heard[j1 + k]) for k in range(n))
    return confirmed, other


def fix_by_voice(cues, words, details=None, same=None, doubts=None, pad=0.8):
    """Sửa chữ OCR đọc nhầm vì hình dáng giống nhau, chỉ khi giọng đọc nghe ra đúng chữ kia ở đúng chỗ:
      - bộ đọc chữ cũng thấy chữ kia có khả năng (từ LIKELY) và hai chữ đọc khác âm. Đồng âm thì giữ chữ trên hình,
        vì nghe không phân biệt được;
      - hoặc cặp chữ nằm sẵn trong LOOKALIKE (dùng được cả khi không có xác suất).
    cues: [(bắt đầu, kết thúc, chữ)] đọc từ hình; words: [(bắt đầu, kết thúc, từ)] của Whisper; details: song song với
    cues, thông tin từng ký tự (cue_chars); same: hàm hỏi hai chữ có đọc giống nhau (hanzi.same_sound_checker);
    doubts: danh sách rỗng, nếu muốn nhận các câu còn đáng ngờ để người dùng soát: dict(start, end, zh, notes), notes là
    [[chữ đang ghi, chữ khác (giọng đọc nghe ra, hoặc hình cũng có thể là), "nghe" | "hình"]].
    Trả về (cues mới, Counter {'八→儿': số lần})."""
    out, fixed = [], Counter()
    for n, (a, b, text) in enumerate(cues):
        info = {int(k): v for k, v in (details[n] if details and n < len(details) else {}).items()}
        spots = [i for i, ch in enumerate(text) if CJK_RE.match(ch)]
        seen = "".join(text[i] for i in spots)
        notes = []
        if info or any(ch in LOOKALIKE for ch in seen):
            heard = _han("".join(w for wa, wb, w in words if wb > a - pad and wa < b + pad))
            confirmed, differs = _aligned(seen, heard)
            chars = list(text)
            for k, at in enumerate(spots):
                x, y = chars[at], differs.get(k)
                sure, other = info.get(at, (1.0, {}))
                twin = {c: p for c, p in other.items() if simplified(c) == simplified(x)}      # phồn/giản: cùng một chữ
                sure += sum(twin.values())
                alike = bool(y) and same is not None and same(x, y)
                if y:
                    found = [(p, c) for c, p in other.items() if simplified(c) == simplified(y)]
                    p, best = max(found) if found else (0.0, "")
                    rule = LOOKALIKE.get(x)
                    new = None
                    if p >= LIKELY and same is not None and not alike:
                        new = best
                    elif rule and y in rule[1]:
                        new = rule[0]
                    if new:
                        chars[at] = new
                        fixed[f"{x}→{new}"] += 1
                        continue
                    if p >= SEEN and not alike:
                        notes.append([x, y, "nghe"])
                        continue
                if sure < UNSURE and k not in confirmed and not alike:
                    rest = [(p, c) for c, p in other.items() if c not in twin]
                    if rest:
                        notes.append([x, y, "nghe"] if y else [x, max(rest)[1], "hình"])
            text = "".join(chars)
        out.append((a, b, text))
        if notes and doubts is not None:
            doubts.append(dict(start=a, end=b, zh=text, notes=notes))
    return out, fixed


def one_script(texts):
    """Sub giản thể mà lẫn vài chữ phồn thể (bộ đọc chữ phân vân giữa hai dạng của cùng một chữ) thì đổi về giản thể.
    Video viết bằng chữ phồn thể thì giữ nguyên. Trả về (danh sách chữ, Counter {'許→许': số lần})."""
    out = [simplified(t) for t in texts]
    changed = Counter(f"{x}→{y}" for t, u in zip(texts, out) for x, y in zip(t, u) if x != y)
    if sum(changed.values()) > MIXED * sum(len(_han(t)) for t in texts):
        return list(texts), Counter()
    return out, changed


def _echoes(s, e, text, cue):
    """Câu Whisper ngắn này có phải chỉ là nghe lại (sớm/trễ một chút) câu sub ngay bên cạnh không."""
    a, b, shown = cue
    overlap, gap = min(e, b) - max(s, a), max(a - e, s - b)
    if gap > ECHO_GAP:
        return False
    said, shown = _key(text), _key(shown)
    if not said:
        return True
    if overlap > 0 and e - s <= 1.0 and len(said) <= 2:
        return True                                          # mẩu một hai chữ đè lên câu đang hiện
    if e - s > 2.0 or len(said) > len(shown):
        return False
    if len(said) == 1:
        return said in (shown[0], shown[-1])
    return said in shown or any(difflib.SequenceMatcher(None, said, part).ratio() >= 0.6
                                for part in (shown[:len(said)], shown[-len(said):]))


def clean_spans(spans, cues, voice=None, cover=0.5):
    """Video có sub cứng: lọc những câu Whisper sắp được chèn thêm (chỗ hình không phủ) mà thực ra không phải lời thoại
    thiếu sub: nghe trùng câu bên cạnh, hoặc Whisper nghe ra chữ từ nhạc/tiếng ồn.
    voice: song song với spans, [độ chắc của Whisper 0..1, phần thời gian có tiếng người 0..1] (None = không xét nhạc).
    Trả về (spans giữ lại, [(bắt đầu, kết thúc, chữ, lý do)] đã bỏ)."""
    kept, dropped = [], []
    for n, (s, e, text) in enumerate(spans):
        covered = sum(max(0.0, min(e, b) - max(s, a)) for a, b, _ in cues)
        reason = None
        if covered / max(1e-6, e - s) < cover:               # chỉ những câu này mới được chèn vào kết quả
            if any(_echoes(s, e, text, c) for c in cues):
                reason = "nghe trùng câu sub bên cạnh"
            elif voice and n < len(voice) and not any(max(a - e, s - b) <= ECHO_GAP for a, b, _ in cues):
                sure, speech = voice[n]
                if sure < SURE and speech < QUIET:
                    reason = "nhạc hoặc tiếng ồn"
        if reason:
            dropped.append((s, e, text, reason))
        else:
            kept.append((s, e, text))
    return kept, dropped


# ---------------------------------------------------------------------------------------- quét video
def _crop_width(region):
    return min(1.0, max(WIDE, region["width"] / 100 + 0.02))


def _extract_frames(video, dest, fps, region, max_w=1920, start=0.0, length=None):
    """Tách các khung của riêng dải chứa sub (đã cắt, thu nhỏ) ra thư mục dest: f000001.jpg ...
    start/length (giây): chỉ lấy một đoạn của video."""
    top = max(0.0, region["top"] / 100 - 0.01)
    height = min(1.0 - top, region["height"] / 100 + 0.02)
    width = _crop_width(region)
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


def ocr_cues(video, region, log, prog, stop, fps=5.0, read=None, windows=None, start=0.0, length=None, details=None):
    """Đọc dải sub của video, trả về [(bắt đầu, kết thúc, chữ)]. region: dict(top, height, width) tính bằng %.
    windows: danh sách (từ_giây, đến_giây) chỉ quét trong đó (None = quét cả video). read: bộ đọc chữ.
    start/length (giây): chỉ đọc một đoạn; mốc trả về vẫn tính theo video gốc (windows thì tính trong đoạn).
    details: danh sách rỗng, nếu muốn nhận thông tin từng ký tự của mỗi câu (cue_chars), song song với kết quả."""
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
        middle = min(1.0, (region["width"] / 100 + 0.02) / _crop_width(region))     # phần giữa dải, đúng bề ngang dò được
        for i, fp in enumerate(frames):
            if stop.is_set():
                raise Stopped()
            if not want[i]:
                texts.append("")
                prev_small = None
                continue
            image = Image.open(fp)
            w, h = image.size                       # sub canh giữa nên câu đổi thì phần giữa đổi: chỉ so phần giữa
            small = np.asarray(image.convert("L").crop((int(w * (1 - middle) / 2), 0, int(w * (1 + middle) / 2), h))
                               .resize((64, 16)), dtype=np.float32)
            if prev_small is not None and float(np.abs(small - prev_small).mean()) < UNCHANGED:
                text, reused = prev_text, reused + 1       # hình gần như đứng yên: không cần đọc lại
            else:
                text = _frame_text(read(fp), w)
            texts.append(text)
            prev_small, prev_text = small, text
            done += 1
            if done % 10 == 0:
                prog(done, max(1, todo))
        prog(todo, max(1, todo))
        log(f"   (dùng lại kết quả cho {reused} khung hình không đổi)")
        cues = group_cues(texts, fps, duration)
        if details is not None:
            store = getattr(read, "chars", {})
            details += [cue_chars(text, store) for _, _, text in cues]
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
        texts = one_script([c[2] for c in cues])[0]
        cues = [(a, b, t) for (a, b, _), t in zip(cues, texts)]
        srt.parent.mkdir(parents=True, exist_ok=True)
        write_srt(cues, srt)
        log(f"   -> {srt.name} ({len(cues)} câu, mất {fmt_duration(time.time() - t0)})")
        done += 1
    return f"Xong {done} file phụ đề (mốc thời gian theo sub gốc trên hình)."
