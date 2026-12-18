"""Ghép các bước lại thành một lần bấm: tải video từ link -> đóng watermark (và video nền nếu có)."""
import shutil
import tempfile
from pathlib import Path

from .common import Stopped
from .compile import detect_cn_region, ensure_rapidocr, read_srt, run_compile, srt_mismatch, video_size
from .compile import fit_size, has_text, line_fit_size, sub_font, textless_cues, textless_report
from .douyin import download_items, fetch_videos
from .hybridsub import run_hybrid
from .introcard import resolve_card
from .openfiles import require_closed
from .phieu import note
from .translate import backup
from .voiceover import DUCK, list_voices, run_voiceover, speakable
from .workspace import name_for, places


def link_to_watermarked(cfg, log, prog, stop, wait_user):
    """cfg: text (các link), work (thư mục TẠM), profile, channel, hidden, wm, bg (dict|None), size ('auto'|WxH), crf.
    Video tải từ Douyin chỉ nằm tạm trong work/ và bị xoá ngay sau khi đóng watermark; chỉ còn video đã xử lý
    ở work/out/. Trả về (danh sách file đã xử lý, danh sách ID không lấy được)."""
    work = Path(cfg["work"])
    src, out_dir = work / "src", work / "out"
    src.mkdir(parents=True, exist_ok=True)
    out_dir.mkdir(parents=True, exist_ok=True)
    try:
        res = fetch_videos(cfg, log, prog, wait_user, stop)
        if not res["items"]:
            raise RuntimeError("Không lấy được video nào từ các link này (kiểm tra đăng nhập Douyin).")
        download_items(dict(out=str(src), thumbs=True, info=False, sleep=1.0), res, log, prog, stop)
        videos = sorted(src.glob("*.mp4"))
        if not videos:
            raise RuntimeError("Lấy được thông tin nhưng không tải được file video. Thử lại sau.")
        done = []
        for n, video in enumerate(videos, 1):
            if stop.is_set():
                raise Stopped()
            log(f"Đóng watermark {n}/{len(videos)}: {video.name}")
            size = cfg.get("size") or "auto"
            if size == "auto":
                size = "%dx%d" % video_size(video)
            out = out_dir / f"{video.stem[:80].strip()}_wm.mp4"
            run_compile(dict(folder=str(video), out=str(out), target=10 ** 9, tol=0.15, order="oldest", size=size,
                             fps=30, exact=False, crf=int(cfg.get("crf", 23)), wm=dict(cfg["wm"]), bg=cfg.get("bg")),
                        log, prog, stop)
            video.unlink()
            done.append(out)
        return done, res["failed"]
    finally:
        shutil.rmtree(src, ignore_errors=True)  # không giữ video gốc trên máy chủ


def add_watermark(src, out, text, log, prog, stop, crf=23, style="chay"):
    """Đóng watermark CHỮ di chuyển lên 1 video, giữ nguyên khung hình. Cách chạy, tốc độ, độ đậm giống watermark
    "nimokids" của tool; cỡ chữ và lề tính theo video (44px / lề 30px ứng với cạnh ngắn 1080px)."""
    w, h = video_size(src)
    k = min(w, h) / 1080
    static = style == "chim"             # "chim": đứng yên giữa phía dưới, chuyển màu; "chay": di chuyển như nimokids
    run_compile(dict(folder=str(src), out=str(out), target=10 ** 9, tol=0.15, order="oldest", size=f"{w}x{h}", fps=30,
                     exact=False, crf=crf,
                     wm=dict(mode="static" if static else "text", text=text, font=None,
                             fontsize=max(18, round((42 if static else 44) * k)), logo="", logo_h=110,
                             opacity=0.35, speed=0.15, margin=max(10, round(30 * k)))),
                log, prog, stop)
    return Path(out)


# ---------------------------------------------------------------------- video -> phụ đề tiếng Trung khớp sub gốc
def zh_srt_path(video):
    """File phụ đề tiếng Trung của 1 video: subtitles/<tên video>.srt cạnh video."""
    video = Path(video)
    return video.parent / "subtitles" / f"{video.stem}.srt"


