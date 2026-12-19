"""Douyin: nhận dạng link kênh, lấy danh sách video bằng Chrome thật, tải video + thumbnail.
Không chứa giao diện: dùng chung cho bản máy tính (Tkinter) và bản web trên server."""
import json
import os
import re
import shutil
import time
from datetime import datetime
from pathlib import Path
from urllib.parse import urlparse

from .common import Stopped, safe, save_png, strip_audio
from .music import replace_audio
from .cover import cover_stream, embed_cover, folder_icon
from .phieu import is_video_folder, note, video_folder, write_info
from .sheetdownload import deliver, status_failed, status_ok
from .workspace import in_project, is_output, name_for, short_title, video_stem

REFERER = "https://www.douyin.com/"

def norm_url(u):
    if u.startswith("//"):
        u = "https:" + u
    return u.replace("http://", "https://", 1)

def pick_video_url(aweme):
    v = aweme.get("video") or {}
    best = None
    for br in v.get("bit_rate") or []:
        urls = (br.get("play_addr") or {}).get("url_list") or []
        if urls and (best is None or br.get("bit_rate", 0) > best[0]):
            best = (br.get("bit_rate", 0), urls[0])
    if best:
        return norm_url(best[1])
    urls = (v.get("play_addr") or {}).get("url_list") or []
    return norm_url(urls[0]) if urls else None

def thumb_urls(aweme):
    """Link ảnh thumbnail (ảnh minh hoạ tác giả đặt, như hiện trên trang kênh), theo thứ tự ưu tiên.
    cover_original_scale = ảnh thumbnail bản gốc, đủ khung; cover = bản hiện trên lưới kênh.
    origin_cover/dynamic_cover là khung hình cắt từ video -> chỉ dùng khi không có ảnh nào khác."""
    v = aweme.get("video") or {}
    out = []
    for key in ("cover_original_scale", "cover", "origin_cover"):
        urls = [norm_url(u) for u in ((v.get(key) or {}).get("url_list") or [])]
        urls.sort(key=lambda u: 0 if "jpeg" in u or ".jpg" in u else 1)  # ưu tiên JPEG (dễ đổi sang PNG)
        out += [u for u in urls if u not in out]
    return out

SEC_UID_RE = re.compile(r"MS4wLjAB[0-9A-Za-z_\-]+")

def parse_channel_link(text):
    """Nhận link/đoạn chữ chia sẻ bất kỳ, trả về (link_kênh_sạch hoặc None, link_rút_gọn hoặc None).
    Ví dụ: https://www.douyin.com/user/MS4w...?from_tab_name=main&vid=771...  -> https://www.douyin.com/user/MS4w..."""
    text = (text or "").strip()
    m = SEC_UID_RE.search(text)
    if m:
        return f"https://www.douyin.com/user/{m.group(0)}", None
    m = re.search(r"https?://v\.douyin\.com/[0-9A-Za-z_\-]+/?", text)
    if m:
        return None, m.group(0)
    return None, None

def resolve_short(short_url):
    """Mở link v.douyin.com để lấy link thật, rồi tách sec_uid."""
    import requests
    r = requests.get(short_url, allow_redirects=True, timeout=15,
                     headers={"User-Agent": "Mozilla/5.0 (Windows NT 10.0; Win64; x64) Chrome/120 Safari/537.36"})
    hops = [h.headers.get("Location", "") for h in r.history] + [r.url]
    for u in hops:
        m = SEC_UID_RE.search(u or "")
        if m:
            return f"https://www.douyin.com/user/{m.group(0)}"
    if any("/video/" in (u or "") for u in hops):
        raise RuntimeError("Đây là link của MỘT video, không phải link kênh. Mở video đó, bấm vào tên tác giả "
                           "để vào trang kênh rồi copy link trang kênh.")
    raise RuntimeError("Không tìm thấy mã kênh (sec_uid) trong link rút gọn này.")

def video_name(a, title_len=20):
    """Tên file video: <ngày đăng>_<ID đầy đủ>_<tên truyện>. ID giữ nguyên vì tool nhận video đã tải theo nó; tiêu đề đầy
    đủ nằm trong file .txt cạnh video (save_title)."""
    date = datetime.fromtimestamp(a.get("create_time", 0)).strftime("%Y%m%d")
    return video_stem(date, a["aweme_id"], a.get("desc"), title_len)


def new_video_name(a):
    """Tên video gốc trong thư mục riêng (tab 1b): <ngày đăng>_<ID>_videoGoc_<tên truyện>."""
    date = datetime.fromtimestamp(a.get("create_time", 0)).strftime("%Y%m%d")
    return f"{date}_{a['aweme_id']}_videoGoc_{short_title(a.get('desc'))}"


def save_title(video, a):
    """Ghi tiêu đề đầy đủ (kèm hashtag) và link gốc vào <tên video>.txt (kiểu mới: <gốc>_tieuDe_<tên>.txt) cạnh video;
    đã có thì giữ nguyên."""
    note = name_for(video, "tieuDe")
    desc = (a.get("desc") or "").strip()
    if desc and not note.exists():
        note.write_text(f"{desc}\n\nhttps://www.douyin.com/video/{a['aweme_id']}\n", encoding="utf-8")


def title_room(folder, windows=None):
    """Số ký tự tiêu đề được giữ trong tên file. Windows chỉ cho đường dẫn dài ~259 ký tự và còn phải chừa chỗ cho
    file xuất sau này (sub_viet/<tên>_vi_thuyetminh.part.mp4), nên thư mục càng sâu thì tiêu đề càng ngắn."""
    if not (os.name == "nt" if windows is None else windows):
        return 60
    return max(8, min(60, 197 - len(str(Path(folder).resolve()))))

CHANNEL_DIR = re.compile(r".+_\d{10,}(_.*)?")                    # <tên kênh>_<ID kênh>[_<username>]


def is_channel_folder(name):
    """Tên thư mục có đúng dạng thư mục kênh do tool tạo không."""
    return bool(CHANNEL_DIR.fullmatch(name))


def video_dirs(folder):
    """Thư mục lưu video và các thư mục kênh nằm ngay trong nó."""
    p = Path(folder).expanduser()
    if not p.is_dir():
        return []
    return [p] + sorted(d for d in p.iterdir() if d.is_dir() and is_channel_folder(d.name))


def downloaded_file(out, a):
    """File video đã tải của `a`, hoặc None. Tìm trong `out`, thư mục kênh con, và các thư mục chung của từng video
    (tab Sub Douyin chuyển video vào đó) nằm ngay trong chúng."""
    dirs = video_dirs(out)
    skip = {"sub_viet", "subtitles", "the_chu", "thumbnails", "video_nhac"}      # video_nhac: bản thay nhạc, không phải bản tải
    nested = [p for d in dirs for p in sorted(d.iterdir()) if p.is_dir() and p.name not in skip and p not in dirs]
    for d in dirs + nested:
        for f in d.glob(f"*_{a['aweme_id']}_*.mp4"):
            if not is_output(f) and f.stat().st_size > 0:                    # bỏ video đã xuất (sub / thuyết minh)
                return f
    return None


def unfinished_folder(out, a):
    """Thư mục riêng (tab 1b) của video `a` đã tạo ở lần tải trước mà chưa tải xong (còn phần dở / ảnh bìa), hoặc None:
    lần này tải tiếp vào đó thay vì tạo thư mục mới."""
    out = Path(out).expanduser()
    vid = str(a["aweme_id"])
    if not out.is_dir():
        return None
    for d in sorted(out.iterdir()):
        if d.is_dir() and d.name.endswith("_" + vid[-6:]) and is_video_folder(d) and any(d.glob(f"*_{vid}_*")):
            return d
    return None


def _drop_folder(folder):
    """Xoá thư mục riêng vừa tạo khi tải hỏng (chỉ chứa ảnh bìa / file tạm). Không xoá được thì để nguyên."""
    try:
        for f in Path(folder).iterdir():
            if f.is_file():
                f.unlink()
        Path(folder).rmdir()
    except OSError:
        pass


def is_downloaded(out, a):
    return downloaded_file(out, a) is not None

