# Hướng dẫn sử dụng Douyin Tool

Công cụ có **hai bản dùng chung một lõi**: bản máy tính (Windows) và bản web (chạy Docker trên server).
Quy trình chung: **Tải video Douyin → Ghép thành video dài có watermark → Tạo phụ đề SRT → Đăng YouTube.**

> Chỉ tải video từ kênh **đã được tác giả đồng ý**.

## 1. Cấu trúc thư mục

| Thư mục / file | Dùng để |
|---|---|
| `douyin_core/` | Lõi nghiệp vụ dùng chung, không có giao diện |
| `desktop/` | Bản máy tính (Tkinter, Windows) |
| `web/` | Bản web (FastAPI + Docker) |
| `docs/` | `ARCHITECTURE.md` (kiến trúc), `CHANGELOG.md` (lịch sử phiên bản), file này |
| `docker-compose.yml`, `.env.example` | Triển khai bản web |

## 2. Bản máy tính (Windows)

### Cài và mở lần đầu
1. Để nguyên thư mục `DouyinTool` ở chỗ cố định (ví dụ `E:\MY PRO\applications\Tools\DouyinTool`). Không chạy khi còn nằm trong file zip.
2. Bấm đúp `desktop\Mo Douyin Tool.bat`. Lần đầu nó sẽ:
   - tìm Python 3.10–3.13 (chưa có thì mở trang tải Python; nhớ tick *Add python.exe to PATH*),
   - cài thư viện cần thiết (1–2 phút),
   - tạo icon **Douyin Tool** ngoài Desktop, rồi mở tool.
3. Từ lần sau, bấm đúp icon ngoài Desktop. Nếu di chuyển thư mục, bấm lại file `.bat` để tạo lại icon.
4. Cần **ffmpeg** cho tab Ghép video và ảnh bìa: `winget install Gyan.FFmpeg`.
5. Windows hiện "Windows protected your PC": bấm *More info* → *Run anyway*.
6. Tool báo lỗi khi mở: xem file `desktop\douyin_tool_error.log`.

### Các tab
1. **Tải kênh Douyin:** dán link kênh → (tuỳ chọn) đặt **Điều kiện lấy** ở hàng trên nút (năm đăng, mức like; khi đó *Số video tối đa* đếm video khớp) → *1. Lấy danh sách video* → tích chọn video (có nút *Chỉ chọn video chưa tải*, *Đảo chọn dòng*; **lọc** theo *Năm đăng* và *Like* (*≥ 5k*, *≥ 10k*, *≥ 20k* hoặc tự nhập): tool tích các video khớp chưa tải, tích *Chỉ hiện video khớp* để ẩn số còn lại, *Bỏ lọc* để xem lại tất cả; bấm tên cột số liệu / *Ngày đăng* để sắp xếp; bấm vào tiêu đề để chép, chuột phải để chép link. Bảng có Like, Bình luận, Lưu, Chia sẻ, Dài, hashtag gốc và tiếng Việt (Douyin không trả số view); dưới bảng là dòng tổng hợp. *Dịch sang tiếng Việt* (Google), nếu bị chặn thì *Chép để tự dịch* rồi *Dán bản dịch*; *Sửa bản dịch...* để tự sửa; *Xuất báo cáo Excel* lưu file vào thư mục kênh rồi mở) → *2. Tải video đã chọn*. Nếu Douyin bắt đăng nhập hoặc captcha, xử lý trong cửa sổ Chrome hiện ra rồi bấm tiếp tục.
2. **Ghép video + watermark:** chọn thư mục video nguồn, đặt thời lượng, watermark chữ hoặc logo PNG (có nút *Tạo logo Nimo Kids*). Khung **Chữ trong video** gồm:
   - *Che phụ đề cũ* (làm mờ hoặc hộp đen), *Tự dò vị trí chữ Trung*, *Xem thử 1 khung hình*;
   - *Chèn phụ đề tiếng Việt* từ file SRT.
3. **Sub Douyin:** làm một video: tạo sub, chèn sub Việt, lồng thuyết minh (xem mục dưới).
4. **Làm hàng loạt** và 5. **Lên server:** xem các mục dưới.
6. **YouTube / TikTok:** xem mục *Tải video YouTube / TikTok* dưới đây.

Bản máy tính đánh số: 1, 1b (tải video từ link), 2, 3, 4, 5, 6.

### Tải video YouTube / TikTok (máy tính, tab 6)
Dán link **từng video** (mỗi dòng một link): `youtube.com/watch?v=...`, `youtu.be/...`, `youtube.com/shorts/...`, `tiktok.com/@kênh/video/...`, link chia sẻ `vm.tiktok.com/...`. Link kênh, danh sách phát, trang khác bị bỏ qua (nhật ký báo từng link). Chọn thư mục lưu và **Chất lượng** (*Tốt nhất*, tối đa 1080p / 720p / 480p), bấm **Tải video**.
- File `<ngày đăng>_<ID video>_<tiêu đề rút gọn>.mp4` (hashtag bị bỏ khỏi tên), ảnh bìa ở `thumbnails/<cùng tên>.png` và **đã gắn vào file MP4**, tiêu đề đầy đủ + mô tả + link gốc ở `<cùng tên>.txt`. Tích *Lưu vào thư mục con của từng kênh* thì mỗi kênh một thư mục theo tên kênh.
- Video đã có (cùng ID, ở thư mục lưu hoặc thư mục con ngay dưới) thì bỏ qua. Một video lỗi (riêng tư, đã xóa, bị chặn...) không làm dừng các video còn lại; nhật ký ghi lý do và cách xử lý.
- Tích *Tải xong tự gửi lên server* thì video vừa tải được gửi lên server như tab 1 / 1b.
- Dùng thư viện **yt-dlp**, tool tự cài ở lần tải đầu tiên (cần mạng, vài chục giây). YouTube / TikTok hay đổi cách phát video nên bản cũ sẽ báo lỗi: bấm **Cập nhật yt-dlp** rồi tải lại. Chỉ tải video của bạn hoặc đã được tác giả đồng ý.
- Video để tạo sub / xuất ở tab 3 cũng dùng được: chọn file đã tải làm video.
- Bản web chưa có tab này (lõi `douyin_core/ytdl.py` dùng chung, sẽ thêm khi cần).

### Ảnh bìa của video (máy tính và web)
Tải ở đâu cũng luôn kèm đúng ảnh bìa trên Douyin: gắn vào trong file MP4 (Explorer hiện đúng bìa) và lưu thêm file PNG. Video gắn sub / thuyết minh giữ nguyên bìa. Ghép **nhiều** video thành một thì không gắn bìa.
- Video tải từ bản cũ chưa có bìa: dán lại link ở tab 1b (hoặc tích lại ở tab 1), thư mục lưu như cũ, rồi tải; video không tải lại, chỉ thêm bìa.
- Explorer còn nhớ ảnh cũ: đổi tên thư mục rồi đổi lại, hoặc đợi một lúc.

### Gửi video lên server (máy tính tab 5)
Có hai cách gửi, chọn ở dòng **Cách gửi**.

**SSH, cổng 22 (mặc định, dùng khi có IP server).** Tool ghi thẳng vào ổ video trên server; không cần cập nhật bản web, không cần mở thêm cổng. Cài một lần:
1. Gõ **Địa chỉ server** (IP trong Tailscale / mạng nhà), **Tài khoản SSH** (tên đăng nhập trên server), **Ổ video trên server** (mặc định `/media/mos/PhotoStorage`).
2. Bấm **Cài khóa SSH (lần đầu)**. Cửa sổ đen hiện ra: gõ `yes` nếu được hỏi, rồi gõ **mật khẩu server** (chữ không hiện ra). Tool không đọc, không lưu mật khẩu.
3. Bấm **Kiểm tra kết nối**.

