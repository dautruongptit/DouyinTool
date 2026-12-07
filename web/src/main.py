"""Bản web Douyin Tool (FastAPI).

Phục vụ giao diện + REST API + job nền + proxy noVNC trong cùng một tiến trình.
Nghiệp vụ gọi thẳng vào douyin_core (không chép code).
"""
import asyncio
import base64
import io
import json
import os
import re
import shutil
import tempfile
import threading
import time
import zipfile
from datetime import datetime
from pathlib import Path

from fastapi import FastAPI, HTTPException, Request, WebSocket
from fastapi.responses import FileResponse, HTMLResponse, JSONResponse, Response
from fastapi.staticfiles import StaticFiles
from fastapi.templating import Jinja2Templates
from starlette.routing import WebSocketRoute
from pydantic import BaseModel

from douyin_core import __version__, douyin
from douyin_core import compile as ncompile
from douyin_core import introcard, livesub, pipeline, subtitles, tiktokplan, translate, upload as nupload, voiceover

from . import auth, config, push, store, thumbs, tiktok, wm
from .jobs import manager
from .live import Busy, live

app = FastAPI(title="Douyin Tool (web)", version=__version__)
app.mount("/static", StaticFiles(directory=str(config.STATIC_DIR)), name="static")
if config.NOVNC_DIR.is_dir():
    app.mount("/novnc", StaticFiles(directory=str(config.NOVNC_DIR), html=True), name="novnc")
templates = Jinja2Templates(directory=str(config.TEMPLATES_DIR))
# MẶC ĐỊNH CHẶN: khách chỉ xem video; mọi chức năng khác (kể cả /novnc, /websockify) cần đăng nhập quản trị
gate = auth.Auth(config.APP_DIR, os.environ.get("ADMIN_USER", ""), os.environ.get("ADMIN_PASSWORD_HASH", ""))
app.add_middleware(auth.AuthGate, auth=gate)
store.clean_temp(0)               # khởi động lại thì dọn sạch file tạm cũ
store.ensure_default_folders()
notifier = push.Push(config.APP_DIR)
marker = wm.Marker(config.APP_DIR / "wm")
push.FolderWatcher(config.MEDIA_DIR / "em_be", config.APP_DIR / "em_be_seen.json", notifier).start()


# ----------------------------------------------------------------------------
# Mô hình request
# ----------------------------------------------------------------------------
class ListReq(BaseModel):
    url: str
    folder: str = ""
    limit: int = 0
    by_channel: bool = True      # mỗi kênh một thư mục con <tên kênh>_<ID kênh>_<username>


class DownloadReq(BaseModel):
    ids: list
    by_channel: bool = True


class LinksReq(BaseModel):
    text: str                     # mỗi dòng một link video
    folder: str = ""             # thư mục trong /data/media
    info_only: bool = False       # chỉ xem kênh đăng video, không tải gì
    by_channel: bool = True       # mỗi kênh một thư mục con <tên kênh>_<ID kênh>_<username>


class SubscribeReq(BaseModel):
    subscription: dict


class UnsubscribeReq(BaseModel):
    endpoint: str


class DeleteReq(BaseModel):
    rel: str                      # đường dẫn video trong /data/media


class Wm(BaseModel):
    mode: str = "text"            # text | logo | none
    text: str = "nimokids"
    fontsize: int = 44
    logo: str = ""               # tên file PNG trong /data/media
    logo_h: int = 110
    opacity: float = 0.35
    speed: float = 0.15


class LinkWmReq(BaseModel):
    text: str                     # mỗi dòng một link video
    bg: str = ""                 # video nền đã tải lên (đường dẫn trong media), để trống = không dùng
    bg_opacity: float = 0.35
    bg_scale: float = 0.85
    size: str = "auto"
    wm: Wm = Wm()


class ComposeReq(BaseModel):
    folder: str
    out: str = ""
    target_min: float = 10.0
    order: str = "oldest"        # oldest | newest | random
    size: str = "1920x1080"
    fps: int = 30
    exact: bool = False
    crf: int = 21
    wm: Wm = Wm()
    dry: bool = False


class SingleReq(BaseModel):
    video: str                    # đường dẫn trong /data/media
    bg: str = ""                 # video nền (để trống = không dùng)
    bg_opacity: float = 0.35
    bg_scale: float = 0.85
    size: str = "auto"            # auto = giữ khung video gốc
    crf: int = 23
    wm: Wm = Wm()


class SubReq(BaseModel):
    src_folder: str = ""
    src_file: str = ""
    model: str = config.DEFAULT_WHISPER_MODEL
    lang: str = "Tự nhận dạng"
    task: str = "Giữ nguyên lời nói"
    skip: bool = True
    txt: bool = False


class SubVideoReq(BaseModel):
    video: str                    # đường dẫn video trong /data/media (có sẵn hoặc vừa tải lên)
    srt: str                      # nội dung file .vi.srt, mã hoá base64 (giữ nguyên byte của file)
    burn: bool = True             # che chữ Trung + chèn sub Việt
    auto: bool = True             # tự dò vị trí chữ Trung (không dò được thì dùng top/height)
    top: float = 88.0             # dòng chữ Trung: từ mép trên (% chiều cao)
    height: float = 9.0
    size: float = 7.0             # cỡ chữ sub (% chiều cao)
    font: str = ""                # tên font trong ncompile.sub_fonts(); rỗng = mặc định
    bg: int = 100                 # độ đậm nền đen bo góc sau chữ Việt (%), 0 = không nền
    blur: bool = False            # làm mờ chữ Trung
    wm: str = ""                  # watermark chữ; rỗng = không
    dub: bool = True              # lồng thuyết minh
    voice: str = ""
    duck: int = 20                # phần tiếng gốc giữ lại khi đang đọc (%)
    card: str = ""                # ảnh thay thẻ chữ Trung mở đầu, base64; rỗng = không thay
    card_from: float | None = None   # thẻ chữ từ giây / đến giây; bỏ trống cả hai = tự dò
    card_to: float | None = None
    card_fade_in: float = 0.0     # giây mờ vào / mờ ra (lấy từ lần tự dò)
    card_fade_out: float = 0.0
    card_clean: bool = True       # xóa dấu ✦ (Gemini) ở góc ảnh thay thế


class VideoReq(BaseModel):
    video: str


class ZhSubReq(BaseModel):
    video: str                    # đường dẫn video trong /data/media
    model: str = config.DEFAULT_WHISPER_MODEL


class ExtSubReq(BaseModel):
    link: str                     # địa chỉ trang đang xem (douyin.com/video/<id> hoặc có modal_id=<id>)
    translator: str = "google"    # google | claude
    force: bool = False           # làm lại dù đã có kết quả


class ExtStopReq(BaseModel):
    id: str


# ----------------------------------------------------------------------------
# Tiện ích
# ----------------------------------------------------------------------------
def _folder_from_url(url: str) -> str:
    m = douyin.SEC_UID_RE.search(url or "")
    tail = m.group(0)[-10:] if m else "kenh"
    return "kenh_" + re.sub(r"[^0-9A-Za-z_\-]", "", tail)


