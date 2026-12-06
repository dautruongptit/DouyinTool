"""Hai việc nhỏ với chữ Hán, không cần tải thêm gì: hỏi hai chữ có đọc gần giống nhau không (dùng bộ phát âm
espeak đi kèm piper, thứ đã dùng để thuyết minh), và đổi chữ phồn thể sang giản thể (hàm sẵn có của Windows).
Máy thiếu một trong hai thì hàm tương ứng trả None / giữ nguyên chữ. Không có giao diện."""
import os
import re

SPOKEN_NUMBER = re.compile(r"(wˈɒn|tˈuː|θɹˈiː|fˈoː|fˈɔː|fˈaɪv)")     # espeak đọc số thanh điệu thành tiếng Anh ở vài âm
TONES = re.compile(r"[ˈˌː.\s0-9ɜ]")
KEEP = "著瞭祇藉"                                   # Windows đổi từng chữ một nên đổi sai các chữ này (著名 -> 着名): giữ nguyên
BETTER = {"麼": "么", "麽": "么", "鍾": "钟", "於": "于"}     # ...và các chữ này Windows đổi chưa tới


def same_sound_checker():
    """Hàm same(a, b): hai chữ Hán đọc giống hoặc gần giống nhau (bỏ thanh điệu, không phân biệt zh/z, ng/n).
    None nếu máy không có bộ phát âm."""
    try:
        from piper.phonemize_espeak import EspeakPhonemizer
        voice = EspeakPhonemizer()
        voice.phonemize("cmn", "好")
    except Exception:
        return None
    known = {}

    def sound(ch):
        if ch not in known:
            phones = "".join(p for part in voice.phonemize("cmn", simplified(ch)) for p in part)
            known[ch] = TONES.sub("", SPOKEN_NUMBER.sub("", phones)).replace("ŋ", "n")
        return known[ch]

    def same(a, b):
        return a == b or _convert(a) == _convert(b) or sound(a) == sound(b)

    return same


def simplified(text):
    """Chữ giản thể của `text`, từng chữ ứng đúng một chữ (Windows); hệ khác hoặc lỗi thì trả nguyên văn."""
    out = _convert(text)
    if out is text:
        return text
    return "".join(BETTER.get(a, a if a in KEEP else b) for a, b in zip(text, out))


def _convert(text):
    """Bảng đổi phồn -> giản sẵn có của Windows; hệ khác hoặc lỗi thì trả đúng đối tượng đã đưa vào."""
    if os.name != "nt" or not text:
        return text
    try:
        import ctypes
        convert = ctypes.windll.kernel32.LCMapStringEx
        flags = 0x02000000                                       # LCMAP_SIMPLIFIED_CHINESE
        size = convert("zh-CN", flags, text, len(text), None, 0, None, None, None)
        if size <= 0:
            return text
        out = ctypes.create_unicode_buffer(size)
        if convert("zh-CN", flags, text, len(text), out, size, None, None, None) != size:
            return text
        return out[:size]
    except Exception:
        return text