Khóa nằm ở `%USERPROFILE%\.ssh\douyin_tool_ed25519`, không đặt mật khẩu cho khóa: ai lấy được file này thì đăng nhập được server. Muốn thu hồi: xóa dòng có chữ `douyin-tool` trong `~/.ssh/authorized_keys` trên server.

Nếu tool báo **chưa có quyền ghi**, chạy trên server đúng lệnh mà tool hiện ra (dùng `setfacl`, cho cả tài khoản của bạn và trang web).

**Qua trang web (mã tải lên).** Cần bản web 6.6.0 trở lên:
1. Trên web, đăng nhập quản trị → tab **1b** → mở **Gửi video từ tool máy tính lên máy chủ này** → **Chép mã**.
2. Trên tool: chọn *Qua trang web*, gõ **Địa chỉ server**, dán **Mã tải lên** (không phải mật khẩu web), bấm **Kiểm tra kết nối**.

Địa chỉ server là địa chỉ trang web, hoặc IP server (chỉ gõ IP thì tool hiểu là `http://<IP>:8600`). Gửi thẳng bằng IP Tailscale thì mở cổng một lần trên server:
```bash
sudo tailscale serve --bg --tcp=8600 tcp://127.0.0.1:8600   # chỉ máy trong tailnet của bạn vào được
tailscale serve status                                      # xem lại
sudo tailscale serve --tcp=8600 off                         # tắt
```
Mã tải lên lưu trong cài đặt trên máy này. Lộ mã thì bấm **Tạo mã mới** trên web, mã cũ hết dùng.

**Dùng (cả hai cách):**
- Tích **Tải xong tự gửi lên server** (có ở tab 1, 1b và 5): tải xong là gửi luôn.
- Hoặc ở tab 5: **Thêm video...** / **Thêm cả thư mục...** / kéo thả vào → **Gửi lên server**.
- **Thư mục trên server** mặc định `video_le` (trên server ZBook là `/media/mos/PhotoStorage/video_le`). Video nằm trong thư mục kênh thì server cũng xếp theo kênh; thumbnail ở `thumbnails/`.
- Đứt mạng: bấm gửi lại, tool gửi tiếp từ chỗ dở. File server đã có đúng cỡ thì bỏ qua (cùng tên, cùng cỡ được coi là đã có).

### Báo cáo Google Sheet khi tải xong (tab 1b: tải từng link)
Mỗi lần bấm **Tải video** ở tab 1b, tool tự ghi mỗi video vừa tải một dòng vào trang `douyin` của Google Sheet (tiêu đề, kênh, link, nơi lưu, ngày đăng, trạng thái,
view, tải bằng tool hay web). Cài một lần:
1. Trang `douyin` có dòng 1: `STT | Tải lúc | Nơi lưu | Tiêu đề | Tên Kênh | Username | Link kênh | ID video | Link video | Ngày đăng | Trạng thái download | Tổng view | Tải bằng web or tool` (thứ tự tuỳ ý).
2. Trong Sheet: Tiện ích mở rộng -> Apps Script -> dán toàn bộ file `douyin_core/apps_script_bao_cao_tai.gs`, đổi dòng `SECRET`
   thành một chuỗi dài tự đặt -> Lưu -> Triển khai -> Tùy chọn triển khai mới -> loại **Ứng dụng web**, Thực thi với tư cách **Tôi**,
   Ai có quyền truy cập **Bất kỳ ai** -> Triển khai -> cho phép quyền -> chép **URL ứng dụng web** (kết thúc bằng `/exec`).
3. Bản máy tính: bấm **Báo cáo Google Sheet...** ở tab 1b, dán URL + mã SECRET, bấm **Thử kết nối** rồi **Lưu**.
   Bản web: `.env` có `DOWNLOAD_SHEET_URL=<URL>` và `DOWNLOAD_SHEET_SECRET=<SECRET>`, rồi `docker compose up -d`.
Tải cả kênh (tab 1) và tải video đã chọn từ danh sách kênh thì **không** báo cáo. Tải lại video bị lỗi thì dòng cũ được cập nhật (không ghi trùng theo *ID video*). Tool chỉ báo cáo khi đã cài; báo cáo lỗi
(mất mạng, sai mã) chỉ ghi nhật ký, video vẫn tải xong. Mã bí mật máy tính lưu trong cài đặt của tool, không ghi ra nhật ký.

### Tải không có âm thanh (tab 1 và 1b)
Tích ô **Tải không có âm thanh** thì mỗi video tải mới được bỏ tiếng ngay sau khi tải: file chỉ còn hình, chất lượng hình
giữ nguyên. Hợp khi bạn tự thêm giọng đọc hoặc nhạc. Video đã tải từ trước thì không bị đổi. Tab 3 làm sub từ lời nói nên
cần video còn tiếng: ô này mặc định tắt. Không bỏ được tiếng (file hỏng) thì tool giữ bản có tiếng và báo trong nhật ký.
**Tab 1b có thể thay bằng nhạc:** khi tích ô này, ô **Nhạc thay tiếng gốc** chọn được một bài trong thư mục `nhac/` (cạnh tool;
bấm **Mở thư mục nhạc** để chép thêm bài .mp3 .m4a .wav...) hoặc **Chọn file...** ở bất kỳ đâu. Nhạc lặp / cắt cho đúng
độ dài video, mờ dần 2 giây cuối; **Âm lượng** chỉnh 0-200%. Chọn "(không nhạc)" là video im lặng. Chỉ dùng nhạc bạn có quyền dùng:
nhạc có bản quyền thì TikTok / YouTube có thể tắt tiếng hoặc gỡ video.

**Tab 4 (làm hàng loạt) cũng thay được nhạc, là bước 3 riêng, không dính tới sub:** tích **Tắt âm thanh gốc, thay bằng nhạc**,
chọn bài (dùng chung danh sách với tab 1b) thì nút **3. Thay nhạc, xuất video** mới bấm được. Mỗi video bỏ hẳn tiếng gốc, nhạc khớp
đúng độ dài từng video (hết video là hết nhạc, dài thì cắt, ngắn thì lặp). Video gốc giữ nguyên; bản mới nằm trong thư mục
**video_nhac** cạnh video gốc. Làm lại video đã thay thì tích **Xuất lại cả video đã có**.
Bản web có cùng ô ở hai tab tải kênh và tải từ link.

### Tab 1b (máy tính): mỗi video một thư mục
Mỗi video tải ở tab 1b là **một thư mục riêng** nằm ngay trong thư mục lưu (không xếp vào thư mục kênh), tên
`<ngày>_<giờ phút tải>_<tên kênh>_<tên truyện>_<6 số cuối ID>`, ví dụ `20261212_1842_古卷残灯_水莽鬼_355750`.
Xếp theo tên trong Explorer là xếp theo giờ tải (mới nhất ở cuối); gõ tên kênh vào ô tìm kiếm để lọc theo kênh.
- Ảnh bìa của video được lấy làm **ảnh của thư mục** trong Explorer (thư mục kênh: ảnh video đăng mới nhất); Explorer đang mở thì bấm F5.
- Tên file bên trong: `<ngày đăng>_<ID>_<loại>_<tên truyện>`, loại là `videoGoc`, `thumbnail`, `tieuDe`, `sub`, `subViet`, `the_goc`, `the_vi`, `vi`, `thuyetminh`, `vi_thuyetminh` (xem bảng ở tab 3).
- Nút **Sắp xếp lại thư mục**: đổi các thư mục video có sẵn sang tên file mới và đặt ảnh bìa thư mục (hỏi lại trước khi làm).
- Trong thư mục: video gốc, ảnh bìa, tiêu đề và **`thong_tin.txt`**: kênh, link kênh, ID và
  link video, ngày đăng, giờ tải, rồi **nhật ký** mọi việc đã làm (tạo sub Trung, dịch, xuất video nào kiểu gì, dùng
  trong video ghép nào). Tool tự ghi; bạn ghi chú thêm ở cuối cũng được.
