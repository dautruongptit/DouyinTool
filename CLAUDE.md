# CLAUDE.md — Hướng dẫn cho Claude Code (đọc trước khi làm bất cứ việc gì)

> File này Claude Code tự đọc đầu mỗi phiên. Giữ cho ngắn gọn và đúng thực tế.

## Dự án này là gì
**Douyin Tool** — **một repo duy nhất cho cả bản máy tính và bản web**. Pipeline: lấy video hoạt hình từ kênh Douyin
(chỉ kênh đã được tác giả đồng ý) → ghép thành video dài có watermark "nimokids" → tạo phụ đề SRT →
đăng lên kênh YouTube **Nimo Kids** (nội dung trẻ em).

Repo này gồm **2 giao diện dùng chung 1 lõi**:
- **Bản máy tính** (Tkinter, Windows, GPU RTX): thư mục `desktop/` (`douyin_tool.py` + `Mo Douyin Tool.bat`).
- **Bản web** (Docker, Ubuntu, CPU): thư mục `web/`.
Tên cũ của dự án là *Nimo Kids Tool* (đổi ở v3.0.0; "Nimo Kids" giờ chỉ là tên kênh YouTube). Thư mục `NimoKidsTool` cũ (repo gốc) đã bỏ; **từ nay chỉ phát triển ở đây**.

## Người dùng
- Truong, lập trình viên backend Java (Spring Boot). **Luôn trả lời bằng tiếng Việt.**
- Thích công cụ bấm-1-click, giao diện/nhật ký/thông báo lỗi bằng tiếng Việt, dễ hiểu với người không gõ lệnh.

## Quy tắc QUAN TRỌNG NHẤT: lõi dùng chung
- **Mọi nghiệp vụ nằm trong gói `douyin_core/`** (`douyin.py`, `compile.py`, `subtitles.py`, `titles.py`, `translate.py`, `pipeline.py`, `hardsub.py`, `hybridsub.py`, `hanzi.py`, `livesub.py`, `voiceover.py`, `introcard.py`, `workspace.py`, `phieu.py`, `review.py`, `batch.py`, `openfiles.py`, `hashtags.py`, `report.py`, `cover.py`, `upload.py`, `sshupload.py`, `ytdl.py`, `tiktokpost.py`, `tiktokplan.py`, `telegram.py`, `sheetreport.py`, `sheetdownload.py`, `music.py`, `common.py`).
  Hai giao diện (Tkinter và web) chỉ **import** và gọi, **KHÔNG chép / viết lại nghiệp vụ** trong `desktop/` hay `web/`.
- `douyin_core/` ở đây là **nguồn sự thật duy nhất** (không còn bản copy nào khác): sửa thẳng ở đây,
  cả bản máy tính lẫn bản web tự nhận theo. Dockerfile COPY thư mục này vào image.
- **Một số phiên bản cho cả hai bản:** `douyin_core/__init__.py` → `__version__` (hiện 9.8.0).
  Bản web đọc version này động (hiện trên tiêu đề trang + API /health).
- Hợp đồng gọi hàm (mọi tác vụ dài): `fn(cfg, log, prog, stop[, wait_user])`
  - `cfg`: dict cấu hình · `log(msg)`: ghi nhật ký · `prog(value, max)`: tiến độ · `stop`: threading.Event (bật → ném `Stopped`).
  - `douyin.collect_list(cfg, log, prog, wait_user, stop)` → dict(items, cookies, ua, total)
  - `douyin.fetch_videos(cfg, log, prog, wait_user, stop)` (video lẻ từ link, cfg["text"]) → cùng dạng collect_list
  - `douyin.download_items(cfg, res, log, prog, stop)` · `compile.run_compile(cfg, log, prog, stop, dry=)` · `subtitles.run_transcribe(cfg, log, prog, stop)`