def _busy_guard():
    if manager.busy():
        raise HTTPException(409, "Đang có việc chạy. Chờ xong hoặc bấm Dừng trước.")


# ----------------------------------------------------------------------------
# Trang + sức khỏe
# ----------------------------------------------------------------------------
@app.get("/", response_class=HTMLResponse)
def index(request: Request):
    if not request.scope.get("admin"):
        return view(request)
    s = store.load_settings()
    return templates.TemplateResponse(request, "index.html", {
        "version": __version__,
        "settings": s,
        "folders": store.list_media_folders(),
        "whisper_models": subtitles.WHISPER_MODELS,
        "spoken_langs": list(subtitles.SPOKEN_LANGS.keys()),
        "default_model": config.DEFAULT_WHISPER_MODEL,
    })


@app.get("/view", response_class=HTMLResponse)
def view(request: Request):
    return templates.TemplateResponse(request, "viewer.html", {"version": __version__})


@app.get("/login", response_class=HTMLResponse)
def login_page(request: Request):
    return templates.TemplateResponse(request, "login.html", {"version": __version__})


# ----------------------------------------------------------------------------
# Thông báo đẩy khi em_be có video mới (ai xem trang cũng đăng ký được)
# ----------------------------------------------------------------------------
@app.get("/sw.js")
def service_worker():
    # phải nằm ở gốc để quản được cả trang; no-cache để Cloudflare không giữ bản cũ
    return FileResponse(str(config.STATIC_DIR / "sw.js"), media_type="application/javascript",
                        headers={"Cache-Control": "no-cache"})


@app.get("/api/push/key")
def push_key():
    try:
        return {"key": notifier.public_key()}
    except ImportError:
        raise HTTPException(503, "Server chưa cài thư viện thông báo. Chạy: docker compose build")


@app.post("/api/push/subscribe")
def push_subscribe(req: SubscribeReq, request: Request):
    who = request.headers.get("cf-connecting-ip") or (request.client.host if request.client else "?")
    if notifier.too_many(who):
        raise HTTPException(429, "Đăng ký quá nhiều lần. Thử lại sau 1 giờ.")
    try:
        notifier.add(req.subscription, request.headers.get("origin", ""))
    except ValueError as e:
        raise HTTPException(400, str(e))
    try:
        sent = notifier.send("Đã bật thông báo", "Bạn sẽ được báo khi Em bé có video mới.",
                             only=str(req.subscription.get("endpoint", "")))
    except ImportError:
        raise HTTPException(503, "Server chưa cài thư viện thông báo. Chạy: docker compose build")
    return {"ok": True, "sent": sent}


@app.post("/api/push/unsubscribe")
def push_unsubscribe(req: UnsubscribeReq):
    notifier.remove(req.endpoint)
    return {"ok": True}


@app.get("/health")
def health():
    return {"status": "ok", "version": __version__}


@app.get("/api/folders")
def folders(request: Request):
    found = store.list_media_folders()
    if not request.scope.get("admin"):               # khách chỉ thấy thư mục công khai
        found = [f for f in found if f in store.DEFAULT_FOLDERS]
    return {"folders": found}


# ----------------------------------------------------------------------------
# Tab 1: tải Douyin
# ----------------------------------------------------------------------------
@app.post("/api/douyin/list")
def douyin_list(req: ListReq):
    _busy_guard()
    url, short = douyin.parse_channel_link(req.url)
    if not url and not short:
        if re.search(r"douyin\.com/video/\d+", req.url):
            raise HTTPException(400, "Đây là link của MỘT video. Mở video, bấm tên tác giả để vào trang kênh "
                                     "rồi copy link trang kênh (douyin.com/user/MS4wLjAB...).")
        raise HTTPException(400, "Không nhận ra link kênh. Dán link douyin.com/user/MS4wLjAB... hoặc v.douyin.com/...")

    folder = (req.folder or "").strip()
    if req.by_channel and re.fullmatch(r"kenh_[0-9A-Za-z_\-]{1,10}", folder):
        folder = ""                       # tên tự đặt theo mã kênh còn điền sẵn từ lần trước: coi như để trống
    auto = not folder
    folder = folder or _folder_from_url(url or "")
    out = store.safe_media_path(folder)
    cfg = dict(url=url, short=short, out=str(out), profile=str(config.BROWSER_PROFILE),
               channel=config.BROWSER_CHANNEL, limit=int(req.limit), sleep=2.0,
               thumbs=True, hidden=config.BROWSER_HIDDEN)

    def fn(job):
        res = douyin.collect_list(cfg, job.log, job.prog, job.wait_user, job.stop)
        if not res["items"]:
            raise RuntimeError("Không lấy được video nào. Mở 'Màn hình Chrome' kiểm tra đăng nhập rồi thử lại.")
        target, ch = out, res.get("channel")
        has_old = any(f.suffix.lower() in store.UPLOAD_EXT for d in douyin.video_dirs(out) for f in d.iterdir())
        if auto and req.by_channel and ch and ch["id"] and not has_old:     # đã có video ở thư mục cũ thì giữ chỗ đó
            # không tự chọn thư mục: kênh có luôn thư mục riêng ngay trong media, khỏi lồng thêm thư mục theo mã
            target = douyin.channel_dir(config.MEDIA_DIR, ch)
            target.mkdir(parents=True, exist_ok=True)
            if out != target and (out / "links.txt").is_file():
                (out / "links.txt").replace(target / "links.txt")
                if not any(out.iterdir()):
                    out.rmdir()
            job.log(f"Video của kênh này sẽ lưu vào thư mục: {target.name}")
        manager.last_result = res
        manager.last_list_items = res["items"]
        manager.last_channel_url = cfg.get("url")
        manager.last_out = str(target)
        store.update_settings(last_url=req.url, last_folder="" if auto and req.by_channel else folder)
        return f"Lấy danh sách xong: {len(res['items'])} video."

    if not manager.start("Lấy danh sách Douyin", fn):
        _busy_guard()
    return {"ok": True}


DEVICE_ONLY = "__device__"      # giá trị "thư mục" của tab 1b: chỉ tải về máy người dùng