- Tab 3 làm sub, dịch, xuất video **ngay trong thư mục đó**, không tạo thêm thư mục con.
- Video đã tải rồi (ở đâu trong thư mục lưu cũng vậy) thì không tải lại; nhật ký báo nó đang ở thư mục nào.
- Máy chủ Douyin trả chậm thì tool tự đổi sang máy chủ khác của cùng video và tải tiếp từ chỗ dở.
- Bấm Dừng hay mất mạng giữa chừng: phần đã tải được giữ lại; bấm *Tải video* lại thì tải tiếp vào đúng thư mục cũ, không tải lại từ đầu. Không tải được chút nào thì thư mục vừa tạo được xoá.
- Tab 1 (tải cả kênh) vẫn như cũ: mọi video của kênh vào chung thư mục kênh. Bản web chưa đổi.

### Thư mục theo kênh (tab 1, máy tính và web; tab 1b bản web)
Ô **Lưu vào thư mục con của từng kênh** (web: *Thư mục con theo kênh*) bật sẵn. Video vào thư mục `<tên kênh>_<ID kênh>_<username>` nằm trong thư mục lưu bạn chọn, ví dụ `小小梦工厂 看动画学英语_2376519771776668_88951274316`. *ID kênh* là mã số tài khoản, *username* là ID Douyin (抖音号).
- Đã tải video nào rồi (ở thư mục lưu hoặc thư mục kênh bên trong) thì tool bỏ qua, không tải lại, không dời chỗ.
- Thư mục lưu nên là thư mục chung (ví dụ `...\Download douyin`), đừng là thư mục riêng của một kênh, kẻo bị lồng hai lớp.
- Không lấy được ID kênh (Douyin không trả đủ dữ liệu) thì video lưu thẳng vào thư mục lưu, nhật ký có báo.
- Tab 2 (ghép video) lấy video trong thư mục đã chọn, kể cả video gốc trong các thư mục riêng của từng video ngay bên trong (không lấy video đã xuất `_vi`, `_thuyetminh`). Ghép xong, cạnh video ghép có file `<tên>.nguon.txt` liệt kê các video gốc đã dùng; phiếu `thong_tin.txt` của video gốc nào nằm trong thư mục riêng cũng ghi lại.

### Tên file video
Video tải về có tên `<ngày đăng>_<ID video>_<tên truyện>.mp4`, ví dụ `20260807_7671151749335355750_水莽鬼.mp4`. *Tên truyện* là chữ trong 《 》 của tiêu đề (không có thì lấy cụm chữ đầu, tối đa 20 ký tự).
- Tiêu đề đầy đủ, hashtag và link gốc nằm trong file `.txt` cùng tên cạnh video.
- Đừng xóa **ID** (dãy 19 số) khỏi tên: tool dựa vào đó để biết video đã tải.
- Video tải từ trước còn tên dài: ở tab 3 bấm **Rút gọn tên video, sub và ảnh**. Tool cũng tự rút khi bạn tạo sub, dịch, soát, dò thẻ chữ hoặc xuất video đó (tab 3 và 4). Cả bộ file đổi tên cùng lúc: video, sub (và bản `.bak`), ảnh thẻ mở đầu, ảnh đã dịch, thumbnail, video đã xuất. File bạn tự đặt tên (không bắt đầu bằng tên video) giữ nguyên.
- Có file đang mở (VLC, trình xem ảnh, phần mềm dựng) thì tool không đổi file nào; đóng lại rồi bấm lại.
- Video đã gửi lên server dưới tên cũ, nếu gửi lại sẽ thành bản thứ hai dưới tên mới.

### Xem kênh của một video (tab "1b", máy tính và web)
Dán link video rồi bấm **Xem tên kênh** (không tải gì) hoặc **Tải video**. Khung *Kênh đăng video* hiện tên kênh, ID kênh, username và link trang kênh.
- **Tải cả kênh này:** điền link kênh sang tab 1; bấm *1. Lấy danh sách video* để tiếp tục. Chỉ tải kênh đã được tác giả đồng ý.
- **Chép link kênh** / **Mở trang kênh** (web: bấm vào link).
- Khi Douyin không trả đủ dữ liệu (tool phải lấy video từ trình phát) thì không có tên kênh.

### Tab "3. Sub Douyin" (làm một video)
1. **Chọn video...** (hoặc **kéo thả** video, file `.srt`, hay cả hai vào cửa sổ).

**Mỗi video một thư mục (bản máy tính).** Khi bạn tạo sub, chọn file `.vi.srt`, dò thẻ chữ hoặc xuất, tool tạo thư mục `<ngày đăng>_<tên truyện>_<6 số cuối ID>` (ví dụ `20260728_种梨_112155`) ngay trong thư mục đang chứa video và **chuyển video vào đó**. Mọi file nằm chung, không có thư mục con:

Tên file (từ 9.0.0): `<ngày đăng>_<ID>_<loại>_<tên truyện>`, ví dụ với `20261206_7716133654132575542` và tên `一副29块9的情侣手铐`:

| File | Nội dung |
|---|---|
| `…_videoGoc_<tên>.mp4` | video gốc |
| `…_sub_<tên>.srt` / `…_subViet_<tên>.srt` | phụ đề tiếng Trung / tiếng Việt (bản cũ khi ghi đè: thêm `.bak`) |
| `…_the_goc_<tên>.png` / `…_the_vi_<tên>.*` | ảnh thẻ mở đầu / ảnh đã dịch bạn chọn |
| `…_thumbnail_<tên>.png` | ảnh bìa của video (cũng là ảnh của thư mục) |
| `…_tieuDe_<tên>.txt` | tiêu đề đầy đủ, hashtag, link gốc |
| `…_vi_<tên>.mp4`, `…_thuyetminh_<tên>.mp4`, `…_vi_thuyetminh_<tên>.mp4` | video xuất |
| `thong_tin.txt` | phiếu: kênh, link, giờ tải, nhật ký đã làm gì |

Video gom từ trước (tên kiểu cũ `<tên>.srt`, `<tên>.vi.srt`, `<tên>_thumbnail.png`...) được tự đổi sang tên mới khi bạn mở nó ở tab 3; cả bộ đổi một lần, có file đang mở thì không đổi gì.

