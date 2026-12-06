"""Phụ đề tiếng Trung khớp sub gốc: faster-whisper (mốc thời gian, đủ câu thoại) + PaddleOCR (mặt chữ trên hình).

  1. faster-whisper (GPU) nghe toàn bộ giọng nói -> mọi câu thoại + mốc [bắt đầu -> kết thúc].
  2. PaddleOCR PP-OCRv5 server (GPU) quét dải phụ đề của CẢ video (kể cả đoạn Whisper không nghe thấy gì): chữ đổi lúc nào
     thì câu đổi lúc đó, mặt chữ lấy từ hình. Câu nào OCR không đọc được (bị che chữ, video không có sub cứng) thì
     dùng chữ Whisper làm dự phòng (xem hardsub.merge_spans_ocr).
  3. Đối chiếu hai bên: chữ OCR đọc nhầm vì giống hình được sửa theo giọng đọc (hardsub.fix_by_voice, dựa trên xác
     suất từng ký tự của bộ đọc chữ và cách đọc của hai chữ); câu Whisper chỉ nghe trùng câu bên cạnh hoặc nghe ra chữ
     từ nhạc/tiếng ồn bị bỏ (hardsub.clean_spans); chữ phồn thể lẻ đưa về giản thể (hardsub.one_script); chỗ còn đáng
     ngờ ghi vào <tên sub>.nghi.json để Soát sub đánh dấu (review.save_doubts).

Hai giai đoạn chạy ở HAI tiến trình riêng (python -m douyin_core.hybridsub --stage ...): hai bộ thư viện CUDA không
đụng nhau, GPU được giải phóng giữa hai bước, và giao diện (Tkinter) không phải nạp paddle.
Hợp đồng gọi hàm như mọi tác vụ dài: run_hybrid(cfg, log, prog, stop). Không có giao diện.
"""
import argparse
import difflib
import json
import os
import queue
import statistics
import subprocess
import sys
import tempfile
import threading
import time
from pathlib import Path

from .common import NO_WINDOW, Stopped, fmt_duration
from .hanzi import simplified

MARK = "@@"                     # dòng log của tiến trình con bắt đầu bằng dấu này thì mới chuyển lên giao diện
WHISPER_SHARE = 0.4             # phần trăm thanh tiến độ dành cho bước nghe (còn lại là OCR)


# ---------------------------------------------------------------------------------------- giai đoạn (tiến trình con)
def _say(msg):
    print(MARK + msg, flush=True)


def _stage_whisper(a):
    from .subtitles import whisper_spans
    last = {"v": -1}

    def prog(v, m):
        if v // 20 != last["v"]:
            last["v"] = v // 20
            print(f"{MARK}P {v} {m}", flush=True)

    res = whisper_spans(a.video, a.model, a.lang, "auto", _say, prog, threading.Event())
    Path(a.json).write_text(json.dumps(res, ensure_ascii=False), encoding="utf-8")
    _say(f"   Whisper xong: {len(res['spans'])} câu, chạy {res['device'].upper()}, mất {res['seconds']} giây.")


def _stage_ocr(a):
    from . import hardsub
    from .compile import detect_cn_region
    t0 = time.time()
    if a.ocr == "rapid":
        read, engine = hardsub.rapid_reader(), "RapidOCR (CPU)"
    elif a.ocr == "paddle":
        read, engine = hardsub.paddle_reader(_say), "PaddleOCR"
    else:
        read = hardsub.default_reader(_say)
        engine = "PaddleOCR PP-OCRv5 (GPU)" if hardsub._PADDLE is not None else "RapidOCR (CPU)"
    _say(f"   Bộ đọc chữ: {engine}")
    stop = threading.Event()
    heard = json.loads(Path(a.heard).read_text(encoding="utf-8"))["spans"] if a.heard else None
    region = detect_cn_region([Path(a.video)], _say, stop, ocr=read, hints=heard)
    out = dict(region=region, cues=[], seconds=0.0, engine=engine)
    if region:
        _say(f"   Sub nằm ở {region['top']}% → {region['top'] + region['height']:.1f}% chiều cao khung hình.")
        last = {"v": -1}

        def prog(v, m):
            if v * 20 // max(1, m) != last["v"]:
                last["v"] = v * 20 // max(1, m)
                print(f"{MARK}P {v} {m}", flush=True)

        # quét CẢ video: có đoạn trên hình có sub mà Whisper không nghe thấy tiếng (nhạc nền, nói nhỏ)
        details = []
        cues = hardsub.ocr_cues(Path(a.video), region, _say, prog, stop, fps=a.fps, read=read, details=details)
        out.update(cues=cues, chars=details)
    else:
        _say("   Không thấy sub cứng trên hình: sẽ dùng toàn bộ chữ Whisper.")
    out["seconds"] = round(time.time() - t0, 1)
    Path(a.json).write_text(json.dumps(out, ensure_ascii=False), encoding="utf-8")
    _say(f"   OCR xong: {len(out['cues'])} câu đọc từ hình, mất {out['seconds']} giây.")