@app.post("/api/douyin/links")
def douyin_links(req: LinksReq):
    """Tải video lẻ từ link: lấy thông tin rồi tải luôn (một lần bấm)."""
    _busy_guard()
    ids, shorts = douyin.parse_video_links(req.text)
    if not ids and not shorts:
        raise HTTPException(400, "Không thấy link video Douyin nào. Dán link douyin.com/video/<id>, link có "
                                 "modal_id=<id> hoặc v.douyin.com/...")
    if req.info_only:
        look_cfg = dict(text=req.text, profile=str(config.BROWSER_PROFILE), channel=config.BROWSER_CHANNEL,
                        hidden=config.BROWSER_HIDDEN)

        def look(job):
            res = douyin.fetch_videos(look_cfg, job.log, job.prog, job.wait_user, job.stop)
            if not res["items"]:
                raise RuntimeError("Không lấy được video nào từ các link này. Mở 'Màn hình Chrome' kiểm tra đăng nhập.")
            return {"message": f"Đã xem {len(res['items'])} video, không tải gì.",
                    "channels": douyin.channels_of(res["items"])}

        if not manager.start("Xem tên kênh", look):
            _busy_guard()
        return {"ok": True}
    folder = (req.folder or "").strip() or "video_le"
    device = folder == DEVICE_ONLY                   # chỉ tải về máy người dùng: không lưu vào thư mục nào trên server
    if device:
        token, work = store.new_temp()
        out = work / "out"
        out.mkdir()
    else:
        out = store.safe_media_path(folder)
    cfg = dict(text=req.text, out=str(out), profile=str(config.BROWSER_PROFILE), channel=config.BROWSER_CHANNEL,
               hidden=config.BROWSER_HIDDEN, thumbs=True, info=False, sleep=2.0,     # luôn giữ ảnh bìa gốc
               by_channel=req.by_channel and not device)

    def fn(job):
        try:
            res = douyin.fetch_videos(cfg, job.log, job.prog, job.wait_user, job.stop)
            if not res["items"]:
                raise RuntimeError("Không lấy được video nào từ các link này. Mở 'Màn hình Chrome' kiểm tra đăng nhập.")
            msg = douyin.download_items(cfg, res, job.log, job.prog, job.stop)
            found = [f for f in (douyin.downloaded_file(out, a) for a in res["items"]) if f]
            if device and not found:
                raise RuntimeError("Lấy được thông tin nhưng không tải được file video. Thử lại sau.")
        except BaseException:
            if device:
                shutil.rmtree(work, ignore_errors=True)
            raise
        failed = f" | Không lấy được link: {', '.join(res['failed'][:10])}" if res["failed"] else ""
        if device:
            store.expire_temp(token)
            msg = (f"Xong {len(found)} video. Đang lưu về máy bạn (không lưu vào thư mục nào trên máy chủ; "
                   f"file tạm tự xoá sau 30 phút)." + failed)
            job.log(msg)
            return {"message": msg, "temp": token, "files": [f.name for f in found],
                    "channels": douyin.channels_of(res["items"])}
        msg += failed
        base = config.MEDIA_DIR.resolve()
        files = [f.resolve().relative_to(base).as_posix() for f in found]
        have = store.load_titles()                   # dịch tiêu đề các video chưa có bản tiếng Việt
        titles = {a["aweme_id"]: a.get("desc") or "" for a in res["items"] if a["aweme_id"] not in have}
        store.save_titles(translate.translate_titles(titles, job.log, job.stop,
                                                     api_key=os.environ.get("ANTHROPIC_API_KEY", "").strip()))
        return {"message": msg, "files": files, "channels": douyin.channels_of(res["items"])}

    if not manager.start("Tải video từ link", fn):
        if device:
            shutil.rmtree(work, ignore_errors=True)
        _busy_guard()
    return {"ok": True}


@app.post("/api/douyin/login")
def douyin_login():
    """Mở Chrome trên màn ảo để người dùng đăng nhập Douyin một lần (xem qua noVNC)."""
    _busy_guard()
    cfg = dict(profile=str(config.BROWSER_PROFILE), channel=config.BROWSER_CHANNEL)

    def fn(job):
        return douyin.open_for_login(cfg, job.log, job.prog, job.wait_user, job.stop)

    if not manager.start("Đăng nhập Douyin", fn):
        _busy_guard()
    return {"ok": True}


@app.get("/api/douyin/videos")
def douyin_videos():
    out = manager.last_out
    items = []
    for i, a in enumerate(manager.last_list_items, 1):
        items.append({
            "id": a["aweme_id"],
            "n": i,
            "date": datetime.fromtimestamp(a.get("create_time", 0)).strftime("%d/%m/%Y"),
            "desc": (a.get("desc") or "").replace("\n", " ")[:120],
            "downloaded": douyin.is_downloaded(out, a) if out else False,
        })
    return {
        "items": items,
        "total": (manager.last_result or {}).get("total"),
        "folder": Path(out).name if out else "",
        "channel_url": manager.last_channel_url,
    }


@app.post("/api/douyin/download")
def douyin_download(req: DownloadReq):
    _busy_guard()
    if not manager.last_result:
        raise HTTPException(409, "Chưa có danh sách. Bấm 'Lấy danh sách video' trước.")
    ids = set(req.ids)
    sel = [a for a in manager.last_list_items if a["aweme_id"] in ids]
    if not sel:
        raise HTTPException(400, "Chưa chọn video nào.")
    cfg = dict(out=manager.last_out, thumbs=True, sleep=2.0, by_channel=req.by_channel)
    res_sel = dict(manager.last_result, items=sel)

    def fn(job):
        return douyin.download_items(cfg, res_sel, job.log, job.prog, job.stop)

    if not manager.start(f"Tải {len(sel)} video", fn):
        _busy_guard()
    return {"ok": True, "count": len(sel)}


# ----------------------------------------------------------------------------
# Tab 2: ghép video + watermark
# ----------------------------------------------------------------------------
@app.post("/api/compose")
def compose(req: ComposeReq):
    _busy_guard()
    folder = store.safe_media_path(req.folder)
    if not folder.is_dir():
        raise HTTPException(400, "Thư mục video nguồn không tồn tại.")
    out_name = Path(req.out).name or f"tong_{int(req.target_min)}p.mp4"
    out = folder / out_name

    logo_path = ""
    if req.wm.mode == "logo" and req.wm.logo:
        logo_path = str(store.safe_media_path(req.wm.logo))

    cfg = dict(
        folder=str(folder), out=str(out), target=float(req.target_min) * 60, tol=0.15,
        order=req.order, size=req.size.strip(), fps=int(req.fps), exact=req.exact, crf=int(req.crf),
        wm=dict(mode=req.wm.mode, text=req.wm.text or "nimokids", font=None, fontsize=int(req.wm.fontsize),
                logo=logo_path, logo_h=int(req.wm.logo_h), opacity=round(float(req.wm.opacity), 2),
                speed=float(req.wm.speed), margin=30),
    )
    dry = req.dry

    def fn(job):
        r = ncompile.run_compile(cfg, job.log, job.prog, job.stop, dry=dry)
        if dry:
            return "Đã liệt kê danh sách sẽ ghép (xem nhật ký)."
        rel = Path(r).relative_to(config.MEDIA_DIR)
        return {"message": f"Đã tạo xong: {r}", "download": str(rel)}

    name = "Xem danh sách sẽ ghép" if dry else "Render video tổng"
    if not manager.start(name, fn):
        _busy_guard()
    return {"ok": True}


@app.post("/api/logo")
def make_logo():
    im, _ = ncompile.make_logo_png(None, 800)
    dst = config.MEDIA_DIR / "nimokids_logo.png"
    im.save(dst)
    return {"ok": True, "rel": "nimokids_logo.png"}