def zh_sub(cfg, log, prog, stop):
    """Tạo phụ đề tiếng Trung khớp sub gốc (Whisper + OCR) cho 1 video -> subtitles/<tên video>.srt, bản cũ giữ .bak.
    cfg: video, model, out (file .srt đích khác, vd trong thư mục chung của video), only_screen (bỏ câu không có chữ
    trên hình: lời hát, nhạc nền). Trả về (file .srt, thông báo)."""
    video = Path(cfg["video"])
    if not video.is_file():
        raise RuntimeError("Không thấy video.")
    out = Path(cfg["out"]) if cfg.get("out") else zh_srt_path(video)
    out.parent.mkdir(exist_ok=True)
    old = backup(out)
    if old:
        log(f"Phụ đề tiếng Trung cũ được giữ ở: {old.name}")
    message = run_hybrid(dict(src=str(video), out=str(out), model=cfg["model"], lang="zh",
                              only_screen=bool(cfg.get("only_screen"))), log, prog, stop)
    if out.is_file():
        note(out, f"Tạo sub tiếng Trung (khớp chữ trên hình): {out.name}")
    return out, message


# ---------------------------------------------------------------------- video + file .vi.srt -> sub Việt / thuyết minh
SUB_STYLES = {"den": "Chữ trắng, nền đen", "vang": "Chữ vàng viền đen, làm mờ chữ Trung"}
YELLOW = "&H002AFAF3"          # màu chữ ASS (&HAABBGGRR): vàng chanh #F3FA2A, đo từ ảnh sub TikTok mẫu
YELLOW_OUTLINE = 0.04          # viền đen MỎNG: chừng này lần cỡ chữ (~8% chiều cao chữ hoa, như ảnh mẫu)
STYLE_SCALE = {"den": 1.0, "vang": 1.2}   # tự chọn cỡ chữ: kiểu vàng không có nền, font hẹp -> chữ to hơn chút


def style_fit_size(height, style="den", line=None, font=None):
    """Cỡ chữ tự chọn vừa dòng chữ Trung cho kiểu sub `style`. Biết cỡ thật 1 dòng chữ Trung (`line`, %, máy dò) thì
    tính theo nó và theo font (chính xác); không thì ước theo vùng `height` (đặt tay)."""
    if line:
        return line_fit_size(line, sub_font(dict(font=font)) or "")
    return fit_size(height, STYLE_SCALE.get(style, 1.0))


def vsub_cfg(video, out, srt_folder, top=88.0, height=9.0, size=5.0, wm_text="nimokids", font=None, bg=100, blur=False,
             auto_size=False, style="den", zh_width=None, line=None, mid=None, cx=None):
    """Cấu hình run_compile để chèn sub Việt đè lên dòng chữ Trung của 1 video, giữ nguyên khung hình.
    srt_folder chứa <tên video>.vi.srt. top/height/size tính bằng % chiều cao; wm_text rỗng = không watermark;
    font: file .ttf cho chữ phụ đề (None = font mặc định); bg: độ đậm (%) nền đen bo góc sau chữ Việt, 0 = không nền;
    blur: làm mờ chữ Trung (bám theo từng câu); auto_size: bỏ qua `size`, tự chọn cỡ chữ để chữ Việt và nền đen
    vừa khít dòng chữ Trung (theo `height`); style: "den" (chữ trắng, nền đen) | "vang" (chữ vàng viền đen dày, không
    nền, làm mờ chữ Trung: bỏ qua bg / blur); zh_width: bề ngang dòng chữ Trung (%, như tool dò ra) để dải làm mờ che
    hết chữ Trung dù câu Việt ngắn; line / mid: chiều cao và tâm THẬT của 1 dòng chữ Trung (%, máy dò): nền / dải mờ
    che đúng dòng đó và cỡ chữ tự chọn theo nó."""
    if auto_size:
        size = style_fit_size(height, style, line, font)
    yellow = style == "vang"
    if yellow:
        bg, blur = 0, True
    w, h = video_size(video)
    text = (wm_text or "").strip()
    return dict(folder=str(video), out=str(out), target=10 ** 9, tol=0.15, order="oldest", size=f"{w}x{h}", fps=30,
                exact=False, crf=21,
                wm=dict(mode="text" if text else "none", text=text, font=None, fontsize=max(12, int(h * 0.041)), logo="",
                        logo_h=110, opacity=0.35, speed=0.15, margin=30),
                cover=dict(top=float(top), height=float(height), width=100.0, style="blur" if blur else "none", fit=True,
                           pad=0.5, min_width=float(zh_width or 0) if blur else 0.0,
                           **({"line": float(line), "mid": float(mid), "cx": float(cx or 50)} if line and mid else {})),
                vsub=dict(folder=str(srt_folder), size=float(size), font=font, bg=min(100.0, max(0.0, float(bg))) / 100,
                          zh=known_zh(video) if line else [],     # lời chữ Trung: nền / dải mờ rộng bằng câu chữ Trung
                          **(dict(color=YELLOW, outline=YELLOW_OUTLINE) if yellow else {})),
                titles=None)


