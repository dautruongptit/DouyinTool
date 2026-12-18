"""Dịch phụ đề SRT sang tiếng Việt: Google Translate (miễn phí) hoặc API Claude (cần API key).

Cả hai cách đều GỬI LỜI THOẠI ra dịch vụ bên ngoài. Cách thứ ba "tự đưa file vào" không cần module này.
Mốc thời gian giữ nguyên theo file gốc, mỗi câu gốc ra đúng một câu dịch.
"""
import json
import re
import shutil
import textwrap
import time
from pathlib import Path

from .common import Stopped
from .compile import fmt_srt, read_srt
from .phieu import note

CLAUDE_MODEL = "claude-opus-5-5"
GOOGLE_URL = "https://translate.googleapis.com/translate_a/single"  # điểm truy cập miễn phí, không chính thức
BATCH = 40  # số câu mỗi lần gửi cho Claude
NEWLINE = chr(10)

PROMPT = ("Bạn dịch phụ đề phim hoạt hình từ tiếng Trung sang tiếng Việt. Phụ đề được chép từ giọng nói nên có thể "
          "sai chữ đồng âm: hãy hiểu theo ngữ cảnh. Dịch đủ ý, tự nhiên, xưng hô nhất quán giữa các câu, tên riêng "
          "phiên âm Hán Việt, câu đủ ngắn để đọc kịp. Trả về đúng một bản dịch cho mỗi id, không gộp, không bỏ câu.")

SCHEMA = {"type": "object", "additionalProperties": False, "required": ["lines"], "properties": {
    "lines": {"type": "array", "items": {"type": "object", "additionalProperties": False, "required": ["id", "vi"],
                                          "properties": {"id": {"type": "integer"}, "vi": {"type": "string"}}}}}}


def _check(stop):
    if stop.is_set():
        raise Stopped()


def google_batches(texts, max_lines=30, max_chars=1500):
    """Gộp nhiều câu vào một lần gọi (mỗi câu một dòng) để gửi ít yêu cầu nhất có thể."""
    batch, size = [], 0
    for t in texts:
        if batch and (len(batch) >= max_lines or size + len(t) > max_chars):
            yield batch
            batch, size = [], 0
        batch.append(t)
        size += len(t) + 1
    if batch:
        yield batch


def google_translate(texts, log, prog, stop, post=None):
    if post is None:
        import requests
        post = requests.Session().post

    def call(lines):
        _check(stop)
        try:
            r = post(GOOGLE_URL, params={"client": "gtx", "sl": "zh-CN", "tl": "vi", "dt": "t"},
                     data={"q": NEWLINE.join(lines)}, timeout=30)
            if r.status_code == 429:
                raise RuntimeError("Google đang CHẶN yêu cầu từ mạng của bạn (429 - quá nhiều yêu cầu). Chờ vài giờ rồi "
                                   "thử lại, tắt VPN nếu đang bật, hoặc tự dịch file .srt rồi chọn file đó vào tool.")
            r.raise_for_status()
            vi = "".join(part[0] for part in r.json()[0] if part and part[0]).strip().split(NEWLINE)
        except RuntimeError:
            raise
        except Exception as e:
            raise RuntimeError(f"Google Translate lỗi: {type(e).__name__}. Kiểm tra mạng, thử lại sau hoặc dùng cách khác.")
        time.sleep(1.0)
        if len(vi) == len(lines):
            return [v.strip() or t for v, t in zip(vi, lines)]
        if len(lines) == 1:
            return [" ".join(vi) or lines[0]]
        half = len(lines) // 2  # Google gộp/tách dòng: chia nhỏ lô để mỗi câu vẫn khớp mốc thời gian
        return call(lines[:half]) + call(lines[half:])

    out = []
    for batch in google_batches(texts):
        out += call(batch)
        prog(len(out), len(texts))
    return out


