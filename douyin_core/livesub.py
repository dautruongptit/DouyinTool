"""Sub Việt ĐỌC TRƯỚC cho extension trình duyệt: người dùng mở một video Douyin, máy chủ tải video đó về,
đọc dải sub chữ Trung in sẵn trên hình theo TỪNG ĐOẠN, dịch rồi trả dần, để người xem không phải chờ cả video.

Không chứa giao diện. Dùng lại: douyin (tải), compile.detect_cn_region (tìm dải sub), hardsub.ocr_cues (đọc chữ),
translate (dịch). Video tải về chỉ nằm trong thư mục tạm và bị xoá ngay khi xong.
"""
import shutil
import time
from pathlib import Path

from . import hardsub, translate
from .common import Stopped, fmt_duration, fmt_time, probe
from .compile import detect_cn_region, ensure_rapidocr
from .douyin import download_items, fetch_videos, parse_video_links

FIRST_CHUNK = 15.0          # đoạn đầu ngắn để sub đầu tiên hiện sớm
CHUNK = 30.0
FPS = 3.0                   # số khung/giây đem đọc chữ
TRANSLATORS = ("google", "claude")


def video_id(link):
    """ID video trong một link Douyin (phải đúng 1 video), không có thì None."""
    ids, _ = parse_video_links(link)
    return ids[0] if len(ids) == 1 else None


def video_link(vid):
    return f"https://www.douyin.com/video/{vid}"


def split_tail(cues, start, end, duration):
    """Câu còn đang hiện ở cuối đoạn thì để đoạn sau đọc lại cho trọn câu.
    Trả (các câu dùng được, mốc bắt đầu đoạn sau)."""
    if cues and end < duration - 0.3:
        a, b, _ = cues[-1]
        if b >= end - 0.5 and a > start + 1.0:          # câu dài hơn cả đoạn thì lấy luôn, tránh lặp mãi
            return cues[:-1], a
    return cues, end


def translate_cues(cues, method, log, stop, api_key=None, history=()):
    """[(bắt đầu, kết thúc, chữ Trung)] -> câu tiếng Việt, cùng số lượng và thứ tự."""
    texts = [" ".join(t.split()) for _, _, t in cues]
    quiet = lambda *a: None
    if not texts:
        return []
    if method == "claude":
        return translate.claude_translate(texts, log, quiet, stop, api_key=api_key, history=history)
    return translate.google_translate(texts, log, quiet, stop)


def sub_chunks(video, method, log, prog, stop, publish, api_key=None, fps=FPS, read=None):
    """Đọc + dịch một video theo từng đoạn. publish(dict) được gọi khi biết dải sub và sau mỗi đoạn, với
    {"duration", "region", "ready_until": đã xong đến giây nào, "cues": [câu MỚI {a, b, zh, vi}]}.
    Trả về tổng số câu."""
    info = probe(video)
    if not info:
        raise RuntimeError("File video tải về bị hỏng, thử lại.")
    duration = info[0]
    read = read or hardsub.default_reader(log)
    log("Tìm dải phụ đề chữ Trung trên hình...")
    region = detect_cn_region([Path(video)], log, stop, ocr=read)
    if not region:
        raise RuntimeError("Video này không có sub chữ Trung in sẵn trên hình, bản thử chưa hỗ trợ.")
    region = {k: region[k] for k in ("top", "height", "width")}
    log(f"Dải sub: {region['top']:g}% → {region['top'] + region['height']:.1f}% chiều cao khung hình.")
    publish(dict(duration=duration, region=region, ready_until=0.0, cues=[]))
    pos, size, total, history = 0.0, FIRST_CHUNK, 0, []
    started = time.time()
    while pos < duration - 0.3:
        if stop.is_set():
            raise Stopped()
        end = min(duration, pos + size)
        if duration - end < 5.0:                        # đoạn đuôi quá ngắn thì gộp luôn vào đoạn này
            end = duration
        t0 = time.time()
        cues = hardsub.ocr_cues(video, region, lambda m: None, lambda *a: None, stop, fps=fps, read=read,
                                start=pos, length=end - pos)
        cues, following = split_tail(cues, pos, end, duration)
        t_read = time.time() - t0
        vi = translate_cues(cues, method, log, stop, api_key=api_key, history=history)
        history = (history + [(c[2], v) for c, v in zip(cues, vi)])[-5:]
        total += len(cues)
        publish(dict(duration=duration, region=region, ready_until=following,
                     cues=[dict(a=a, b=b, zh=zh, vi=v) for (a, b, zh), v in zip(cues, vi)]))
        took = max(0.01, time.time() - t0)
        log(f"Đoạn {fmt_time(pos)}–{fmt_time(end)}: {len(cues)} câu, mất {took:.1f} giây "
            f"(đọc chữ {t_read:.1f}), nhanh gấp {(following - pos) / took:.1f} lần tốc độ phát.")
        prog(int(1000 * following / duration), 1000)
        pos, size = following, CHUNK
    log(f"Đọc và dịch cả video ({fmt_time(duration)}) mất {fmt_duration(time.time() - started)}.")
    return total


def run_livesub(cfg, log, prog, stop, wait_user, publish):
    """cfg: video_id, work (thư mục TẠM, sẽ bị xoá), profile, channel, hidden, translator ('google'|'claude'),
    api_key. publish: xem sub_chunks. Trả về thông báo kết quả."""
    method = cfg.get("translator") or "google"
    if method not in TRANSLATORS:
        raise RuntimeError("Cách dịch không hợp lệ.")
    if not ensure_rapidocr(log):
        raise RuntimeError("Thiếu thư viện nhận dạng chữ trên máy chủ.")
    work = Path(cfg["work"])
    work.mkdir(parents=True, exist_ok=True)
    started = time.time()
    try:
        log("Bước 1: tải video về máy chủ...")
        res = fetch_videos(dict(text=video_link(cfg["video_id"]), profile=cfg["profile"], channel=cfg.get("channel"),
                                hidden=cfg.get("hidden", True)), log, prog, wait_user, stop)
        if not res["items"]:
            raise RuntimeError("Không lấy được video này (video riêng tư/đã gỡ, hoặc Douyin bắt đăng nhập: "
                               "mở web, bấm 'Màn hình Chrome' để kiểm tra).")
        download_items(dict(out=str(work), thumbs=False, info=False, sleep=0.5), res, log, prog, stop)
        videos = sorted(work.glob("*.mp4"))
        if not videos:
            raise RuntimeError("Lấy được thông tin nhưng không tải được file video. Thử lại sau.")
        log(f"Tải xong sau {fmt_duration(time.time() - started)}.")
        log(f"Bước 2: đọc sub trên hình và dịch bằng {'API Claude' if method == 'claude' else 'Google Translate'} "
            "(lời thoại được gửi ra dịch vụ dịch)...")
        prog(0, 1000)
        total = sub_chunks(videos[0], method, log, prog, stop, publish, api_key=cfg.get("api_key") or None)
        return f"Xong: {total} câu phụ đề tiếng Việt, mất {fmt_duration(time.time() - started)} tính cả tải."
    finally:
        shutil.rmtree(work, ignore_errors=True)
