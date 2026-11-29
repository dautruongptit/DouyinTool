"""Ghép các bước lại thành một lần bấm: tải video từ link -> đóng watermark (và video nền nếu có)."""
import shutil
from pathlib import Path

from .common import Stopped
from .compile import run_compile, video_size
from .douyin import download_items, fetch_videos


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
        download_items(dict(out=str(src), thumbs=False, info=False, sleep=1.0), res, log, prog, stop)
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