# ----------------------------------------------------------------------------
# Tab 4: tải 1 video lên -> watermark + video nền phía sau
# ----------------------------------------------------------------------------
@app.post("/api/upload")
async def upload(request: Request, token: str, name: str, offset: int, total: int):
    data = bytearray()
    async for piece in request.stream():
        data += piece
        if len(data) > store.UPLOAD_CHUNK_MAX:
            raise HTTPException(413, "Khúc tải lên quá lớn.")
    try:
        return store.save_chunk(token, name, offset, total, bytes(data))
    except ValueError as e:
        raise HTTPException(400, str(e))


@app.post("/api/single")
def single(req: SingleReq):
    _busy_guard()
    video = store.safe_media_path(req.video)
    if not video.is_file():
        raise HTTPException(400, "Chưa tải video lên.")
    bg = store.safe_media_path(req.bg) if req.bg else None
    if bg and not bg.is_file():
        raise HTTPException(400, "Video nền không tồn tại, hãy tải lên lại.")
    logo_path = ""
    if req.wm.mode == "logo" and req.wm.logo:
        logo_path = str(store.safe_media_path(req.wm.logo))
    out = store.safe_media_path("upload/xuat") / f"{video.stem}_xong.mp4"
    size = req.size.strip()
    if size == "auto":
        size = "%dx%d" % ncompile.video_size(video)
    cfg = dict(
        folder=str(video), out=str(out), target=10 ** 9, tol=0.15, order="oldest", size=size, fps=30,
        exact=False, crf=int(req.crf),
        wm=dict(mode=req.wm.mode, text=req.wm.text or "nimokids", font=None, fontsize=int(req.wm.fontsize),
                logo=logo_path, logo_h=int(req.wm.logo_h), opacity=round(float(req.wm.opacity), 2),
                speed=float(req.wm.speed), margin=30),
        bg=dict(video=str(bg), opacity=req.bg_opacity, scale=req.bg_scale) if bg else None,
    )

    def fn(job):
        r = ncompile.run_compile(cfg, job.log, job.prog, job.stop)
        return {"message": f"Đã tạo xong: {r}", "download": Path(r).relative_to(config.MEDIA_DIR.resolve()).as_posix()}

    if not manager.start("Watermark + video nền", fn):
        _busy_guard()
    return {"ok": True}


@app.post("/api/link-wm")
def link_wm(req: LinkWmReq):
    """Link -> tải -> watermark -> chờ trình duyệt lưu về máy. Không lưu gì vào thư mục media."""
    _busy_guard()
    ids, shorts = douyin.parse_video_links(req.text)
    if not ids and not shorts:
        raise HTTPException(400, "Không thấy link video Douyin nào.")
    bg = store.safe_media_path(req.bg) if req.bg else None
    if bg and not bg.is_file():
        raise HTTPException(400, "Video nền không tồn tại, hãy tải lên lại.")
    logo_path = ""
    if req.wm.mode == "logo" and req.wm.logo:
        logo_path = str(store.safe_media_path(req.wm.logo))
    token, work = store.new_temp()
    cfg = dict(
        text=req.text, work=str(work), profile=str(config.BROWSER_PROFILE), channel=config.BROWSER_CHANNEL,
        hidden=config.BROWSER_HIDDEN, size=req.size.strip(), crf=23,
        wm=dict(mode=req.wm.mode, text=req.wm.text or "nimokids", font=None, fontsize=int(req.wm.fontsize),
                logo=logo_path, logo_h=int(req.wm.logo_h), opacity=round(float(req.wm.opacity), 2),
                speed=float(req.wm.speed), margin=30),
        bg=dict(video=str(bg), opacity=req.bg_opacity, scale=req.bg_scale) if bg else None,
    )

    def fn(job):
        try:
            files, failed = pipeline.link_to_watermarked(cfg, job.log, job.prog, job.stop, job.wait_user)
        except BaseException:
            shutil.rmtree(work, ignore_errors=True)
            raise
        store.expire_temp(token)
        msg = f"Xong {len(files)} video. Đang lưu về máy bạn (file tạm trên máy chủ tự xoá sau 30 phút)."
        if failed:
            msg += f" Không lấy được link: {', '.join(failed[:10])}"
        job.log(msg)
        return {"message": msg, "temp": token, "files": [f.name for f in files]}

    if not manager.start("Tải link + watermark", fn):
        shutil.rmtree(work, ignore_errors=True)
        _busy_guard()
    return {"ok": True}


@app.get("/api/temp")
def temp_download(token: str, name: str):
    try:
        p = store.temp_file(token, name)
    except ValueError as e:
        raise HTTPException(400, str(e))
    if not p.is_file():
        raise HTTPException(404, "File tạm đã bị xoá (quá 30 phút). Hãy xử lý lại.")
    return FileResponse(str(p), filename=p.name)


# ----------------------------------------------------------------------------
# Tab 6: video + file .vi.srt -> chèn sub Việt, lồng thuyết minh (chỉ quản trị)
# ----------------------------------------------------------------------------
SRT_MAX = 2 * 1024 ** 2
CARD_MAX = 8 * 1024 * 1024          # ảnh thay thẻ chữ mở đầu


def _sub_source(rel: str) -> Path:
    video = store.safe_media_path(rel)
    if not video.is_file() or video.suffix.lower() not in store.UPLOAD_EXT:
        raise HTTPException(400, "Chưa chọn video (hoặc video không còn trên máy chủ).")
    return video


def _srt_file(encoded: str, folder: Path, stem: str) -> Path:
    """Ghi file phụ đề người dùng tải lên vào thư mục tạm; từ chối file quá lớn hoặc không đọc ra câu nào."""
    try:
        data = base64.b64decode(encoded or "", validate=True)
    except ValueError:
        raise HTTPException(400, "File phụ đề tải lên bị lỗi, hãy chọn lại.")
    if not data or len(data) > SRT_MAX:
        raise HTTPException(400, "Chưa chọn file .srt (hoặc file lớn hơn 2 MB).")
    path = folder / f"{stem}.vi.srt"
    path.write_bytes(data)
    if not ncompile.read_srt(path):
        path.unlink()
        raise HTTPException(400, "Không đọc được câu nào trong file phụ đề. Cần file .srt có mốc thời gian.")
    return path


def _card_file(encoded: str, folder: Path) -> Path:
    """Ghi ảnh thay thẻ chữ người dùng tải lên vào thư mục tạm; từ chối file quá lớn hoặc không phải ảnh."""
    try:
        data = base64.b64decode(encoded, validate=True)
    except ValueError:
        raise HTTPException(400, "Ảnh tải lên bị lỗi, hãy chọn lại.")
    if not data or len(data) > CARD_MAX:
        raise HTTPException(400, "Ảnh lớn hơn 8 MB, hãy chọn ảnh nhỏ hơn.")
    path = folder / "anh_thay_the_chu"
    path.write_bytes(data)
    try:
        introcard.prepare_image(path, 64, 36, folder / "thu.png")
    except RuntimeError as e:
        raise HTTPException(400, str(e))
    return path


