"""Soát phụ đề: ghép từng câu tiếng Trung với câu tiếng Việt, chỉ ra câu có vấn đề, lưu lại file .vi.srt.
Không có giao diện."""
import json
from pathlib import Path

from .compile import CJK_RE, TAGS, fmt_srt, grab_frame, has_text, read_srt
from .translate import backup
from .voiceover import GAP

MAX_CPS = 25            # chữ hiện quá số ký tự mỗi giây này thì người xem đọc không kịp
MAX_SPEED = 1.35        # mức tăng tốc tối đa của giọng thuyết minh (voiceover.plan_voice)
VOICE_BASE = 0.2        # giọng đọc một câu mất khoảng VOICE_BASE + VOICE_PER_CHAR x số ký tự (giây);
VOICE_PER_CHAR = 0.045  # đo trên giọng ngochuyennew, 260 câu thật, sai số giữa khoảng 0,1 giây


DOUBT = "Nghi đọc sai chữ"


def doubt_path(zh_path):
    """File đi kèm sub tiếng Trung, ghi những câu tool đọc chưa chắc: <tên sub>.nghi.json (sub kiểu mới
    <gốc>_sub_<tên>.srt -> <gốc>_nghi_<tên>.json)."""
    from .workspace import parse_name
    zh_path = Path(zh_path)
    got = parse_name(zh_path.stem)
    if got and got[1] == "sub":
        return zh_path.with_name(f"{got[0]}_nghi_{got[2]}.json")
    return zh_path.with_suffix(".nghi.json")


def load_doubts(zh_path):
    """-> danh sách dict(start, end, zh, notes) (hardsub.fix_by_voice); chưa có hoặc file hỏng thì rỗng."""
    try:
        found = json.loads(doubt_path(zh_path).read_text(encoding="utf-8"))
        return [d for d in found if {"start", "end", "zh", "notes"} <= set(d)]
    except (OSError, ValueError, TypeError):
        return []


def save_doubts(zh_path, entries):
    """Ghi danh sách câu đáng ngờ; không còn câu nào thì xoá file."""
    path = doubt_path(zh_path)
    if entries:
        path.write_text(json.dumps(entries, ensure_ascii=False, indent=1), encoding="utf-8")
    else:
        path.unlink(missing_ok=True)


def _same_line(doubt, row):
    """Ghi chú này còn đúng với câu không: trùng giờ và câu tiếng Trung chưa bị đổi."""
    return min(doubt["end"], row["end"]) > max(doubt["start"], row["start"]) and doubt["zh"] in row["zh"]


def clear_doubts(zh_path, rows):
    """Bỏ đánh dấu những câu người dùng đã xem."""
    save_doubts(zh_path, [d for d in load_doubts(zh_path) if not any(_same_line(d, r) for r in rows)])


def doubt_text(notes):
    """Nói bằng lời chữ nào đáng ngờ và vì sao."""
    parts = [f"“{x}” (" + ("giọng đọc nghe giống" if kind == "nghe" else "trên hình cũng giống") + f" “{y}”)"
             for x, y, kind in notes]
    return ("Chữ Trung đọc chưa chắc: " + ", ".join(parts) + ". Nhìn khung hình bên cạnh (bấm vào để phóng to), sai "
            "thì sửa chữ Trung hoặc câu tiếng Việt; đúng rồi thì bấm 'Bỏ đánh dấu'.")


def load_rows(zh_path, vi_path):
    """-> danh sách dict(start, end, zh, vi, src (số thứ tự các câu trong file sub Trung)), xếp theo giờ. File sub Việt quyết định mốc giờ; vi = None là câu tiếng
    Trung chưa có câu Việt nào đi cùng, vi = "" là câu Việt bỏ trống."""
    zh = read_srt(zh_path) if zh_path and Path(zh_path).is_file() else []
    vi = read_srt(vi_path, keep_empty=True) if vi_path and Path(vi_path).is_file() else []
    rows = [dict(start=a, end=b, zh="", vi=t, src=[]) for a, b, t in vi]
    for n, (a, b, t) in enumerate(zh):
        best, overlap = None, 0.2
        for row in rows:
            if row["vi"] is None:
                continue
            common = min(b, row["end"]) - max(a, row["start"])
            if common > overlap:
                best, overlap = row, common
        if best:
            best["zh"] = f"{best['zh']} {t}".strip()
            best["src"].append(n)
        else:
            rows.append(dict(start=a, end=b, zh=t, vi=None, src=[n]))
    rows.sort(key=lambda r: (r["start"], r["end"]))
    for row in rows:
        row["zh_old"] = row["zh"]                          # để biết câu nào bị sửa khi lưu
    for doubt in load_doubts(zh_path) if zh else []:
        for row in rows:
            if _same_line(doubt, row):
                row.setdefault("doubt", []).extend(doubt["notes"])
                break
    for i, row in enumerate(rows):                          # chỗ trống cho giọng đọc: được lấn tới trước câu sau
        after = next((r["start"] for r in rows[i + 1:] if r["vi"] is not None), row["end"] + 1.0)
        row["room"] = max(0.3, max(after, row["end"]) - row["start"] - GAP)
    return rows