def main():
    """Điểm vào của tiến trình con: python -m douyin_core.hybridsub --stage whisper|ocr ..."""
    ap = argparse.ArgumentParser()
    ap.add_argument("--stage", required=True, choices=["whisper", "ocr"])
    ap.add_argument("--video", required=True)
    ap.add_argument("--json", required=True)
    ap.add_argument("--heard", default="")          # file JSON của bước nghe: giúp tìm dải sub
    ap.add_argument("--model", default="large-v3")
    ap.add_argument("--lang", default="zh")
    ap.add_argument("--fps", type=float, default=5.0)
    ap.add_argument("--ocr", default="auto", choices=["auto", "paddle", "rapid"])
    a = ap.parse_args()
    (_stage_whisper if a.stage == "whisper" else _stage_ocr)(a)


# ---------------------------------------------------------------------------------------- điều phối (tiến trình chính)
def _run_stage(args, log, prog, stop, base, span):
    """Chạy một giai đoạn ở tiến trình riêng; chuyển dòng log + tiến độ lên giao diện; Dừng thì tắt tiến trình con."""
    from .subtitles import python_console_exe
    env = {**os.environ, "PYTHONIOENCODING": "utf-8", "PYTHONUTF8": "1",
           "PYTHONPATH": str(Path(__file__).resolve().parent.parent) + os.pathsep + os.environ.get("PYTHONPATH", "")}
    p = subprocess.Popen([python_console_exe(), "-m", "douyin_core.hybridsub"] + args, stdout=subprocess.PIPE,
                         stderr=subprocess.STDOUT, text=True, encoding="utf-8", errors="replace", env=env,
                         creationflags=NO_WINDOW)
    lines, tail = queue.Queue(), []

    def pump():
        for line in p.stdout:
            lines.put(line.rstrip())
        lines.put(None)

    threading.Thread(target=pump, daemon=True).start()
    while True:
        if stop.is_set():
            p.kill()
            raise Stopped()
        try:
            line = lines.get(timeout=0.5)
        except queue.Empty:
            continue
        if line is None:
            break
        if line.startswith(MARK + "P "):
            try:
                _, v, m = line[len(MARK):].split()
                prog(int(1000 * (base + span * int(v) / max(1, int(m)))), 1000)
            except ValueError:
                pass
        elif line.startswith(MARK):
            log(line[len(MARK):])
        elif line.strip():
            tail = (tail + [line])[-12:]                 # nhiễu của thư viện: chỉ giữ để báo khi lỗi
    if p.wait() != 0:
        raise RuntimeError("Bước chạy ở tiến trình riêng bị lỗi:\n" + "\n".join(tail[-8:]))


def fmt(t):
    return f"{int(t // 60):02d}:{t % 60:05.2f}"


def compare(whisper_cues, hybrid, region, w_secs, o_secs, words):
    """Bảng so sánh: câu Whisper ngắt theo giọng nói vs câu ghép theo sub gốc."""
    key = lambda s: "".join(ch for ch in s if ch.isalnum())
    rows, deltas, changed, ocr_n = [], [], 0, 0
    for a, b, text, src in hybrid:
        best, ov = None, 0.0
        for wa, wb, wt in whisper_cues:
            o = min(b, wb) - max(a, wa)
            if o > ov:
                best, ov = (wa, wb, wt), o
        if src == "ocr":
            ocr_n += 1
            heard = "".join(w for wa, wb, w in words if wb > a - 0.2 and wa < b + 0.2)   # chữ Whisper nghe được lúc câu này hiện
            if difflib.SequenceMatcher(None, key(text), key(heard)).ratio() < 0.9:
                changed += 1
            if best:
                deltas.append(abs(a - best[0]))
        rows.append((a, b, text, src, best))
    lines = [f"Video có sub cứng: {'có' if region else 'không'}",
             f"Whisper ngắt câu: {len(whisper_cues)} câu   |   Ghép: {len(hybrid)} câu "
             f"({ocr_n} đọc từ hình, {len(hybrid) - ocr_n} dùng chữ Whisper dự phòng)",
             f"Chữ OCR khác chữ Whisper nghe được cùng lúc (giống dưới 90%): {changed}/{ocr_n} câu",
             (f"Mốc bắt đầu lệch so với Whisper: trung vị {statistics.median(deltas):.2f}s, "
              f"lớn nhất {max(deltas):.2f}s") if deltas else "",
             f"Thời gian: Whisper {w_secs}s + OCR {o_secs}s", "", "=" * 100]
    for a, b, text, src, best in rows:
        lines.append(f"[{fmt(a)} → {fmt(b)}] ({'OCR    ' if src == 'ocr' else 'Whisper'}) {text}")
        if best:
            same = key(best[2]) == key(text)
            lines.append(f"    Whisper [{fmt(best[0])} → {fmt(best[1])}] {best[2]}" + ("   (giống)" if same else ""))
    return "\n".join(l for l in lines if l is not None)