READ_TIMEOUT = 30          # giây không nhận được byte nào thì nối lại
SLOW_WINDOW = 15           # đo tốc độ theo từng khoảng chừng này giây...
SLOW_BPS = 32 * 1024       # ...dưới mức này (byte/giây) thì nối lại (máy chủ Douyin đôi khi trả nhỏ giọt)
FAST_BPS = 300 * 1024      # ...dưới mức này mà còn máy chủ chưa thử thì thử máy chủ khác: tốc độ mỗi máy chủ chênh nhau cả
                           # trăm lần (đo thật: 77 KB/s lúc chậm, 8 MB/s lúc khác). Thử hết các máy chủ rồi thì ở lại máy nhanh nhất
REPORT_EVERY = 20          # giây giữa 2 dòng nhật ký tiến độ
MAX_ATTEMPTS = 40          # tổng số lần nối (mỗi lần tải TIẾP phần dở, không tải lại từ đầu)


class _Slow(Exception):
    def __init__(self, msg, goto=None):
        super().__init__(msg)
        self.goto = goto                                      # số thứ tự máy chủ cần chuyển tới (None = máy kế tiếp)


def _mb(n):
    return f"{n / 1048576:.1f} MB"


def _content_total(r, have):
    """Tổng dung lượng file theo phản hồi (206: Content-Range '.../tổng'; 200: Content-Length). Không biết -> None."""
    m = re.search(r"/(\d+)\s*$", r.headers.get("Content-Range", ""))
    if m:
        return int(m.group(1))
    size = r.headers.get("Content-Length", "")
    return int(size) + (have if r.status_code == 206 else 0) if size.isdigit() else None


def _drop(path):
    """Xoá file tạm. -> False nếu Windows không cho (file đang bị chương trình khác mở), không ném lỗi."""
    try:
        if path.exists():
            path.unlink()
        return True
    except OSError:
        return False


BUSY = ("file tạm đang bị chương trình khác dùng (có thể đang tải cùng video ở cửa sổ tool khác). "
        "Chờ bên kia xong rồi bấm tải lại")


def _read_size(meta):
    try:
        return int(meta.read_text(encoding="ascii").strip())
    except (OSError, ValueError):
        return None


def download_file(session, url, dest, stop, retries=3, log=None, clock=time.monotonic, sleep=time.sleep,
                  keep_part=False):
    """Tải `url` về `dest` (ghi ra .part rồi mới đổi tên). Đứt / đứng / quá chậm thì nối lại và TẢI TIẾP phần dở
    (Range), không tải lại từ đầu. `retries` = số lần liên tiếp KHÔNG tải thêm được byte nào thì bỏ cuộc.
    url: một link, hoặc DANH SÁCH link của cùng một file ở các máy chủ khác nhau (Douyin cho 2-3 link): chậm / đứt thì
    chuyển sang link kế tiếp (quay vòng), vẫn tải tiếp từ byte đang dở.
    keep_part=True (tải video): bấm Dừng hay bỏ cuộc thì GIỮ phần dở (.part + .part.size ghi dung lượng thật), lần sau
    tải tiếp; dung lượng trên máy chủ khác thì bỏ phần dở, tải lại từ đầu. keep_part=False: xoá phần dở như cũ.
    log(msg): báo MB + tốc độ mỗi REPORT_EVERY giây (bỏ trống = không báo). -> (True, None) | (False, lỗi)."""
    urls = [u for u in (url if isinstance(url, (list, tuple)) else [url]) if u]
    part = dest.with_suffix(dest.suffix + ".part")
    meta = dest.with_suffix(dest.suffix + ".part.size")
    total = None
    if keep_part and part.exists():
        try:
            open(part, "ab").close()                       # cửa sổ tool khác đang ghi file tạm này?
        except OSError:
            return False, BUSY
        total = _read_size(meta)
        if not total:                                      # không biết của bản nào: bỏ
            if not _drop(part):
                return False, BUSY
        elif log:
            log(f"   tải tiếp phần dở của lần trước ({_mb(part.stat().st_size)} / {_mb(total)})")
    elif not _drop(part):                                  # phần dở của lần chạy trước có thể khác bản: bỏ
        return False, BUSY

    def give_up():
        if not keep_part:
            _drop(part)
            _drop(meta)

    last_err, stuck, at = None, 0, 0
    speeds, settled = {}, False                            # tốc độ đo được ở từng máy chủ; True = đã chọn máy nhanh nhất
    last_report = clock()
    for attempt in range(1, MAX_ATTEMPTS + 1):
        if stop.is_set():
            give_up()
            raise Stopped()
        have = part.stat().st_size if part.exists() else 0
        if total and have > total:                             # lớn hơn file thật: bị ghi lẫn (2 nơi cùng tải?) -> làm lại
            if log:
                log(f"   phần dở ({_mb(have)}) lớn hơn file thật ({_mb(total)}): tải lại từ đầu.")
            if not _drop(part):
                return False, BUSY
            have = 0
        before = have
        link = urls[at % len(urls)]
        try:
            headers = {"Range": f"bytes={have}-"} if have else {}
            with session.get(link, stream=True, timeout=(15, READ_TIMEOUT), headers=headers) as r:
                if have and r.status_code == 416:            # "không còn gì sau byte này": đã đủ, hoặc phần dở sai
                    m = re.search(r"/(\d+)\s*$", r.headers.get("Content-Range", ""))
                    total = int(m.group(1)) if m else total
                    if total != have:
                        if not _drop(part):
                            return False, BUSY
                        raise RuntimeError("HTTP 416 (phần dở không khớp file trên máy chủ, tải lại từ đầu)")
                elif r.status_code not in (200, 206):
                    raise RuntimeError(f"HTTP {r.status_code}")
                else:
                    if have and r.status_code == 200:          # máy chủ không cho tải tiếp: tải lại từ đầu
                        have = before = 0
                    now_total = _content_total(r, have)
                    if have and total and now_total and now_total != total:   # phần dở là của bản khác
                        if not _drop(part):
                            return False, BUSY
                        total = now_total
                        raise RuntimeError(f"phần dở khác bản trên máy chủ ({_mb(now_total)}), tải lại từ đầu")
                    total = now_total or total
                    if keep_part and total:
                        meta.write_text(str(total), encoding="ascii")
                    win_t, win_n = clock(), have
                    with open(part, "ab" if have else "wb") as f:
                        for chunk in r.iter_content(chunk_size=1024 * 256):
                            if stop.is_set():
                                raise Stopped()
                            if not chunk:
                                continue
                            f.write(chunk)
                            have += len(chunk)
                            now = clock()
                            if log and now - last_report >= REPORT_EVERY:
                                speed = (have - win_n) / max(now - win_t, 0.001)
                                log(f"   đã tải {_mb(have)}" + (f" / {_mb(total)}" if total else "")
                                    + f" ({speed / 1024:.0f} KB/s, máy chủ {at % len(urls) + 1}/{len(urls)}: "
                                      f"{urlparse(link).netloc[:30]})")
                                last_report = now
                            if now - win_t >= SLOW_WINDOW:
                                spd = (have - win_n) / (now - win_t)
                                speeds[at % len(urls)] = spd
                                if not total or have < total:
                                    if spd < SLOW_BPS:
                                        raise _Slow(f"chậm {spd / 1024:.0f} KB/s")
                                    if len(urls) > 1 and spd < FAST_BPS and not settled:
                                        if len(speeds) < len(urls):               # còn máy chủ chưa thử
                                            raise _Slow(f"chậm {spd / 1024:.0f} KB/s")
                                        best = max(speeds, key=speeds.get)
                                        if best != at % len(urls) and speeds[best] > spd * 1.5:
                                            settled = True                         # thử hết rồi: về máy nhanh nhất, ở đó luôn
                                            raise _Slow(f"chậm {spd / 1024:.0f} KB/s", goto=best)
                                        settled = True
                                win_t, win_n = now, have
            size = part.stat().st_size if part.exists() else 0
            if total and size != total:
                raise RuntimeError(f"file nhận được {_mb(size)}, đúng ra {_mb(total)}")
            try:
                part.replace(dest)
            except OSError:
                return False, BUSY
            _drop(meta)
            return True, None
        except Stopped:
            give_up()
            raise
        except Exception as e:
            last_err = str(e) if not isinstance(e, _Slow) else f"máy chủ trả {e}"
            got = (part.stat().st_size if part.exists() else 0) > before
            stuck = 0 if got else stuck + 1
            if stuck >= retries:
                break
            if len(urls) > 1:                                  # thử máy chủ khác của cùng file
                at = e.goto if isinstance(e, _Slow) and e.goto is not None else at + 1
            if log:
                log(f"   {'đứng / đứt kết nối' if not isinstance(e, _Slow) else last_err}"
                    f" ({_mb(part.stat().st_size if part.exists() else 0)}), "
                    + (f"chuyển sang máy chủ khác ({at % len(urls) + 1}/{len(urls)}), tải tiếp..."
                       if len(urls) > 1 else "nối lại tải tiếp..."))
            sleep(min(2 * max(stuck, 1), 10))
    give_up()
    if keep_part and part.exists() and log:
        log(f"   giữ phần đã tải ({_mb(part.stat().st_size)}): bấm tải lại sau, tool tải tiếp từ chỗ dở.")
    return False, last_err


