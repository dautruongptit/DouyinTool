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
1. **Tải kênh Douyin:** dán link kênh → *1. Lấy danh sách video* → tích chọn video (có nút *Chỉ chọn video chưa tải*, *Đảo chọn dòng*) → *2. Tải video đã chọn*. Nếu Douyin bắt đăng nhập hoặc captcha, xử lý trong cửa sổ Chrome hiện ra rồi bấm tiếp tục.
2. **Ghép video + watermark:** chọn thư mục video nguồn, đặt thời lượng, watermark chữ hoặc logo PNG (có nút *Tạo logo Nimo Kids*). Khung **Chữ trong video** gồm:
   - *Che phụ đề cũ* (làm mờ hoặc hộp đen), *Tự dò vị trí chữ Trung*, *Xem thử 1 khung hình*;
   - *Chèn phụ đề tiếng Việt* từ file SRT.
3. **Sub Douyin:** làm một video: tạo sub, chèn sub Việt, lồng thuyết minh (xem mục dưới).

Bản máy tính đánh số: 1, 1b (tải video từ link), 2, 3.

### Thư mục theo kênh (tab 1 và 1b, máy tính và web)
Ô **Lưu vào thư mục con của từng kênh** (web: *Thư mục con theo kênh*) bật sẵn. Video vào thư mục `<tên kênh>_<ID kênh>_<username>` nằm trong thư mục lưu bạn chọn, ví dụ `小小梦工厂 看动画学英语_2376519771776668_88951274316`. *ID kênh* là mã số tài khoản, *username* là ID Douyin (抖音号).
- Đã tải video nào rồi (ở thư mục lưu hoặc thư mục kênh bên trong) thì tool bỏ qua, không tải lại, không dời chỗ.
- Thư mục lưu nên là thư mục chung (ví dụ `...\Download douyin`), đừng là thư mục riêng của một kênh, kẻo bị lồng hai lớp.
- Không lấy được ID kênh (Douyin không trả đủ dữ liệu) thì video lưu thẳng vào thư mục lưu, nhật ký có báo.
- Tab 2 (ghép video) lấy video trong đúng thư mục đã chọn, nên chọn thư mục của kênh.

### Xem kênh của một video (tab "1b", máy tính và web)
Dán link video rồi bấm **Xem tên kênh** (không tải gì) hoặc **Tải video**. Khung *Kênh đăng video* hiện tên kênh, ID kênh, username và link trang kênh.
- **Tải cả kênh này:** điền link kênh sang tab 1; bấm *1. Lấy danh sách video* để tiếp tục. Chỉ tải kênh đã được tác giả đồng ý.
- **Chép link kênh** / **Mở trang kênh** (web: bấm vào link).
- Khi Douyin không trả đủ dữ liệu (tool phải lấy video từ trình phát) thì không có tên kênh.

### Tab "3. Sub Douyin" (làm một video)
1. **Chọn video...** (hoặc **kéo thả** video, file `.srt`, hay cả hai vào cửa sổ).

**Mỗi video một thư mục (bản máy tính).** Khi bạn tạo sub, chọn file `.vi.srt`, dò thẻ chữ hoặc xuất, tool tạo thư mục `<ngày đăng>_<tên truyện>_<6 số cuối ID>` (ví dụ `20260728_种梨_112155`) ngay trong thư mục đang chứa video và **chuyển video vào đó**. Mọi file nằm chung, không có thư mục con:

| File | Nội dung |
|---|---|
| `<tên>.mp4` | video gốc |
| `<tên>.srt` / `<tên>.vi.srt` | phụ đề tiếng Trung / tiếng Việt |
| `<tên>_the_goc.png` / `<tên>_the_vi.*` | ảnh thẻ mở đầu / ảnh đã dịch bạn chọn |
| `<tên>_thumbnail.png` | ảnh minh hoạ của video (tải kèm ở tab 1 / 1b) |
| `<tên>_vi.mp4`, `<tên>_thuyetminh.mp4`, `<tên>_vi_thuyetminh.mp4` | video xuất |