def drop_unseen(hybrid):
    """Video có sub cứng đi cùng lời thoại: bỏ những câu chỉ nghe được mà trên hình không có chữ (thường là lời hát
    của nhạc nền). Chỉ bỏ khi chữ trên hình là nguồn chính (từ 2 câu và không ít hơn số câu chỉ nghe được), để video
    chỉ có vài dòng chữ chú thích không bị mất lời thoại. hybrid: [(bắt đầu, kết thúc, chữ, nguồn)].
    Trả về (các câu giữ, các câu bỏ)."""
    seen = [h for h in hybrid if h[3] == "ocr"]
    unseen = [h for h in hybrid if h[3] != "ocr"]
    if len(seen) < 2 or len(unseen) > len(seen):
        return hybrid, []
    return seen, unseen


def place_doubts(doubts, hybrid):
    """Gắn các câu đáng ngờ (hardsub.fix_by_voice) vào đúng câu của file sub cuối cùng; hybrid: [(bắt đầu, kết thúc,
    chữ, nguồn)]. Chữ trong ghi chú đổi theo nếu câu đã được đưa về giản thể."""
    marked = []
    for d in doubts:
        line = next((h for h in hybrid if h[3] == "ocr" and abs(h[0] - d["start"]) < 0.05), None)
        if line:
            notes = [[x if x in line[2] else simplified(x), y, kind] for x, y, kind in d["notes"]]
            marked.append(dict(start=line[0], end=line[1], zh=line[2], notes=notes))
    return marked


