"""Lồng thuyết minh tiếng Việt vào video bằng giọng đọc Piper (chạy trên máy, không cần mạng).

  1. Đọc từng câu trong file .vi.srt bằng giọng đã chọn (file <tên>.onnx + <tên>.onnx.json).
  2. Câu đọc dài hơn khoảng trống thì tăng tốc vừa phải (giữ nguyên cao độ); vẫn dài thì câu sau lùi lại một chút,
     không bao giờ để hai câu đọc chồng lên nhau.
  3. Giảm tiếng gốc từ lúc đọc tới hết câu thoại gốc (chuyển dần cho êm), trộn giọng đọc vào, giữ nguyên hình,
     ghi video mới.

Hợp đồng gọi hàm như mọi tác vụ dài: run_voiceover(cfg, log, prog, stop). Không có giao diện.
"""
import os
import re
import subprocess
import tempfile
import time
import wave
from pathlib import Path

from .common import NO_WINDOW, Stopped, fmt_duration, need, probe
from .cover import keep_cover
from .openfiles import finish_file
from .compile import has_text, read_srt, strip_decor

RATE = 48000                 # tần số của rãnh tiếng xuất ra
CHUNK = RATE                 # trộn mỗi lần 1 giây: video dài mấy cũng không tốn thêm bộ nhớ
RAMP = 0.15                  # giây chuyển dần khi giảm / trả lại tiếng gốc
GAP = 0.05                   # khoảng hở tối thiểu giữa hai câu đọc
DUCK = 0.2                   # mặc định: giữ lại 20% tiếng gốc
CJK_RE = re.compile(r"[぀-ヿ㐀-鿿가-힯]")


def default_models_dir():
    """Thư mục chứa giọng: biến DOUYIN_TTS_DIR, không có thì thư mục 'tts-model' nằm cạnh thư mục dự án."""
    env = os.environ.get("DOUYIN_TTS_DIR")
    return Path(env) if env else Path(__file__).resolve().parents[2] / "tts-model"


def list_voices(models_dir=None):
    """Tên các giọng dùng được: có đủ <tên>.onnx và <tên>.onnx.json ngay trong thư mục (không tính thư mục con)."""
    d = Path(models_dir or default_models_dir())
    if not d.is_dir():
        return []
    return sorted(f.stem for f in d.glob("*.onnx") if f.with_name(f.name + ".json").is_file())


def ensure_piper(log):
    try:
        import piper  # noqa: F401
        return
    except ImportError:
        pass
    from .subtitles import pip_install
    log("Đang cài bộ đọc giọng Piper (chỉ lần đầu, ~35MB)...")
    if not pip_install(["piper-tts"], log):
        raise RuntimeError("Cài piper-tts thất bại. Mở PowerShell chạy: py -3.13 -m pip install --user piper-tts")
    import importlib
    import site
    import sys
    if site.getusersitepackages() not in sys.path:
        sys.path.append(site.getusersitepackages())
    importlib.invalidate_caches()


def load_voice(name, models_dir=None):
    d = Path(models_dir or default_models_dir())
    model, conf = d / f"{name}.onnx", d / f"{name}.onnx.json"
    if not model.is_file() or not conf.is_file():
        raise RuntimeError(f"Không thấy giọng '{name}' trong {d} (cần cả {name}.onnx và {name}.onnx.json).")
    from piper import PiperVoice
    return PiperVoice.load(model, config_path=conf)


def speak(voice, text):
    """Đọc một đoạn chữ -> (mảng float32 một kênh, tần số), đã cắt khoảng lặng hai đầu."""
    import numpy as np
    parts, rate = [], 22050
    for chunk in voice.synthesize(text):
        rate = chunk.sample_rate
        parts.append(np.asarray(chunk.audio_float_array, dtype=np.float32))
    if not parts:
        return np.zeros(0, dtype=np.float32), rate
    audio = np.concatenate(parts)
    loud = np.flatnonzero(np.abs(audio) > 0.006)                    # khoảng -45 dB
    if loud.size:
        pad = int(0.03 * rate)
        audio = audio[max(0, loud[0] - pad):loud[-1] + pad]
    return audio, rate


def stretch(audio, rate, speed):
    """Đổi sang 48 kHz và tăng tốc `speed` lần (giữ cao độ) bằng ffmpeg."""
    import numpy as np
    filters = ([f"atempo={speed:.4f}"] if speed > 1.005 else []) + [f"aresample={RATE}"]
    r = subprocess.run(["ffmpeg", "-hide_banner", "-loglevel", "error", "-f", "f32le", "-ar", str(rate), "-ac", "1",
                        "-i", "pipe:0", "-af", ",".join(filters), "-f", "f32le", "-ac", "1", "pipe:1"],
                       input=audio.astype(np.float32).tobytes(), capture_output=True, creationflags=NO_WINDOW)
    if r.returncode != 0:
        raise RuntimeError("ffmpeg không xử lý được giọng đọc: " + r.stderr.decode("utf-8", "replace")[-300:])
    return np.frombuffer(r.stdout, np.float32).copy()