def timing(row):
    """Số đo thời gian của một câu Việt: chars, shown (giây chữ hiện), cps, need (giây giọng đọc cần), room (giây
    có được), speed (phải đọc nhanh mấy lần), fits (số ký tự tối đa mà giọng đọc còn kịp)."""
    chars = len(" ".join(TAGS.sub("", row["vi"] or "").split()))
    shown = max(0.3, row["end"] - row["start"])
    room = row.get("room") or shown
    need = VOICE_BASE + VOICE_PER_CHAR * chars
    return dict(chars=chars, shown=shown, cps=chars / shown, need=need, room=room, speed=need / room,
                fits=max(0, int((room * MAX_SPEED - VOICE_BASE) / VOICE_PER_CHAR)))


def explain(row):
    """Giải thích bằng lời vì sao câu bị (hoặc không bị) báo lỗi."""
    text = _explain(row)
    return f"{doubt_text(row['doubt'])}\n{text}" if row.get("doubt") else text


def _explain(row):
    if row["vi"] is None:
        return "Có câu tiếng Trung nhưng file sub Việt không có câu nào cùng lúc."
    issue = problem(row)
    if issue in ("Chưa có bản dịch", "Bỏ trống", "Không phải chữ", "Còn chữ Trung"):
        return {"Chưa có bản dịch": "Có câu tiếng Trung nhưng file sub Việt không có câu nào cùng lúc.",
                "Bỏ trống": "Câu tiếng Việt bỏ trống: sẽ không chèn sub, không đọc.",
                "Không phải chữ": "Chỉ có ký hiệu: sẽ không chèn sub, không đọc.",
                "Còn chữ Trung": "Câu này chưa dịch: phần lớn vẫn là chữ Trung."}[issue]
    t = timing(row)
    num = lambda v: f"{v:.1f}".replace(".", ",")
    text = (f"Tính theo câu tiếng Việt: {t['chars']} ký tự, chữ hiện {num(t['shown'])} giây ({t['cps']:.0f} ký tự/giây). "
            f"Giọng đọc cần khoảng {num(t['need'])} giây, có {num(t['room'])} giây tới câu sau")
    if t["speed"] > MAX_SPEED:
        return text + (f" → phải đọc nhanh {num(t['speed'])} lần, tool chỉ tăng tối đa {str(MAX_SPEED).replace('.', ',')}: câu sau bị đọc "
                       f"trễ. Nên rút còn khoảng {t['fits']} ký tự.")
    if t["cps"] > MAX_CPS:
        return text + f". Giọng đọc vẫn kịp, nhưng chữ hiện nhanh (nên dưới {MAX_CPS} ký tự/giây)."
    return text + ". Ổn."


def problem(row):
    """Vấn đề của một câu (chuỗi ngắn), "" nếu ổn."""
    text = row["vi"]
    if text is None:
        return DOUBT if row.get("doubt") else "Chưa có bản dịch"       # chữ Trung đáng ngờ: xem trước khi đem dịch
    if not text.strip():
        return "Bỏ trống"
    if not has_text(text):
        return "Không phải chữ"
    plain = "".join(TAGS.sub("", text).split())
    if len(CJK_RE.findall(plain)) >= 0.5 * len(plain):
        return "Còn chữ Trung"
    t = timing(row)
    if t["speed"] > MAX_SPEED:
        return "Giọng đọc không kịp"
    if t["cps"] > MAX_CPS:
        return "Chữ hiện nhanh"
    return DOUBT if row.get("doubt") else ""


def frame_time(row):
    """Giây lấy khung hình đại diện cho một câu: giữa câu."""
    return (row["start"] + row["end"]) / 2


def save_frame(video, row):
    """Lưu khung hình của câu (đúng độ phân giải video, .png) vào thư mục của video. Không ghi đè ảnh đã có.
    Trả về file đã lưu."""
    video, t = Path(video), frame_time(row)
    stem = f"{video.stem}_anh_{int(t) // 60:02d}m{t % 60:04.1f}s"
    dest, n = video.with_name(stem + ".png"), 1
    while dest.exists():
        n += 1
        dest = video.with_name(f"{stem}_{n}.png")
    if not grab_frame(video, t, dest):
        raise RuntimeError("Không lấy được khung hình từ video.")
    return dest


def editable_zh(row):
    """Sửa được chữ Trung của dòng này không: dòng phải ứng đúng một câu trong file sub Trung."""
    return len(row.get("src") or []) == 1


def save_zh(zh_path, rows):
    """Ghi những câu tiếng Trung người dùng đã sửa vào file sub Trung (bản cũ giữ .bak), mốc giờ giữ nguyên.
    Trả số câu đã sửa; 0 thì không đụng vào file."""
    edits = [r for r in rows if editable_zh(r) and r["zh"] != r.get("zh_old", r["zh"])]
    if not edits:
        return 0
    path = Path(zh_path)
    cues = [list(c) for c in read_srt(path)] if path.is_file() else []
    for r in edits:
        n = r["src"][0]
        if n >= len(cues) or cues[n][2] != r["zh_old"]:
            raise RuntimeError("File sub tiếng Trung đã bị thay đổi từ lúc mở cửa sổ này. Đóng rồi mở lại để sửa.")
    for r in edits:
        cues[r["src"][0]][2] = r["zh"].strip()
    backup(path)
    path.write_text("\n".join(f"{i}\n{fmt_srt(a)} --> {fmt_srt(b)}\n{t}\n" for i, (a, b, t) in enumerate(cues, 1)),
                    encoding="utf-8")
    for r in edits:
        r["zh_old"] = r["zh"]
    return len(edits)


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
