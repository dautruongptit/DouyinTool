"""Thư mục riêng của 1 video tải từ link (tab 1b) và phiếu thông tin thong_tin.txt trong đó. Không có giao diện.

Tab 1b: mỗi video tải về là 1 thư mục nằm ngay trong thư mục lưu, tên
    <năm tháng ngày>_<giờ phút tải>_<tên kênh>_<tên truyện>_<6 số cuối ID video>   (vd 20261212_1842_古卷残灯_水莽鬼_355750)
đúng dạng "thư mục chung" của tab Sub Douyin (workspace.PROJECT_DIR), nên sub, ảnh thẻ, video xuất được làm ngay tại đó.
Tên các file bên trong giữ dạng <ngày đăng>_<ID>_<tên truyện>... như mọi chỗ khác của tool (tool, lịch đăng TikTok,
server nhận video theo ID trong tên file).

thong_tin.txt: kênh, link, ID, ngày đăng, giờ tải, và NHẬT KÝ mọi việc đã làm với video (tạo sub, dịch, xuất, dùng
trong video ghép). Ghi phiếu không bao giờ được làm hỏng việc chính: lỗi ghi file thì bỏ qua."""
import re
from datetime import datetime
from pathlib import Path

from .common import safe

INFO = "thong_tin.txt"
FOLDER_RE = re.compile(r"\d{8}_.+_\d{6}(_\d+)?")          # = workspace.PROJECT_DIR (không import để khỏi vòng lặp)
LOG_HEAD = "NHẬT KÝ"
STAMP = "%d/%m/%Y %H:%M"


def _part(text, limit):
    """Một khúc tên thư mục: bỏ ký tự Windows cấm, gộp khoảng trắng, không để dấu _ (dấu ngăn các khúc)."""
    text = re.sub(r"[“”‘’「」『』《》【】\"'`]+", " ", str(text or ""))      # dấu ngoặc của tiêu đề: bỏ
    if not text.strip():
        return ""
    return " ".join(safe(text, limit).replace("_", " ").split()).strip(". ")


def folder_name(a, ch=None, when=None):
    """Tên thư mục riêng của video `a` (dict aweme) tải lúc `when`: <ngày>_<giờ phút>_<kênh>_<tên truyện>_<6 số ID>."""
    from .workspace import story_title
    when = when or datetime.now()
    channel = _part((ch or {}).get("name") or ((a.get("author") or {}).get("nickname")) or "", 16) or "kenh"
    title = _part(story_title(a.get("desc") or ""), 16) or "video"
    return f"{when:%Y%m%d_%H%M}_{channel}_{title}_{str(a['aweme_id'])[-6:]}"


def video_folder(out, a, ch=None, when=None):
    """Thư mục mới cho video `a` trong `out`. Trùng tên (hiếm) thì thêm _2, _3..."""
    base = Path(out).expanduser() / folder_name(a, ch, when)
    folder, n = base, 1
    while folder.exists() and any(folder.iterdir()):
        n += 1
        folder = base.with_name(f"{base.name}_{n}")
    return folder


def is_video_folder(folder):
    return bool(FOLDER_RE.fullmatch(Path(folder).name))


def header(a, ch=None, when=None, how="tab 1b - tải từ link"):
    """Phần đầu phiếu: thông tin kênh + video."""
    when = when or datetime.now()
    ch = ch or {}
    vid = str(a["aweme_id"])
    desc = " ".join((a.get("desc") or "").split())
    posted = datetime.fromtimestamp(a["create_time"]).strftime("%d/%m/%Y") if a.get("create_time") else "?"
    rows = ["PHIẾU THÔNG TIN VIDEO (tool tự ghi - đừng xoá, có thể ghi chú thêm ở cuối)", "",
            f"Kênh:        {ch.get('name') or '?'}   |   ID kênh: {ch.get('id') or '?'}   |   Username: {ch.get('username') or '?'}",
            f"Link kênh:   {ch.get('url') or '?'}",
            f"Tiêu đề:     {desc or '?'}",
            f"ID video:    {vid}",
            f"Link video:  https://www.douyin.com/video/{vid}",
            f"Ngày đăng:   {posted}",
            f"Tải lúc:     {when.strftime(STAMP)} ({how})",
            "", LOG_HEAD]
    return "\n".join(rows) + "\n"


def write_info(folder, a, ch=None, when=None, how="tab 1b - tải từ link"):
    """Tạo phiếu cho thư mục video mới tải (đã có thì giữ nguyên). -> đường dẫn phiếu hoặc None nếu không ghi được."""
    path = Path(folder) / INFO
    try:
        if not path.exists():
            path.write_text(header(a, ch, when, how), encoding="utf-8")
        return path
    except OSError:
        return None


def note(path, text, when=None):
    """Ghi 1 dòng nhật ký "<ngày giờ>  <việc>" vào phiếu của video mà `path` (file hoặc thư mục) thuộc về.
    Chỉ ghi khi `path` nằm trong thư mục riêng của 1 video (tab 1b, hoặc thư mục chung của tab Sub Douyin); phiếu chưa
    có thì tạo phần đầu ngắn. -> True nếu đã ghi."""
    p = Path(path)
    folder = p if p.is_dir() else p.parent
    if not is_video_folder(folder):
        return False
    info = folder / INFO
    try:
        if not info.exists():
            info.write_text(f"PHIẾU THÔNG TIN VIDEO (tool tự ghi - đừng xoá)\n\nThư mục: {folder.name}\n\n{LOG_HEAD}\n",
                            encoding="utf-8")
        with info.open("a", encoding="utf-8") as f:
            f.write(f"{(when or datetime.now()).strftime(STAMP)}  {text}\n")
        return True
    except OSError:
        return False


def read_log(folder):
    """Các dòng nhật ký trong phiếu (để hiện / kiểm thử)."""
    info = Path(folder) / INFO
    if not info.is_file():
        return []
    text = info.read_text(encoding="utf-8", errors="replace")
    return [l for l in text.split(LOG_HEAD, 1)[-1].splitlines() if l.strip()] if LOG_HEAD in text else []


def write_sources(out, sources, when=None):
    """Video ghép từ nhiều video gốc: ghi <tên video ghép>.nguon.txt cạnh nó (video gốc nào, ở thư mục nào) và ghi vào
    phiếu của từng video gốc (nếu nó nằm trong thư mục riêng) là đã dùng trong video ghép này. -> file .nguon.txt."""
    out = Path(out)
    when = when or datetime.now()
    lines = [f"Video ghép: {out.name}", f"Làm lúc:    {when.strftime(STAMP)}", f"Gồm {len(sources)} video gốc:", ""]
    for i, src in enumerate(sources, 1):
        src = Path(src)
        lines.append(f"{i:>3}. {src.name}")
        lines.append(f"     thư mục: {src.parent}")
    path = out.with_name(out.stem + ".nguon.txt")
    try:
        path.write_text("\n".join(lines) + "\n", encoding="utf-8")
    except OSError:
        path = None
    for src in sources:
        note(src, f"Dùng trong video ghép: {out}", when)
    return path