def speakable(text):
    """Chữ để đọc: gộp dòng, bỏ dấu trang trí (~ ♪ ♡...); trả '' nếu không có gì để đọc hoặc câu vẫn là tiếng Trung
    (chưa dịch)."""
    text = " ".join(strip_decor(text).split())
    if not has_text(text):
        return ""
    cjk = len(CJK_RE.findall(text))
    return "" if cjk >= 0.5 * len(text.replace(" ", "")) else text


def plan_voice(cues, say, duration, max_speed=1.35, log=None, prog=None, stop=None):
    """say(text) -> (audio, rate). Trả về (các đoạn [(giây bắt đầu, mảng 48k)], thống kê).
    Mỗi câu bắt đầu đúng mốc sub (hoặc ngay sau câu trước nếu câu trước còn đang đọc) và được phép đọc lấn sang
    khoảng lặng tới trước câu kế tiếp; chỉ khi vẫn không đủ mới tăng tốc, tối đa max_speed lần."""
    clips, cursor = [], 0.0
    stats = dict(read=0, skipped=0, faster=0, late=0, max_late=0.0, top_speed=1.0,
                 hold=[])                 # (bắt đầu, kết thúc) câu thoại gốc của những câu ĐƯỢC đọc
    for i, (start, end, text) in enumerate(cues):
        if stop is not None and stop.is_set():
            raise Stopped()
        text = speakable(text)
        if not text or start >= duration:
            stats["skipped"] += 1
            continue
        audio, rate = say(text)
        if not audio.size:
            stats["skipped"] += 1
            continue
        at = max(start, cursor)
        limit = cues[i + 1][0] if i + 1 < len(cues) else duration
        room = max(0.3, max(limit, end) - at - GAP)
        speed = min(max_speed, max(1.0, audio.size / rate / room))
        clip = stretch(audio, rate, speed)
        clips.append((at, clip))
        stats["hold"].append((start, min(end, duration)))
        cursor = at + clip.size / RATE + GAP
        stats["read"] += 1
        if speed > 1.005:
            stats["faster"] += 1
            stats["top_speed"] = max(stats["top_speed"], speed)
        if at - start > 0.5:
            stats["late"] += 1
        stats["max_late"] = max(stats["max_late"], at - start)
        if prog:
            prog(i + 1, len(cues))
    return clips, stats


def duck_curve(clips, duck, ramp=RAMP, hold=()):
    """Đường âm lượng tiếng gốc theo thời gian: 1 khi bình thường, `duck` khi đang đọc, chuyển dần trong `ramp` giây.
    hold: các khoảng (bắt đầu, kết thúc) câu thoại gốc cũng phải giữ nhỏ, để giọng Việt đọc xong sớm thì tiếng gốc
    không bật to lại khi câu gốc còn đang nói. Trả (mốc thời gian, âm lượng) để nội suy; các khoảng sát nhau gộp làm
    một cho tiếng gốc khỏi nhấp nhô."""
    spans = []
    for a, b in sorted([(at, at + clip.size / RATE) for at, clip in clips] + list(hold)):
        if spans and a - spans[-1][1] <= 2 * ramp + 0.25:
            spans[-1][1] = max(spans[-1][1], b)
        else:
            spans.append([a, b])
    xs, ys = [], []
    for a, b in spans:
        xs += [a - ramp, a, b, b + ramp]
        ys += [1.0, duck, duck, 1.0]
    return xs, ys


