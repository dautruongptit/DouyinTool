"""Hashtag của video Douyin: lấy hashtag gốc, thống kê, dịch sang tiếng Việt và nhớ bản dịch. Không có giao diện."""
import json
import re
from pathlib import Path

from .douyin import video_stats
from .translate import google_translate

TAG_RE = re.compile(r"#([^#\s]+)")
PAIR_RE = re.compile(r"\s*(?:=|＝|→|->)\s*")
ASK = ('Dịch các hashtag tiếng Trung dưới đây sang tiếng Việt ngắn gọn. Trả lại đúng dạng "gốc = tiếng Việt", '
       'mỗi dòng một hashtag, giữ nguyên phần gốc.')


def video_tags(a):
    """Hashtag của một video (không kèm dấu #), giữ thứ tự, không trùng."""
    tags = [x.get("hashtag_name") for x in (a.get("text_extra") or []) if x.get("hashtag_name")]
    if not tags:                                               # lấy từ trang kênh: chỉ có chữ trong tiêu đề
        tags = TAG_RE.findall(a.get("desc") or "")
    return list(dict.fromkeys(t.strip() for t in tags if t.strip()))


def count_tags(items):
    """Các hashtag của danh sách video -> [dict(tag, videos, likes)], dùng nhiều nhất đứng trước."""
    found = {}
    for a in items:
        like = video_stats(a)[0] or 0
        for tag in video_tags(a):
            row = found.setdefault(tag, dict(tag=tag, videos=0, likes=0))
            row["videos"] += 1
            row["likes"] += like
    return sorted(found.values(), key=lambda r: (-r["videos"], -r["likes"]))


def as_hashtag(text):
    """"Liêu Trai chí dị" -> "#LiêuTraiChíDị". Rỗng thì ""."""
    words = re.findall(r"\w+", text or "")
    return "#" + "".join(w[:1].upper() + w[1:] for w in words) if words else ""


def load_known(path):
    """Các bản dịch đã nhớ: {hashtag gốc: tiếng Việt}."""
    try:
        data = json.loads(Path(path).read_text(encoding="utf-8"))
        return {str(k): str(v) for k, v in data.items()}
    except (OSError, ValueError, AttributeError):
        return {}


def save_known(path, known):
    path = Path(path)
    path.parent.mkdir(parents=True, exist_ok=True)
    path.write_text(json.dumps(known, ensure_ascii=False, indent=1), encoding="utf-8")


def ask_text(tags):
    """Đoạn chữ để người dùng tự đem đi dịch ở nơi khác rồi dán kết quả về."""
    return "\n".join([ASK, ""] + [f"{t} = " for t in tags])


def apply_pasted(text, tags, path, clear=False):
    """Đọc các dòng "gốc = tiếng Việt", nhớ bản dịch của những hashtag có trong `tags`.
    clear=True (cửa sổ sửa): bên phải để trống là bỏ bản dịch. -> số hashtag nhận được."""
    wanted, found = set(tags), {}
    for line in (text or "").splitlines():
        parts = PAIR_RE.split(line, maxsplit=1)
        if len(parts) != 2:
            continue
        tag = re.sub(r"^[\s\-*•`|]*(?:\d+[.)]\s*)?[*`#\s]*", "", parts[0]).rstrip("*` ")
        vi = " ".join(parts[1].strip().strip("*`|").lstrip("#").split())
        if tag in wanted and (vi or clear):
            found[tag] = vi
    if found:
        known = load_known(path)
        for tag, vi in found.items():
            if vi:
                known[tag] = vi
            else:
                known.pop(tag, None)
        save_known(path, known)
    return len(found)


def translate_tags(tags, path, log, prog, stop):
    """Dịch các hashtag chưa có trong bản nhớ bằng Google (hashtag được gửi lên Google) rồi lưu lại.
    -> {hashtag: tiếng Việt} của mọi hashtag đã biết."""
    known = load_known(path)
    todo = [t for t in tags if not known.get(t)]
    if not todo:
        log("Các hashtag này đã có bản dịch sẵn.")
        return known
    log(f"Đang dịch {len(todo)} hashtag bằng Google...")
    try:
        done = google_translate(todo, log, prog, stop)
    except RuntimeError as e:
        reason = "Google đang chặn yêu cầu từ mạng của bạn (lỗi 429)." if "429" in str(e) else str(e)
        raise RuntimeError(reason + "\n\nCách khác: bấm 'Chép để tự dịch', dán vào trang dịch bạn đang dùng, chép kết "
                                    "quả rồi bấm 'Dán bản dịch'. Hoặc bấm 'Sửa bản dịch...' để tự gõ.") from None
    for tag, vi in zip(todo, done):
        if vi and vi != tag:
            known[tag] = " ".join(vi.split())
    save_known(path, known)
    log(f"Đã dịch xong, nhớ {len(known)} hashtag cho lần sau.")
    return known