def video_urls(aweme):
    """Các link tải CÙNG MỘT file video (bản chất lượng cao nhất) ở các máy chủ khác nhau, link đầu = pick_video_url."""
    v = aweme.get("video") or {}
    best = None
    for br in v.get("bit_rate") or []:
        urls = (br.get("play_addr") or {}).get("url_list") or []
        if urls and (best is None or br.get("bit_rate", 0) > best[0]):
            best = (br.get("bit_rate", 0), urls)
    urls = best[1] if best else (v.get("play_addr") or {}).get("url_list") or []
    return list(dict.fromkeys(norm_url(u) for u in urls if u))


SCROLL_JS = """() => {
  // Cuộn mọi khung có thanh cuộn xuống đáy (Douyin để danh sách video trong một khung cuộn riêng)
  let n = 0;
  for (const el of [document.scrollingElement, ...document.querySelectorAll('*')]) {
    if (!el) continue;
    const st = getComputedStyle(el);
    if (el === document.scrollingElement || /(auto|scroll)/.test(st.overflowY)) {
      if (el.scrollHeight > el.clientHeight + 50) { el.scrollTop = el.scrollHeight; n++; }
    }
  }
  window.scrollTo(0, document.body.scrollHeight);
  return n;
}"""

# Khung "Log in to Douyin" (đăng nhập bằng QR/SĐT) hay bật lên che trang. Tìm nút X và bấm.
CLOSE_LOGIN_JS = """() => {
  const vis = el => { if (!el) return false; const r = el.getBoundingClientRect(); return r.width > 0 && r.height > 0; };
  const sels = ['.dy-account-close', '[class*="dy-account-close"]', '[data-e2e="login-close"]',
                '#login-panel-new [class*="close"]', '[id^="login-pa"] [class*="close"]',
                '[class*="login-panel"] [class*="close"]', '[class*="login"] [class*="close"]'];
  for (const s of sels) {
    const el = document.querySelector(s);
    if (vis(el)) { el.click(); return 'sel|' + s; }
  }
  const panel = document.querySelector('#login-panel-new, [id^="login-pa"], [class*="login-panel"]');
  if (!vis(panel)) return '';
  // Không có mã nhận diện nút X: tìm "thẻ" đăng nhập (khối lớn nhất) rồi bấm phần tử nhỏ ở góc phải-trên của nó
  let card = null, best = 0;
  for (const el of panel.querySelectorAll('*')) {
    const r = el.getBoundingClientRect();
    if (r.width >= 400 && r.width <= 1100 && r.height >= 300 && r.height <= 800 && r.width * r.height > best) { card = el; best = r.width * r.height; }
  }
  if (card) {
    const c = card.getBoundingClientRect();
    const cands = [];
    for (const el of card.querySelectorAll('*')) {
      const r = el.getBoundingClientRect();
      if (r.width >= 10 && r.width <= 70 && r.height >= 10 && r.height <= 70 && r.right > c.right - 90 && r.top < c.top + 90) cands.push(el);
    }
    const nm = e => e.tagName + '.' + String(e.className && e.className.baseVal !== undefined ? e.className.baseVal : e.className).slice(0, 40);
    const d = 'card ' + Math.round(c.width) + 'x' + Math.round(c.height) + ' ứng viên: ' + cands.slice(0, 5).map(nm).join(' , ');
    if (cands.length) { cands[0].click(); return 'geo|' + d; }
    return 'esc|' + d + ' | HTML: ' + card.outerHTML.slice(0, 300).replace(/\\s+/g, ' ');
  }
  return 'esc|không thấy thẻ; HTML: ' + panel.outerHTML.slice(0, 300).replace(/\\s+/g, ' ');
}"""

def close_login_popup(page, log=None, state=None):
    """Nếu đang có khung đăng nhập Douyin (đang hiện) thì đóng (bấm X). Trả về True nếu thấy khung."""
    try:
        raw = page.evaluate(CLOSE_LOGIN_JS)
        kind, _, dbg = (raw or "").partition("|")
        if kind == "esc":
            page.keyboard.press("Escape")
        if kind:
            if state is None:
                state = {}
            n = state["n"] = state.get("n", 0) + 1
            if log and (n == 1 or n % 20 == 0):
                log(f"Thấy khung đăng nhập Douyin (lần {n}), cách đóng: {kind}. {dbg[:420]}")
            return True
    except Exception:
        pass
    return False

# ---- Lấy danh sách trực tiếp từ trang kênh (khi Douyin không trả dữ liệu API cho Chromium tự động) ----
# Trang kênh vẫn hiện lưới video dù chưa đăng nhập. Đọc link /video/<id>, tiêu đề và ảnh bìa từ lưới đó.
GRID_JS = r"""() => {
  const rows = [];
  // Ưu tiên khung bài đăng của kênh, tránh lẫn video gợi ý của kênh khác
  const root = document.querySelector('[data-e2e="user-post-list"]') || document;
  for (const a of root.querySelectorAll('a[href*="/video/"]')) {
    const href = a.getAttribute('href') || '';
    const id = (href.split('/video/')[1] || '').split(/[^0-9]/)[0];
    if (!id) continue;
    const img = a.querySelector('img');
    let cover = img ? (img.currentSrc || img.src || '') : '';
    if (cover.startsWith('data:')) cover = '';
    const box = a.closest('li') || a;
    const all = (box.innerText || '').split('\n').map(s => s.trim()).filter(s => s);
    const number = /^[0-9.,]+[KkWw万亿]?$/;
    const lines = all.filter(s => !number.test(s));
    lines.sort((x, y) => y.length - x.length);
    rows.push({id: id, cover: cover, title: lines[0] || '', likes: all.find(s => number.test(s)) || ''});
  }
  return rows;
}"""

# Trên trang một video: lấy link file mp4 từ thẻ <video>.
# Ảnh bìa trên trang một video (dùng khi không bắt được dữ liệu của video)
PAGE_COVER_JS = """() => {
  const v = document.querySelector('video');
  if (v && /^https?:/.test(v.poster || '')) return v.poster;
  const p = document.querySelector('xg-poster, .xgplayer-poster');
  const m = p && /url\\(["']?(https?:[^"')]+)/.exec(getComputedStyle(p).backgroundImage || '');
  if (m) return m[1];
  const og = document.querySelector('meta[property="og:image"]');
  return og ? og.content : '';
}"""

VIDEO_SRC_JS = r"""() => {
  const urls = [];
  for (const v of document.querySelectorAll('video')) {
    if (v.currentSrc) urls.push(v.currentSrc);
    if (v.src) urls.push(v.src);
    for (const s of v.querySelectorAll('source')) if (s.src) urls.push(s.src);
  }
  return urls.filter(u => u.startsWith('http'));
}"""