@app.post("/api/sub/card")
def sub_card(req: VideoReq):
    """Tự dò thẻ chữ Trung mở đầu xuất hiện từ giây nào đến giây nào, kèm 1 khung hình để kiểm tra."""
    _busy_guard()
    video = _sub_source(req.video)

    def fn(job):
        found = introcard.find_card(video, job.log, job.stop)
        if not found:
            raise RuntimeError(f"Không thấy thẻ chữ Trung nền đen trong {introcard.SEARCH:.0f} giây đầu. "
                               "Hãy điền giây bắt đầu và kết thúc bằng tay.")
        job.log(f"Thẻ chữ Trung: từ giây {found['start']:g} đến giây {found['end']:g}.")
        frame, folder = "", Path(tempfile.mkdtemp(prefix="douyin_tool_the_"))
        try:
            if ncompile.grab_frame(video, found["time"], folder / "the.jpg", max_w=480):
                frame = "data:image/jpeg;base64," + base64.b64encode((folder / "the.jpg").read_bytes()).decode()
        finally:
            shutil.rmtree(folder, ignore_errors=True)
        return {"card": {k: found[k] for k in ("start", "end", "fade_in", "fade_out")}, "frame": frame}

    if not manager.start("Dò thẻ chữ mở đầu", fn):
        _busy_guard()
    return {"ok": True}


@app.get("/api/sub/voices")
def sub_voices():
    return {"voices": voiceover.list_voices(config.TTS_DIR), "dir": str(config.TTS_DIR), "fonts": list(ncompile.sub_fonts(config.FONT_DIR)),
            "font_dir": str(config.FONT_DIR)}


def _zh_info(video: Path) -> dict:
    """Phụ đề tiếng Trung đang có của video: {video, srt: đường dẫn trong media ("" = chưa có), cues: số câu}."""
    base = config.MEDIA_DIR.resolve()
    srt = pipeline.zh_srt_path(video)
    found = srt.is_file()
    return {"video": video.resolve().relative_to(base).as_posix(),
            "srt": srt.resolve().relative_to(base).as_posix() if found else "",
            "cues": len(ncompile.read_srt(srt)) if found else 0}


@app.get("/api/sub/zh")
def sub_zh_info(video: str):
    return _zh_info(_sub_source(video))


@app.post("/api/sub/zh")
def sub_zh(req: ZhSubReq):
    """Tạo phụ đề tiếng Trung khớp sub gốc (Whisper + OCR) cho 1 video."""
    _busy_guard()
    video = _sub_source(req.video)
    if req.model not in subtitles.WHISPER_MODELS:
        raise HTTPException(400, "Model nghe giọng không hợp lệ.")

    def fn(job):
        _, message = pipeline.zh_sub(dict(video=str(video), model=req.model), job.log, job.prog, job.stop)
        job.log(message)
        return {"message": message, **_zh_info(video)}

    if not manager.start("Tạo sub khớp sub gốc", fn):
        _busy_guard()
    return {"ok": True}


@app.post("/api/sub/detect")
def sub_detect(req: VideoReq):
    """Tự dò vị trí dòng chữ Trung in sẵn trên hình."""
    _busy_guard()
    video = _sub_source(req.video)

    def fn(job):
        r = pipeline.find_region(video, job.log, job.stop)
        if not r:
            raise RuntimeError("Không thấy dòng chữ Trung nào. Hãy đặt vị trí bằng tay rồi bấm 'Xem thử'.")
        return {"region": {"top": r["top"], "height": r["height"]}}

    if not manager.start("Dò vị trí chữ Trung", fn):
        _busy_guard()
    return {"ok": True}


@app.post("/api/sub/preview")
def sub_preview(req: SubVideoReq):
    """1 khung hình dựng thử với khung che + sub Việt, trả thẳng ảnh PNG."""
    video = _sub_source(req.video)
    folder = Path(tempfile.mkdtemp(prefix="douyin_tool_pv_"))
    try:
        _srt_file(req.srt, folder, video.stem)
        top, height, headers = req.top, req.height, {"Cache-Control": "no-store"}
        if req.auto:
            found = pipeline.find_region(video, lambda m: None, threading.Event())
            if found:
                top, height = found["top"], found["height"]
                headers["X-Region"] = f"{top:g},{height:g}"
        cfg = pipeline.vsub_cfg(video, folder / "x.mp4", folder, top, height, req.size, req.wm, ncompile.sub_fonts(config.FONT_DIR).get(req.font),
                                req.bg, req.blur)
        png = ncompile.preview_frame(cfg, lambda m: None, folder / "xem_thu.png")
        return Response(Path(png).read_bytes(), media_type="image/png", headers=headers)
    except RuntimeError as e:
        raise HTTPException(400, str(e))
    finally:
        shutil.rmtree(folder, ignore_errors=True)


@app.post("/api/sub/run")
def sub_run(req: SubVideoReq):
    _busy_guard()
    video = _sub_source(req.video)
    if not (req.burn or req.dub):
        raise HTTPException(400, "Chọn ít nhất một việc: chèn sub Việt hoặc lồng thuyết minh.")
    if req.dub and req.voice not in voiceover.list_voices(config.TTS_DIR):
        raise HTTPException(400, f"Chưa có giọng đọc trên máy chủ. Chép <tên>.onnx và <tên>.onnx.json vào {config.TTS_DIR}.")
    folder = Path(tempfile.mkdtemp(prefix="douyin_tool_up_"))
    try:
        srt = _srt_file(req.srt, folder, video.stem)
        card = None
        if req.card:
            if (req.card_from is None) != (req.card_to is None):
                raise HTTPException(400, "Điền cả hai ô giây của thẻ chữ, hoặc để trống cả hai cho tool tự dò.")
            card = dict(image=str(_card_file(req.card, folder)), start=req.card_from, end=req.card_to,
                        fade_in=max(0.0, req.card_fade_in), fade_out=max(0.0, req.card_fade_out), clean=req.card_clean)
    except BaseException:
        shutil.rmtree(folder, ignore_errors=True)
        raise
    cfg = dict(video=str(video), srt=str(srt), out_dir=str(store.safe_media_path("upload/sub_viet")), burn=req.burn,
               auto_region=req.auto, font=ncompile.sub_fonts(config.FONT_DIR).get(req.font), bg=req.bg, blur=req.blur, top=req.top, height=req.height,
               size=req.size, wm_text=req.wm, dub=req.dub, voice=req.voice,
               models=str(config.TTS_DIR), duck=min(100, max(0, req.duck)) / 100, intro=card)

    def fn(job):
        try:
            bad, total = ncompile.textless_cues(cfg["srt"])
            made = pipeline.sub_video(cfg, job.log, job.prog, job.stop)
        finally:
            shutil.rmtree(folder, ignore_errors=True)
        base = config.MEDIA_DIR.resolve()
        files = [Path(f).resolve().relative_to(base).as_posix() for f in made]
        job.log("Đã tạo xong: " + ", ".join(files))
        note = ncompile.textless_report(bad, total, 12)
        return {"message": "Đã tạo xong." + (f"\n{note}" if note else ""), "files": files}

    if not manager.start("Sub Việt / thuyết minh", fn):
        shutil.rmtree(folder, ignore_errors=True)
        _busy_guard()
    return {"ok": True}