def ensure_anthropic(log):
    try:
        import anthropic  # noqa: F401
        return True
    except ImportError:
        pass
    from .subtitles import pip_install
    log("Đang cài thư viện API Claude (chỉ lần đầu)...")
    return pip_install(["anthropic"], log)


def claude_translate(texts, log, prog, stop, api_key=None, client=None, prompt=PROMPT, history=()):
    """history: các cặp (câu Trung, câu Việt) đã dịch trước đó (khi dịch từng đoạn) để giữ xưng hô."""
    if client is None:
        if not ensure_anthropic(log):
            raise RuntimeError("Cài thư viện anthropic thất bại. Mở PowerShell chạy: py -3.13 -m pip install anthropic")
        import anthropic
        client = anthropic.Anthropic(api_key=api_key) if api_key else anthropic.Anthropic()
    out = []
    for start in range(0, len(texts), BATCH):
        _check(stop)
        items = [{"id": start + i + 1, "zh": t} for i, t in enumerate(texts[start:start + BATCH])]
        done = list(history) + list(zip(texts[:start], out))
        context = [{"zh": z, "vi": v} for z, v in done[-5:]]  # vài câu trước để giữ xưng hô
        ask = {"cau_truoc_da_dich": context, "can_dich": items}
        try:
            res = client.beta.messages.create(
                model=CLAUDE_MODEL, max_tokens=16000, system=prompt,
                betas=["server-side-fallback-2026-07-01"], fallbacks="default",
                output_config={"effort": "medium", "format": {"type": "json_schema", "schema": SCHEMA}},
                messages=[{"role": "user", "content": json.dumps(ask, ensure_ascii=False)}])
        except Exception as e:
            name = type(e).__name__
            if name in ("AuthenticationError", "TypeError"):
                raise RuntimeError(f"API key Claude chưa có hoặc không đúng. Dán key vào ô 'API key Claude'. ({e})")
            raise RuntimeError(f"Gọi API Claude lỗi ({name}): {e}")
        if res.stop_reason == "refusal":
            raise RuntimeError("Claude từ chối dịch đoạn này. Hãy dùng cách khác.")
        if res.stop_reason == "max_tokens":
            raise RuntimeError("Câu trả lời của Claude bị cắt giữa chừng, thử lại.")
        text = next((b.text for b in res.content if b.type == "text"), "")
        got = {x["id"]: x["vi"].strip() for x in json.loads(text)["lines"]}
        missing = [x["id"] for x in items if not got.get(x["id"])]
        if missing:
            raise RuntimeError(f"Claude trả thiếu câu {missing[:5]}, thử lại.")
        out += [got[x["id"]] for x in items]
        prog(len(out), len(texts))
    return out


TITLE_PROMPT = ("Bạn dịch tiêu đề video ngắn từ tiếng Trung sang tiếng Việt. Dịch tự nhiên, ngắn gọn, đúng ý, "
                "không thêm lời bình, không thêm hashtag. Trả về đúng một bản dịch cho mỗi id.")
CHINESE = re.compile(r"[\u3400-\u9fff]")


def clean_title(text):
    """Bỏ hashtag, gộp khoảng trắng; tiêu đề chỉ toàn hashtag thì giữ chữ của hashtag."""
    plain = " ".join(re.sub(r"#\S+", " ", text or "").split())
    if not plain:
        plain = " ".join((text or "").replace("#", " ").split())
    return plain[:200]