- File cũ của video đó trong `subtitles/`, `the_chu/`, `sub_viet/` (và thumbnail) được chuyển vào luôn; file tên khác thì giữ nguyên.
- Tên thư mục bạn đổi tuỳ ý, tool vẫn nhận ra nhờ các file bên trong (khi đã có phụ đề hoặc ảnh thẻ).
- Video gom từ trước mà chưa có thumbnail: dán lại link ở tab 1b (thư mục lưu như cũ) rồi bấm *Tải video*; video không tải lại, chỉ thêm thumbnail.
- Tab 1 / 1b vẫn coi video đã chuyển là "đã tải". Tab 2 (ghép video) lấy cả video gốc trong các thư mục này.
- Mỗi việc làm xong (tạo sub, dịch, xuất) được ghi thêm một dòng vào `thong_tin.txt` của thư mục.
- Đang mở video trong VLC hay phần mềm khác thì tool báo lỗi và không chuyển gì; đóng lại rồi bấm làm lại.
2. **Bước 1:** *Tạo sub tiếng Trung*, hoặc *Tạo sub khớp sub gốc (Whisper + OCR)* nếu video có sub in sẵn.
3. Bấm **Dịch sang tiếng Việt (Google)** (miễn phí, lời thoại được gửi lên Google; Google có lúc chặn vì gửi nhiều, lỗi 429, chờ vài giờ rồi thử lại). Bản dịch máy nên soát lại. Hoặc dịch file `.srt` tiếng Trung ở ngoài (Subtitle Edit, nhờ người dịch...), rồi bấm **Chọn file .vi.srt...** ở Bước 1, cạnh *Mở thư mục video* (tool chép file vào thư mục của video). Chọn lại file khác bất cứ lúc nào; bấm **✕** cạnh tên file để xóa (bản `.bak` vẫn giữ). Nếu sub Trung và sub Việt lệch số câu, tool hiện cảnh báo đỏ kèm mốc giây. Watermark mặc định tắt; đóng tool thì chỉ nhớ đường dẫn video.
4. **Bước 2 (tùy chỉnh, để mặc định cũng chạy được):** ba thẻ nhỏ:
   - *Kiểu sub*: *Chữ trắng, nền đen* (mặc định) hoặc *Chữ vàng viền đen, làm mờ chữ Trung* (chữ vàng chanh viền đen mỏng, không nền; dải dưới chữ tô lại theo màu cảnh rồi làm mờ, chữ Trung mất hẳn; font Oswald đậm nếu máy có; bản web: chép `Oswald-Bold.ttf` vào thư mục `fonts` trong dữ liệu của tool).
   - *Phụ đề Việt*: cỡ chữ (ô *Tự chọn vừa chữ Trung* bật sẵn: tool tự chọn cỡ chữ để chữ Việt và nền đen vừa khít dòng chữ Trung; bỏ tích để tự đặt số), *Font chữ sub*, *Nền đen sau chữ*, *Làm mờ chữ Trung*, *Xem thử 1 khung hình*; vị trí chữ Trung luôn tự dò khi xem thử / xuất, hai ô số hiện chỗ tool dò được (dò sai thì sửa số, tool dùng số của bạn cho video đang chọn; bấm *Tự dò vị trí chữ Trung* để tự dò lại; tab 4 luôn tự dò). *Nền đen sau chữ (%)* là độ đậm của hộp đen bo góc sau câu tiếng Việt; mặc định 100 (đen đặc, che hẳn chữ Trung). Muốn nền trong mờ như 75 thì tích thêm *Làm mờ chữ Trung* (mặc định tắt), nếu không chữ Trung sẽ hiện xuyên qua nền.
   - *Thẻ chữ mở đầu*: thay đoạn giới thiệu nền đen chữ Trung bằng ảnh (xem mục riêng ở dưới).
   - *Thuyết minh*: chọn giọng, *Nghe thử giọng*, mức giữ tiếng gốc.
5. **Bước 3:** bấm một trong ba nút xuất.

**Câu sub không phải chữ** (chỉ ♪, ký hiệu, bỏ trống): tool bỏ qua câu đó (không chèn sub, không che chữ Trung, không đọc) và báo lỗi liệt kê số câu, mốc giờ khi bạn chọn file và sau khi xuất; Bước 1 cũng có dòng cảnh báo. Muốn có phụ đề thì ghi chữ vào các câu đó rồi xuất lại.

| Nút | File trong thư mục của video | Nội dung |
|---|---|---|
| **Xuất sub + thuyết minh** | `<tên>_vi_thuyetminh.mp4` | che chữ Trung, chèn sub Việt và đọc thuyết minh |
| **Chỉ sub** | `<tên>_vi.mp4` | che chữ Trung, chèn sub Việt, giữ tiếng gốc |
| **Chỉ thuyết minh** | `<tên>_thuyetminh.mp4` | giữ nguyên hình, chỉ thêm giọng đọc (nhanh nhất) |

Tên video đã xuất hiện ngay dưới hàng nút; bấm vào tên để mở thư mục.

Xuất lại khi video cũ đang mở trong VLC (hoặc trình xem video khác): tool hỏi *Ghi đè?*, đóng trình xem đó rồi ghi đè đúng tên cũ. Chương trình khác (ví dụ phần mềm dựng video) đang mở file thì bạn tự đóng; tool không ghi đè khi file còn đang mở.

### Soát sub (máy tính)
Ở Bước 1 bấm **Soát sub...** (hoặc nhấp đôi một dòng ở tab 4). Bảng hiện từng câu tiếng Trung và tiếng Việt; câu có vấn đề tô đỏ: *Chưa có bản dịch*, *Bỏ trống*, *Không phải chữ*, *Còn chữ Trung*, *Giọng đọc không kịp* (giọng thuyết minh phải đọc nhanh quá 1,35 lần), *Chữ hiện nhanh* (màu cam: trên 25 ký tự/giây), *Nghi đọc sai chữ* (màu tím: tool đọc chữ Trung trên hình chưa chắc, dòng giải thích nói rõ chữ nào; xem khung hình, sai thì sửa câu tiếng Việt, đúng thì bấm **Bỏ đánh dấu**, rồi lưu). Hai mục *Giọng đọc không kịp*, *Chữ hiện nhanh* chỉ tính trên câu tiếng Việt, câu tiếng Trung để đối chiếu; chép nó bằng nút *Chép*, Ctrl+C hoặc chuột phải trên bảng. Tích *Chỉ hiện câu có vấn đề* để sửa nhanh. Sửa ở ô bên dưới (Ctrl+Enter sang câu sau), Chọn câu nào thì khung hình câu đó hiện ngay bên phải (bấm vào ảnh hoặc nhấp đôi một dòng để phóng to). **Chuột phải vào ảnh**: *Lưu ảnh vào thư mục video* (`<tên video>_anh_<phút>m<giây>s.png`, đúng độ phân giải video, không ghi đè ảnh đã có) hoặc *Sao chép ảnh* để dán bằng Ctrl+V. Xong thì **Lưu file** (Ctrl+S). Bản cũ giữ `.bak`. Tool đọc sai chữ Trung thì sửa ngay ở ô **Tiếng Trung** (mở được cả khi chưa dịch, để sửa xong mới đem dịch); dòng nào gộp nhiều câu Trung thì chỉ xem, không sửa.

### Làm hàng loạt (máy tính, tab 4)
1. **Thêm video...** hoặc **Thêm cả thư mục...** (lấy cả thư mục kênh bên trong, bỏ video đã xuất). Đang ở tab 4 thì kéo thả video vào được.
2. **Chuẩn bị tất cả:** mỗi video được gom vào thư mục riêng, tạo sub tiếng Trung, cắt ảnh thẻ mở đầu, dịch bằng Google (bỏ tích nếu tự dịch).
3. Soát sub từng video; muốn thay thẻ mở đầu thì đặt ảnh đã dịch tên `<tên video>_the_vi.png` vào thư mục video (hoặc mở ở tab 3 rồi bấm *Chọn ảnh...*).
4. **Xuất tất cả:** font, cỡ chữ, giọng đọc lấy theo tab 3. Video chưa có sub Việt hoặc đã xuất rồi thì bỏ qua (tích *Xuất lại* để làm lại). Có thể để chạy qua đêm; máy đừng để ngủ.

Một video lỗi thì tool ghi ở cột *Kết quả* và làm tiếp video sau.

### Thay thẻ chữ Trung mở đầu bằng ảnh (máy tính tab 3, web tab 5)
Dùng cho đoạn giới thiệu nền đen chữ Trung (tên truyện, tác giả...). Bạn làm sẵn một ảnh tiếng Việt, nên cùng tỉ lệ với video (thường là 16:9; khác tỉ lệ thì tool chèn viền đen).

