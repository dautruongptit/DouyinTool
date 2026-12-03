"""Dịch phụ đề bằng một chat AI ở ngoài (ví dụ chat.deepseek.com) mà KHÔNG cần API key hay token đăng nhập.

Tool không đăng nhập, không gọi trang chat: người dùng tự dán qua lại.
  1. next_chunk(): tạo khối cần dịch (câu lệnh + các dòng "số|câu tiếng Trung") để người dùng dán vào chat.
  2. add_reply(): nhận câu trả lời người dùng dán lại ("số|bản dịch"), nhớ vào file tạm, báo còn thiếu câu nào.
  3. finish(): đủ mọi câu thì ghi file .vi.srt, giữ nguyên mốc thời gian của file tiếng Trung.
Không có giao diện: dùng được cho bản máy tính và bản web.
"""
import hashlib
import json
import re
from pathlib import Path

from .compile import fmt_srt
from .translate import backup, wrap_vi

PER_CHUNK = 60
CJK_RE = re.compile(r"[぀-ヿ㐀-鿿가-힯]")
LINE_RE = re.compile(r"^[\s>\-\*•]*(\d{1,5})\s*[|｜:：.、\)）]\s*(.+?)\s*$")

PROMPT = ("Dịch phụ đề phim hoạt hình sau từ tiếng Trung sang tiếng Việt. Chữ được đọc từ hình nên có thể sai vài chữ: "
          "hãy hiểu theo ngữ cảnh. Dịch đủ ý, tự nhiên, xưng hô nhất quán, tên riêng phiên âm Hán Việt, mỗi câu đủ ngắn "
          "để đọc kịp. Nếu đây là phần tiếp theo thì giữ đúng cách dịch và xưng hô của các phần trước.\n"
          "Mỗi dòng cần dịch có dạng  số|câu tiếng Trung. Hãy trả lời đúng dạng  số|bản dịch  (giữ nguyên số), mỗi số "
          "đúng một dòng, không gộp, không bỏ câu, không giải thích thêm, không dùng khối mã.")


def pending_path(zh_srt):
    """File nhớ các câu đã dịch: <tên>.srt -> <tên>.chat_dich.json (cạnh file sub tiếng Trung)."""
    p = Path(zh_srt)
    return p.with_name(p.stem + ".chat_dich.json")


def _sig(texts):
    return hashlib.sha1("\n".join(texts).encode("utf-8")).hexdigest()


def load_pending(path, texts):
    """{số câu: bản dịch} đã nhận. File tạm của một bản sub tiếng Trung KHÁC (đổi số câu/chữ) thì bỏ đi."""
    p = Path(path)
    try:
        data = json.loads(p.read_text(encoding="utf-8"))
        if data.get("sig") == _sig(texts):
            return {int(k): v for k, v in data.get("lines", {}).items()}
    except (OSError, ValueError):
        pass
    return {}


def _save(path, texts, pending):
    Path(path).write_text(json.dumps(dict(sig=_sig(texts), total=len(texts),
                                          lines={str(k): v for k, v in sorted(pending.items())}),
                                     ensure_ascii=False, indent=0), encoding="utf-8")


def missing(texts, pending):
    return [i for i in range(1, len(texts) + 1) if i not in pending]


def next_chunk(texts, pending, per=PER_CHUNK):
    """Khối kế tiếp cần dịch (chỉ gồm các câu CHƯA có bản dịch). Trả về (khối_thứ, tổng_số_khối, nội_dung) hoặc None."""
    todo = missing(texts, pending)
    if not todo:
        return None
    total_chunks = (len(todo) + per - 1) // per + (len(texts) - len(todo)) // per
    done_chunks = (len(texts) - len(todo)) // per
    ids = todo[:per]
    lines = [f"{i}|{' '.join(texts[i - 1].split())}" for i in ids]
    head = f"{PROMPT}\n(Các câu {ids[0]} đến {ids[-1]} trên tổng {len(texts)} câu)\n\n"
    return done_chunks + 1, max(total_chunks, done_chunks + 1), head + "\n".join(lines)


def parse_reply(text):
    """Câu trả lời của chat -> ({số: bản dịch}, [dòng lạ bị bỏ qua]). Chịu được khối mã, dấu | toàn góc, '1. ...'."""
    out, skipped = {}, []
    for raw in text.replace("\r", "").split("\n"):
        line = raw.strip().strip("`")
        if not line:
            continue
        m = LINE_RE.match(line)
        if m:
            out[int(m.group(1))] = m.group(2).strip()
        else:
            skipped.append(line)
    return out, skipped


def add_reply(path, texts, reply):
    """Nhận câu trả lời đã dán. Trả về dict(added, replaced, rejected=[số câu], unknown=[số], skipped=[dòng], missing=[số])."""
    pending = load_pending(path, texts)
    got, skipped = parse_reply(reply)
    added = replaced = 0
    rejected, unknown = [], []
    for i, vi in sorted(got.items()):
        if not 1 <= i <= len(texts):
            unknown.append(i)
            continue
        cjk = len(CJK_RE.findall(vi))
        if cjk and cjk >= 0.5 * len(vi.replace(" ", "")):    # vẫn là tiếng Trung: chat chưa dịch câu này
            rejected.append(i)
            continue
        if i in pending:
            replaced += 1
        else:
            added += 1
        pending[i] = " ".join(vi.split())
    _save(path, texts, pending)
    return dict(added=added, replaced=replaced, rejected=rejected, unknown=unknown, skipped=skipped,
                missing=missing(texts, pending), have=len(pending))


def step(cues, path, dst, clipboard, log):
    """MỘT nút cho cả hai việc: nhận câu trả lời đang nằm trong bộ nhớ tạm (nếu có), rồi
    - còn thiếu câu: trả về khối kế tiếp để chép vào bộ nhớ tạm;
    - đủ câu: ghi file .vi.srt.
    Bấm lần đầu (bộ nhớ tạm không phải câu trả lời) thì chỉ lấy khối đầu tiên. Trả về dict(done, res, chunk=(k, tổng, nội dung)|None)."""
    texts = [" ".join(t.split()) for _, _, t in cues]
    res = add_reply(path, texts, clipboard or "")
    if not res["missing"]:
        finish(cues, path, dst, log)
        return dict(done=True, res=res, chunk=None)
    return dict(done=False, res=res, chunk=next_chunk(texts, load_pending(path, texts)))


def finish(cues, path, dst, log):
    """Đủ mọi câu thì ghi file .vi.srt (bản cũ giữ .bak). cues: list (bắt đầu, kết thúc, chữ Trung) của file tiếng Trung."""
    texts = [" ".join(t.split()) for _, _, t in cues]
    pending = load_pending(path, texts)
    gap = missing(texts, pending)
    if gap:
        raise RuntimeError(f"Còn thiếu {len(gap)} câu chưa có bản dịch (câu {', '.join(map(str, gap[:10]))}"
                           f"{'...' if len(gap) > 10 else ''}).")
    old = backup(dst)
    if old:
        log(f"Đã giữ bản cũ ở {old.name}")
    dst = Path(dst)
    dst.parent.mkdir(parents=True, exist_ok=True)
    dst.write_text("\n".join(f"{i}\n{fmt_srt(a)} --> {fmt_srt(b)}\n{wrap_vi(pending[i])}\n"
                             for i, (a, b, _) in enumerate(cues, 1)), encoding="utf-8")
    Path(path).unlink(missing_ok=True)
    log(f"XONG: {dst} ({len(cues)} câu). Nên mở ra soát lại trước khi xuất video.")
    return dst
