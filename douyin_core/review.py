"""Soát phụ đề: ghép từng câu tiếng Trung với câu tiếng Việt, chỉ ra câu có vấn đề, lưu lại file .vi.srt.
Không có giao diện."""
from pathlib import Path

from .compile import CJK_RE, TAGS, fmt_srt, has_text, read_srt
from .translate import backup

MAX_CPS = 25            # số ký tự mỗi giây; quá mức này người xem đọc không kịp, giọng đọc phải tăng tốc nhiều


def load_rows(zh_path, vi_path):
    """-> danh sách dict(start, end, zh, vi), xếp theo giờ. File sub Việt quyết định mốc giờ; vi = None là câu tiếng
    Trung chưa có câu Việt nào đi cùng, vi = "" là câu Việt bỏ trống."""
    zh = read_srt(zh_path) if zh_path and Path(zh_path).is_file() else []
    vi = read_srt(vi_path, keep_empty=True) if vi_path and Path(vi_path).is_file() else []
    rows = [dict(start=a, end=b, zh="", vi=t) for a, b, t in vi]
    for a, b, t in zh:
        best, overlap = None, 0.2
        for row in rows:
            if row["vi"] is None:
                continue
            common = min(b, row["end"]) - max(a, row["start"])
            if common > overlap:
                best, overlap = row, common
        if best:
            best["zh"] = f"{best['zh']} {t}".strip()
        else:
            rows.append(dict(start=a, end=b, zh=t, vi=None))
    rows.sort(key=lambda r: (r["start"], r["end"]))
    return rows


def problem(row):
    """Vấn đề của một câu (chuỗi ngắn), "" nếu ổn."""
    text = row["vi"]
    if text is None:
        return "Chưa có bản dịch"
    if not text.strip():
        return "Bỏ trống"
    if not has_text(text):
        return "Không phải chữ"
    plain = "".join(TAGS.sub("", text).split())
    if len(CJK_RE.findall(plain)) >= 0.5 * len(plain):
        return "Còn chữ Trung"
    if len(" ".join(TAGS.sub("", text).split())) / max(0.3, row["end"] - row["start"]) > MAX_CPS:
        return "Dài, đọc không kịp"
    return ""


def save_rows(vi_path, rows):
    """Ghi file sub Việt (bản cũ giữ .bak). Câu chưa có bản dịch (vi = None) không ghi. Trả số câu đã ghi."""
    keep = [r for r in rows if r["vi"] is not None]
    if not keep:
        raise RuntimeError("Chưa có câu tiếng Việt nào để lưu.")
    path = Path(vi_path)
    backup(path)
    path.parent.mkdir(parents=True, exist_ok=True)
    blocks = []
    for n, r in enumerate(keep, 1):
        body = "\n".join(line.strip() for line in r["vi"].splitlines() if line.strip())
        blocks.append(f"{n}\n{fmt_srt(r['start'])} --> {fmt_srt(r['end'])}\n{body}\n")
    path.write_text("\n".join(blocks), encoding="utf-8")
    return len(keep)