Cách nhanh nhất để có ảnh thay thế (bản máy tính): dò ra thẻ chữ thì tool **cắt sẵn ảnh thẻ gốc** `<tên>_the_goc.png` vào thư mục của video (giữ nguyên độ phân giải). Bấm vào đường dẫn *Ảnh thẻ gốc đã lưu* (ở Bước 1) để mở thư mục. Mở ảnh, dịch chữ Trung trên ảnh sang tiếng Việt (Photoshop, Canva, Paint...), lưu đè hoặc lưu thành file mới (tool không ghi đè ảnh đã có), rồi chọn làm *Ảnh thay thế* — kích thước đã khớp sẵn với video.

1. Chọn ảnh. Máy tính: khung *Thẻ chữ Trung mở đầu: thay bằng ảnh* ở Bước 2. Web: ô *Ảnh thay thẻ chữ Trung mở đầu* ở tab 6.
2. Thẻ chữ mỗi video nằm ở một chỗ khác nhau. Để trống hai ô giây thì tool **tự dò khi xuất**. Muốn xem trước thì bấm **Tự dò giây xuất hiện** (web: *Tự dò giây xuất hiện thẻ chữ*): tool điền hai ô và hiện khung hình vừa tìm được. Sai thì sửa số.
3. Xuất video như thường.

Trên bản máy tính, hai ô giây này còn được **điền sẵn ngay khi bạn tạo sub ở Bước 1** (tool dò luôn thẻ chữ mở đầu cho tiện); chỉ cần chọn ảnh là xong. Nếu chưa chọn ảnh mà bấm xuất ở Bước 3, tool **hỏi có thay không**: *Yes* chọn ảnh rồi xuất, *No* xuất và giữ nguyên thẻ chữ Trung, *Cancel* chưa xuất. Video chưa dò lần nào thì tool dò ngay lúc xuất.

- Chỉ tự dò được thẻ **nền gần đen, chữ sáng, trong 90 giây đầu**. Thẻ kiểu khác: mở video xem giây bắt đầu, giây kết thúc rồi điền tay. Không dò được thì tool báo lỗi, không tự bỏ qua ảnh.
- Trong đoạn đó ảnh phủ kín khung hình (che cả phụ đề), watermark nếu bật vẫn nằm trên. Mọi thứ có trên ảnh đều vào video.
- **Dấu ✦ của Gemini** ở góc dưới bên phải được tự xóa khi chèn (máy tính luôn làm; web có ô *Xóa dấu ✦*, bật sẵn). File ảnh gốc giữ nguyên; chỉ xóa đúng hình ✦ ở góc đó, dấu hay logo khác thì tự sửa ảnh. Dấu ẩn đánh dấu ảnh AI của Google (SynthID) không bị ảnh hưởng.
- Đổi sang video khác thì ảnh và hai ô giây tự xóa. Bản máy tính: ảnh bạn chọn được chép vào thư mục video thành `<tên>_the_vi.*`, lần sau mở video đó tool chọn sẵn.

### Thông báo khi Em bé có video mới
Trên thiết bị cần nhận, mở trang (không cần đăng nhập) → bấm nút chuông **🔕** → **Cho phép**. Sẽ có một thông báo thử ngay. iPhone phải thêm trang vào màn hình chính (iOS 16.4+) rồi mở từ biểu tượng.

### Tiêu đề tiếng Việt
Video tải ở tab "1b" được dịch tiêu đề tự động. Muốn dùng Claude thay vì Google miễn phí: thêm `ANTHROPIC_API_KEY=...` vào `.env` rồi `docker compose up -d`.

### Bản web: tab "5. Sub Việt + thuyết minh"
Chọn video trên server hoặc tải từ máy lên → (nếu chưa có phụ đề) bấm **Tạo sub khớp sub gốc (Whisper + OCR)**, tải file `.srt` tiếng Trung về, dịch sang tiếng Việt → chọn file **.vi.srt** → (chèn sub) *Tự dò vị trí chữ Trung* → *Xem thử* → (thuyết minh) chọn giọng → **Xử lý** → bấm **Tải về máy**. Chọn cả hai ô ra một file `_vi_thuyetminh.mp4`; chỉ chọn một ô thì ra riêng `_vi.mp4` hoặc `_thuyetminh.mp4`. Video xuất nằm trong `media/upload/sub_viet/`.
Để lồng thuyết minh, server cần giọng đọc: chép cặp file `<tên>.onnx` và `<tên>.onnx.json` vào `<DATA_PATH>/models/tts/`. Server chạy CPU nên chèn sub video dài sẽ lâu.

### Bản web: dùng font Tahoma cho phụ đề

Server Linux không có sẵn Tahoma (font của Microsoft, không kèm trong tool). Chép một lần từ máy Windows:

1. Lấy file `tahoma.ttf` (và `tahomabd.ttf` nếu muốn có thêm bản đậm để chọn) trong `C:\Windows\Fonts`, chuyển sang ZBook (USB, hoặc chép qua mạng).
2. Trên ZBook, trong thư mục dự án, chép vào `fonts/` của thư mục dữ liệu (thay `/duong/dan/` bằng nơi bạn để file):

```text
DATA=$(grep ^DATA_PATH= .env | cut -d= -f2)
sudo cp /duong/dan/tahoma*.ttf "$DATA/fonts/"
sudo chmod 644 "$DATA"/fonts/*.ttf
```

3. Mở lại tab 5: ô *Font chữ sub* chọn sẵn **Tahoma** (nét thanh). Không cần khởi động lại.

## Bản web: Extension xem sub Việt (đã bỏ tab)
Tab *Extension xem sub Việt* đã bỏ khỏi trang web ở 8.0.0. Máy chủ vẫn giữ phần phục vụ extension (`/api/ext/...`), nên extension đã cài và mã truy cập đang dùng vẫn chạy; muốn tải lại extension hoặc đổi mã thì cần bật lại tab.

## Bản web: tab "6. Đăng TikTok" (đăng theo lịch trên Google Sheet)
Server tự đăng video lên trang TikTok của bạn đúng giờ ghi trong file Excel, bằng Google Chrome trên màn hình ảo (như khi đăng nhập Douyin); đóng trang web vẫn đăng. Chỉ đăng video của bạn hoặc đã được tác giả đồng ý.
1. **Đăng nhập một lần:** bấm *Đăng nhập TikTok*, rồi *Mở màn hình Chrome*, đăng nhập TikTok trong đó (nhanh nhất: *Use QR code* rồi quét bằng app TikTok). Thấy trang tải video lên là xong; hồ sơ Chrome TikTok nằm ở `/data/tiktok_profile` (riêng với hồ sơ Douyin).
   Kiểm tra: bấm **Kiểm tra đăng nhập TikTok** (khoảng 30 giây, không đăng gì); dòng trạng thái hiện *TikTok: ĐÃ đăng nhập* là được. Muốn nhìn tận mắt thì bấm *Mở màn hình Chrome* trong lúc kiểm tra (Chrome mở thêm 15 giây). Màn hình đen lúc khác là bình thường (không có việc nào mở Chrome).
2. **Lịch nằm trên Google Sheet** (nối Sheet ở mục *Ghi kết quả vào Google Sheet* bên dưới; tab không còn tải file lên). Mỗi dòng một video:
   - *Thời gian đăng*: giờ Việt Nam, viết `2026-12-07 20:00` hoặc `07/12/2026 20:00` (ô ngày giờ của Excel cũng được). Server ở múi giờ khác thì đặt biến `TIKTOK_TZ_OFFSET` (mặc định 7).
   - *Tiêu đề*, *Hashtag* (cách nhau bằng dấu cách / dấu phẩy, thiếu `#` thì tool thêm): ghép thành chú thích, tối đa 2200 ký tự.
   - *Thư mục video*: đường dẫn trong media như ở tab *Video Douyin* (ví dụ `video_le/Ten_kenh/<thư mục của video>`). Là thư mục thì tool lấy bản đã xuất `_vi_thuyetminh`, rồi `_vi`, rồi `_thuyetminh`, không có thì video duy nhất trong đó; hoặc ghi thẳng file `.mp4`.
   - *Ai được xem*: *Công khai* / *Bạn bè* / *Chỉ mình tôi*, trống = theo mặc định TikTok.
