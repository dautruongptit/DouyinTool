"""Làm hàng loạt: chuẩn bị nhiều video (gom thư mục, tạo sub tiếng Trung, dò thẻ chữ, dịch) rồi xuất cả loạt.
Một video lỗi thì ghi lại và làm tiếp video sau. Không có giao diện."""
from pathlib import Path

from . import introcard, openfiles, workspace
from .music import mix
from .common import Stopped
from .compile import textless_cues
from .pipeline import sub_outputs, sub_video, zh_sub
from .review import load_rows, problem
from .translate import run_translate

MUSIC_DIR = "video_nhac"                 # video đã thay nhạc nằm trong thư mục này, cạnh video gốc
SKIP_DIRS = {"sub_viet", "subtitles", "the_chu", "thumbnails", MUSIC_DIR}
BLOCKED = "429"                    # Google chặn: thôi dịch các video còn lại, đừng gửi thêm


def find_videos(folder, depth=3):
    """Mọi video nguồn trong thư mục (kể cả thư mục kênh và thư mục riêng của video bên trong), bỏ video đã xuất."""
    found = []

    def walk(d, left):
        for p in sorted(d.iterdir()):
            if p.is_dir():
                if left > 0 and p.name not in SKIP_DIRS:
                    walk(p, left - 1)
            elif (p.suffix.lower() in workspace.VIDEO_EXT and not workspace.is_output(p)
                    and not p.stem.endswith(".part")):
                found.append(p)

    walk(Path(folder), depth)
    return found


def state(video):
    """Tình trạng một video: dict(exists, zh, vi, bad (số câu sub Việt có vấn đề), card, card_vi, outputs (kiểu đã xuất))."""
    video = Path(video)
    if not video.is_file():
        return dict(exists=False, zh=False, vi=False, bad=0, card=False, card_vi=False, outputs=[])
    at = workspace.places(video)
    vi = at["vi"].is_file()
    bad = sum(1 for r in load_rows(at["zh"], at["vi"]) if problem(r)) if vi else 0
    return dict(exists=True, zh=at["zh"].is_file(), vi=vi, bad=bad, card=at["card"].is_file(),
                card_vi=workspace.card_image(video) is not None,
                outputs=[k for k, f in sub_outputs(video, at["out_dir"]).items() if f.is_file()])


def prepare_one(video, opts, log, prog, stop):
    """Gom thư mục, tạo sub Trung (nếu chưa có), cắt ảnh thẻ mở đầu, dịch (nếu chọn và chưa có sub Việt).
    opts: model, translate (bool), only_screen (bool, xem pipeline.zh_sub). -> dict(video (đường dẫn mới), note, blocked (Google đang chặn))."""
    video, _ = workspace.organize(video, log)
    at = workspace.places(video)
    notes, blocked = [], False
    if not at["zh"].is_file():
        zh_sub(dict(video=str(video), model=opts["model"], out=str(at["zh"]), only_screen=opts.get("only_screen")), log,
               lambda v, m: prog(int(800 * v / max(1, m)), 1000), stop)
    if not at["card"].is_file():
        try:
            found = introcard.find_card(video, log, stop)
            if found:
                introcard.save_card(video, at["card"], found, log)
        except Stopped:
            raise
        except Exception as e:                                   # dò thẻ lỗi không làm hỏng phần phụ đề
            log(f"Bỏ qua dò thẻ chữ mở đầu: {e}")
    prog(850, 1000)
    if not at["vi"].is_file():
        if not opts.get("translate"):
            notes.append("chờ sub tiếng Việt")
        else:
            try:
                run_translate(dict(src=str(at["zh"]), dst=str(at["vi"]), method="google"), log,
                              lambda v, m: prog(850 + int(150 * v / max(1, m)), 1000), stop)
            except Stopped:
                raise
            except Exception as e:
                blocked = BLOCKED in str(e)
                notes.append("Google đang chặn, chưa dịch" if blocked else f"chưa dịch được: {e}")
                log(f"Chưa dịch được: {e}")
    prog(1000, 1000)
    return dict(video=video, note="; ".join(notes) or "sẵn sàng soát", blocked=blocked)