# ----------------------------------------------------------------------------
# Tab 3: phụ đề SRT
# ----------------------------------------------------------------------------
@app.post("/api/subtitle")
def subtitle(req: SubReq):
    _busy_guard()
    if req.src_file:
        src = store.safe_media_path(req.src_file)
        if not src.is_file():
            raise HTTPException(400, "File video không tồn tại.")
    else:
        src = store.safe_media_path(req.src_folder)
        if not src.is_dir():
            raise HTTPException(400, "Thư mục video không tồn tại.")
    cfg = dict(
        src=str(src), model=req.model, lang=subtitles.SPOKEN_LANGS.get(req.lang),
        task="translate" if req.task.startswith("Dịch") else "transcribe",
        device="cpu", skip=req.skip, txt=req.txt,
    )

    def fn(job):
        started = time.time()
        message = subtitles.run_transcribe(cfg, job.log, job.prog, job.stop)
        suffix = ".en.srt" if cfg["task"] == "translate" else ".srt"
        base = config.MEDIA_DIR.resolve()
        made, old = [], []                                  # file vừa tạo / file có từ trước (bị bỏ qua)
        for video in subtitles.collect_media(cfg["src"]):
            srt = video.parent / "subtitles" / (video.stem + suffix)
            if srt.is_file():
                (made if srt.stat().st_mtime >= started - 2 else old).append(srt.resolve().relative_to(base).as_posix())
        return {"message": message, "files": made, "old": old}

    if not manager.start("Tạo phụ đề SRT", fn):
        _busy_guard()
    return {"ok": True}


# ----------------------------------------------------------------------------
# Extension trình duyệt: sub Việt đọc trước cho video Douyin đang xem
# /api/ext/ping, /sub, /stop: extension gọi bằng mã truy cập riêng (xem auth.EXT_ROUTES); còn lại chỉ quản trị
# ----------------------------------------------------------------------------
def _claude_key() -> str:
    return os.environ.get("ANTHROPIC_API_KEY", "").strip()


@app.get("/api/ext/ping")
def ext_ping():
    return {"ok": True, "version": __version__, "claude": bool(_claude_key())}


@app.get("/api/ext/sub")
def ext_state(id: str, since: int = 0):
    try:
        return live.snapshot(id, since)
    except ValueError as e:
        raise HTTPException(400, str(e))


@app.post("/api/ext/sub")
def ext_start(req: ExtSubReq):
    vid = livesub.video_id(req.link)
    if not vid:
        raise HTTPException(400, "Không thấy mã video trong địa chỉ trang. Mở riêng một video Douyin (địa chỉ có "
                                 "/video/... hoặc modal_id=...) rồi bấm lại.")
    if req.translator not in livesub.TRANSLATORS:
        raise HTTPException(400, "Cách dịch không hợp lệ.")
    if req.translator == "claude" and not _claude_key():
        raise HTTPException(400, "Máy chủ chưa có ANTHROPIC_API_KEY trong file .env. Chọn Google trong Cài đặt extension.")
    try:
        return live.start(vid, req.translator, api_key=_claude_key(), force=req.force)
    except Busy as e:
        raise HTTPException(409, str(e))


@app.post("/api/ext/stop")
def ext_stop(req: ExtStopReq):
    return {"ok": live.stop(req.id)}


@app.get("/api/ext/key")
def ext_key():
    return {"token": gate.ext_token()}


@app.post("/api/ext/key/reset")
def ext_key_reset():
    return {"token": gate.reset_ext_token()}


# ----------------------------------------------------------------------------
# Tool máy tính gửi video lên (mã tải lên riêng, xem auth.UP_ROUTES)
# ----------------------------------------------------------------------------
@app.get("/api/up/ping")
def up_ping():
    return {"ok": True, "version": __version__, "folders": nupload.folders(config.MEDIA_DIR)}


@app.get("/api/up/status")
def up_status(folder: str, name: str, total: int, channel: str = ""):
    try:
        return nupload.status(config.MEDIA_DIR, folder, channel, name, total)
    except ValueError as e:
        raise HTTPException(400, str(e))
    except OSError as e:
        raise HTTPException(500, f"Máy chủ không đọc được ổ chứa video: {e.strerror}")


@app.post("/api/up/chunk")
async def up_chunk(request: Request, folder: str, name: str, offset: int, total: int, channel: str = ""):
    data = bytearray()
    async for piece in request.stream():
        data += piece
        if len(data) > nupload.CHUNK_MAX:
            raise HTTPException(413, "Khúc tải lên quá lớn.")
    try:
        return nupload.receive(config.MEDIA_DIR, folder, channel, name, offset, total, bytes(data))
    except ValueError as e:
        raise HTTPException(400, str(e))
    except OSError as e:
        raise HTTPException(500, f"Máy chủ không ghi được file (ổ đầy hoặc không có quyền): {e.strerror}")


@app.get("/api/up/key")                                      # chỉ quản trị
def up_key():
    return {"token": gate.up_token()}


@app.post("/api/up/key/reset")
def up_key_reset():
    return {"token": gate.reset_up_token()}


@app.get("/api/ext/download")
def ext_download(request: Request):
    """Đóng gói thư mục extension thành .zip, điền sẵn địa chỉ máy chủ đang dùng."""
    if not (config.EXTENSION_DIR / "manifest.json").is_file():
        raise HTTPException(503, "Server chưa có mã extension. Chạy: docker compose build")
    scheme = request.headers.get("x-forwarded-proto", request.url.scheme).split(",")[0].strip()
    host = request.headers.get("host", "")
    if scheme not in ("http", "https") or not re.fullmatch(r"[A-Za-z0-9.\-]+(:\d{1,5})?", host):
        raise HTTPException(400, "Không xác định được địa chỉ máy chủ.")
    buf = io.BytesIO()
    with zipfile.ZipFile(buf, "w", zipfile.ZIP_DEFLATED) as z:
        for f in sorted(p for p in config.EXTENSION_DIR.iterdir() if p.is_file()):
            if f.name == "manifest.json":
                m = json.loads(f.read_text(encoding="utf-8"))
                m["version"] = __version__
                allow = f"{scheme}://{host.split(':')[0]}/*"          # mẫu quyền của Chrome không ghi cổng
                if allow not in m["host_permissions"]:
                    m["host_permissions"].append(allow)
                z.writestr(f.name, json.dumps(m, ensure_ascii=False, indent=2))
            elif f.name == "server.json":
                z.writestr(f.name, json.dumps({"server": f"{scheme}://{host}"}))
            else:
                z.writestr(f.name, f.read_bytes())
    return Response(buf.getvalue(), media_type="application/zip", headers={
        "Content-Disposition": 'attachment; filename="douyin-tool-extension.zip"', "Cache-Control": "no-store"})


# ----------------------------------------------------------------------------
# Tab 8: đăng TikTok theo lịch trong file Excel (Chrome trên màn ảo, đăng nhập qua noVNC)
# ----------------------------------------------------------------------------
XLSX = "application/vnd.openxmlformats-officedocument.spreadsheetml.sheet"
tiktok_lich = tiktok.Scheduler().start_thread()