def parse_count(text):
    """"5k" -> 5000, "1,5k" -> 1500, "2.1万" -> 21000, "10000" -> 10000; không đọc được thì None."""
    m = re.fullmatch(r"\s*(\d+(?:[.,]\d+)?)\s*([kKmMwW万亿]?)\s*", str(text or ""))
    if not m:
        return None
    number, unit = m.group(1), m.group(2).lower()
    if not unit:
        return int(re.sub(r"[.,]", "", number))              # số đầy đủ: dấu chấm / phẩy là phân cách hàng nghìn
    scale = {"k": 1_000, "m": 1_000_000, "w": 10_000, "万": 10_000, "亿": 100_000_000}[unit]
    return round(float(number.replace(",", ".")) * scale)


def format_count(n):
    """Số like / view cho dễ đọc: 856, 5,2k, 1,3M. Làm tròn XUỐNG để 4999 không hiện thành 5k. None -> "-"."""
    if n is None:
        return "-"
    if n < 1000:
        return str(n)
    value, unit = (n / 1_000_000, "M") if n >= 1_000_000 else (n / 1000, "k")
    return f"{int(value * 10) / 10:.1f}".replace(".0", "").replace(".", ",") + unit


def video_stats(a):
    """(số like, số view) của một video; None = không biết. Douyin thường không công khai view (trả 0)."""
    s = a.get("statistics") or {}
    like = s.get("digg_count")
    return (int(like) if like is not None else None), (int(s["play_count"]) if s.get("play_count") else None)


def post_year(a):
    """Năm đăng video, hoặc None nếu không biết."""
    return datetime.fromtimestamp(a["create_time"]).year if a.get("create_time") else None


def filter_items(items, year=None, min_like=None):
    """ID các video đăng trong năm `year` và có từ `min_like` like trở lên (None = không xét điều kiện đó)."""
    return [a["aweme_id"] for a in items
            if (year is None or post_year(a) == year)
            and (min_like is None or (video_stats(a)[0] or 0) >= min_like)]


def enough_matches(items, limit, year=None, min_like=None):
    """Đã đủ `limit` video khớp điều kiện chưa (limit = 0: không giới hạn nên không bao giờ "đủ")."""
    return bool(limit) and len(filter_items(items, year, min_like)) >= limit


def cut_to_limit(items, limit, year=None, min_like=None):
    """Cắt danh sách (mới nhất đứng trước) ngay sau video khớp thứ `limit`. Video không khớp đứng xen giữa vẫn giữ,
    để nới điều kiện thì xem được mà không phải lấy lại."""
    if not limit:
        return items
    match, count = set(filter_items(items, year, min_like)), 0
    for i, a in enumerate(items):
        count += a["aweme_id"] in match
        if count >= limit:
            return items[:i + 1]
    return items


def dom_to_aweme(row):
    """Chuyển 1 ô trên lưới thành dict giống aweme của API. ID video của Douyin có 32 bit cao là mốc thời gian (giây)."""
    vid = row["id"]
    ts = int(vid) >> 32
    a = {"aweme_id": vid, "desc": row.get("title", ""), "create_time": ts if 1_400_000_000 < ts < 4_000_000_000 else 0,
         "video": {"cover": {"url_list": [row["cover"]] if row.get("cover") else []}}, "_dom": True}
    likes = parse_count(row.get("likes"))                    # ô trên lưới kênh ghi số like
    if likes is not None:
        a["statistics"] = {"digg_count": likes}
    return a


def scrape_grid(page, log, stop, enough, total, prog, popup):
    """Cuộn trang kênh và đọc lưới video. Trả về list dict {id, cover, title}."""
    found = {}
    idle = 0
    page.mouse.move(640, 500)
    for _ in range(120):
        if stop.is_set():
            raise Stopped()
        close_login_popup(page, log, popup)
        try:
            rows = page.evaluate(GRID_JS)
        except Exception:
            rows = []
        before = len(found)
        for r in rows:
            found.setdefault(r["id"], r)
        n = len(found)
        if n != before:
            log(f"Đã đọc {n}{('/' + str(total)) if total else ''} video từ trang kênh...")
            if total:
                prog(n, total)
            idle = 0
        else:
            idle += 1
        if enough([dom_to_aweme(r) for r in found.values()]) or (total and n >= total) or idle >= 6:
            break
        try:
            page.evaluate(SCROLL_JS)
        except Exception:
            pass
        page.mouse.wheel(0, 3000)
        page.keyboard.press("End")
        page.wait_for_timeout(1500)
    return list(found.values())


def resolve_dom_videos(need, browser, log, prog, stop):
    """Mở từng trang video bằng trình duyệt để lấy link mp4, gắn vào item (item['video']['play_addr'])."""
    try:
        from playwright.sync_api import sync_playwright
    except ImportError:
        raise RuntimeError("Thiếu thư viện. Chạy: python -m pip install playwright requests")
    log(f"Lấy link tải của {len(need)} video bằng trình duyệt (danh sách đọc từ trang nên chưa có link)...")
    hidden = browser.get("hidden", True)
    args = ["--disable-backgrounding-occluded-windows", "--disable-renderer-backgrounding",
            "--disable-background-timer-throttling"]
    if hidden:
        args.append("--window-position=-32000,-32000")
    popup = {"n": 0}
    with sync_playwright() as p:
        ctx = p.chromium.launch_persistent_context(
            browser["profile"], channel=browser.get("channel"), headless=False,
            viewport={"width": 1280, "height": 900}, args=args)
        page = ctx.pages[0] if ctx.pages else ctx.new_page()
        ok = 0
        for i, a in enumerate(need, 1):
            if stop.is_set():
                ctx.close()
                raise Stopped()
            vid = a["aweme_id"]
            url = None
            try:
                page.goto(f"https://www.douyin.com/video/{vid}", wait_until="domcontentloaded")
                t0 = time.time()
                while not url and time.time() - t0 < 20:
                    page.wait_for_timeout(700)
                    close_login_popup(page, None, popup)
                    srcs = page.evaluate(VIDEO_SRC_JS)
                    mp4 = [u for u in srcs if "video_mp4" in u or ".mp4" in u]
                    url = (mp4 or srcs or [None])[0]
            except Exception as e:
                log(f"   [{i}/{len(need)}] lỗi mở trang {vid}: {e}")
            if url:
                a["video"]["play_addr"] = {"url_list": [url]}
                ok += 1
            else:
                log(f"   [{i}/{len(need)}] không thấy link video trên trang {vid}")
            prog(i, len(need))
        ctx.close()
    log(f"Đã lấy được link của {ok}/{len(need)} video.")


# ---- Tải video lẻ từ link (douyin.com/video/<id>, ...?modal_id=<id>, v.douyin.com/...) ----
# Thứ tự ƯU TIÊN: modal_id là video đang mở đè lên trang (video người dùng đang xem), rồi tới tham số khác,
# cuối cùng mới đến ID trong đường dẫn (/video/<A>?modal_id=<B> nghĩa là đang xem B).
VIDEO_ID_PATTERNS = [r"[?&#]modal_id=(\d{15,21})", r"[?&#](?:vid|aweme_id|item_id)=(\d{15,21})",
                     r"/(?:video|note|share/video)/(\d{15,21})"]


def parse_video_links(text):
    """Tách video trong đoạn chữ dán vào: MỖI LINK CHỈ RA MỘT VIDEO (mỗi dòng một link, hoặc lẫn trong chữ chia sẻ,
    hoặc nhiều link dính liền nhau). Trả về (danh sách ID theo thứ tự, danh sách link rút gọn v.douyin.com)."""
    ids, shorts = [], []
    for line in re.split(r"[\r\n]+|(?=https?://)", text or ""):
        line = line.strip()
        if not line:
            continue
        found = None
        for pat in VIDEO_ID_PATTERNS:
            m = re.search(pat, line)
            if m:
                found = m.group(1)
                break
        if not found and re.fullmatch(r"\d{15,21}", line):
            found = line  # chỉ dán số ID
        if found:
            if found not in ids:
                ids.append(found)
            continue
        m = re.search(r"https?://v\.douyin\.com/[0-9A-Za-z_\-]+/?", line)
        if m and m.group(0) not in shorts:
            shorts.append(m.group(0))
    return ids, shorts


