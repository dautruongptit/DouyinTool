"""Lưu cài đặt và trạng thái nhẹ của bản web vào file JSON trong /data/app.
(Chưa cần SQLite: 1 người dùng, dữ liệu nhỏ. Có thể nâng cấp sau nếu cần lịch sử job.)"""
import json
import re
from pathlib import Path

from . import config


def load_settings() -> dict:
    try:
        return json.loads(config.SETTINGS_FILE.read_text(encoding="utf-8"))
    except Exception:
        return {}


def save_settings(d: dict) -> None:
    try:
        config.SETTINGS_FILE.write_text(json.dumps(d, ensure_ascii=False, indent=2), encoding="utf-8")
    except Exception:
        pass


def update_settings(**kw) -> None:
    s = load_settings()
    s.update({k: v for k, v in kw.items() if v is not None})
    save_settings(s)


def list_media_folders() -> list:
    """Các thư mục con trong /data/media (mỗi kênh một thư mục)."""
    try:
        return sorted(p.name for p in config.MEDIA_DIR.iterdir() if p.is_dir())
    except Exception:
        return []


UPLOAD_EXT = {".mp4", ".mov", ".mkv", ".webm"}
UPLOAD_MAX = 2 * 1024 ** 3      # 2 GB mỗi file
UPLOAD_CHUNK_MAX = 32 * 1024 ** 2  # trang web gửi từng khúc nhỏ (Cloudflare chặn yêu cầu > 100 MB)


def save_chunk(token: str, name: str, offset: int, total: int, data: bytes) -> dict:
    """Ghi 1 khúc của file tải lên vào media/upload/. Trả {received, done, rel}."""
    if not re.fullmatch(r"[a-z0-9]{8,32}", token or ""):
        raise ValueError("Mã tải lên không hợp lệ.")
    raw = Path((name or "").replace("\\", "/")).name
    ext = Path(raw).suffix.lower()
    if ext not in UPLOAD_EXT:
        raise ValueError("Chỉ nhận video .mp4 .mov .mkv .webm")
    if not 0 < total <= UPLOAD_MAX:
        raise ValueError("File rỗng hoặc lớn hơn 2 GB.")
    if len(data) > UPLOAD_CHUNK_MAX or offset < 0 or offset + len(data) > total:
        raise ValueError("Khúc dữ liệu không hợp lệ.")
    stem = re.sub(r"[^\w\- ]+", "_", Path(raw).stem).strip()[:60] or "video"
    folder = safe_media_path("upload")
    folder.mkdir(parents=True, exist_ok=True)
    final = folder / f"{token[:8]}_{stem}{ext}"
    part = final.with_name(final.name + ".part")
    have = part.stat().st_size if part.exists() else 0
    if offset != have and offset != 0:
        raise ValueError("Mất đồng bộ khi tải lên, hãy chọn lại file.")
    with open(part, "ab" if offset else "wb") as f:
        f.write(data)
    received = offset + len(data)
    done = received == total
    if done:
        part.replace(final)
    return {"received": received, "done": done, "rel": f"upload/{final.name}"}


def list_videos(folder: str, limit: int = 50) -> list:
    """Video trong một thư mục media, mới tải nhất đứng trước: [{rel, name, mb}]."""
    base = safe_media_path("")
    p = safe_media_path(folder)
    if not p.is_dir():
        return []
    files = [f for f in p.iterdir() if f.is_file() and f.suffix.lower() in UPLOAD_EXT]
    files.sort(key=lambda f: f.stat().st_mtime, reverse=True)
    return [{"rel": f.resolve().relative_to(base).as_posix(), "name": f.name,
             "mb": round(f.stat().st_size / 1e6, 1)} for f in files[:limit]]


def delete_video(rel: str) -> list:
    """Xoá hẳn 1 video trong media cùng file đi kèm (.json, thumbnail). Trả tên các file đã xoá."""
    p = safe_media_path(rel)
    if not p.is_file() or p.suffix.lower() not in UPLOAD_EXT:
        raise ValueError("Không tìm thấy video.")
    extra = [p.with_suffix(".json"), p.parent / f"{p.stem}.cover.jpg", p.parent / "thumbnails" / f"{p.stem}.png"]
    gone = []
    for f in [p] + extra:
        if f.is_file():
            f.unlink()
            gone.append(f.name)
    return gone


def safe_media_path(rel: str) -> Path:
    """Ghép đường dẫn tương đối vào MEDIA_DIR, chặn thoát ra ngoài (path traversal)."""
    base = config.MEDIA_DIR.resolve()
    p = (base / (rel or "")).resolve()
    if base != p and base not in p.parents:
        raise ValueError("Đường dẫn không hợp lệ.")
    return p