class PlanUpload(BaseModel):
    name: str = "lich.xlsx"
    data: str                     # file .xlsx mã hoá base64


class PlanLine(BaseModel):
    line: int                     # số dòng trong file Excel


class PlanRun(BaseModel):
    on: bool


class PlanMake(BaseModel):
    folder: str                   # thư mục kênh trong media (hoặc đường dẫn đầy đủ trên máy chủ)
    start: str = ""               # ngày bắt đầu YYYY-MM-DD, trống = hôm nay
    times: str = "06:00-06:30, 10:30-11:00, 18:45-19:15"   # giờ đăng mỗi ngày (khoảng giờ: bốc ngẫu nhiên)
    tags: str = ""                # hashtag chung thêm vào mọi video
    privacy: str = ""
    translate: bool = True
    limit: int = 0


@app.get("/api/tiktok/template")
def tiktok_template():
    f = tiktokplan.make_template(tiktok.FOLDER / "mau_lich_dang_tiktok.xlsx")
    return FileResponse(f, media_type=XLSX, filename="mau_lich_dang_tiktok.xlsx", headers={"Cache-Control": "no-store"})


@app.post("/api/tiktok/plan")
def tiktok_plan_upload(req: PlanUpload):
    try:
        raw = base64.b64decode(req.data)
    except ValueError:
        raise HTTPException(400, "File tải lên bị hỏng.")
    if not raw or len(raw) > 5 * 1024 * 1024:
        raise HTTPException(400, "File Excel rỗng hoặc lớn quá 5 MB.")
    f = tiktok.FOLDER / "lich_tai_len.xlsx"
    f.parent.mkdir(parents=True, exist_ok=True)
    f.write_bytes(raw)
    try:
        return tiktok_lich.load_excel(f, Path(req.name).name)
    except RuntimeError as e:
        raise HTTPException(400, str(e))


@app.get("/api/tiktok/plan")
def tiktok_plan():
    return tiktok_lich.snapshot()


@app.post("/api/tiktok/run")
def tiktok_run(req: PlanRun):
    try:
        tiktok_lich.set_running(req.on)
    except RuntimeError as e:
        raise HTTPException(400, str(e))
    return tiktok_lich.snapshot()


@app.post("/api/tiktok/post")
def tiktok_post_now(req: PlanLine):
    _busy_guard()
    try:
        tiktok_lich.post(req.line, now_=True)
    except RuntimeError as e:
        raise HTTPException(409, str(e))
    return {"ok": True}


@app.post("/api/tiktok/login")
def tiktok_login():
    _busy_guard()
    if not tiktok_lich.login():
        _busy_guard()
    return {"ok": True}


@app.post("/api/tiktok/telegram")
def tiktok_telegram_test():
    try:
        return {"message": tiktok_lich.telegram_test()}
    except RuntimeError as e:
        raise HTTPException(400, str(e))


@app.post("/api/tiktok/sync")
def tiktok_sync():
    try:
        snap = tiktok_lich.sync_sheet()
    except RuntimeError as e:
        raise HTTPException(400, str(e))
    if snap is None:
        raise HTTPException(409, "Chưa nối Google Sheet (TIKTOK_SHEET_URL), hoặc đang đăng dở một video: thử lại sau.")
    return snap


@app.post("/api/tiktok/sheet")
def tiktok_sheet_test():
    try:
        return {"message": tiktok_lich.sheet_test()}
    except RuntimeError as e:
        raise HTTPException(400, str(e))


@app.post("/api/tiktok/clear")
def tiktok_clear():
    tiktok_lich.clear()
    return tiktok_lich.snapshot()


@app.post("/api/tiktok/make")
def tiktok_make(req: PlanMake):
    _busy_guard()
    try:
        start = datetime.strptime(req.start.strip(), "%Y-%m-%d").replace(tzinfo=tiktokplan.TZ) if req.start.strip()             else tiktokplan.now()
    except ValueError:
        raise HTTPException(400, "Ngày bắt đầu không đọc được.")
    try:
        job = tiktok_lich.make(req.folder, start, [t for t in req.times.replace(";", ",").split(",") if t.strip()],
                               req.tags, req.privacy, req.translate, max(0, req.limit))
    except ValueError as e:
        raise HTTPException(400, str(e) or "Đường dẫn không hợp lệ.")
    if not job:
        _busy_guard()
    return {"ok": True}


@app.get("/api/tiktok/made")
def tiktok_made():
    f = tiktok.FOLDER / "lich_tu_thu_muc.xlsx"
    if not f.is_file():
        raise HTTPException(404, "Chưa tạo lịch từ thư mục.")
    return FileResponse(f, media_type=XLSX, filename=f"lich_tiktok_tu_thu_muc_{datetime.now():%Y%m%d_%H%M}.xlsx",
                        headers={"Cache-Control": "no-store"})


@app.get("/api/tiktok/export")
def tiktok_export():
    f = tiktok_lich.export(tiktok.FOLDER / "lich_dang_tiktok_ket_qua.xlsx")
    return FileResponse(f, media_type=XLSX, filename=f"lich_dang_tiktok_{datetime.now():%Y%m%d_%H%M}.xlsx",
                        headers={"Cache-Control": "no-store"})


# ----------------------------------------------------------------------------
# Job: trạng thái + điều khiển
# ----------------------------------------------------------------------------
@app.get("/api/job")
def job_status(since: int = 0):
    j = manager.current
    if not j:
        return {"status": "idle", "busy": False, "progress": 0, "logs": [], "log_cursor": 0}
    return j.snapshot(since)


@app.post("/api/job/stop")
def job_stop():
    j = manager.current
    if j and j.status in ("running", "needs_login"):
        j.stop.set()
        j.do_continue()
        return {"ok": True}
    return {"ok": False, "reason": "Không có việc đang chạy."}


@app.post("/api/job/continue")
def job_continue():
    j = manager.current
    if j and j.status == "needs_login":
        j.do_continue()
        return {"ok": True}
    return {"ok": False}


@app.get("/api/videos")
def videos(request: Request, folder: str = "em_be"):
    if not request.scope.get("admin") and folder not in store.DEFAULT_FOLDERS:
        raise HTTPException(403, "Chỉ xem được các thư mục công khai.")
    try:
        return {"videos": store.list_videos(folder)}
    except ValueError as e:
        raise HTTPException(400, str(e))


@app.get("/api/video")
def video(request: Request, rel: str):
    """Phát video ngay trên trang (không ép tải về); FileResponse hỗ trợ tua (Range)."""
    try:
        p = store.safe_media_path(rel)
    except ValueError as e:
        raise HTTPException(400, str(e))
    if not p.is_file() or p.suffix.lower() not in store.UPLOAD_EXT:
        raise HTTPException(404, "Không tìm thấy video.")
    if not request.scope.get("admin") and not store.guest_may_see(p):
        raise HTTPException(403, "Chỉ xem được video trong các thư mục công khai.")
    kind = {".webm": "video/webm", ".mov": "video/quicktime", ".mkv": "video/x-matroska"}.get(p.suffix.lower(), "video/mp4")
    return FileResponse(str(p), media_type=kind)