## Định danh hạ tầng (theo quy chuẩn Docker riêng của Truong)
| Mục | Giá trị |
|---|---|
| Tên dự án (PP) | **douyin-tool**, mã **86** |
| Cổng web | **8600** (bind `127.0.0.1`, Cloudflare Tunnel trỏ vào) |
| Redis DB | 6 (để dành, chưa dùng) |
| Container / image | `douyin-tool-web` / `douyin-tool-web:latest` |
| Network | `douyin-tool-net` |
> ⚠️ KHÔNG dùng mã 85 / tên "nimokids" — đó là dự án **NimoKids-web** khác.

## Kiến trúc (một container)
FastAPI (uvicorn :8600) phục vụ **UI + REST API + job nền + proxy noVNC** trong cùng container.
Cùng container còn chạy: **Xvfb :99 → Chromium (Playwright) → x11vnc :5900**; FastAPI bắc cầu
WebSocket `/websockify` sang x11vnc để xem màn Chromium trên web khi Douyin bắt đăng nhập/captcha.
Một volume `${DATA_PATH}:/data` chứa `media/` `models/` `browser_profile/` `app/`.
Server ZBook **không có CUDA** → Whisper chạy CPU (chậm); mỗi lúc chỉ chạy **1 job nặng**.

## Bản đồ file
```
douyin_core/            # LÕI DÙNG CHUNG — nghiệp vụ Douyin/ghép/phụ đề/dò chữ (nguồn duy nhất)
tools/sub_hybrid.py     # dòng lệnh: sub Trung khớp sub gốc (Whisper + PaddleOCR), gọi douyin_core/hybridsub.py
tests/                  # kiểm thử (unittest); chạy: Chay kiem thu.bat
desktop/                # BẢN MÁY TÍNH: douyin_tool.py (Tkinter), soat_sub.py (soát sub), hang_loat.py (tab 4), bao_cao.py (hashtag, báo cáo ở tab 1), len_server.py (tab 5 gửi video lên server), Mo Douyin Tool.bat, ico/logo, DOC_TRUOC.txt
docs/                   # ARCHITECTURE.md + CHANGELOG.md (mục [Lõi]/[Máy tính]/[Web])
web/                    # BẢN WEB
  Dockerfile            # python:3.12-slim + ffmpeg + Chromium + Xvfb/x11vnc + noVNC, chạy non-root
  entrypoint.sh         # bật Xvfb + x11vnc rồi chạy uvicorn (GIỮ xuống dòng LF)
  requirements.txt
  src/
    main.py             # FastAPI: routes + proxy noVNC /websockify
    config.py           # đường dẫn, đọc DOUYIN_TOOL_DATA_DIR, model Whisper mặc định
    jobs.py             # JobManager: 1 job nặng/lúc, log + % + Dừng + wait_user(needs_login)
    store.py            # settings.json + liệt kê thư mục media (JSON, chưa cần SQLite)
    live.py             # sub Việt đọc trước cho extension (gọi douyin_core/livesub.py)
    tiktok.py           # tab 8: lịch đăng TikTok lấy từ Google Sheet (gọi douyin_core/tiktokplan.py + tiktokpost.py + sheetreport.py)
    webui/templates/index.html, webui/static/{app.js,styles.css}
extension/              # extension Chrome/Edge (douyin.com); API /api/ext/download đóng gói .zip (tab web đã bỏ ở 8.0.0), Dockerfile COPY vào /app/extension
docker-compose.yml  .env.example  .dockerignore  .gitignore  .gitattributes
```

## Chạy / deploy
```bash
cp .env.example .env            # sửa DATA_PATH, WHISPER_MODEL
mkdir -p /srv/douyin-tool/data
docker compose build            # lần đầu lâu (tải Chromium, image ~2.5GB)
docker compose up -d
docker compose logs -f web
```
Cloudflare Tunnel: ingress → `http://douyin-tool-web:8600` (nếu cloudflared cùng network) hoặc `http://127.0.0.1:8600`.