3. **Lấy lịch:** server tự lấy lịch từ Sheet 5 phút một lần (nút *Lấy lịch từ Google Sheet* để lấy ngay) và báo lỗi theo từng dòng (không thấy video, thư mục có nhiều video, giờ đã qua, không đọc được giờ, trùng video, chú thích quá dài, video đã đăng trước đây). Sửa trên Sheet. Bảng trạng thái chia trang, 10 dòng một trang, mở sẵn trang có video sắp đăng.
4. **Bắt đầu chạy lịch:** tới giờ server tự đăng; đang có việc nặng khác (tải, ghép, phụ đề) thì đăng ngay khi việc đó xong. Quá 60 phút sau giờ đăng mà chưa đăng được (server tắt, bận lâu) thì dòng thành *Lỡ giờ*, không tự đăng; bấm *Đăng ngay* nếu vẫn muốn. Chưa đăng nhập TikTok thì lịch tự tạm dừng và báo trên trang.
5. Cột *Trạng thái*, *Ghi chú* trên Google Sheet được tool tự điền. Video đã đăng được nhớ (theo file và dung lượng) nên tải lại file cũ cũng không đăng lại.
- Lỗi khi đăng: tool chụp màn hình + lưu trang vào `/data/app/tiktok/loi/`. Phần thao tác TikTok Studio dùng chung với tool máy tính **Auto Tiktok** (`douyin_core/tiktokpost.py`): TikTok đổi giao diện thì sửa một chỗ.
- **Nhạc nền** (cột *Nhạc nền* trên Sheet): chép nhạc vào `/media/mos/PhotoStorage/nhac_nen/` (.mp3 .m4a .wav...), rồi ghi `ngẫu nhiên` (mỗi video một bài trong thư mục, cố định theo video) hoặc tên bài cụ thể. Để trống là không ghép. Nhạc lặp cho đủ dài, nhỏ hơn tiếng gốc (mặc định 30%, đổi bằng `TIKTOK_MUSIC_VOLUME` trong `.env`), mờ dần cuối video. **Chỉ dùng nhạc bạn có quyền dùng** (miễn phí bản quyền, tự làm, đã mua); nhạc có bản quyền TikTok sẽ tắt tiếng hoặc gỡ video.
- **Nhạc TikTok** (cột *Nhạc TikTok* trên Sheet) — nên dùng cách này cho nhạc Việt có bản quyền: trên app TikTok, vào trang bài hát bấm **Thêm vào Yêu thích**. Trên Sheet ghi tên bài (không cần dấu, viết tắt được, ví dụ `3107-2`, `hen em o lan yeu thu 2`), nhiều bài cách nhau bằng `|` thì bốc một bài, hoặc `ngẫu nhiên` để bốc một bài bất kỳ trong Yêu thích. Lúc đăng tool tự gắn bài trong TikTok Studio, nhạc nhỏ hơn tiếng gốc (mặc định −10 dB, đổi bằng `TIKTOK_SOUND_DB` trong `.env`). Bài trong Yêu thích thường dài 1 phút: video dài hơn có thể hết nhạc ở phút thứ 1 (chưa thử). Không tìm thấy bài thì vẫn đăng tiếng gốc và ghi vào cột Ghi chú. Danh sách Yêu thích đi theo **tài khoản TikTok đang đăng**.
- Hashtag: tool đăng đúng hashtag ghi trên Sheet (không tự đổi sang gợi ý của TikTok).
- **Ảnh bìa:** tool tự lấy `thumbnails/<tên video>.png` (bản đã xuất `_vi_thuyetminh` thì lấy bìa của bản gốc) và tải lên ở mục sửa ảnh bìa trước khi điền chú thích. Phần này chưa thử trên trang thật: không đặt được thì vẫn đăng (TikTok tự chọn bìa), *Ghi chú* và tin Telegram ghi rõ.
- TikTok có thể hạn chế tài khoản dùng công cụ tự động: đăng vừa phải, các video nên cách nhau vài chục phút (tool nhắc khi hai video cách nhau dưới 5 phút).

**Báo kết quả về Telegram** (tuỳ chọn): mỗi lần đăng xong (✅ kèm tiêu đề, video, ai được xem, còn bao nhiêu video và giờ video kế tiếp), lỗi (❌ kèm lý do và ảnh màn hình lúc lỗi), lỡ giờ (⚠️) hoặc lịch tự tạm dừng vì chưa đăng nhập (⏸) đều gửi tin về Telegram.
1. Trong Telegram nhắn **@BotFather** → `/newbot` → đặt tên → chép **token**.
2. Trên server, mở file `.env` của Douyin Tool, ghi `TELEGRAM_BOT_TOKEN=<token>`, chạy `docker compose up -d`.
3. Mở chat với bot vừa tạo, bấm **Start** (muốn báo vào nhóm thì thêm bot vào nhóm rồi nhắn một câu).
4. Tab 6 bấm **Gửi thử Telegram**: trang hiện số chat (ví dụ `123456789 (Truong Dau)`). Ghi vào `TELEGRAM_CHAT_ID=` trong `.env`, chạy `docker compose up -d` lần nữa, bấm **Gửi thử Telegram** để nhận tin thử.
- Token là bí mật: chỉ để trong `.env` trên server, tool không ghi nó ra nhật ký hay thông báo lỗi. Telegram lỗi / mất mạng thì việc đăng vẫn chạy bình thường, chỉ không có tin báo.

**Ghi kết quả vào Google Sheet lịch đăng** (tuỳ chọn): đăng xong / lỗi / lỡ giờ thì tool tự điền cột *Trạng thái* và *Ghi chú* của đúng dòng (tìm theo cột *Thư mục video*) trong Google Sheet, qua Google Apps Script; không cần khoá Google Cloud.
1. File lịch trên Drive phải là **Google Sheet** (file .xlsx: mở bằng Google Trang tính rồi *Tệp → Lưu dưới dạng Google Trang tính*).
2. Trong Sheet: *Tiện ích mở rộng → Apps Script*, xoá chữ có sẵn, dán toàn bộ file `douyin_core/apps_script_lich_tiktok.gs`, đổi dòng `SECRET` thành một chuỗi dài khó đoán, bấm *Lưu*.
3. *Triển khai → Tùy chọn triển khai mới →* loại *Ứng dụng web*; *Thực thi với tư cách: Tôi*; *Ai có quyền truy cập: Bất kỳ ai* → *Triển khai* → cho phép quyền (Google cảnh báo "ứng dụng chưa được xác minh" vì là script của chính bạn: *Nâng cao → Đi tới ...*). Chép *URL ứng dụng web* (kết thúc bằng `/exec`).
- **Lịch lấy thẳng từ Sheet:** đã nối Sheet thì không cần tải file lên nữa. Server tự lấy lịch 5 phút một lần (nút *Lấy lịch từ Google Sheet* để lấy ngay); sửa tiêu đề, hashtag, giờ đăng trên Sheet là tool đăng theo. Ô *Trạng thái* đang ghi *Lỗi khi đăng* / *Lỡ giờ* thì tool không tự đăng lại: xoá ô đó (và sửa giờ nếu đã qua) để đăng lại.
- **Cột "Tự động đăng"** (ô tích): bỏ tích dòng nào (ví dụ cả ngày 10/12, hay chỉ video 10:30) thì tới giờ tool **không đăng** dòng đó (trạng thái *Không đăng*, có tin Telegram ⏭). Đã nối Google Sheet thì ngay trước giờ đăng tool hỏi lại ô này trên Sheet: bỏ / tích lại lúc nào cũng được, không cần tải file lên lại (tích lại trong vòng 60 phút sau giờ hẹn vẫn đăng). Chưa nối Sheet thì theo file đã tải lên. Muốn đăng dòng *Không đăng* ngay: bấm *Đăng ngay* ở tab 6.
4. Trên server, `.env`: `TIKTOK_SHEET_URL=<URL đó>`, `TIKTOK_SHEET_SECRET=<giống SECRET trong script>`, chạy `docker compose up -d`. Tab 6 bấm **Lấy lịch từ Google Sheet**: hiện đủ các dòng là đã nối được.
- Link và mã bí mật chỉ để trong `.env`, tool không ghi ra nhật ký. Sheet lỗi / mất mạng thì việc đăng vẫn chạy, chỉ không điền được. Sửa script thì phải *Triển khai → Quản lý các bản triển khai → Sửa → Phiên bản mới* thì mới có hiệu lực.