@app.post("/api/video/delete")
def video_delete(req: DeleteReq):
    if manager.busy():
        raise HTTPException(409, "Đang có việc chạy. Chờ xong rồi mới xoá.")
    try:
        gone = store.delete_video(req.rel)
    except ValueError as e:
        raise HTTPException(404, str(e))
    except OSError as e:
        raise HTTPException(500, f"Không xoá được file: {e.strerror or e}")
    return {"ok": True, "deleted": gone}


def _viewable(request: Request, rel: str) -> Path:
    """Video người đang hỏi được phép xem (khách: chỉ các thư mục công khai)."""
    try:
        p = store.safe_media_path(rel)
    except ValueError as e:
        raise HTTPException(400, str(e))
    if not p.is_file() or p.suffix.lower() not in store.UPLOAD_EXT:
        raise HTTPException(404, "Không tìm thấy video.")
    if not request.scope.get("admin") and not store.guest_may_see(p):
        raise HTTPException(403, "Chỉ xem được video trong các thư mục công khai.")
    return p


@app.get("/api/meta")
def video_meta(request: Request, rel: str):
    d = thumbs.info(_viewable(request, rel), config.APP_DIR / "thumbs")
    return {"dur": d["dur"], "thumb": bool(d["image"])}


@app.get("/api/thumb")
def video_thumb(request: Request, rel: str):
    d = thumbs.info(_viewable(request, rel), config.APP_DIR / "thumbs")
    if not d["image"]:
        raise HTTPException(404, "Chưa có ảnh.")
    return FileResponse(str(d["image"]), media_type="image/jpeg", headers={"Cache-Control": "private, max-age=86400"})


@app.get("/api/subs")
def subtitles_vtt(request: Request, rel: str):
    try:
        p = store.safe_media_path(rel)
    except ValueError as e:
        raise HTTPException(400, str(e))
    if not p.is_file() or p.suffix.lower() not in store.UPLOAD_EXT:
        raise HTTPException(404, "Không tìm thấy video.")
    if not request.scope.get("admin") and not store.guest_may_see(p):
        raise HTTPException(403, "Chỉ xem được video trong các thư mục công khai.")
    vtt = store.subtitle_vtt(p)
    return Response(vtt, media_type="text/vtt; charset=utf-8") if vtt else Response(status_code=204)


@app.get("/api/wm")
def watermark_status(request: Request, rel: str, text: str = "", style: str = "chay"):
    """Chuẩn bị bản có watermark chữ `text`: trả trạng thái, chưa có thì bắt đầu làm."""
    p = _viewable(request, rel)
    mark = store.clean_watermark(text)
    if not mark or not store.watermark_text(p):
        return {"state": "ready", "pct": 100}
    who = "" if request.scope.get("admin") else (
        request.headers.get("cf-connecting-ip") or (request.client.host if request.client else "?"))
    return marker.status(p, mark, who, "chim" if style == "chim" else "chay")


@app.get("/api/download")
def download(request: Request, rel: str, text: str = "", style: str = "chay"):
    """text rỗng = bản gốc; có text (chỉ thư mục có watermark) = bản đã đóng chữ đó."""
    try:
        p = store.safe_media_path(rel)
    except ValueError as e:
        raise HTTPException(400, str(e))
    if not p.is_file():
        raise HTTPException(404, "Không tìm thấy file.")
    # khách chỉ tải được VIDEO nằm trong thư mục công khai
    if not request.scope.get("admin") and not (p.suffix.lower() in store.UPLOAD_EXT and store.guest_may_see(p)):
        raise HTTPException(403, "Chỉ tải được video trong các thư mục công khai.")
    mark = store.clean_watermark(text)
    if mark and store.watermark_text(p):
        done = marker.ready(p, mark, "chim" if style == "chim" else "chay")
        if not done:
            raise HTTPException(409, "Video đang được chèn watermark, thử lại sau.")
        tail = re.sub(r"[^\w\-]+", "_", mark).strip("_") or "wm"
        return FileResponse(str(done), filename=f"{p.stem}_{tail}.mp4", media_type="video/mp4")
    return FileResponse(str(p), filename=p.name)


# ----------------------------------------------------------------------------
# noVNC: bắc cầu WebSocket sang x11vnc (xem màn hình Chromium để đăng nhập/captcha)
# ----------------------------------------------------------------------------
async def _start_vnc():
    """x11vnc chỉ được bật một lần lúc container khởi động (entrypoint.sh); nó tắt thì noVNC báo "Failed to connect".
    Bật lại (cùng tham số với entrypoint), có Xvfb thì mới bật được."""
    try:
        proc = await asyncio.create_subprocess_exec(
            "x11vnc", "-display", os.environ.get("DISPLAY", ":99"), "-rfbport", str(config.VNC_PORT), "-localhost",
            "-forever", "-shared", "-nopw", "-quiet", "-noxdamage", "-bg",
            stdout=asyncio.subprocess.DEVNULL, stderr=asyncio.subprocess.DEVNULL)
        await asyncio.wait_for(proc.wait(), 15)
    except Exception as e:
        print(f"[novnc] không bật lại được x11vnc: {e}", flush=True)


async def _open_vnc():
    for attempt in range(3):
        try:
            return await asyncio.open_connection(config.VNC_HOST, config.VNC_PORT)
        except OSError:
            if attempt == 0:
                print("[novnc] x11vnc không chạy -> bật lại", flush=True)
                await _start_vnc()
            await asyncio.sleep(1.5)
    return None


@app.websocket("/websockify")
async def websockify(ws: WebSocket):
    await ws.accept()
    opened = await _open_vnc()
    if not opened:
        print("[novnc] vẫn không nối được x11vnc (Xvfb có chạy không?)", flush=True)
        await ws.close(code=1011)
        return
    reader, writer = opened

    async def browser_to_vnc():
        try:
            while True:
                data = await ws.receive_bytes()
                writer.write(data)
                await writer.drain()
        except Exception:
            pass

    async def vnc_to_browser():
        try:
            while True:
                data = await reader.read(65536)
                if not data:
                    break
                await ws.send_bytes(data)
        except Exception:
            pass

    try:
        await asyncio.gather(browser_to_vnc(), vnc_to_browser())
    finally:
        try:
            writer.close()
        except Exception:
            pass
        try:
            await ws.close()
        except Exception:
            pass


# noVNC bản mới hiểu "path=websockify" theo thư mục của trang -> nối tới /novnc/websockify. Đường này phải đứng TRƯỚC
# thư mục tĩnh /novnc (mount ở đầu file), nếu không StaticFiles nhận websocket và trả 403.
app.router.routes.insert(0, WebSocketRoute("/novnc/websockify", websockify))


# Thông báo lỗi dạng JSON gọn cho giao diện
@app.exception_handler(HTTPException)
async def http_exc(request: Request, exc: HTTPException):
    return JSONResponse(status_code=exc.status_code, content={"error": exc.detail})