def channel_of(a):
    """Kênh đăng video: dict(name, id, username, url, folder), hoặc None nếu không có thông tin tác giả (video lấy từ
    trình phát). id = ID số của tài khoản; username = ID Douyin (抖音号); folder = "<tên>_<id>_<username>"
    (rỗng nếu không biết id: khi đó không tạo thư mục con)."""
    au = a.get("author") or {}
    name = " ".join((au.get("nickname") or "").split())
    sec = au.get("sec_uid") or ""
    if not re.fullmatch(r"[0-9A-Za-z_.\-]+", sec):             # chữ lạ thì bỏ, không ghép vào đường link
        sec = ""
    if not name and not sec:
        return None
    uid = str(au.get("uid") or "")
    uid = uid if uid.isdigit() and uid != "0" else ""
    username = str(au.get("unique_id") or au.get("short_id") or "").strip()
    username = "" if username == "0" else username

    def part(text):                                          # một khúc của tên thư mục
        return " ".join(safe(text, 30).split()).strip(". ") if text.strip() else ""

    folder = "_".join(p for p in (part(name) or "kenh", uid, part(username)) if p) if uid else ""
    return dict(name=name or "(không rõ tên)", id=uid, username=username,
                url=f"https://www.douyin.com/user/{sec}" if sec else "", folder=folder)


def channels_of(items):
    """Các kênh (không trùng, theo thứ tự gặp) của danh sách video, kèm số video mỗi kênh."""
    found = {}
    for a in items:
        ch = channel_of(a)
        if ch:
            key = ch["url"] or ch["id"] or ch["name"]
            found.setdefault(key, dict(ch, count=0))["count"] += 1
    return list(found.values())


def list_channel(user, items, url):
    """Kênh của danh sách lấy ở trang kênh: ưu tiên thông tin trang cá nhân (`user`, có username), thiếu thì lấy từ
    video của đúng kênh đó."""
    au = next((a["author"] for a in items
               if (a.get("author") or {}).get("sec_uid") and a["author"]["sec_uid"] in (url or "")), {})
    merged = dict(au)
    merged.update({k: v for k, v in (user or {}).items() if v})
    return channel_of({"author": merged})


def channel_dir(out, ch):
    """Thư mục của kênh `ch` trong `out`. Đã có thư mục mang ID kênh (kể cả khi kênh đổi tên) thì dùng lại; `out`
    chính là thư mục của kênh đó thì dùng luôn; không biết ID kênh thì trả `out`."""
    out = Path(out).expanduser()
    if not ch or not ch.get("id"):
        return out
    tag = re.compile(rf"_{ch['id']}(_|$)")
    if tag.search(out.name):
        return out
    if out.is_dir():
        for d in sorted(out.iterdir()):
            if d.is_dir() and tag.search(d.name):
                return d
    return out / ch["folder"]


def fetch_videos(cfg, log, prog, wait_user, stop):
    """Lấy thông tin các video lẻ bằng Chrome thật (cùng profile với tab tải kênh).
    cfg: text (các link), profile, channel, hidden.
    Mở trang từng video, bắt phản hồi aweme/detail (có link phát KHÔNG watermark: play_addr / bit_rate,
    không dùng download_addr là bản có watermark); không có thì lấy link từ thẻ <video> của trình phát.
    Trả về dict giống collect_list để dùng thẳng với download_items."""
    try:
        from playwright.sync_api import sync_playwright
    except ImportError:
        raise RuntimeError("Thiếu thư viện. Chạy: python -m pip install playwright requests")
    ids, shorts = parse_video_links(cfg["text"])
    if not ids and not shorts:
        raise RuntimeError("Không thấy link video nào. Dán link dạng douyin.com/video/..., link có modal_id=..., "
                           "hoặc link chia sẻ v.douyin.com/...")
    hidden = cfg.get("hidden", True)
    args = ["--disable-backgrounding-occluded-windows", "--disable-renderer-backgrounding",
            "--disable-background-timer-throttling"]
    if hidden:
        args.append("--window-position=-32000,-32000")
    details = {}
    popup = {"n": 0}
    items, failed = [], []
    log("Đang mở Chrome ở chế độ ẩn..." if hidden else "Đang mở Chrome...")
    with sync_playwright() as p:
        ctx = p.chromium.launch_persistent_context(
            cfg["profile"], channel=cfg.get("channel"), headless=False,
            viewport={"width": 1280, "height": 900}, args=args)
        page = ctx.pages[0] if ctx.pages else ctx.new_page()

        def on_response(resp):
            if "aweme/detail" not in resp.url:
                return
            try:
                a = (resp.json() or {}).get("aweme_detail") or {}
            except Exception:
                return
            if a.get("aweme_id"):
                details[a["aweme_id"]] = a

        page.on("response", on_response)
        try:
            for s in shorts:  # link rút gọn: mở để lấy link thật rồi tách ID
                if stop.is_set():
                    raise Stopped()
                try:
                    page.goto(s, wait_until="domcontentloaded")
                    page.wait_for_timeout(1500)
                    got, _ = parse_video_links(page.url)
                    if got:
                        ids += [i for i in got if i not in ids]
                    else:
                        log(f"Link rút gọn không phải link video: {s}")
                except Stopped:
                    raise
                except Exception as e:
                    log(f"Không mở được link rút gọn {s}: {e}")
            log(f"Có {len(ids)} video cần lấy thông tin: {', '.join(ids)}")
            for n, vid in enumerate(ids, 1):
                if stop.is_set():
                    raise Stopped()
                a, src = None, None
                try:
                    page.goto(f"https://www.douyin.com/video/{vid}", wait_until="domcontentloaded")
                    t0 = time.time()
                    while time.time() - t0 < 20:
                        if stop.is_set():
                            raise Stopped()
                        page.wait_for_timeout(500)
                        close_login_popup(page, log, popup)
                        a = details.get(vid)
                        if a and pick_video_url(a):
                            break
                        if time.time() - t0 > 6:  # chưa thấy dữ liệu: thử lấy link từ trình phát
                            srcs = page.evaluate(VIDEO_SRC_JS)
                            mp4 = [u for u in srcs if "video_mp4" in u or ".mp4" in u]
                            src = (mp4 or srcs or [None])[0]
                            if src:
                                break
                except Stopped:
                    raise
                except Exception as e:
                    log(f"[{n}/{len(ids)}] lỗi mở trang video {vid}: {e}")
                if a and pick_video_url(a):
                    items.append(a)
                    ch = channel_of(a)
                    log(f"[{n}/{len(ids)}] {vid}: {(a.get('desc') or '').strip()[:60]}"
                        + (f"  (kênh: {ch['name']})" if ch else ""))
                elif src:
                    title = re.sub(r"\s*-\s*抖音\s*$", "", page.title() or "").strip()
                    if a:                                      # có thông tin video, chỉ thiếu link phát
                        it = dict(a, video=dict(a.get("video") or {}, play_addr={"url_list": [src]}))
                    else:
                        try:
                            image = page.evaluate(PAGE_COVER_JS) or ""
                        except Exception:
                            image = ""
                        it = dom_to_aweme({"id": vid, "cover": image, "title": title})
                        it["video"]["play_addr"] = {"url_list": [src]}
                    items.append(it)
                    log(f"[{n}/{len(ids)}] {vid}: lấy link từ trình phát"
                        + ("" if thumb_urls(it) else " (không tìm được thumbnail)") + f". {title[:50]}")
                else:
                    failed.append(vid)
                    log(f"[{n}/{len(ids)}] {vid}: KHÔNG lấy được link video (video riêng tư/đã gỡ, "
                        "hoặc Douyin bắt đăng nhập)")
                prog(n, len(ids))
            if failed and not items:
                log("Không lấy được video nào. Cửa sổ Chrome sẽ hiện ra: đăng nhập Douyin (nếu cần) rồi bấm "
                    "'Đã đăng nhập xong - Tiếp tục', sau đó bấm tải lại.")
                if hidden:
                    try:
                        cdp = ctx.new_cdp_session(page)
                        wid = cdp.send("Browser.getWindowForTarget")["windowId"]
                        cdp.send("Browser.setWindowBounds", {"windowId": wid, "bounds": {"windowState": "normal"}})
                        cdp.send("Browser.setWindowBounds",
                                 {"windowId": wid, "bounds": {"left": 80, "top": 40, "width": 1280, "height": 900}})
                    except Exception:
                        pass

                def ready():
                    page.wait_for_timeout(200)
                    return False
                wait_user(ready)
            ua = page.evaluate("navigator.userAgent")
            cookies = ctx.cookies()
        finally:
            try:
                ctx.close()
            except Exception:
                pass  # Chrome đã tự đóng (người dùng tắt cửa sổ): giữ lỗi gốc, không che bằng lỗi đóng
    if stop.is_set():
        raise Stopped()
    log(f"Lấy thông tin xong: {len(items)}/{len(ids)} video" + (f", lỗi {len(failed)}" if failed else "") + ".")
    for ch in channels_of(items):
        log(f"Kênh: {ch['name']}  |  ID kênh: {ch['id'] or '?'}  |  Username: {ch['username'] or '?'}  |  "
            f"{ch['url'] or 'không có link kênh'}")
    return dict(items=items, cookies=cookies, ua=ua, total=len(ids), failed=failed,
                browser=dict(profile=cfg["profile"], channel=cfg.get("channel"), hidden=hidden))