### Lồng thuyết minh tiếng Việt (bản máy tính)
Mỗi giọng là cặp file `<tên>.onnx` và `<tên>.onnx.json` trong thư mục giọng (mặc định `tts-model` cạnh thư mục dự án). Tool đọc từng câu trong `.vi.srt`, câu dài thì đọc nhanh hơn một chút, và giảm tiếng gốc từ lúc đọc tới hết câu thoại gốc. Ô **"Giữ lại tiếng gốc khi đang đọc (%)"** mặc định **20**; đặt **10** hoặc **5** nếu muốn nhỏ hơn, 0 là tắt hẳn (mất cả nhạc nền trong lúc đó). Video gốc giữ nguyên. Chạy trên máy, không cần mạng; lần đầu tool tự cài `piper-tts`. Chỉ dùng giọng bạn có quyền sử dụng.

### Sub tiếng Trung khớp sub gốc (máy tính và web)
Bản máy tính: tab **Sub Douyin**, bước 1. Bản web: tab **5. Sub Việt + thuyết minh**, ngay dưới ô chọn video (chạy bằng CPU nên khá lâu; lần đầu dùng một model thì server phải tải model đó về). Với video có sub Trung in sẵn trên hình, bấm **Tạo sub khớp sub gốc (Whisper + OCR)** thay cho nút nghe giọng nói. File nằm ở `subtitles/<tên video>.srt` cạnh video, bản cũ giữ `.bak`. Câu hiện và tắt đúng lúc sub gốc, đúng mặt chữ. Tự chọn thiết bị: có card NVIDIA (và `paddleocr`) thì chạy GPU; không có thì chạy CPU bằng RapidOCR, chậm hơn khoảng 4 lần. Lần đầu có GPU tải thêm 2 model OCR (~170MB). Nên mở file soát lại, nhất là dòng chú thích của tác giả. Muốn so sánh với bản Whisper: `py -3.13 tools/sub_hybrid.py "video.mp4"`.

**Video có nhạc nền:** chữ và mốc thời gian lấy từ sub trên hình, nên nhạc không làm sai các câu đó. Giọng đọc chỉ dùng để đối chiếu:
- Chỗ phông chữ trang trí làm máy đọc nhầm (儿 thành 八, 见 thành 贝, 兄 thành 只...) được sửa khi giọng đọc nghe ra đúng chữ kia **và** bộ đọc chữ cũng thấy chữ đó có khả năng; không cần biết trước cặp chữ nào. Chữ đồng âm (他/她, 的/得) thì giữ theo hình. Cách tổng quát này cần PaddleOCR (máy có card NVIDIA) và bộ phát âm của `piper-tts` (cài sẵn khi dùng thuyết minh); thiếu thì chỉ sửa các cặp chữ đã biết.
- Chữ phồn thể lẻ lẫn trong sub giản thể được đổi về giản thể (chỉ trên Windows; video viết bằng chữ phồn thể thì giữ nguyên).
- Chỗ tool không tự quyết được thì đánh dấu **Nghi đọc sai chữ** trong *Soát sub* (ghi ở file `<tên sub>.nghi.json` cạnh sub tiếng Trung). Không phải chỗ nào sai cũng phát hiện được: cả hình lẫn giọng cùng nhầm thì tool không biết.
- Câu Whisper chỉ nghe trùng câu sub bên cạnh, hoặc nghe ra chữ từ nhạc / tiếng ồn ở chỗ không có sub, thì bị bỏ.
- **Chỉ lấy câu có chữ trên hình (bỏ lời hát, nhạc nền)** (máy tính, tự làm, cả tab 3 và tab 4): câu chỉ nghe được mà trên hình không có chữ thì không đưa vào sub; nhật ký ghi phút:giây từng câu đã bỏ. Chữ trên hình không đi cùng phần lớn lời nói (video chỉ có vài dòng chú thích) thì tool giữ hết. Cần đủ cả lời không kèm chữ thì dùng nút *Tạo sub tiếng Trung* (chỉ nghe giọng đọc).
- Video ngắn, sub chỉ hiện vài lúc: tool tìm dải sub bằng cách xem khung hình đúng lúc có người nói và đối chiếu chữ với lời. Khi xuất, *tự dò vị trí chữ Trung* cũng dùng sub Trung đã có để tìm đúng dòng.
- Nhật ký liệt kê từng chữ đã sửa, từng câu đã bỏ và câu bị đánh dấu (kèm phút:giây) để bạn kiểm tra lại.
- Sub đã tạo từ trước không tự đổi: bấm tạo sub khớp sub gốc lại (bản cũ giữ `.bak`) rồi dịch lại.

### Tải video có watermark
Ở **Hoạt hình**, **TH97**, **Nimo Kids** (điền sẵn `@nimokids`) và **VocabImage Studio** (điền sẵn `@VocabImage Studio`), bấm nút tải sẽ hiện hộp: sửa chữ (điền sẵn `@TH97`) rồi **Tải kèm watermark**, hoặc **Tải không watermark**. Chèn chữ lần đầu phải chờ (nút hiện %), lần sau cùng chữ thì tải ngay.

Hai kiểu: **Chạy** (wm-chay, chữ di chuyển) và **Chìm** (wm-chim, chữ đứng yên phía dưới, chuyển màu).

### Xem trên điện thoại
Trang chủ là danh sách video có ảnh; bấm một video để xem, nút **←** để quay lại. Thanh dưới: **Trang chủ** về Em bé; nút giữa (tên thư mục đang xem) mở danh sách để đổi thư mục.

### Trình phát
- Phím tắt: **cách** phát/dừng · **← →** tua 10 giây · **F** toàn màn hình · **M** tắt tiếng · **T** chế độ rạp · **C** phụ đề.
- Điện thoại: chạm một lần để phát / tạm dừng; chạm đúp bên trái/phải để tua 10 giây.
- Toàn màn hình: vuốt sang trái xem video sau, sang phải xem video trước; nút xoay để xem ngang.
- Nút **CC** chỉ hiện khi có file phụ đề cùng tên video (trong thư mục `subtitles/` hoặc cạnh video).

### Đăng nhập
- Quản trị: mở `/login`. Đăng nhập xong dùng được mọi tab; phiên giữ 7 ngày.
- Khách: mở trang chủ chỉ có tab **4. Video Douyin** để xem video (mặc định mở thư mục `em_be`; khách chỉ xem và tải được video trong `em_be`, `HoatHinh`, `Video TH97`, `NimoKids` và `VocabImage Studio`).
- Đổi mật khẩu: `docker compose exec web python -m web.auth`, chép 2 dòng in ra vào `.env`, rồi `docker compose up -d`.