def card_cfg(video, out, card):
    """Cấu hình run_compile CHỈ thay thẻ chữ mở đầu bằng ảnh (không sub, không watermark)."""
    c = vsub_cfg(video, out, Path(out).parent, wm_text="")
    c.update(cover=None, vsub=None, intro=card)
    return c


def known_zh(video):
    """Các câu của sub tiếng Trung đã có cho video (thư mục riêng của video hoặc subtitles/), rỗng nếu chưa có."""
    for srt in (places(video)["zh"], zh_srt_path(video)):
        if srt.is_file():
            return read_srt(srt)
    return []


def find_region(video, log, stop):
    """Dò vị trí dòng chữ Trung in sẵn -> dict(top, height) theo % chiều cao, hoặc None nếu không thấy.
    Đã có sub tiếng Trung thì dùng nó để tìm đúng dòng chữ trên hình."""
    if not ensure_rapidocr(log):
        return None
    r = detect_cn_region([Path(video)], log, stop, hints=known_zh(video))
    if not r:
        log("Không dò thấy dòng chữ Trung: dùng vị trí đã đặt trong ô.")
        return None
    region = dict(top=float(r["top"]), height=float(r["height"]), zh_width=float(r.get("width") or 0),
                  line=r.get("line"), mid=r.get("mid"), cx=r.get("cx"))
    log(f"Chữ Trung ở {region['top']:g}% → {region['top'] + region['height']:.1f}% chiều cao.")
    return region


def sub_outputs(video, out_dir):
    """Tên file xuất của 3 kiểu: chỉ sub, chỉ thuyết minh, cả hai (video kiểu mới: <gốc>_vi_<tên>.mp4...)."""
    d = Path(out_dir)
    return {key: d / name_for(video, kind).name for key, kind in (("sub", "vi"), ("dub", "thuyetminh"),
                                                                    ("both", "vi_thuyetminh"))}