def mix(video, clips, out, duration, has_audio, duck, volume, log, prog, stop, hold=()):
    """Trộn giọng đọc vào tiếng gốc (từng giây một) rồi ghép với hình giữ nguyên thành file out."""
    import numpy as np
    out = Path(out)
    part = out.with_name(out.stem + ".part.mp4")
    errlog = tempfile.TemporaryFile()
    dec = None
    if has_audio:
        dec = subprocess.Popen(["ffmpeg", "-nostdin", "-loglevel", "error", "-i", str(video), "-vn", "-ac", "2", "-ar", str(RATE),
                                "-f", "f32le", "pipe:1"], stdout=subprocess.PIPE, stderr=subprocess.DEVNULL, creationflags=NO_WINDOW)
    enc = subprocess.Popen(["ffmpeg", "-y", "-loglevel", "error", "-i", str(video), "-f", "f32le", "-ar", str(RATE), "-ac", "2",
                            "-i", "pipe:0", "-map", "0:v:0", "-map", "1:a:0", "-c:v", "copy", "-c:a", "aac", "-b:a", "192k",
                            "-movflags", "+faststart", "-shortest", str(part)],
                           stdin=subprocess.PIPE, stderr=errlog, creationflags=NO_WINDOW)
    xs, ys = duck_curve(clips, duck, hold=hold)
    total = int(duration * RATE)
    first, ok = 0, False
    try:
        for pos in range(0, total, CHUNK):
            if stop.is_set():
                raise Stopped()
            n = min(CHUNK, total - pos)
            sound = np.zeros((n, 2), dtype=np.float32)
            if dec:
                raw = dec.stdout.read(n * 8)
                got = np.frombuffer(raw[:len(raw) // 8 * 8], np.float32).reshape(-1, 2)
                sound[:len(got)] = got
            if xs:
                t = (pos + np.arange(n)) / RATE
                sound *= np.interp(t, xs, ys, left=1.0, right=1.0).astype(np.float32)[:, None]
            while first < len(clips) and int(clips[first][0] * RATE) + clips[first][1].size <= pos:
                first += 1                                    # đoạn đã đọc xong hẳn
            for at, clip in clips[first:]:
                a = int(at * RATE)
                if a >= pos + n:
                    break
                lo, hi = max(a, pos), min(a + clip.size, pos + n)
                if hi > lo:
                    sound[lo - pos:hi - pos] += (clip[lo - a:hi - a] * volume)[:, None]
            try:
                enc.stdin.write(np.clip(sound, -1.0, 1.0).astype(np.float32).tobytes())
            except (BrokenPipeError, OSError):
                break                                         # ffmpeg ghi đã dừng: xem mã lỗi bên dưới
            prog(pos + n, total)
        try:
            enc.stdin.close()
        except (BrokenPipeError, OSError):
            pass
        if enc.wait() != 0 or not part.exists():
            errlog.seek(0)
            raise RuntimeError("ffmpeg không ghi được video: " + errlog.read().decode("utf-8", "replace")[-400:])
        ok = True                                             # video đã ghi xong: từ đây không xóa file tạm nữa
        return finish_file(part, out, log, stop)
    finally:
        for p in (dec, enc):
            if p and p.poll() is None:
                p.kill()
                p.wait()
        if dec:
            dec.stdout.close()
        errlog.close()
        if not ok:
            part.unlink(missing_ok=True)


def run_voiceover(cfg, log, prog, stop):
    """cfg: video, srt (file .vi.srt), out (video xuất), voice (tên giọng), models (thư mục giọng, bỏ trống = mặc định),
    duck (phần tiếng gốc giữ lại trong lúc đọc 0..1, mặc định 0.2), volume (giọng đọc, 1.0), max_speed (1.35)."""
    need("ffmpeg")
    need("ffprobe")
    video, srt, out = Path(cfg["video"]), Path(cfg["srt"]), Path(cfg["out"])
    if not video.is_file():
        raise RuntimeError(f"Không thấy video: {video}")
    if not srt.is_file():
        raise RuntimeError("Chưa có phụ đề tiếng Việt (.vi.srt). Làm bước dịch trước.")
    if out.resolve() == video.resolve():
        raise RuntimeError("File xuất trùng với video nguồn, hãy đổi tên.")
    cues = read_srt(srt)
    if not any(speakable(t) for _, _, t in cues):
        raise RuntimeError("File phụ đề không có câu tiếng Việt nào để đọc (có thể chưa dịch).")
    info = probe(video)
    if not info:
        raise RuntimeError("Không đọc được video.")
    duration, has_audio = info
    ensure_piper(log)
    t0 = time.time()
    log(f"Nạp giọng '{cfg['voice']}'...")
    voice = load_voice(cfg["voice"], cfg.get("models"))
    log(f"Đọc {len(cues)} câu phụ đề...")
    clips, st = plan_voice(cues, lambda text: speak(voice, text), duration, float(cfg.get("max_speed", 1.35)), log,
                           lambda v, m: prog(int(600 * v / max(1, m)), 1000), stop)
    note = f"   Đã đọc {st['read']} câu"
    if st["skipped"]:
        note += f", bỏ qua {st['skipped']} câu (trống, chưa dịch hoặc nằm ngoài video)"
    if st["faster"]:
        note += f"; {st['faster']} câu phải đọc nhanh hơn (tối đa {st['top_speed']:.2f} lần)"
    if st["late"]:
        note += f"; {st['late']} câu vào trễ hơn sub (nhiều nhất {st['max_late']:.1f} giây) vì câu trước dài"
    log(note + ".")
    out.parent.mkdir(parents=True, exist_ok=True)
    log("Trộn giọng đọc vào video (giữ nguyên hình)...")
    out = mix(video, clips, out, duration, has_audio, float(cfg.get("duck", DUCK)), float(cfg.get("volume", 1.0)), log,
              lambda v, m: prog(600 + int(400 * v / max(1, m)), 1000), stop, hold=st["hold"])
    keep_cover(video, out, log, stop)
    prog(1000, 1000)
    log(f"Xong: {out.name} ({st['read']} câu thuyết minh, mất {fmt_duration(time.time() - t0)}).")
    return out


def preview_voice(voice_name, text, dest, models=None, log=print):
    """Đọc thử một đoạn ra file wav để nghe trước."""
    import numpy as np
    ensure_piper(log)
    audio, rate = speak(load_voice(voice_name, models), " ".join(strip_decor(text).split()) or text)
    with wave.open(str(dest), "wb") as fh:
        fh.setnchannels(1)
        fh.setsampwidth(2)
        fh.setframerate(rate)
        fh.writeframes((np.clip(audio, -1, 1) * 32767).astype(np.int16).tobytes())
    return Path(dest)