def open_for_login(cfg, log, prog, wait_user, stop):
    """Mở Chrome (cùng profile với lúc lấy danh sách) tới douyin.com để người dùng tự đăng nhập
    (quét mã QR). Đăng nhập được lưu trong profile, các lần sau không phải làm lại.
    Chờ đến khi người dùng bấm Tiếp tục (wait_user) hoặc bấm Dừng."""
    try:
        from playwright.sync_api import sync_playwright
    except ImportError:
        raise RuntimeError("Thiếu thư viện. Chạy: python -m pip install playwright requests")
    log("Đang mở Chrome tới douyin.com ...")
    with sync_playwright() as p:
        ctx = p.chromium.launch_persistent_context(
            cfg["profile"], channel=cfg["channel"], headless=False,
            viewport={"width": 1280, "height": 900},
            args=["--disable-backgrounding-occluded-windows", "--disable-renderer-backgrounding",
                  "--disable-background-timer-throttling"])
        page = ctx.pages[0] if ctx.pages else ctx.new_page()
        page.goto("https://www.douyin.com/", wait_until="domcontentloaded")
        log("Chrome đã mở douyin.com. Mở 'Màn hình Chrome', đăng nhập (quét mã QR bằng app Douyin), "
            "xong bấm 'Tiếp tục'. Đăng nhập được lưu cho các lần sau.")

        def ready():
            page.wait_for_timeout(200)  # cho Playwright xử lý sự kiện của trang trong lúc chờ
            return False
        wait_user(ready)
        ctx.close()
    if stop.is_set():
        raise Stopped()
    log("Đã đóng Chrome. Đăng nhập (nếu đã làm) được lưu trong profile.")
    return "ok"