def export_one(video, opts, log, prog, stop):
    """Xuất một video theo opts (burn, dub, overwrite và các tùy chọn của pipeline.sub_video).
    Có ảnh thẻ đã dịch (…_the_vi) thì thay vào thẻ mở đầu. -> dict(video, note, skipped)."""
    video = Path(video)

    def skipped(why):
        log(f"Bỏ qua: {why}")
        return dict(video=video, note=f"bỏ qua: {why}", skipped=True)

    if not video.is_file():
        return skipped("không thấy video")
    video, _ = workspace.organize(video, log)
    at = workspace.places(video)
    if not at["vi"].is_file():
        return skipped("chưa có sub tiếng Việt")
    burn, dub = bool(opts.get("burn")), bool(opts.get("dub"))
    final = sub_outputs(video, at["out_dir"])["both" if burn and dub else ("sub" if burn else "dub")]
    if final.exists() and not opts.get("overwrite"):
        return skipped("đã xuất rồi")
    notes, intro = [], None
    image = workspace.card_image(video)
    if image:
        found = introcard.find_card(video, log, stop)
        if found:
            intro = dict(image=str(image), start=found["start"], end=found["end"], fade_in=found["fade_in"],
                         fade_out=found["fade_out"])
        else:
            notes.append("không dò ra thẻ chữ nên chưa chèn ảnh dịch")
    elif at["card"].is_file():
        notes.append("giữ thẻ chữ Trung (chưa có ảnh dịch)")
    bad, _ = textless_cues(at["vi"])
    if bad:
        notes.append(f"{len(bad)} câu không phải chữ bị bỏ qua")
    cfg = {k: v for k, v in opts.items() if k != "overwrite"}
    cfg.update(video=str(video), srt=str(at["vi"]), out_dir=str(at["out_dir"]), intro=intro)
    made = sub_video(cfg, log, prog, stop)[-1]
    return dict(video=video, note="; ".join([f"đã xuất {made.name[-24:]}"] + notes), skipped=False)


def music_one(video, opts, log, prog, stop):
    """Bỏ hẳn âm thanh gốc của video và thay bằng nhạc `opts["music"]` (độc lập với sub / thuyết minh). Nhạc khớp đúng dòng
    thời gian: dài thì cắt, ngắn thì lặp, hết video là hết nhạc. Video gốc giữ nguyên; bản mới ghi vào
    <thư mục video>/video_nhac/<tên video>.mp4. opts: music (bắt buộc), music_volume (0-200), overwrite.
    -> dict(video, note, skipped)."""
    video = Path(video)

    def skipped(why):
        log(f"Bỏ qua: {why}")
        return dict(video=video, note=f"bỏ qua: {why}", skipped=True)

    track = Path(opts["music"]) if opts.get("music") else None
    if not track:
        return skipped("chưa chọn nhạc")
    if not track.is_file():
        return skipped(f"không thấy file nhạc {track.name}")
    if not video.is_file():
        return skipped("không thấy video")
    out = video.parent / MUSIC_DIR / f"{video.stem}.mp4"
    if out.exists() and not opts.get("overwrite"):
        return skipped("đã thay nhạc rồi")
    out.parent.mkdir(exist_ok=True)
    part = out.with_name(out.stem + ".part.mp4")
    try:
        mix(video, track, part, opts.get("music_volume", 100), log, replace=True)
        openfiles.finish_file(part, out, log, stop)
    finally:
        if part.exists() and not stop.is_set():
            part.unlink()
    prog(1, 1)
    return dict(video=video, note=f"đã thay nhạc: {track.stem} -> {MUSIC_DIR}/{out.name}", skipped=False)


def run(videos, one, opts, log, prog, stop, on_item=None, organize=True):
    """Chạy `one` (prepare_one / export_one / music_one) lần lượt. on_item(vị trí, video cũ, kết quả) sau mỗi video.
    organize=False: không gom video vào thư mục riêng (việc thay nhạc không đụng tới vị trí video).
    -> danh sách kết quả dict(video, note, error)."""
    results, opts = [], dict(opts)
    for i, video in enumerate(videos):
        if stop.is_set():
            raise Stopped()
        log(f"=== Video {i + 1}/{len(videos)}: {Path(video).name} ===")

        def step(value, total, i=i):
            prog(int(1000 * (i + value / max(1, total)) / len(videos)), 1000)

        at = Path(video)
        try:
            if organize and at.is_file():                    # gom trước: lỗi sau đó vẫn biết video đang nằm ở đâu
                at, _ = workspace.organize(at, log)
            result = dict(one(at, opts, log, step, stop), error=False)
        except Stopped:
            raise
        except Exception as e:
            log(f"LỖI video {i + 1}: {e}")
            result = dict(video=at, note=f"LỖI: {str(e).splitlines()[0][:120]}", error=True)
        if result.get("blocked"):
            opts["translate"] = False
            log("Google đang chặn: các video còn lại chỉ tạo sub tiếng Trung, không gửi thêm yêu cầu dịch.")
        results.append(result)
        if on_item:
            on_item(i, Path(video), result)
        prog(int(1000 * (i + 1) / len(videos)), 1000)
    return results


def summary(results):
    errors = sum(1 for r in results if r["error"])
    skipped = sum(1 for r in results if r.get("skipped"))
    text = f"Xong {len(results) - errors - skipped}/{len(results)} video"
    if skipped:
        text += f", bỏ qua {skipped}"
    if errors:
        text += f", lỗi {errors}"
    return text + "."