### Cài web như app trên điện thoại
- **Android (Chrome):** mở trang → menu ⋮ → **Cài đặt ứng dụng** (hoặc *Thêm vào màn hình chính*).
- **iPhone (Safari):** mở trang → nút **Chia sẻ** → **Thêm vào MH chính**.

Vẫn cần mạng và server đang chạy.

### Bản web: tab "1b. Tải video từ link"
Chọn thư mục lưu (*video_le*, *em_be* hoặc thư mục đã có; hoặc **Chỉ tải về máy này** để video chỉ lưu về máy đang dùng, không nằm lại trên server: file tạm tự xoá sau 30 phút) → dán link (mỗi dòng một link; nút **📋 Dán** thay ô link bằng thứ bạn vừa sao chép) → **Tải video** → bấm các dòng **Tải về máy**. Khung bên phải phát video vừa tải; bấm tên video khác để xem; bấm **Xóa** để xóa hẳn khỏi server (có hỏi lại). Tích nhiều video rồi bấm **Tải về** để tải một lượt; dưới trình phát có nút *Trước*, *Sau*, tua 10 giây và *Xem lại*. Video lưu ở `media/video_le/`. Mục **Gửi video từ tool máy tính lên máy chủ này** (cuối tab, chỉ quản trị) chứa mã tải lên cho tab 5 của tool. Nếu Douyin bắt đăng nhập, bấm *Mở màn hình Chrome*, đăng nhập rồi bấm *Tiếp tục*.

### Bản web: tab "3. Watermark + nền"
Có hai nguồn: *Tải file từ máy lên*, hoặc *Lấy từ link Douyin* (dán link → **Xử lý** → video đã đóng watermark tự lưu về máy bạn, server không giữ lại).

Với file tải lên: chọn video chính → (tuỳ chọn) chọn video nền → chỉnh độ đậm nền và mức thu video chính → **Tải lên và xử lý** → **Tải video về máy**. File tải lên và file xuất nằm trong `media/upload/`, thỉnh thoảng nên xoá bớt. Bản web chưa có đăng nhập: nên đặt Cloudflare Access trước khi mở ra Internet.

Nhật ký có màu: đỏ = lỗi, xanh lá = xong, cam = cảnh báo, xanh dương = đang làm. Nút **Dừng** dừng việc đang chạy.

## 3. Bản web (Docker trên server)

### Cài đặt
```bash
cp .env.example .env           # sửa DATA_PATH, WHISPER_MODEL, giới hạn CPU/RAM
mkdir -p /srv/douyin-tool/data # đúng với DATA_PATH
docker compose build           # lần đầu lâu (tải Chromium, image khoảng 2.5GB)
docker compose up -d
docker compose logs -f web
```
Kiểm tra: mở `http://127.0.0.1:8600/health`. Truy cập từ ngoài qua Cloudflare Tunnel: service = `http://douyin-tool-web:8600` (cloudflared cùng network `douyin-tool-net`) hoặc `http://127.0.0.1:8600` (cloudflared trên host).

### Cập nhật phiên bản
```bash
git pull   # hoặc chép mã mới lên server
docker compose build && docker compose up -d
```
Dữ liệu nằm ở `DATA_PATH` nên không mất khi build lại.

### Cách dùng trên trình duyệt
Bản web có các tab: Tải kênh Douyin, Tải video từ link, Ghép video + watermark, Watermark + nền, Video Douyin, Sub Việt + thuyết minh, Đăng TikTok (tab *Phụ đề SRT* và *Extension xem sub Việt* đã bỏ ở 8.0.0). Khi Douyin bắt đăng nhập, bấm *Mở màn hình Chrome* (noVNC), xử lý xong bấm *Tiếp tục*; đăng nhập được lưu ở `browser_profile/`.

Lưu ý:
- Server không có CUDA nên Whisper chạy CPU, chậm. Dùng model `small` hoặc `medium`.
- Mỗi lúc chỉ chạy **một** việc nặng.
- Các tính năng mới của lõi 2.8–2.9 (che vùng, phụ đề Việt, dò chữ, thẻ chữ) **chưa có giao diện trên web**; hiện chỉ dùng được ở bản máy tính.

### Xuất bằng card đồ họa (máy tính)
Tool tự chọn, nhật ký ghi *mã hoá bằng ...*:
- **Card NVIDIA:** cần driver đủ mới cho bản ffmpeg đang cài (ffmpeg 9 đòi driver **610 trở lên**). Driver cũ hơn thì tool bỏ qua card. Cập nhật driver qua GeForce Experience / NVIDIA App hoặc trang nvidia.com rồi mở lại tool.
- **Chip đồ họa Intel:** dùng cho video từ 720p; video nhỏ hơn thì CPU nhanh ngang và file nhỏ hơn.
- Muốn luôn dùng CPU (file nhỏ hơn): đặt biến môi trường `DOUYIN_ENCODER=cpu`.

Phần lớn thời gian xuất là vẽ phụ đề, che chữ (chạy trên CPU), nên card chỉ rút ngắn được một phần.

## 4. Quy tắc phát triển
- Sửa xong thì bấm `Chay kiem thu.bat` (hoặc `py -3.13 -m unittest discover -s tests -t tests`). Phải thấy `OK`.

1. **Nghiệp vụ chỉ viết trong `douyin_core/`.** `desktop/` và `web/` chỉ lo giao diện: thu thập lựa chọn, gọi hàm lõi, hiển thị kết quả. Không chép logic sang giao diện, và lõi không được import Tkinter hay FastAPI.
2. **Hợp đồng gọi hàm:** `fn(cfg, log, prog, stop[, wait_user])`. `cfg` là dict cấu hình, `log(msg)` ghi nhật ký, `prog(value, max)` báo tiến độ, `stop` là `threading.Event` (bật thì ném `Stopped`).
3. **Phiên bản** (SemVer) chỉ có một số: `douyin_core/__init__.py` → `__version__`.
   - MAJOR: đổi cách dùng cũ · MINOR: thêm tính năng · PATCH: sửa lỗi.
4. **Phát hành:** tăng `__version__` → thêm mục lên đầu `docs/CHANGELOG.md` (nhóm Thêm / Thay đổi / Sửa lỗi / Bỏ, ghi rõ [Lõi] / [Máy tính] / [Web]) → đóng zip `DouyinTool_vX.Y.Z.zip` cho bản máy tính và build image Docker cùng tag cho bản web.
5. Giao diện, nhật ký, thông báo lỗi bằng **tiếng Việt**.

## 5. Dữ liệu và nơi lưu
- Máy tính: `%LOCALAPPDATA%\DouyinTool` (profile Chrome, model Whisper, cài đặt).
- Server: `DOUYIN_TOOL_DATA_DIR` → volume `${DATA_PATH}:/data` gồm `media/`, `models/`, `browser_profile/`, `app/`.
- Không commit `.env`, thư mục dữ liệu, file zip và `douyin_tool_error.log` (đã có trong `.gitignore`).

## 6. Xử lý sự cố nhanh
| Triệu chứng | Cách xử lý |
|---|---|
| Không mở được bản máy tính | Xem `desktop\douyin_tool_error.log`; bấm lại file `.bat` |
| Ghép video báo thiếu ffmpeg | `winget install Gyan.FFmpeg`, mở lại tool |
| Danh sách video ít hơn số kênh báo | Có thể do video ẩn, riêng tư hoặc đã gỡ |
| Douyin bắt đăng nhập/captcha (web) | Dùng *Mở màn hình Chrome* rồi *Tiếp tục* |
| Whisper quá chậm trên server | Đổi sang model `small`, hoặc phụ đề ở máy có GPU |