def sub_video(cfg, log, prog, stop):
    """1 video + 1 file phụ đề tiếng Việt -> video chèn sub và/hoặc video thuyết minh.
    cfg: video, srt, out_dir, burn (chèn sub), auto_region (tự dò vị trí chữ Trung), top, height, size,
    auto_size (tự chọn cỡ chữ vừa dòng chữ Trung, bỏ qua size), sub_style ("den" | "vang", xem vsub_cfg), zh_width,
    font, bg, blur, wm_text,
    dub (lồng tiếng), voice, models, duck (0..1), intro (None, hoặc dict(image, start, end, fade_in, fade_out): thay thẻ
    chữ Trung mở đầu bằng ảnh; start / end = None thì tự dò).
    Chỉ burn -> <tên>_vi.mp4; chỉ dub -> <tên>_thuyetminh.mp4 (giữ nguyên hình); cả hai -> MỘT file
    <tên>_vi_thuyetminh.mp4 (chèn sub vào file trung gian ở thư mục tạm rồi lồng tiếng). Trả về file đã tạo."""
    video, srt = Path(cfg["video"]), Path(cfg["srt"])
    burn, dub = bool(cfg.get("burn")), bool(cfg.get("dub"))
    if not (burn or dub):
        raise RuntimeError("Chọn ít nhất một việc: chèn sub Việt hoặc lồng thuyết minh.")
    if not video.is_file():
        raise RuntimeError("Không thấy video.")
    cues = read_srt(srt)
    if not cues:
        raise RuntimeError("Không đọc được câu nào trong file phụ đề. Cần file .srt có mốc thời gian.")
    bad, total = textless_cues(srt)
    if not any(has_text(t) for _, _, t in cues):
        raise RuntimeError("Không xử lý được: file phụ đề không có câu nào là chữ.\n\n" + textless_report(bad, total, 15))
    if dub:                                          # báo thiếu giọng NGAY, đừng để chèn sub xong mới báo
        if cfg.get("voice") not in list_voices(cfg.get("models")):
            raise RuntimeError("Chưa có giọng đọc: mỗi giọng cần 2 file <tên>.onnx và <tên>.onnx.json trong thư mục giọng.")
        if not any(speakable(t) for _, _, t in cues):
            raise RuntimeError("File phụ đề không có câu tiếng Việt nào để đọc (có thể chưa dịch).")
    out_dir = Path(cfg["out_dir"])
    out_dir.mkdir(parents=True, exist_ok=True)
    outs = sub_outputs(video, out_dir)
    final = outs["both" if burn and dub else ("sub" if burn else "dub")]
    require_closed(final, log)                       # video cũ đang mở: đóng trình xem video NGAY, đừng làm xong mới biết
    card = resolve_card(video, cfg["intro"], log, stop) if cfg.get("intro") else None   # dò trước khi xử lý lâu
    subs = Path(tempfile.mkdtemp(prefix="douyin_tool_vs_"))
    try:
        own = subs / f"{video.stem}.vi.srt"
        shutil.copyfile(srt, own)
        log(f"Phụ đề: {len(cues)} câu.")
        if bad:                                      # vẫn xuất; các câu này được bỏ qua và báo rõ
            log(textless_report(bad, total))
        zh = known_zh(video)
        if zh:
            warning = srt_mismatch(zh, cues)
            if warning:
                log(f"CẢNH BÁO: {warning}")
        source = video
        split = 600 if (burn or card) and dub else 1000
        quiet = (lambda m: None if m.startswith("XONG:") else log(m)) if dub else log       # khỏi báo tên file trung gian
        if burn:
            out = subs / "co_sub.mp4" if dub else final            # còn lồng tiếng thì đây chỉ là file trung gian
            if cfg.get("auto_region"):
                found = find_region(video, log, stop)
                if found:
                    cfg = {**cfg, **found}
            if cfg.get("auto_size"):
                log(f"Cỡ chữ sub tự chọn vừa dòng chữ Trung: {style_fit_size(cfg.get('height', 9.0), cfg.get('sub_style', 'den'), cfg.get('line'), cfg.get('font')):g}% chiều cao"
                    + (f" (dòng chữ Trung cao {cfg['line']:g}%)." if cfg.get("line") else "."))
            log("Chèn phụ đề tiếng Việt...")
            c = vsub_cfg(video, out, subs, cfg.get("top", 88.0), cfg.get("height", 9.0), cfg.get("size", 5.0),
                         cfg.get("wm_text", ""), cfg.get("font"), cfg.get("bg", 100), cfg.get("blur", False),
                         cfg.get("auto_size", False), cfg.get("sub_style", "den"), cfg.get("zh_width"),
                         cfg.get("line"), cfg.get("mid"), cfg.get("cx"))
            run_compile(dict(c, intro=card), quiet, lambda v, m: prog(int(split * v / max(1, m)), 1000), stop)
            source = out
        elif card:                                                 # chỉ thuyết minh: vẫn phải dựng lại hình để đè ảnh
            out = subs / "co_anh.mp4"
            log("Dựng lại hình với ảnh thay thẻ chữ...")
            run_compile(card_cfg(video, out, card), quiet, lambda v, m: prog(int(split * v / max(1, m)), 1000), stop)
            source = out
        if dub:
            base = split if source != video else 0
            log("Lồng thuyết minh...")
            run_voiceover(dict(video=str(source), srt=str(own), out=str(final), voice=cfg["voice"], models=cfg.get("models"),
                               duck=cfg.get("duck", DUCK)), log,
                          lambda v, m: prog(base + int((1000 - base) * v / max(1, m)), 1000), stop)
        made = [final]
        what = [f"chèn sub Việt ({SUB_STYLES.get(cfg.get('sub_style', 'den'), 'chữ trắng, nền đen').lower()})"] if burn else []
        what += [f"thuyết minh giọng {cfg.get('voice')}"] if dub else []
        what += ["thay thẻ chữ mở đầu bằng ảnh"] if card else []
        note(final, f"Xuất {final.name}: {', '.join(what)}, sub {srt.name}")
        prog(1000, 1000)
        return made
    finally:
        shutil.rmtree(subs, ignore_errors=True)