## Bài học kỹ thuật (đừng lặp lỗi cũ)
- Lấy danh sách Douyin bằng cách **bắt phản hồi `aweme/post`** trong Chrome thật, không gọi API trực tiếp (Douyin đổi chữ ký liên tục).
- Trên server: Playwright dùng **Google Chrome thật** (`channel="chrome"`, cài trong image; Chromium bundled bị Douyin trả danh sách rỗng, đã gặp), cửa sổ **hiện trên Xvfb** (`hidden=False`) để noVNC xem được. Chrome không được "ngủ" khi bị che.
- Thumbnail lấy `cover_original_scale`/`cover`, **không** lấy `origin_cover` (khung hình cắt từ video).
- Whisper: **tắt VAD**, đọc âm thanh bằng **ffmpeg** (không dùng `av`), không ép sai ngôn ngữ / không `initial_prompt`, lọc câu "bịa".
- Bộ file model faster-whisper trên Hugging Face **khác nhau**: `large-v3` có `preprocessor_config.json` + `vocabulary.json`, model nhỏ hơn chỉ có `vocabulary.txt` (xem `subtitles.model_files`). Thử trên máy có card NVIDIA (chỉ dùng `large-v3`) sẽ không lộ lỗi của `medium`.
- Font Windows có dấu `:` làm hỏng `drawtext` → chép font sang thư mục tạm tên đơn giản (đã xử lý trong core).
- Windows không cho đè file đang mở (video đang chiếu trong VLC → `WinError 5`): ghi video ra `.part.mp4` rồi thay file cũ bằng `openfiles.finish_file`, đừng `Path.replace` thẳng. Người dùng muốn: đóng trình xem video rồi ghi đè, **không** lưu khi file còn đang mở, không đẻ ra tên khác.

- Tốc độ tải Douyin **chênh cả trăm lần giữa các máy chủ / các lúc** (đo cùng một video: 16-80 KB/s lúc chậm, 6-10 MB/s lúc khác;
  tải nhiều luồng song song không nhanh hơn 1 luồng). Đừng đổ lỗi cho code hay ổ đĩa: xem máy chủ nào trong dòng nhật ký tiến độ,
  `download_file` tự thử các máy chủ khi dưới `FAST_BPS` và ở lại máy nhanh nhất.

## Từ khoá watermark (người dùng dùng để gọi lại)
- **wm-chay**: chữ mờ di chuyển khắp khung (kiểu nimokids).
- **wm-chim**: chữ đứng yên giữa phía dưới (91% chiều cao), mờ, chuyển màu xanh → vàng (`compile.make_text_mark`).

## Quy tắc khi sửa
- Web mặc định chặn (`web/src/auth.py`): thêm route mới thì chỉ quản trị vào được; muốn khách vào phải thêm vào `PUBLIC_GET/PUBLIC_POST`. Extension không dùng cookie mà dùng mã truy cập, chỉ vào được `EXT_ROUTES`; tool máy tính gửi video bằng mã tải lên, chỉ vào được `UP_ROUTES`.
- Web nằm sau Cloudflare (đệm file tĩnh 4 giờ): đổi `app.js`/`styles.css` thì **phải tăng `__version__`** (trang nạp `?v=<version>`).
- Sửa nghiệp vụ → sửa trực tiếp ở `douyin_core/` (một nơi). Tăng `__version__` theo SemVer, ghi `docs/CHANGELOG.md` (mục `[Web]` / `[Lõi]` / `[Máy tính]`).
- Giao diện/nhật ký/lỗi bằng tiếng Việt. Chạy thử trước khi gửi, nói rõ phần nào đã thử/chưa thử.
- Trước khi báo xong: chạy `py -3.13 -m unittest discover -s tests -t tests`; thêm tính năng ở lõi thì thêm bài thử trong `tests/`.

## Việc còn mở
- Bản máy tính (`desktop/douyin_tool.py`) đã có giao diện cho che vùng, phụ đề Việt, tự dò chữ Trung (khung thẻ chữ đã bỏ ở v4.0.0); **bản web chưa có**:
- Chưa phơi UI cho tính năng **che vùng (cover)** + **chèn phụ đề tiếng Việt (vsub)** mà `compile.run_compile` đã hỗ trợ (cfg["cover"], cfg["vsub"]).
- Chưa đo tốc độ ffmpeg/Whisper CPU trên ZBook thật; chưa test noVNC + đăng nhập Douyin end-to-end.