- File cũ của video đó trong `subtitles/`, `the_chu/`, `sub_viet/` (và thumbnail) được chuyển vào luôn; file tên khác thì giữ nguyên.
- Tên thư mục bạn đổi tuỳ ý, tool vẫn nhận ra nhờ các file bên trong (khi đã có phụ đề hoặc ảnh thẻ).
- Video gom từ trước mà chưa có thumbnail: dán lại link ở tab 1b (thư mục lưu như cũ) rồi bấm *Tải video*; video không tải lại, chỉ thêm thumbnail.
- Tab 1 / 1b vẫn coi video đã chuyển là "đã tải". Tab 2 (ghép video) chỉ lấy video nằm trực tiếp trong thư mục bạn chọn.
- Đang mở video trong VLC hay phần mềm khác thì tool báo lỗi và không chuyển gì; đóng lại rồi bấm làm lại.
2. **Bước 1:** *Tạo sub tiếng Trung*, hoặc *Tạo sub khớp sub gốc (Whisper + OCR)* nếu video có sub in sẵn.
3. Bấm **Dịch sang tiếng Việt (Google)** (miễn phí, lời thoại được gửi lên Google; Google có lúc chặn vì gửi nhiều, lỗi 429, chờ vài giờ rồi thử lại). Bản dịch máy nên soát lại. Hoặc dịch file `.srt` tiếng Trung ở ngoài (Subtitle Edit, nhờ người dịch...), rồi bấm **Chọn file .vi.srt...** ở Bước 1, cạnh *Mở thư mục video* (tool chép file vào thư mục của video). Chọn lại file khác bất cứ lúc nào; bấm **✕** cạnh tên file để xóa (bản `.bak` vẫn giữ). Nếu sub Trung và sub Việt lệch số câu, tool hiện cảnh báo đỏ kèm mốc giây. Watermark mặc định tắt; đóng tool thì chỉ nhớ đường dẫn video.
4. **Bước 2 (tùy chỉnh, để mặc định cũng chạy được):** ba thẻ nhỏ:
   - *Phụ đề Việt*: cỡ chữ, *Font chữ sub*, *Nền đen sau chữ*, *Làm mờ chữ Trung*, *Xem thử 1 khung hình*; vị trí chữ Trung tự dò khi xuất (bỏ tích thì hai ô số mới mở ra để đặt tay). *Nền đen sau chữ (%)* là độ đậm của hộp đen bo góc sau câu tiếng Việt; mặc định 100 (đen đặc, che hẳn chữ Trung). Muốn nền trong mờ như 75 thì tích thêm *Làm mờ chữ Trung* (mặc định tắt), nếu không chữ Trung sẽ hiện xuyên qua nền.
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
Ở Bước 1 bấm **Soát sub...** (hoặc nhấp đôi một dòng ở tab 4). Bảng hiện từng câu tiếng Trung và tiếng Việt; câu có vấn đề tô đỏ: *Chưa có bản dịch*, *Bỏ trống*, *Không phải chữ*, *Còn chữ Trung*, *Dài, đọc không kịp*. Tích *Chỉ hiện câu có vấn đề* để sửa nhanh. Sửa ở ô bên dưới (Ctrl+Enter sang câu sau), **Xem khung hình** (hoặc nhấp đôi) để xem cảnh đó, rồi **Lưu file** (Ctrl+S). Bản cũ giữ `.bak`.

### Làm hàng loạt (máy tính, tab 4)
1. **Thêm video...** hoặc **Thêm cả thư mục...** (lấy cả thư mục kênh bên trong, bỏ video đã xuất). Đang ở tab 4 thì kéo thả video vào được.
2. **Chuẩn bị tất cả:** mỗi video được gom vào thư mục riêng, tạo sub tiếng Trung, cắt ảnh thẻ mở đầu, dịch bằng Google (bỏ tích nếu tự dịch).
3. Soát sub từng video; muốn thay thẻ mở đầu thì đặt ảnh đã dịch tên `<tên video>_the_vi.png` vào thư mục video (hoặc mở ở tab 3 rồi bấm *Chọn ảnh...*).
4. **Xuất tất cả:** font, cỡ chữ, giọng đọc lấy theo tab 3. Video chưa có sub Việt hoặc đã xuất rồi thì bỏ qua (tích *Xuất lại* để làm lại). Có thể để chạy qua đêm; máy đừng để ngủ.

Một video lỗi thì tool ghi ở cột *Kết quả* và làm tiếp video sau.

### Thay thẻ chữ Trung mở đầu bằng ảnh (máy tính tab 3, web tab 6)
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

### Bản web: tab "6. Sub Việt + thuyết minh"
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

3. Mở lại tab 6: ô *Font chữ sub* chọn sẵn **Tahoma** (nét thanh). Không cần khởi động lại.

## Bản web: tab "7. Extension xem sub Việt" (bản thử)
Xem video Douyin với sub tiếng Việt ngay trên douyin.com. Toàn bộ việc tải video, đọc chữ và dịch chạy trên máy chủ.

Cài một lần: đăng nhập quản trị → tab 7 → **Tải extension (.zip)** → giải nén → mở `chrome://extensions` (Edge: `edge://extensions`) → bật *Chế độ dành cho nhà phát triển* → **Tải tiện ích đã giải nén** → chọn thư mục vừa giải nén → bấm biểu tượng extension, dán **mã truy cập** lấy ở tab 7 → **Lưu và kiểm tra kết nối**.