def collect_list(cfg, log, prog, wait_user, stop):
    """Bước 1: dùng Chrome lấy danh sách video + cookie. Trả về dict(items, cookies, ua, total).
    cfg["year"], cfg["min_like"] (tuỳ chọn): điều kiện lấy; khi đó cfg["limit"] đếm số video KHỚP điều kiện."""
    try:
        from playwright.sync_api import sync_playwright
    except ImportError:
        raise RuntimeError("Thiếu thư viện. Chạy: python -m pip install playwright requests")

    if cfg.get("short"):
        log(f"Đang mở link rút gọn {cfg['short']} ...")
        cfg["url"] = resolve_short(cfg["short"])
        log(f"Link kênh: {cfg['url']}")
    out = Path(cfg["out"]).expanduser()
    out.mkdir(parents=True, exist_ok=True)
    limit = cfg["limit"]
    year, min_like = cfg.get("year"), cfg.get("min_like")

    def full(items):
        return enough_matches(items, limit, year, min_like)

    collected = {}
    info = {"total": None, "has_more": True, "posts": []}
    popup = {"n": 0}

    hidden = cfg.get("hidden", True)
    log("Đang mở Chrome ở chế độ ẩn..." if hidden else "Đang mở Chrome...")
    with sync_playwright() as p:
        # Chế độ ẩn: vẫn là Chrome thật (Douyin không chặn), chỉ đặt cửa sổ ra ngoài màn hình.
        extra = ["--window-position=-32000,-32000"] if hidden else []
        # không cho Chrome "ngủ" khi cửa sổ bị che/ẩn, nếu không trang sẽ không tải thêm video khi cuộn
        extra += ["--disable-backgrounding-occluded-windows", "--disable-renderer-backgrounding",
                  "--disable-background-timer-throttling"]
        ctx = p.chromium.launch_persistent_context(
            cfg["profile"], channel=cfg["channel"], headless=False,
            viewport={"width": 1280, "height": 900}, args=extra)
        page = ctx.pages[0] if ctx.pages else ctx.new_page()

        def show_window():
            try:
                cdp = ctx.new_cdp_session(page)
                wid = cdp.send("Browser.getWindowForTarget")["windowId"]
                cdp.send("Browser.setWindowBounds", {"windowId": wid, "bounds": {"windowState": "normal"}})
                cdp.send("Browser.setWindowBounds",
                         {"windowId": wid, "bounds": {"left": 80, "top": 40, "width": 1280, "height": 900}})
                page.bring_to_front()
            except Exception as e:
                log(f"(Không đưa được cửa sổ Chrome ra giữa: {e})")

        def on_response(resp):
            u = resp.url
            if "aweme/post" in u:
                try:
                    data = resp.json()
                except Exception:
                    try:
                        body = resp.body()
                        snip = body[:80].decode("utf-8", "replace").replace("\n", " ")
                        info["posts"].append(f"HTTP {resp.status}, thân {len(body)} byte, không phải JSON: '{snip}'")
                    except Exception:
                        info["posts"].append(f"HTTP {resp.status}, không đọc được thân phản hồi")
                    return
                lst = data.get("aweme_list") or []
                info["posts"].append(f"HTTP {resp.status}, {len(lst)} video, status_code={data.get('status_code')}, "
                                     f"msg={str(data.get('status_msg') or '')[:60]}")
                for a in lst:
                    if a.get("aweme_id"):
                        collected[a["aweme_id"]] = a
                info["has_more"] = bool(data.get("has_more", 1))
            elif "user/profile/other" in u:
                try:
                    user = resp.json().get("user") or {}
                    if user:
                        info["user"] = user                  # tên, ID, username của kênh
                    if user.get("aweme_count"):
                        info["total"] = int(user["aweme_count"])
                except Exception:
                    pass

        page.on("response", on_response)
        page.goto(cfg["url"], wait_until="domcontentloaded")
        # Tự chờ danh sách video xuất hiện (tối đa 25 giây)
        t0 = time.time()
        closed_at, reloads = None, 0
        while not collected and time.time() - t0 < 25:
            if stop.is_set():
                ctx.close()
                raise Stopped()
            page.wait_for_timeout(500)
            if close_login_popup(page, log, popup):
                closed_at = closed_at or time.time()
            if closed_at and not collected and time.time() - closed_at > 3 and reloads < 2:
                # đã đóng khung đăng nhập mà vẫn chưa có danh sách -> tải lại trang để lấy lại
                log("Đã đóng khung đăng nhập nhưng chưa có danh sách, tải lại trang để lấy lại...")
                page.reload(wait_until="domcontentloaded")
                reloads, closed_at, t0 = reloads + 1, None, time.time()
            if time.time() - t0 > 8 and not collected:
                page.mouse.wheel(0, 1500)  # đôi khi phải cuộn nhẹ Douyin mới gọi danh sách
        if collected:
            log(f"Đã tự nhận danh sách video ({len(collected)} video đầu tiên), bắt đầu cuộn...")
        else:
            try:
                has_cap = page.evaluate("!!document.querySelector('#captcha_container, .captcha_verify_container, [class*=captcha]')")
                log(f"[Chẩn đoán] Trang: {page.url[:90]} | Tiêu đề: {page.title()[:50]} | "
                    f"Khung đăng nhập thấy {popup['n']} lần | Captcha: {'có' if has_cap else 'không'}")
                dom = page.evaluate("""() => ({
                    videos: document.querySelectorAll('a[href*="/video/"]').length,
                    renderData: !!document.querySelector('#RENDER_DATA'),
                    webdriver: navigator.webdriver, lang: navigator.language, ua: navigator.userAgent.slice(0, 90)})""")
                log(f"[Chẩn đoán] Trong trang: {dom}")
                log("[Chẩn đoán] Phản hồi aweme/post: " + (" ; ".join(info["posts"][:5]) or "KHÔNG có phản hồi nào"))
            except Exception as e:
                log(f"[Chẩn đoán] lỗi: {e}")
            # Không cần đăng nhập: trang kênh vẫn hiện lưới video -> đọc danh sách thẳng từ trang
            log("Douyin không trả danh sách qua API, thử đọc danh sách trực tiếp từ trang kênh (không cần đăng nhập)...")
            try:
                rows = scrape_grid(page, log, stop, full, info["total"], prog, popup)
            except Stopped:
                ctx.close()
                raise
            for r in rows:
                collected.setdefault(r["id"], dom_to_aweme(r))  # không đè lên dữ liệu API (API có sẵn link tải)

            def has_api():
                return any(not a.get("_dom") for a in collected.values())

            enough = full(list(collected.values())) or (info["total"] and len(collected) >= info["total"])
            if not enough and not has_api():
                # Thiếu video thì KHÔNG coi là xong: giữ Chrome mở để người dùng đăng nhập rồi lấy tiếp
                log(f"Cảnh báo: mới đọc được {len(collected)}/{info['total'] or '?'} video vì Douyin không trả phần còn lại. "
                    "Đăng nhập trong cửa sổ Chrome rồi bấm tiếp tục để lấy đủ, hoặc bấm tiếp tục luôn để dùng "
                    "danh sách thiếu này.")
                if hidden:
                    show_window()

                def ready():
                    page.wait_for_timeout(200)  # cho Playwright nhận phản hồi mạng
                    return has_api()
                wait_user(ready)
                if not stop.is_set() and not has_api():
                    log("Tải lại trang kênh để lấy tiếp danh sách...")
                    try:
                        page.goto(cfg["url"], wait_until="domcontentloaded")
                        t1 = time.time()
                        while not has_api() and not stop.is_set() and time.time() - t1 < 15:
                            page.wait_for_timeout(500)
                    except Exception as e:
                        log(f"Không tải lại được trang: {e}")
            if not has_api():
                info["has_more"] = False  # chỉ có danh sách đọc từ trang, cuộn tiếp cũng không ra thêm
        if stop.is_set():
            ctx.close()
            raise Stopped()

        def tot():
            return f"/{info['total']}" if info["total"] else ""

        page.mouse.move(640, 500)  # đặt chuột giữa danh sách để cuộn đúng khung
        idle, last, shown_win = 0, len(collected), False
        while True:
            if stop.is_set():
                ctx.close()
                raise Stopped()
            n = len(collected)
            if full(list(collected.values())):
                break
            if not info["has_more"] or (info["total"] and n >= info["total"]):
                break  # Douyin báo đã hết video
            close_login_popup(page, log, popup)  # khung đăng nhập có thể bật lại giữa chừng và chặn cuộn
            try:
                page.evaluate(SCROLL_JS)
            except Exception:
                pass
            page.mouse.wheel(0, 4000)
            page.keyboard.press("End")
            page.wait_for_timeout(1500)  # chờ bằng Playwright để nó kịp nhận dữ liệu mạng
            n = len(collected)
            if n != last:
                log(f"Đã lấy {n}{tot()} video...")
                if info["total"]:
                    prog(n, info["total"])
                idle, last = 0, n
            else:
                idle += 1
                if idle == 6 and hidden and not shown_win:
                    # ẩn mà không cuộn được -> hiện cửa sổ ra thử tiếp
                    log("Chưa lấy thêm được video ở chế độ ẩn, đưa cửa sổ Chrome ra để thử tiếp...")
                    show_window()
                    page.mouse.move(640, 500)
                    shown_win, idle = True, 0
                elif idle >= 8:
                    break
        ua = page.evaluate("navigator.userAgent")
        cookies = ctx.cookies()
        ctx.close()

    items = sorted(collected.values(), key=lambda a: a.get("create_time", 0), reverse=True)
    items = cut_to_limit(items, limit, year, min_like)
    (out / "links.txt").write_text(
        "\n".join(f"https://www.douyin.com/video/{a['aweme_id']}" for a in items), encoding="utf-8")
    msg = f"Lấy danh sách xong: {len(items)}{tot()} video. Chrome đã đóng."
    if info["total"] and len(items) < info["total"] and not limit:
        msg += (f" (Kênh báo {info['total']}, chênh {info['total'] - len(items)} video: có thể là video ẩn/riêng tư/đã gỡ, "
                "hoặc đã tải về từ trước. Bấm 'Lấy danh sách' lại nếu muốn thử tiếp.)")
    log(msg)
    prog(1, 1)                   # xong: kênh có thể báo nhiều hơn số lấy được, đừng để thanh dừng lưng chừng
    channel = list_channel(info.get("user"), items, cfg["url"])
    if channel:
        log(f"Kênh: {channel['name']}  |  ID kênh: {channel['id'] or '?'}  |  Username: {channel['username'] or '?'}")
    return dict(items=items, cookies=cookies, ua=ua, total=info["total"], channel=channel,
                browser=dict(profile=cfg["profile"], channel=cfg["channel"], hidden=hidden))

