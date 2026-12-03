"""Tool riêng: ghép faster-whisper (mốc thời gian, đủ câu thoại) với PaddleOCR (mặt chữ Hán chuẩn) -> file .srt.

  1. faster-whisper (GPU) nghe toàn bộ giọng nói -> mọi câu thoại + mốc [bắt đầu -> kết thúc].
  2. PaddleOCR PP-OCRv5 server (GPU) chỉ quét dải phụ đề trong các khoảng Whisper nghe thấy tiếng nói:
     chữ đổi lúc nào thì câu đổi lúc đó, mặt chữ lấy từ hình. Câu nào OCR không đọc được (bị che chữ, video không có
     sub cứng) thì dùng chữ Whisper làm dự phòng.
  3. Ghi 3 file cạnh nhau: <tên>.whisper.srt (chỉ Whisper), <tên>.hybrid.srt (kết quả ghép), <tên>.so_sanh.txt.

Chạy (Windows, Python 3.13 đã cài faster-whisper + paddleocr + paddlepaddle-gpu):
    py -3.13 tools/sub_hybrid.py "video.mp4" [--out thư_mục] [--model large-v3] [--fps 5] [--margin 0.8]

Toàn bộ nghiệp vụ nằm ở douyin_core/hybridsub.py (cũng là thứ nút trong tab "Sub Douyin" gọi); file này chỉ là dòng lệnh.
"""
import argparse
import sys
import threading
from pathlib import Path

sys.path.insert(0, str(Path(__file__).resolve().parent.parent))


def main():
    from douyin_core.hybridsub import run_hybrid
    ap = argparse.ArgumentParser(description="Ghép Whisper + PaddleOCR thành .srt")
    ap.add_argument("video")
    ap.add_argument("--out", help="thư mục ghi kết quả (mặc định: cạnh video, thư mục 'sub_hybrid')")
    ap.add_argument("--model", default="large-v3")
    ap.add_argument("--lang", default="zh")
    ap.add_argument("--fps", type=float, default=5.0, help="số khung/giây quét OCR")
    ap.add_argument("--margin", type=float, default=0.8, help="nở khoảng quét thêm mỗi đầu (giây)")
    ap.add_argument("--ocr", choices=["auto", "paddle", "rapid"], default="paddle")
    a = ap.parse_args()
    video = Path(a.video)
    out = Path(a.out) if a.out else video.parent / "sub_hybrid"
    cfg = dict(src=str(video), out=str(out / f"{video.stem[:60]}.hybrid.srt"), model=a.model, lang=a.lang, fps=a.fps,
               margin=a.margin, ocr=a.ocr, report_dir=str(out))
    print(run_hybrid(cfg, lambda m: print(m, flush=True), lambda v, m: None, threading.Event()))
    print(f"\nĐã ghi vào: {out}\n  <tên>.whisper.srt  |  <tên>.hybrid.srt  |  <tên>.so_sanh.txt")


if __name__ == "__main__":
    main()