def translate_titles(titles, log, stop, api_key=None, post=None, client=None):
    """titles: {khoá: tiêu đề gốc}. Trả {khoá: tiếng Việt} cho những cái dịch được.
    Có API key Claude thì dùng Claude, không (hoặc lỗi) thì Google miễn phí. Lỗi không làm hỏng việc tải video."""
    todo = {k: clean_title(v) for k, v in titles.items()}
    todo = {k: v for k, v in todo.items() if v and CHINESE.search(v)}   # không có chữ Trung thì khỏi dịch
    if not todo:
        return {}
    keys, texts = list(todo), list(todo.values())
    quiet = lambda *a: None
    if api_key or client:
        try:
            vi = claude_translate(texts, log, quiet, stop, api_key=api_key, client=client, prompt=TITLE_PROMPT)
            log(f"Đã dịch {len(vi)} tiêu đề bằng Claude.")
            return dict(zip(keys, vi))
        except Stopped:
            raise
        except Exception as e:
            log(f"Dịch tiêu đề bằng Claude lỗi: {e} -> thử Google.")
    try:
        vi = google_translate(texts, log, quiet, stop, post=post)
    except Stopped:
        raise
    except Exception as e:
        log(f"Chưa dịch được tiêu đề (giữ tên gốc): {e}")
        return {}
    log(f"Đã dịch {len(vi)} tiêu đề bằng Google.")
    return dict(zip(keys, vi))


def wrap_vi(text, width=42):
    """Ngắt tối đa 2 dòng cân nhau."""
    text = " ".join(text.split())
    if len(text) <= width:
        return text
    w = max(len(text) // 2, 20)
    while len(textwrap.wrap(text, w)) > 2:
        w += 1
    return "\n".join(textwrap.wrap(text, w))


def backup(path):
    """Giữ bản cũ trước khi ghi đè: tên.vi.srt -> tên.vi.srt.bak (rồi .bak2, .bak3...)."""
    p = Path(path)
    if not p.exists():
        return None
    n, b = 1, p.with_name(p.name + ".bak")
    while b.exists():
        n += 1
        b = p.with_name(f"{p.name}.bak{n}")
    shutil.copyfile(p, b)
    return b


def newer_edit(current, data, src_time):
    """Chép file sub khác (nội dung `data`, sửa lúc `src_time`) đè lên `current` có làm mất bản sửa không: `current`
    có nội dung khác và được sửa SAU file định chép. -> (lúc sửa current, lúc sửa file chép) hoặc None."""
    p = Path(current)
    try:
        if not p.is_file() or p.read_bytes() == data:
            return None
        mine = p.stat().st_mtime
    except OSError:
        return None
    return (mine, src_time) if mine > src_time + 1 else None


def run_translate(cfg, log, prog, stop):
    """cfg: src (srt tiếng Trung), dst (srt tiếng Việt), method 'google'|'claude', api_key"""
    src, dst = Path(cfg["src"]), Path(cfg["dst"])
    if not src.is_file():
        raise RuntimeError("Chưa có phụ đề tiếng Trung. Làm bước 1 trước.")
    cues = read_srt(src)
    if not cues:
        raise RuntimeError("File phụ đề tiếng Trung không có câu nào.")
    texts = [" ".join(t.split()) for _, _, t in cues]
    if cfg["method"] == "google":
        log(f"Đang dịch {len(texts)} câu bằng Google Translate (lời thoại được gửi lên Google)...")
        vi = google_translate(texts, log, prog, stop)
    elif cfg["method"] == "claude":
        log(f"Đang dịch {len(texts)} câu bằng API Claude (lời thoại gửi lên Anthropic, tính phí theo API key)...")
        vi = claude_translate(texts, log, prog, stop, api_key=cfg.get("api_key") or None)
    else:
        raise RuntimeError("Cách này không tự dịch: hãy bấm 'Chọn file .vi.srt'.")
    old = backup(dst)
    if old:
        log(f"Đã giữ bản cũ ở {old.name}")
    dst.parent.mkdir(parents=True, exist_ok=True)
    dst.write_text("\n".join(f"{i}\n{fmt_srt(a)} --> {fmt_srt(b)}\n{wrap_vi(t)}\n"
                             for i, ((a, b, _), t) in enumerate(zip(cues, vi), 1)), encoding="utf-8")
    note(dst, f"Dịch sub sang tiếng Việt ({'Google' if cfg['method'] == 'google' else 'Claude'}, {len(vi)} câu): {dst.name}")
    log(f"XONG: {dst} ({len(vi)} câu). Nên mở ra soát lại trước khi xuất video.")
    return dst