def download_items(cfg, res, log, prog, stop):
    """Bước 2: tải video + thumbnail từ danh sách đã lấy.
    cfg["by_channel"]: mỗi kênh một thư mục con "<tên kênh>_<ID kênh>_<username>" trong cfg["out"] (không rõ ID kênh thì
    lưu ngay trong cfg["out"]). cfg["per_video"] (tab 1b): mỗi video MỘT thư mục riêng ngay trong cfg["out"]
    (phieu.folder_name: <ngày>_<giờ phút tải>_<kênh>_<tên truyện>_<6 số ID>) kèm phiếu thong_tin.txt; ảnh bìa, tiêu đề
    nằm ngay cạnh video. Video đã tải trước đó (ở cfg["out"], thư mục kênh con hay thư mục riêng) thì bỏ qua, không dời
    chỗ. Ghi lại các thư mục đã dùng vào res["folders"]."""
    try:
        import requests
    except ImportError:
        raise RuntimeError("Thiếu thư viện. Chạy: python -m pip install requests")
    out = Path(cfg["out"]).expanduser()
    out.mkdir(parents=True, exist_ok=True)
    items, cookies, ua = res["items"], res["cookies"], res["ua"]
    mute = bool(cfg.get("mute"))                             # tải không có âm thanh: bỏ tiếng sau khi tải xong
    track = Path(cfg["music"]) if mute and cfg.get("music") else None     # (tuỳ chọn) bài nhạc thay vào tiếng gốc
    if track and not track.is_file():
        raise RuntimeError(f"Không thấy file nhạc: {track}. Chọn lại nhạc hoặc chọn '(không nhạc)'.")
    if mute and not shutil.which("ffmpeg"):
        raise RuntimeError("Không tìm thấy 'ffmpeg' để bỏ âm thanh. Cài ffmpeg (Windows: winget install Gyan.FFmpeg) "
                           "rồi mở lại ứng dụng, hoặc bỏ dấu ở ô 'Tải không có âm thanh'.")
    log(f"Bắt đầu tải {len(items)} video vào {out}" + (" (không có âm thanh)" if mute else ""))
    report = cfg.get("report")                               # DownloadSheet: tải xong báo cáo từng video vào Google Sheet
    entries = []                                             # (thông tin video, thư mục, trạng thái) để báo cáo

    shared = res.get("channel")                              # lấy ở trang kênh: cả danh sách thuộc một kênh
    unknown = []
    per_video = bool(cfg.get("per_video"))
    when = datetime.now()                                    # giờ của lần tải này (đầu tên thư mục riêng)

    def channel_for(a):
        return shared if shared and shared.get("id") else channel_of(a)

    def folder_of(a):
        if per_video:
            old = unfinished_folder(out, a)
            if old:
                log(f"   tải tiếp vào thư mục của lần tải trước: {old.name}")
                return old
            return video_folder(out, a, channel_for(a), when)
        if not cfg.get("by_channel"):
            return out
        ch = channel_for(a)
        if not ch or not ch.get("id"):
            unknown.append(a["aweme_id"])
            return out
        return channel_dir(out, ch)

    need = [a for a in items if a.get("_dom") and not pick_video_url(a) and not is_downloaded(out, a)]
    if need:
        if res.get("browser"):
            resolve_dom_videos(need, res["browser"], log, prog, stop)
        else:
            log("Thiếu thông tin trình duyệt để lấy link tải. Hãy bấm 'Lấy danh sách' lại.")

    s = requests.Session()
    s.headers.update({"User-Agent": ua, "Referer": REFERER})
    for c in cookies:
        s.cookies.set(c["name"], c["value"], domain=c.get("domain"), path=c.get("path", "/"))

    ok = fail = skipped = 0
    failed_ids, used = [], []
    covers = {}                                              # thư mục kênh -> (ngày đăng, ảnh bìa video mới nhất)
    prog(0, max(1, len(items)))
    for i, a in enumerate(items, 1):
        if stop.is_set():
            raise Stopped()
        vid = a["aweme_id"]
        have = downloaded_file(out, a)                        # đã tải rồi (kể cả trước khi có thư mục kênh)
        folder = have.parent if have else folder_of(a)
        fresh = per_video and not have                         # thư mục riêng mới tạo cho video này
        name = have.stem if have else video_name(a, title_room(folder))
        if fresh:                                              # thư mục riêng: tên kiểu mới <ngày>_<ID>_videoGoc_<tên>
            name = new_video_name(a)
        folder.mkdir(parents=True, exist_ok=True)
        # đã gom vào thư mục chung (hoặc thư mục riêng của tab 1b): không tạo thư mục con trong đó
        gathered = fresh or (bool(have) and in_project(have))
        if per_video:
            if str(folder) not in used:
                used.append(str(folder))
            if have:
                log(f"[{i}/{len(items)}] đã tải từ trước, đang ở: {folder}")
        elif not gathered and str(folder) not in used:
            used.append(str(folder))
            if folder != out:
                log(f"Thư mục kênh: {folder}")
        mp4 = folder / f"{name}.mp4"
        if cfg.get("thumbs", True):
            if gathered:                                       # thư mục chung của video: thumbnail nằm ngay cạnh
                thumb = name_for(folder / f"{name}.mp4", "thumbnail")
            else:
                thumb = folder / "thumbnails" / f"{name}.png"
                thumb.parent.mkdir(exist_ok=True)
            old = folder / f"{name}.cover.jpg"  # file của bản cũ (khung hình video): xoá
            if not thumb.exists():
                tmp_jpg = thumb.parent / f"{name}.tmp.jpg"
                done_thumb = False
                for cu in thumb_urls(a):
                    try:
                        if download_file(s, cu, tmp_jpg, stop, retries=2)[0]:
                            save_png(tmp_jpg, thumb)
                            done_thumb = True
                            break
                    except Stopped:
                        raise
                    except Exception:
                        continue  # ảnh định dạng lạ -> thử link kế tiếp
                    finally:
                        if tmp_jpg.exists():
                            tmp_jpg.unlink()
                if not done_thumb:
                    log(f"   không tải được thumbnail cho {vid}")
            if old.exists():
                old.unlink()
        if mp4.exists() and mp4.stat().st_size > 0:
            log(f"[{i}/{len(items)}] bỏ qua (đã có): {mp4.name}")
            skipped += 1
            entries.append((a, mp4.parent, "Đã có từ trước"))
        else:
            url = pick_video_url(a)
            if not url:
                log(f"[{i}/{len(items)}] không có link video: {vid}")
                fail += 1
                failed_ids.append(vid)
                entries.append((a, None, status_failed("không có link video")))
            else:
                good, err = download_file(s, video_urls(a) or [url], mp4, stop, retries=5, log=log, keep_part=True)
                if good:
                    muted, music_name = False, ""
                    if mute:
                        muted = strip_audio(mp4, log)
                        log(f"   đã bỏ âm thanh: {mp4.name}" if muted else
                            f"   GIỮ bản có âm thanh của {mp4.name} (không bỏ được tiếng, xem lý do ở trên)")
                        if muted and track and replace_audio(mp4, track, cfg.get("music_volume", 100), log):
                            music_name = track.stem
                            log(f"   đã thay bằng nhạc: {track.name}")
                    if fresh:                  # phiếu thông tin của thư mục riêng
                        write_info(folder, a, channel_for(a), when)
                        note(mp4, f"Tải video gốc: {mp4.name}" + (
                            f" (đã bỏ tiếng gốc, thay nhạc: {music_name})" if music_name else
                            " (đã bỏ âm thanh: video chỉ có hình)" if muted else ""))
                    if cfg.get("info", True):  # tải từ link: chỉ giữ đúng file video
                        (folder / f"{name}.json").write_text(
                            json.dumps({"id": vid, "desc": a.get("desc"), "create_time": a.get("create_time")},
                                       ensure_ascii=False, indent=2), encoding="utf-8")
                    log(f"[{i}/{len(items)}] đã tải: {mp4.name}")
                    ok += 1
                    entries.append((a, mp4.parent, status_ok(muted, music_name)))
                else:
                    log(f"[{i}/{len(items)}] LỖI ({err}): {vid}")
                    fail += 1
                    failed_ids.append(vid)
                    entries.append((a, None, status_failed(err)))
                time.sleep(cfg["sleep"])
        if mp4.is_file():
            try:
                save_title(mp4, a)
            except OSError as e:
                log(f"   không ghi được file tiêu đề cho {mp4.name}: {e}")
        if cfg.get("thumbs", True) and mp4.is_file() and thumb.is_file():
            try:                                               # Explorer / web hiện đúng ảnh bìa của video gốc
                if cover_stream(mp4) is None:
                    embed_cover(mp4, thumb, log, stop)
            except Stopped:
                raise
            except Exception as e:
                log(f"   không gắn được ảnh bìa vào {mp4.name}: {e}")
        if cfg.get("thumbs", True) and mp4.is_file() and thumb.is_file():
            if gathered:                                       # thư mục của 1 video: ảnh bìa video làm ảnh thư mục
                folder_icon(folder, thumb)
            elif folder != out:                                # thư mục kênh: ảnh bìa video đăng mới nhất
                when_posted = a.get("create_time") or 0
                if when_posted >= covers.get(folder, (-1, None))[0]:
                    covers[folder] = (when_posted, thumb)
        if fresh and not mp4.is_file():
            if mp4.with_suffix(".mp4.part").is_file():         # tải dở: giữ thư mục + phần dở, lần sau tải tiếp vào đó
                log(f"   chưa tải xong, giữ ở thư mục {folder.name}: bấm Tải video lại để tải tiếp.")
            else:                                              # không tải được gì: bỏ thư mục vừa tạo
                _drop_folder(folder)
            if str(folder) in used:
                used.remove(str(folder))
        prog(i, len(items))

    res["folders"] = used
    for folder, (_, thumb) in covers.items():
        folder_icon(folder, thumb)
    if per_video and used:
        log(f"Lần tải này: {len(used)} video, mỗi video một thư mục trong {out}:")
        for f in used:
            log(f"   {Path(f).name}")
    if unknown:
        log(f"Không biết ID kênh của {len(unknown)} video nên lưu thẳng vào {out}")
    summary = f"Tải xong. Tải mới: {ok} | Đã có từ trước: {skipped} | Lỗi: {fail}"
    log("XONG. " + summary)
    deliver(report, entries, when, log)                      # báo cáo Google Sheet (lỗi chỉ ghi nhật ký, không làm hỏng việc tải)
    if failed_ids:
        (out / "failed_ids.txt").write_text("\n".join(failed_ids), encoding="utf-8")
        log("Có video lỗi (failed_ids.txt). Bấm tải lại để thử tiếp, file đã tải sẽ được bỏ qua.")
    return summary