def run_hybrid(cfg, log, prog, stop):
    """cfg: src (video), out (file .srt đích), model ('large-v3'|'medium'|...), lang ('zh'), fps (5),
    ocr ('auto'|'paddle'|'rapid'), only_screen (video có sub cứng: bỏ câu không có chữ trên hình, xem drop_unseen),
    report_dir (nếu có: ghi thêm <tên>.whisper.srt, <tên>.so_sanh.txt và 2 file json).
    Trả về chuỗi thông báo kết quả."""
    from .hanzi import same_sound_checker
    from .review import DOUBT, save_doubts
    from .hardsub import clean_spans, fix_by_voice, merge_spans_ocr, one_script
    from .subtitles import build_cues, srt_time, write_srt
    video, out = Path(cfg["src"]), Path(cfg["out"])
    if not video.is_file():
        raise RuntimeError(f"Không thấy video: {video}")
    keep = Path(cfg["report_dir"]) if cfg.get("report_dir") else None
    work = keep or Path(tempfile.mkdtemp(prefix="douyin_tool_hy_"))
    work.mkdir(parents=True, exist_ok=True)
    stem = video.stem[:60]
    wjson, ojson = work / f"{stem}.whisper.json", work / f"{stem}.ocr.json"
    t0 = time.time()
    try:
        log("Bước 1/2: faster-whisper nghe giọng nói (lấy đủ mọi câu thoại và mốc thời gian)...")
        _run_stage(["--stage", "whisper", "--video", str(video), "--json", str(wjson), "--model", cfg.get("model", "large-v3"),
                    "--lang", cfg.get("lang", "zh")], log, prog, stop, 0.0, WHISPER_SHARE)
        log("Bước 2/2: đọc chữ sub trên hình (quét cả video)...")
        _run_stage(["--stage", "ocr", "--video", str(video), "--json", str(ojson), "--heard", str(wjson),
                    "--fps", str(cfg.get("fps", 5.0)),
                    "--ocr", cfg.get("ocr", "auto")], log, prog, stop, WHISPER_SHARE, 1.0 - WHISPER_SHARE)
        w = json.loads(wjson.read_text(encoding="utf-8"))
        o = json.loads(ojson.read_text(encoding="utf-8"))
        whisper_only = build_cues([tuple(x) for x in w["words"]])      # đúng như tool đang tạo sub bằng Whisper
        checks, doubts = [], []             # những gì đã sửa/bỏ khi đối chiếu giọng đọc với chữ trên hình; câu còn ngờ
        if o["region"]:
            cues, fixed = fix_by_voice([tuple(c) for c in o["cues"]], [tuple(x) for x in w["words"]],
                                       details=o.get("chars"), same=same_sound_checker(), doubts=doubts)
            spans, dropped = clean_spans([tuple(x) for x in w["spans"]], cues, w.get("voice"))
            if fixed:
                checks.append(f"Sửa {sum(fixed.values())} chữ đọc nhầm trên hình theo giọng đọc: "
                              + ", ".join(f"{k} ({n})" for k, n in fixed.most_common()))
            if dropped:
                checks.append(f"Bỏ {len(dropped)} câu Whisper không phải lời thoại thiếu sub:")
                checks += [f"   {srt_time(s)[3:8]}  {t}  ({why})" for s, _, t, why in dropped]
            for line in checks:
                log(line)
            hybrid = merge_spans_ocr(spans, cues)
            if cfg.get("only_screen"):
                hybrid, unseen = drop_unseen(hybrid)
                note = []
                if unseen:
                    note = [f"Bỏ {len(unseen)} câu chỉ nghe được, trên hình không có chữ (lời hát, nhạc nền). Cần đủ cả "
                            f"lời không có chữ thì dùng nút 'Tạo sub tiếng Trung':"]
                    note += [f"   {srt_time(a_)[3:8]}  {t_}" for a_, _, t_, _ in unseen]
                elif any(h[3] == "whisper" for h in hybrid):
                    note = ["Giữ các câu chỉ nghe được: chữ trên hình không đi cùng phần lớn lời nói nên không dám bỏ."]
                checks += note
                for line in note:
                    log(line)
        else:
            hybrid = [(a_, b_, t_, "whisper") for a_, b_, t_ in whisper_only]
        if not hybrid:
            raise RuntimeError("Không có câu nào (video không có tiếng nói và không có sub cứng).")
        texts, changed = one_script([h[2] for h in hybrid])
        hybrid = [(h[0], h[1], t, h[3]) for h, t in zip(hybrid, texts)]
        if changed:
            note = f"Đổi {sum(changed.values())} chữ phồn thể lẫn trong sub giản thể: " + ", ".join(
                f"{k} ({n})" for k, n in changed.most_common())
            checks.append(note)
            log(note)
        out.parent.mkdir(parents=True, exist_ok=True)
        write_srt([(a_, b_, t_) for a_, b_, t_, _ in hybrid], out)
        marked = place_doubts(doubts, hybrid)
        save_doubts(out, marked)
        if marked:
            notes = [f"{len(marked)} câu đọc chưa chắc, được đánh dấu '{DOUBT}' trong Soát sub:"]
            notes += [f"   {srt_time(d['start'])[3:8]}  {d['zh']}  (chữ {', '.join(n[0] for n in d['notes'])})"
                      for d in marked]
            checks += notes
            for line in notes:
                log(line)
        if keep:
            write_srt(whisper_only, keep / f"{stem}.whisper.srt")
            (keep / f"{stem}.so_sanh.txt").write_text(
                "\n".join(checks + [""]) +
                compare(whisper_only, hybrid, o["region"], w["seconds"], o["seconds"], [tuple(x) for x in w["words"]]),
                encoding="utf-8")
        n_ocr = sum(1 for h in hybrid if h[3] == "ocr")
        prog(1000, 1000)
        if not o["region"]:
            return (f"Video không có sub cứng nên dùng chữ Whisper: {len(hybrid)} câu -> {out.name} "
                    f"(mất {fmt_duration(time.time() - t0)}).")
        return (f"Xong: {len(hybrid)} câu -> {out.name} ({n_ocr} câu đọc từ hình khớp sub gốc, "
                f"{len(hybrid) - n_ocr} câu dùng chữ Whisper). Mất {fmt_duration(time.time() - t0)}. "
                + (f"Có {len(marked)} câu đọc chưa chắc, đã đánh dấu để soát. " if marked else "")
                + "Nên mở ra soát lại, nhất là các dòng chú thích của tác giả.")
    finally:
        if not keep:
            for f in (wjson, ojson):
                f.unlink(missing_ok=True)
            try:
                work.rmdir()
            except OSError:
                pass


if __name__ == "__main__":
    main()