Dùng: mở riêng một video (địa chỉ có `/video/...` hoặc `modal_id=...`) → bấm **Sub Việt** ở góc trên bên phải. Video tạm dừng đến khi có đoạn sub đầu tiên; bạn tự bấm chạy thì extension không giữ nữa. Cập nhật tool thì tải lại `.zip`, giải nén đè vào thư mục cũ rồi bấm nút nạp lại ở `chrome://extensions`.

Giới hạn: chỉ video có sub chữ Trung in sẵn trên hình; chữ dọc hoặc chữ giữa màn hình không được dịch; mỗi lúc máy chủ làm một việc, đang tải / ghép video thì extension báo bận; đổi sang video khác trong lúc đang dịch thì việc cũ bị dừng. Lời thoại được gửi lên Google Translate (hoặc Claude nếu chọn, tính phí theo API key). Chỉ dùng để xem, video tải về bị xoá ngay sau khi đọc xong.

### Lồng thuyết minh tiếng Việt (bản máy tính)
Mỗi giọng là cặp file `<tên>.onnx` và `<tên>.onnx.json` trong thư mục giọng (mặc định `tts-model` cạnh thư mục dự án). Tool đọc từng câu trong `.vi.srt`, câu dài thì đọc nhanh hơn một chút, và giảm tiếng gốc từ lúc đọc tới hết câu thoại gốc. Ô **"Giữ lại tiếng gốc khi đang đọc (%)"** mặc định **20**; đặt **10** hoặc **5** nếu muốn nhỏ hơn, 0 là tắt hẳn (mất cả nhạc nền trong lúc đó). Video gốc giữ nguyên. Chạy trên máy, không cần mạng; lần đầu tool tự cài `piper-tts`. Chỉ dùng giọng bạn có quyền sử dụng.

### Sub tiếng Trung khớp sub gốc (máy tính và web)
Bản máy tính: tab **Sub Douyin**, bước 1. Bản web: tab **6. Sub Việt + thuyết minh**, ngay dưới ô chọn video (chạy bằng CPU nên khá lâu; lần đầu dùng một model thì server phải tải model đó về). Với video có sub Trung in sẵn trên hình, bấm **Tạo sub khớp sub gốc (Whisper + OCR)** thay cho nút nghe giọng nói. File nằm ở `subtitles/<tên video>.srt` cạnh video, bản cũ giữ `.bak`. Câu hiện và tắt đúng lúc sub gốc, đúng mặt chữ. Tự chọn thiết bị: có card NVIDIA (và `paddleocr`) thì chạy GPU; không có thì chạy CPU bằng RapidOCR, chậm hơn khoảng 4 lần. Lần đầu có GPU tải thêm 2 model OCR (~170MB). Nên mở file soát lại, nhất là dòng chú thích của tác giả. Muốn so sánh với bản Whisper: `py -3.13 tools/sub_hybrid.py "video.mp4"`.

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
- Khách: mở trang chủ chỉ có tab **5. Video Douyin** để xem video (mặc định mở thư mục `em_be`; khách chỉ xem và tải được video trong `em_be`, `HoatHinh`, `Video TH97`, `NimoKids` và `VocabImage Studio`).
- Đổi mật khẩu: `docker compose exec web python -m web.auth`, chép 2 dòng in ra vào `.env`, rồi `docker compose up -d`.

### Cài web như app trên điện thoại
- **Android (Chrome):** mở trang → menu ⋮ → **Cài đặt ứng dụng** (hoặc *Thêm vào màn hình chính*).
- **iPhone (Safari):** mở trang → nút **Chia sẻ** → **Thêm vào MH chính**.

Vẫn cần mạng và server đang chạy.

### Bản web: tab "1b. Tải video từ link"
Chọn thư mục lưu (*video_le*, *em_be* hoặc thư mục đã có; hoặc **Chỉ tải về máy này** để video chỉ lưu về máy đang dùng, không nằm lại trên server: file tạm tự xoá sau 30 phút) → dán link (mỗi dòng một link; nút **📋 Dán** thay ô link bằng thứ bạn vừa sao chép) → **Tải video** → bấm các dòng **Tải về máy**. Khung bên phải phát video vừa tải; bấm tên video khác để xem; bấm **Xóa** để xóa hẳn khỏi server (có hỏi lại). Tích nhiều video rồi bấm **Tải về** để tải một lượt; dưới trình phát có nút *Trước*, *Sau*, tua 10 giây và *Xem lại*. Video lưu ở `media/video_le/`. Nếu Douyin bắt đăng nhập, bấm *Mở màn hình Chrome*, đăng nhập rồi bấm *Tiếp tục*.

### Bản web: tab "4. Watermark + nền"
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
Bản web hiện có 3 tab: Tải kênh Douyin, Ghép video + watermark, Phụ đề SRT. Khi Douyin bắt đăng nhập, bấm *Mở màn hình Chrome* (noVNC), xử lý xong bấm *Tiếp tục*; đăng nhập được lưu ở `browser_profile/`.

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
