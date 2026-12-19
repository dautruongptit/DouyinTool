# Douyin Tool – Lịch sử phiên bản

Phiên bản hiện tại nằm ở `douyin_core/__init__.py` (`__version__`), dùng chung cho bản máy tính và bản web. Số này cũng hiện trên tiêu đề cửa sổ và ở dòng đầu nhật ký.

## Quy tắc đánh số (Semantic Versioning: MAJOR.MINOR.PATCH)

| Phần | Tăng khi | Ví dụ |
|---|---|---|
| **MAJOR** | Bỏ hoặc đổi tính năng làm cách dùng cũ không còn đúng (bỏ tab, đổi cấu trúc thư mục, đổi tên file đầu ra) | 1.7.1 → 2.0.0 |
| **MINOR** | Thêm tính năng mới, cách dùng cũ vẫn đúng | 2.0.0 → 2.1.0 |
| **PATCH** | Chỉ sửa lỗi, không thêm tính năng | 1.7.0 → 1.7.1 |

- Tăng phần nào thì đưa các phần bên phải nó về 0 (1.4.1 → 1.5.0).
- Mỗi lần phát hành thì làm đủ 3 việc:
  1. Sửa `__version__` trong `douyin_core/__init__.py`.
  2. Thêm mục mới lên đầu file này.
  3. Đặt tên file nén theo dạng `DouyinTool_vX.Y.Z.zip`.
- Ghi vào các nhóm: **Thêm**, **Thay đổi**, **Sửa lỗi**, **Bỏ**.

---

## 9.8.0

**Thêm**
- [Lõi] `batch.music_one`: **bỏ hẳn âm thanh gốc và thay bằng nhạc** cho từng video, là việc **riêng**, không dính tới sub / thuyết
  minh. Nhạc luôn khớp dòng thời gian video: dài thì cắt, ngắn thì lặp, **hết video là hết nhạc** (mờ dần 2 giây cuối). Video gốc
  giữ nguyên; bản mới ghi vào `<thư mục video>/video_nhac/<tên video>.mp4` (đã có thì bỏ qua, trừ khi xuất lại; thư mục này không bị
  coi là video nguồn). `batch.run(..., organize=False)` để không gom video vào thư mục riêng. `music.mix(replace=True)`: thay hẳn,
  không trộn với tiếng cũ.
- [Máy tính] Tab 4 "Làm hàng loạt": **bước 3 "Thay nhạc, xuất video"** với ô "Tắt âm thanh gốc, thay bằng nhạc" + chọn bài (cùng danh
  sách nhạc và âm lượng với tab 1b; "Chọn file..." thêm bài khác, "Mở thư mục nhạc" thả thêm file vào `nhac/`). Nút chỉ bấm
  được khi **đã tích ô và đã chọn một bài nhạc có thật**. Bước 2 (xuất sub / thuyết minh) không còn dính tới nhạc.

---

## 9.7.0

**Thêm**
- [Web] **Tối ưu biểu tượng "Thêm vào màn hình chính" của trang xem trên điện thoại**:
  - Manifest riêng cho trang xem (`manifest-view.json`): mở thẳng trang xem video (`/view`), tên "Video Douyin", tên ngắn
    "Video" dưới biểu tượng, nền / thanh trạng thái màu `#0f0f0f` khớp màu trang (trước đây lệch với `#0f1626` nên thấy một
    dải màu khác ở trên cùng và màn chờ), mô tả, cho xoay ngang. Trang quản trị giữ manifest cũ.
  - **Lối tắt giữ-chạm** trên biểu tượng (Android): Em bé, Hoạt hình, Nimo Kids, Video TH97. Trang xem nhận `?folder=<tên>`
    để mở đúng thư mục đó (chỉ thư mục công khai).
  - iOS: tên dưới biểu tượng "Video Douyin" (trước đây lấy theo tiêu đề trang nên dài và bị cắt), thanh trạng thái đen liền màu.
  - Vùng an toàn: `viewport-fit=cover` + lề trái / phải / trên cho điện thoại tai thỏ khi xoay ngang, thanh dưới chừa chỗ thanh cử chỉ.
  - Cảm giác như ứng dụng: không vệt xám khi chạm, không chờ 300 ms / phóng to khi chạm đúp, không kéo xuống để tải lại
    trang hay nảy cuộn nhầm, chữ không tự đổi cỡ khi xoay.

**Sửa lỗi**
- [Web] Khối "Thêm vào danh sách xem" (thêm ở 9.4.0) **hiện cả với khách** trên điện thoại vì `display:flex` đè thuộc tính
  `hidden`. Nút vẫn không dùng được (máy chủ chặn), nhưng nay đã ẩn hẳn với khách.

## 9.6.0

**Sửa lỗi**
- [Lõi] **Tải video Douyin chậm kéo dài**: tốc độ mỗi máy chủ Douyin chênh nhau rất xa (đo thật cùng một video: có lúc chỉ
  16-80 KB/s, lúc khác 6-10 MB/s, mà code tải / ổ đĩa / số luồng không phải nguyên nhân). Trước đây chỉ đổi máy chủ khi dưới
  32 KB/s suốt 30 giây nên các đợt 40-80 KB/s cứ phải chịu. Nay đo mỗi 15 giây: dưới 300 KB/s mà còn máy chủ chưa thử thì
  chuyển sang máy chủ khác (tải tiếp từ chỗ dở, không tải lại); thử hết các máy chủ rồi thì về máy nhanh nhất và ở lại đó.
  Một máy chủ duy nhất thì không đổi gì.

**Thay đổi**
- [Lõi] Dòng nhật ký tiến độ tải ghi thêm máy chủ đang dùng: `đã tải 13.8 MB / 32.9 MB (8922 KB/s, máy chủ 1/3: <tên máy>)`,
  để lần sau chậm biết ngay là máy chủ nào, chậm bao nhiêu.

## 9.5.0

**Thêm**
- [Lõi][Máy tính] **Tab 1b: chọn nhạc thay tiếng gốc**. Khi tích *Tải không có âm thanh*, ô **Nhạc thay tiếng gốc** (chỉ bật
  khi đã tích) cho chọn một bài trong thư mục `nhac/` cạnh tool (đã chép sẵn bài *I DO - 911*), hoặc **Chọn file...**
  bất kỳ; nút **Mở thư mục nhạc** để chép thêm bài; **Âm lượng** 0-200% (mặc định 100). Sau khi bỏ tiếng gốc, nhạc được
  lặp / cắt cho đúng độ dài video, mờ dần 2 giây cuối, hình giữ nguyên. Chọn "(không nhạc)" thì video im lặng như trước.
  Không ghép được nhạc (file hỏng) thì video giữ nguyên bản im lặng và ghi lý do vào nhật ký. Phiếu `thong_tin.txt` ghi
  "thay nhạc: <tên bài>"; báo cáo Google Sheet ghi `Đã tải (thay nhạc: <tên bài>)`. (`music.replace_audio`)
- Thư mục `nhac/` và file `*.mp3` ở gốc repo được bỏ qua trong git (nhạc có bản quyền, không commit). Bản web chưa có.

## 9.4.0

**Thêm**
- [Web] **Tab 4 (Video Douyin, trang xem) thêm / bỏ thư mục được xem**: trước đây ô "Thư mục" chỉ có 5 thư mục công khai cố định nên
  thư mục mới tạo không hiện. Khi đăng nhập quản trị, dưới ô "Thư mục" có ô chọn các thư mục có sẵn trên server và nút
  **➕ Thêm vào danh sách xem**; đứng ở thư mục đã thêm thì có nút **Bỏ thư mục này khỏi danh sách** (video vẫn còn trên
  server). Danh sách lưu trong cài đặt web (`view_folders`). **Khách vẫn chỉ thấy 5 thư mục công khai**; thư mục đã thêm
  chỉ quản trị xem được. API: `GET /api/view/folders` (công khai, khách chỉ nhận danh sách công khai),
  `POST /api/view/folders` (chỉ quản trị).

## 9.3.0

**Thêm**
- [Lõi][Máy tính][Web] **Tự báo cáo vào Google Sheet khi tải xong** (chỉ tab 1b, tải từng link / video lẻ; tải cả kênh ở tab 1 không
  báo cáo): mỗi lần bấm tải, mỗi video được ghi một dòng vào trang
  `douyin` của Sheet: *STT, Tải lúc, Nơi lưu, Tiêu đề, Tên Kênh, Username, Link kênh, ID video, Link video, Ngày đăng,
  Trạng thái download, Tổng view, Tải bằng web or tool*. Trạng thái: `Đã tải`, `Đã tải (không âm thanh)`, `Lỗi: <lý do>`,
  `Đã có từ trước`. Khoá là *ID video*: tải lại video lỗi thì cập nhật chính dòng đó, không ghi trùng; ID 19 số giữ
  nguyên (cột văn bản). Qua Google Apps Script (`douyin_core/apps_script_bao_cao_tai.gs`), không cần khoá Google Cloud.
  Bản máy tính: nút **Báo cáo Google Sheet...** (dán link /exec + mã bí mật, có *Thử kết nối*, báo cột còn thiếu);
  bản web: `DOWNLOAD_SHEET_URL`, `DOWNLOAD_SHEET_SECRET` trong `.env`. Mã bí mật không bao giờ ghi ra nhật ký; lỗi báo
  cáo chỉ ghi nhật ký, video vẫn tải xong. Bản máy tính còn tự đọc link + mã cài sẵn trong `bao_cao_sheet.json` (thư mục
  dữ liệu của tool) khi chưa nhập trong tool. (`sheetdownload.py`)

## 9.2.0

**Thêm**
- [Web] Ô **Lưu vào thư mục** ở tab 1b có mục **➕ Thêm thư mục mới...** ở cuối danh sách: nhập tên là tạo luôn thư mục
  trong thư mục media của server và chọn sẵn thư mục đó (nhớ lựa chọn trên máy này). Chỉ quản trị dùng được. Tên chỉ
  một cấp, không có `/ \ : * ? " < > |`, không bắt đầu hoặc kết thúc bằng dấu chấm, tối đa 60 ký tự; thư mục đã có thì
  dùng lại, không xóa gì.

**Thay đổi**
- [Web] Danh sách thư mục không còn hiện thư mục hệ thống nằm sẵn ở gốc ổ đĩa (`$RECYCLE.BIN`,
  `System Volume Information`, `lost+found`).

## 9.1.0

**Thêm**
- [Lõi][Máy tính][Web] **Tải không có âm thanh** (tab 1 và 1b): ô *Tải không có âm thanh* cho phép bỏ tiếng gốc ngay sau khi
  tải. File lưu ra chỉ có hình (chép thẳng luồng hình, không mã hoá lại nên nhanh và không giảm chất lượng). Không bỏ
  được tiếng thì giữ bản có tiếng và báo trong nhật ký. Video đã tải từ trước (có tiếng) thì giữ nguyên, không bị đổi.
  Tab 1b ghi vào phiếu `thong_tin.txt`: "đã bỏ âm thanh". Cần ffmpeg; thiếu thì báo rõ trước khi tải.
  Lưu ý: tab 3 làm sub từ lời nói nên không dùng được với video đã bỏ tiếng. Mặc định tắt.
  Bản web có cùng ô ở tab "Tải kênh" và "Tải video từ link" (dùng ffmpeg có sẵn trong image); phải build lại image
  và tăng phiên bản để trang nạp `app.js` mới.

## 9.0.0

**Thay đổi (cách lưu của tab 1b khác trước)**
- [Lõi][Máy tính] **Tab 1b: mỗi video tải về là MỘT thư mục riêng** ngay trong thư mục lưu, không xếp vào thư mục kênh: `<ngày>_<giờ phút tải>_<tên kênh>_<tên truyện>_<6 số cuối ID>` (vd `20261212_1842_古卷残灯_水莽鬼_355750`). Xếp theo tên là xếp theo giờ tải; tìm theo tên kênh trong Explorer. Trong thư mục: video gốc, ảnh bìa (`_thumbnail.png`), tiêu đề (`.txt`) và phiếu **`thong_tin.txt`** (kênh, link, ID, ngày đăng, giờ tải + nhật ký). Video đã tải (ở bất cứ đâu trong thư mục lưu) thì không tải lại, nhật ký báo nó đang ở đâu; tải hỏng thì xoá thư mục vừa tạo. Cuối lần tải, nhật ký và hộp thông báo liệt kê các thư mục vừa tải. Tên thư mục đúng dạng thư mục chung của tab 3, nên tab 3 làm sub / xuất video ngay tại đó. Tab 1 (tải cả kênh) và bản web giữ nguyên. (`phieu.py`, `download_items(per_video=)`)
- [Lõi][Máy tính] **Tên file trong thư mục riêng của 1 video: `<ngày đăng>_<ID>_<loại>_<tên truyện>.<đuôi>`** — loại đứng ngay sau ID nên file xếp theo nhóm: `videoGoc` (video gốc), `sub` (sub Trung), `subViet` (sub Việt, bỏ đuôi kép `.vi.srt`), `thumbnail`, `the_goc` / `the_vi` (ảnh thẻ), `tieuDe` (tiêu đề đầy đủ), `nghi` (câu sub đọc chưa chắc), `vi` / `thuyetminh` / `vi_thuyetminh` (video xuất); bản cũ khi ghi đè vẫn thêm `.bak`. Vd `20261206_7716133654132575542_videoGoc_一副29块9的情侣手铐.mp4`, `..._vi_thuyetminh_一副29块9的情侣手铐.mp4`. Áp dụng cho thư mục tab 1b tạo và thư mục chung tab 3 gom video vào; tab 3 tự đổi video cũ sang tên mới khi mở (đổi cả bộ một lần, có file đang mở thì không đổi gì; file bạn tự đặt tên giữ nguyên). Video nằm thẳng trong thư mục kênh (tab 1) giữ tên cũ. Mọi chỗ tìm file đi kèm (tab 3, tab 4, soát sub, tab 2 tìm sub, lịch đăng TikTok chọn bản xuất / ảnh bìa / tiêu đề) nhận cả hai kiểu tên. (`workspace.name_for`, `KINDS`, `new_names`, `base_stem`, `output_kind`)
- [Lõi][Máy tính] **Ảnh bìa video làm ảnh của thư mục** (Windows Explorer): thư mục riêng của 1 video lấy ảnh bìa của chính video; thư mục kênh lấy ảnh bìa video đăng mới nhất. Tự đặt khi tải (tab 1, 1b) và khi tab 3 gom video; tool tạo `folder_cover.ico` + `desktop.ini` (đều ẩn) trong thư mục. Explorer đang mở thư mục thì bấm F5 / mở lại mới thấy. (`cover.folder_icon`)
- [Máy tính] Nút **Sắp xếp lại thư mục** ở tab 1b: đổi các thư mục video có sẵn (cả trong thư mục kênh) sang tên file mới và đặt ảnh bìa cho thư mục video / thư mục kênh; hỏi lại trước khi làm, không sửa nội dung file. Đã chạy cho `E:\MY PRO\Video AI\Tiktok`: đổi 13 thư mục video, đặt ảnh bìa 21 thư mục. (`workspace.tidy_folders`)
- [Lõi] **Nhật ký trong `thong_tin.txt`:** tạo sub Trung (Whisper hoặc khớp chữ trên hình), dịch sub Việt, xuất video (kiểu sub, giọng thuyết minh, ảnh thẻ) đều ghi một dòng có ngày giờ vào phiếu của video nằm trong thư mục riêng (cả thư mục chung cũ của tab 3). (`phieu.note`)
- [Lõi] **Video ghép ghi lại nguồn:** ghép từ nhiều video (tab 2, tab 4) thì cạnh video ghép có `<tên>.nguon.txt` liệt kê các video gốc và thư mục của chúng; phiếu của video gốc nằm trong thư mục riêng ghi "Dùng trong video ghép …". (`phieu.write_sources`)
- [Lõi] Tab 2 lấy thêm video GỐC trong các thư mục riêng của từng video ngay bên trong thư mục đã chọn (trước đây video tab 3 đã gom vào thư mục chung bị bỏ sót); video đã xuất (`_vi`, `_thuyetminh`) vẫn không lấy. (`compile.source_videos`)
- [Lõi] Lịch đăng TikTok lấy mô tả từ file `.txt` duy nhất trong thư mục video: bỏ qua `thong_tin.txt` và `.nguon.txt`.

**Sửa lỗi**
- [Lõi] **Tải video chậm (máy chủ Douyin trả 7-60 KB/s) giờ đổi máy chủ:** mỗi video Douyin có 2-3 link tải cùng một file ở các máy chủ khác nhau; trước đây tool chỉ dùng link đầu nên nối lại bao nhiêu lần cũng về đúng máy chủ chậm. Giờ chậm / đứt thì chuyển sang link kế tiếp (quay vòng) và vẫn tải tiếp từ byte đang dở; nhật ký ghi "chuyển sang máy chủ khác (2/3)". (`douyin.video_urls`, `download_file(url=[...])`)
- [Lõi] **Tải video dở giữ lại để lần sau tải tiếp:** bấm Dừng hay mất mạng lâu thì không xoá phần đã tải nữa (`.part` + `.part.size` ghi dung lượng thật); bấm tải lại thì tải tiếp từ chỗ dở. Dung lượng trên máy chủ khác thì bỏ phần dở, tải lại từ đầu. Tab 1b: video tải dở thì lần sau tải tiếp vào ĐÚNG thư mục riêng cũ, không tạo thư mục mới; tải không được byte nào thì xoá thư mục vừa tạo. Ảnh bìa vẫn xoá phần dở như cũ. (`download_file(keep_part=True)`, `douyin.unfinished_folder`)
- [Lõi] **Tạo sub khớp sub gốc bỏ mất câu có chữ nằm ngoài dải sub:** video có đoạn mở đầu chữ to giữa khung (hai kiểu chữ cho hai người nói) hay chữ viết tay cuối video thì các câu đó nghe được mà không có chữ trong DẢI sub ở đáy, nên bị coi là lời hát / nhạc nền và bị bỏ (video 恋爱久了 mất 3 câu đầu + 2 câu cuối). Giờ trước khi bỏ, tool đọc chữ trên CẢ khung hình lúc câu phát (và 0,5-1,5 giây sau, vì chữ hiệu ứng hiện trễ hơn tiếng): có dòng chữ khớp lời nghe được (chữ cố định như tên kênh, dòng chữ dọc không khớp lời nên tự bị loại) thì giữ câu; khớp gần như y hệt thì lấy mặt chữ trên hình, khớp vừa thì giữ chữ Whisper và đánh dấu chữ lệch trong Soát sub. Lời hát thật (không có chữ nào đi cùng) vẫn bị bỏ. Chạy lại video đó: 52 câu (trước 47), đủ cả đoạn đầu và cuối. (`hybridsub.rescue_unseen`)
- [Lõi] Đọc ảnh bìa gắn trong video (ffprobe) không còn vấp chữ Trung trong đường dẫn (đọc kết quả bằng UTF-8).

**Bỏ**
- [Máy tính] Ô *Mỗi lần tải lưu vào thư mục mới đặt theo giờ tải* (thư mục `20261212_1842`) và việc chuyển video từ thư mục giờ cũ sang (8.1.0): giờ tải đã nằm trong tên từng thư mục video. Ô *Lưu vào thư mục con của từng kênh* chỉ còn ở tab 1. (`douyin.batch_folder`, `adopt_old`)
- Dữ liệu cũ: thư mục `20261212_2243` (1 video tải bằng tab 1b) đã chuyển sang kiểu mới `20261212_2243_老姜和小杨_弄花女人的妆_175872`; thư mục kênh của tab 1 giữ nguyên.

## 8.2.1

**Thay đổi**
- [Lõi] **Kiểu sub chữ vàng giống mẫu TikTok hơn** (đo từ ảnh mẫu): chữ **vàng chanh `#F3FA2A`** (trước `#FFE600` ngả cam), **viền đen mỏng** 0,04 lần cỡ chữ (~8% chiều cao chữ hoa, trước 0,11 — dày gấp 3). (`pipeline.YELLOW`, `YELLOW_OUTLINE`)
- [Lõi] **Dải mờ mang màu của cảnh, không thành vệt màu chữ Trung:** trước đây chỉ làm mờ trong đúng dải chữ nên chữ Trung (vàng, viền đen) hoà thành vệt vàng olive / xám đậm. Giờ trước khi làm mờ, tool **tô lại dải bằng màu nội suy từ cảnh quanh dải** (ffmpeg `delogo`), rồi làm mờ có lấy thêm cảnh trên/dưới dải để mịn. Chữ Trung mất hẳn, dải gần như hoà vào hình như sub TikTok. Mép mặt nạ nới thêm 1 độ mềm (dải cao thêm vài px) để đỉnh nét chữ Trung sát mép không ló thành chấm. Áp dụng cho mọi kiểu làm mờ chữ Trung (cả kiểu trắng nền đen khi bật *Làm mờ chữ Trung*). Đã xuất thử 3 video (720p ngang, 1080×1920 dọc, 1922×1080; soát từng câu 41 câu): không câu nào lộ chữ Trung. (`compile.BLUR_CONTEXT`, `BLUR_RADIUS`, `make_mask_ass`)

## 8.2.0

**Thêm**
- [Lõi][Máy tính][Web] **Kiểu sub "Chữ vàng viền đen, làm mờ chữ Trung"** (ô *Kiểu sub*, như sub TikTok hay gặp): không nền đen; chữ Trung bên dưới bị làm mờ thành một dải **rộng bằng cả dòng chữ Trung** (dù câu Việt ngắn); chữ vàng `#FFE600`, viền đen dày 0,11 lần cỡ chữ. Chọn kiểu này thì ô *Nền đen* / *Làm mờ chữ Trung* bị khoá và font tự đổi sang **Oswald đậm** (hoặc Barlow Condensed đậm) nếu máy có; cỡ chữ tự chọn to hơn 20% vì font hẹp. Kiểu cũ (chữ trắng, nền đen) vẫn là mặc định. Dải mờ (và hộp che bám câu) **cao vừa ô 1 dòng chữ Trung**, không theo cỡ chữ Việt, mép mềm mỏng theo cỡ chữ Trung: đo trên 2 video, phần thấy thay đổi cao ~1,25 lần ô chữ Trung (trước gấp 2–3 lần), chữ Trung vẫn bị che hết. (`pipeline.SUB_STYLES`, `vsub_cfg(style=, zh_width=)`)
- [Lõi] **Dải mờ / nền đen luôn che hết chữ Trung mà không quá cao, không dài hết khung:** khi xuất 1 video, tool **đọc ô chữ Trung thật của từng câu** (2 khung trong câu, một lượt ffmpeg, chỉ đọc dải quanh vùng chữ Trung; ~0,75 giây/câu) rồi đặt dải mờ vừa khít ô đó — dài theo câu chữ Trung, KHÔNG theo câu Việt; nền đen (đặt giữa) nới đủ phủ ô chữ Trung kể cả khi lệch. Câu không đọc ra chữ Trung thì theo vị trí ước. Xem thử chỉ đo câu đang xem. Sửa luôn lỗi RapidOCR coi cả dải mỏng (video ngang) là một dòng chữ. Đã xuất thử 2 video (41 câu): không câu nào lộ chữ Trung. (`compile.measure_zh_boxes`) (`BLUR_LINE`, `FEATHER_LINE`)
- [Lõi][Máy tính][Web] **Tự chọn cỡ chữ sub vừa chữ Trung** (ô *Tự chọn vừa chữ Trung* cạnh *Cỡ chữ sub*, bật sẵn): lúc dò vị trí, tool đo thêm **chiều cao thật của 1 dòng chữ Trung** (trung vị các ô chữ, không phải vùng gộp đã nới — vùng đó cao gần gấp đôi vì chữ xê dịch giữa các khung) và tâm dòng. Cỡ chữ Việt chọn sao cho **chữ hoa cao ~62% dòng chữ Trung**, tính theo đúng font đang chọn (Oswald hẹp, chữ hoa thấp hơn Tahoma). Nền đen / dải mờ cao vừa dòng đó, đặt giữa đúng dòng, và **rộng ít nhất bằng câu chữ Trung đang hiện** (ước từ sub Trung đã có, tính cả khi dòng chữ Trung lệch khỏi giữa), nên câu Việt ngắn không làm ló chữ Trung. Dùng cho Xem thử, Xuất, Làm hàng loạt; tự đặt vùng bằng tay thì ước theo ô *Cao*; bỏ tích để tự đặt cỡ chữ. Ví dụ video 1080×1920, chữ Trung 1 dòng cao 4%: cỡ chữ 4,2% (trước 7%). (`compile.line_fit_size`, `zh_line_width`, `_main_row` → `line/mid/cx`)

**Sửa lỗi**
- [Lõi] **Sub Việt tràn ra ngoài đáy khung hình:** câu trong file sub Việt có sẵn dấu xuống dòng (vd *"Thôi, gác tiền qua một bên đi / Cả đời này bạn thật sự muốn gì?"*) thành 2 dòng, đặt giữa dòng chữ Trung sát đáy (95% chiều cao), nên dòng thứ hai bị cắt mất. Giờ khi có vùng chữ Trung, sub Việt **luôn 1 dòng** như chữ Trung: các dòng có sẵn trong 1 câu được gộp lại (2 câu thì chêm dấu chấm); câu chỉ hơi dài thì thu nhỏ nhẹ (tối đa 10%); câu dài hơn thì **tách thành 2 câu hiện nối tiếp nhau** (dài nữa thì 3…), ngắt ưu tiên sau dấu câu (. ? ! rồi dấu phẩy), không nửa nào quá cụt. Các câu tách **chia nhau đúng mốc thời gian của câu gốc** theo số chữ: câu đầu bắt đầu đúng lúc câu gốc bắt đầu, câu cuối kết thúc đúng lúc câu gốc kết thúc, không kéo dài thêm. Câu tách dùng ô chữ Trung đã đo của câu gốc để che. Chữ và nền đen luôn nằm trong khung, cách mép trên/dưới ít nhất 1,2% chiều cao. Không che vùng chữ Trung thì giữ xuống dòng như cũ. Đã xuất thử video 最美好的东西 (1280×720, cả 2 kiểu sub, có cả câu cố tình kéo dài): mọi câu 1 dòng, nằm gọn trong khung, không lộ chữ Trung. (`compile.join_lines`, `split_long`, `split_times`, `FIT_SHRINK`, `EDGE`)
- [Lõi] **Nền đen sau chữ Việt dư nhiều ở trên và dưới chữ:** nền chỉ cần che đúng dòng chữ Trung, không tính phần nới thêm 1,2% chiều cao mỗi đầu lúc dò vị trí; phần đệm theo cỡ chữ giảm từ 0,35 xuống 0,15 lần cỡ chữ. Video 720p, vùng chữ Trung cao 9%: nền từ 64 px còn 48 px, vẫn che kín chữ Trung, dấu tiếng Việt và chân chữ (g, y) vẫn nằm gọn. (`compile.plan_layout`, `REGION_PAD`, `PLATE_PAD`)

## 8.1.0

**Thêm**
- [Lõi][Web] **Ghép nhạc nền khi đăng TikTok:** cột *Nhạc nền* trên Google Sheet (trống = không ghép; `ngẫu nhiên` = bốc một bài trong `media/nhac_nen`, cùng video luôn cùng bài; hoặc ghi tên bài / đường dẫn trong media). Nhạc lặp cho đủ dài, âm lượng `TIKTOK_MUSIC_VOLUME` (mặc định 30%), tiếng gốc giữ nguyên, mờ dần 2 giây cuối, hình không nén lại; ghép ra file tạm, video gốc giữ nguyên. Dòng ghi nhạc không có / thư mục trống thì báo lỗi theo dòng. (`music.py`)
- [Lõi][Web] **Gắn nhạc TikTok từ danh sách âm thanh Yêu thích:** cột *Nhạc TikTok* trên Google Sheet (trống = tiếng gốc; tên bài, không cần dấu, viết tắt được như `3107-2`; nhiều bài cách nhau bằng `|`; `ngẫu nhiên` = bốc một bài trong Yêu thích, cùng video luôn cùng bài). Lúc đăng tool mở *Sounds → Favorites* trong TikTok Studio, bấm nút **+** của bài, chỉnh âm lượng `TIKTOK_SOUND_DB` (mặc định −10 dB) rồi Lưu. Nhạc lấy từ thư viện của TikTok nên không bị tắt tiếng vì bản quyền. Không tìm thấy bài / lỗi thì vẫn đăng với tiếng gốc, ghi rõ vào Ghi chú và tin Telegram. Tool chỉ đọc danh sách, không bao giờ bấm nút Bookmark (sẽ bỏ bài khỏi Yêu thích). (`tiktokpost.add_sound`, `choose_sound`)
- [Máy tính] Tab 1b *Tải video từ link*: mỗi lần bấm **Tải video** lưu vào thư mục mới đặt theo giờ tải `<thư mục lưu>/<nămthángngày>_<giờphút>` (vd `20261212_1842`, giờ 24h); bên trong vẫn chia theo kênh nếu bật. Tắt bằng ô *Mỗi lần tải lưu vào thư mục mới...* (mặc định bật, nhớ lại khi mở tool). (`douyin.batch_folder`)
- [Máy tính] Tab 1b, thư mục theo giờ: video (cùng ID) **đã tải ở một thư mục giờ cũ** trong thư mục lưu thì **chuyển sang thư mục giờ mới**, không tải lại; chuyển kèm sub, ảnh bìa, video thuyết minh và cả thư mục riêng của video (giữ nguyên thư mục kênh). Thư mục giờ cũ trống thì xoá. File đang mở trong trình xem thì để nguyên và tải lại. (`douyin.adopt_old`)
- [Máy tính] Tab 3 *Sub Douyin*, chọn file sub Việt: nếu sub đang dùng **được sửa sau** file định chọn (khác nội dung), tool hỏi lại trước khi ghi đè (mặc định Không) để không mất chỗ đã sửa. (`translate.newer_edit`)

**Thay đổi**
- [Lõi] Bỏ dấu trang trí `~ ～ 〜 ♪ ♫ ♡ ❤ ★ ✨`... ở **chữ phụ đề Việt chèn lên video** và khi **đọc thuyết minh / nghe thử giọng** (giọng không vấp: *"thật~ thật~"* → *"thật thật"*). Câu chỉ toàn dấu thì không chèn, không đọc. File `.srt` của bạn giữ nguyên. (`compile.strip_decor`)
- [Lõi] Đăng TikTok **không tự đổi hashtag** sang gợi ý của TikTok nữa (đã gặp `#hoathinh` → `#hoathinhtrungquoc`): đăng đúng hashtag ghi trong lịch.

**Sửa lỗi**
- [Lõi] **Tải video Douyin bị máy chủ trả nhỏ giọt / đứt giữa chừng** (đã gặp: 14 phút rồi báo *Read timed out*, mất hết phần đã tải): nay đứt hoặc đứng 30 giây thì nối lại và **tải tiếp phần dở** (Range), không tải lại từ đầu; tốc độ dưới 32 KB/s suốt 30 giây cũng nối lại để đổi kết nối; chỉ bỏ cuộc khi 5 lần liên tiếp không nhích thêm được byte nào. Nhật ký báo số MB / tổng và tốc độ mỗi 20 giây. (`douyin.download_file`)
- [Lõi] Hai cửa sổ cùng tải một video (cùng file `.part`) làm hiện hộp lỗi *WinError 32* và dừng cả lượt tải: nay báo lỗi dòng đó ("file tạm đang bị chương trình khác dùng"), các video khác vẫn tải. Máy chủ trả mã 416 (đã đủ / phần dở không khớp) thì nhận là xong hoặc tải lại từ đầu, không nối lại vô ích.

## 8.0.1

**Sửa lỗi**
- [Web] Phân trang bảng *Đăng TikTok* bị gắn nhầm vào bảng của tab 1 nên không hiện: đã chuyển về dưới bảng lịch đăng.
- [Lõi] Chọn hashtag khi đăng: hashtag ngắn (dưới 7 chữ, ví dụ `#hai`) chỉ nhận đúng nó, không đổi sang gợi ý dài hơn khác nghĩa (`#hair`). Hashtag dài vẫn chọn gợi ý cùng gốc nhiều lượt xem nhất.
- [Web][Lõi] Giờ "lấy lịch lúc" và giờ trong lịch sử đã đăng ghi theo giờ Việt Nam (trước lệch 7 tiếng vì container chạy giờ UTC).

**Thay đổi**
- [Web] Tab *Đăng TikTok* gọn lại: bỏ đoạn giới thiệu, bỏ dòng giải thích cạnh nút lấy lịch, bỏ *Tải Excel kèm trạng thái* (trạng thái đã có trên Google Sheet); nút *Lấy lịch từ Google Sheet* nằm cùng hàng với *Bắt đầu chạy lịch*.
- [Web] *Đăng ngay*, *Bắt đầu chạy lịch*, *Tạm dừng lịch* hỏi lại bằng hộp xác nhận trong trang (Đăng ngay hiện rõ dòng, giờ hẹn, tiêu đề + hashtag, video, ai được xem; Enter / Esc = Hủy). Bỏ nút *Xoá lịch* (và API `/api/tiktok/clear`).

## 8.0.0

**Bỏ**
- [Web] Bỏ tab **3. Phụ đề SRT** và tab **7. Extension xem sub Việt** khỏi trang web. Các tab còn lại đánh số lại: 1. Tải kênh Douyin · 1b. Tải video từ link · 2. Ghép video + watermark · 3. Watermark + nền · 4. Video Douyin · 5. Sub Việt + thuyết minh · 6. Đăng TikTok. Phía máy chủ vẫn giữ API tạo phụ đề và API của extension (extension đã cài vẫn dùng được).

## 7.0.0

**Bỏ**
- [Web] Tab 8 bỏ mục *Tạo lịch tự động từ thư mục video* và phần *Tải file mẫu Excel / Tải lên và kiểm tra* (cùng các API `/api/tiktok/template`, `POST /api/tiktok/plan`, `/api/tiktok/make`, `/api/tiktok/made`). Lịch đăng **chỉ lấy từ Google Sheet**. Lõi `tiktokplan.make_plan` vẫn giữ (dùng khi chuẩn bị lịch ngoài web).

**Thêm**
- [Web] Bảng trạng thái tab 8 **chia trang, 10 dòng một trang** (Đầu / Trước / số trang / Sau / Cuối / *Tới video sắp đăng*); lần đầu mở sẵn trang có video sắp đăng, tự làm mới vẫn giữ trang đang xem.

## 6.8.1

**Thay đổi**
- [Web] Tab 8 thêm nút **Kiểm tra đăng nhập TikTok**: mở TikTok Studio (không đăng gì), vào được trang đăng video là đã đăng nhập; dòng trạng thái ghi *ĐÃ / CHƯA đăng nhập* kèm giờ kiểm tra, tự cập nhật sau mỗi lần đăng nhập / đăng video / lịch tạm dừng vì chưa đăng nhập.
- [Web] Tab 8 bỏ nút *Thử Google Sheet* (đã có *Lấy lịch từ Google Sheet*). Khung *Màn hình Chrome* ghi rõ: màn hình đen là lúc không có việc nào mở Chrome (bình thường; đăng nhập TikTok xong Chrome tự đóng).
- [Lõi] Telegram: báo rõ khi `TELEGRAM_CHAT_ID` là số của chính bot (phần đầu token) hoặc không phải dãy số; lỗi "chat not found" chỉ cách lấy Id qua @userinfobot.

## 6.8.0

**Thay đổi**
- [Lõi][Web] Tab 8 **lấy lịch thẳng từ Google Sheet**, không cần tải file Excel lên: server tự lấy lại 5 phút một lần (và khi bấm *Bắt đầu chạy lịch* / *Lấy lịch từ Google Sheet*); sửa tiêu đề, hashtag, giờ đăng, ô *Tự động đăng* trên Sheet là đủ. Đang đăng dở thì để lần sau; Sheet lỗi thì chạy tiếp theo lịch đang có. Ô *Trạng thái* đang là *Lỗi khi đăng* / *Lỡ giờ* được giữ nguyên (xoá ô đó để đăng lại). Chưa nối Sheet thì vẫn tải file lên như cũ. Apps Script thêm phần `list` (phải dán lại và triển khai phiên bản mới). (`tiktokplan.plan_from_rows`, `sheetreport.rows`)

## 6.7.1

**Sửa lỗi**
- [Web] *Mở màn hình Chrome* báo "Failed to connect to server": noVNC bản mới nối tới `/novnc/websockify` (thư mục tĩnh `/novnc` nhận trước và trả 403). Server nhận cả `/websockify` lẫn `/novnc/websockify`; x11vnc bị tắt thì tự bật lại.

## 6.7.0

**Thêm**
- [Lõi][Web] Tab 8 **Tạo lịch tự động từ thư mục video**: chưa có tiêu đề / hashtag thì tool lấy tiêu đề gốc Douyin của từng video (file `.txt` / `.json` cạnh video, rồi file báo cáo kênh `bao_cao_*.xlsx` trong thư mục, không có thì tên file; bỏ dấu `@`), dịch sang tiếng Việt, đổi hashtag gốc sang hashtag tiếng Việt, cộng hashtag chung, xếp giờ đăng theo các giờ trong ngày bạn chọn (hoặc khoảng giờ, ví dụ `18:45-19:15`: mỗi ngày bốc ngẫu nhiên một phút); nạp luôn vào bảng (chưa chạy) và tải về được file Excel để sửa. Bỏ qua video đã đăng. (`tiktokplan.make_plan`)
- [Lõi] File lịch có thêm cột không bắt buộc *Tiêu đề gốc* (chỉ để đối chiếu).
- [Lõi] Tạo lịch: tiêu đề trùng nhau được đánh số *P1, P2, P3...* theo thứ tự đăng.
- [Lõi][Web] Khi gõ hashtag trên TikTok Studio, tool chọn gợi ý có **nhiều lượt xem / bài đăng nhất** cùng gốc chữ đã gõ (không đọc được số thì giữ như đã gõ); hashtag đã chọn ghi vào *Ghi chú* và tin Telegram. (`tiktokpost.pick_tag`)

- [Lõi][Web] Tab 8 **ghi kết quả vào Google Sheet** lịch đăng (cột *Trạng thái*, *Ghi chú*) qua Google Apps Script dán sẵn (`douyin_core/apps_script_lich_tiktok.gs`); cấu hình `TIKTOK_SHEET_URL`, `TIKTOK_SHEET_SECRET`; nút *Thử Google Sheet*. (`sheetreport.py`)
- [Lõi][Web] Cột **Tự động đăng** (ô tích) trong lịch: bỏ tích thì không đăng dòng đó (trạng thái *Không đăng*, báo Telegram ⏭); nối Google Sheet thì ngay trước giờ đăng tool hỏi lại ô trên Sheet (bỏ / tích lại lúc nào cũng được). `report.write_xlsx` ghi được ô đúng/sai.
- [Lõi][Web] **Ảnh bìa khi đăng TikTok:** tự tìm `thumbnails/<tên video>.png` và tải lên làm bìa (`tiktokplan.find_cover`, `tiktokpost.set_cover`); không đặt được thì vẫn đăng và ghi chú lại.
**Thay đổi**
- [Lõi] Hashtag trong lịch đăng viết **không dấu** (`#HoatHinh`, `#ChuaLanh`).

**Thay đổi**
- [Web] Cột *Thư mục video* nhận cả đường dẫn đầy đủ trên máy chủ (`/media/mos/PhotoStorage/...`, biến `HOST_MEDIA_PATH` trong docker-compose tự lấy từ `MEDIA_PATH`).

## 6.6.0

**Thêm**
- [Lõi][Web] Tab mới **"8. Đăng TikTok"**: đăng video lên trang TikTok của bạn theo lịch trong file Excel (thời gian đăng, tiêu đề, hashtag, thư mục video, ai được xem). Có file mẫu, kiểm tra từng dòng trước khi chạy, tới giờ server tự đăng bằng Chrome trên màn ảo (đăng nhập TikTok một lần qua noVNC), ghi trạng thái ra lại Excel, nhớ video đã đăng, quá 60 phút thì *Lỡ giờ* (không đăng dồn), có *Đăng ngay*. Đọc .xlsx không cần thư viện ngoài. (`tiktokplan.py`, `tiktokpost.py`, `report.read_xlsx`, `web/src/tiktok.py`)
- [Lõi][Web] Tab 8 **báo kết quả về Telegram**: đăng xong, lỗi (kèm ảnh màn hình), lỡ giờ, lịch tạm dừng; nút *Gửi thử Telegram* (tìm luôn số chat). Cấu hình `TELEGRAM_BOT_TOKEN`, `TELEGRAM_CHAT_ID` trong `.env`; token không bao giờ ghi ra nhật ký. (`telegram.py`)
- [Lõi][Máy tính] Tab mới **"6. YouTube / TikTok"**: dán link từng video YouTube / TikTok (kể cả youtu.be, shorts, link rút gọn vm.tiktok.com), chọn chất lượng, tải về `.mp4` kèm ảnh bìa gắn sẵn, tiêu đề + link gốc ghi vào `.txt`; video đã có thì bỏ qua, một video lỗi không chặn các video khác; có thể tự gửi lên server. Dùng yt-dlp (tự cài lần đầu, nút *Cập nhật yt-dlp*). Cửa sổ nhỏ nhất tự nới vừa 7 nút tab. (`ytdl.py`)
- [Lõi][Máy tính][Web] **Ảnh bìa giống video gốc:** tải về là gắn đúng bìa Douyin vào trong file MP4 (Explorer, web hiện đúng bìa) và vẫn lưu file PNG; bản gắn sub / thuyết minh / ghép từ **một** video giữ nguyên bìa đó. Video đã tải từ trước: tải lại là được gắn bìa, không tải lại video. Web lấy ảnh thu nhỏ từ bìa gốc. (`cover.py`)
- [Lõi][Máy tính] **Gửi qua SSH (cổng 22)**, cách mặc định ở tab 5: chỉ cần IP server, ghi thẳng vào ổ video, server không phải cài thêm gì; đăng nhập bằng khóa SSH (nút **Cài khóa SSH**), tool không lưu mật khẩu. (`sshupload.py`)
- [Lõi][Máy tính][Web] **Gửi video lên server:** tab mới **"5. Lên server"** ở bản máy tính gửi video kèm thumbnail lên máy chủ (qua SSH, hoặc qua địa chỉ trang web), mặc định vào thư mục `video_le` (chọn được thư mục khác), giữ nguyên thư mục kênh; đứt mạng thì gửi tiếp, file server đã có thì bỏ qua. Ô **Tải xong tự gửi lên server** ở tab 1 / 1b. Gửi qua web thì chia khúc 8 MB, đăng nhập bằng **mã tải lên** lấy ở web (tab 1b, mục *Gửi video từ tool máy tính*); mã chỉ gửi file được, không vào được chỗ nào khác. (`upload.py`, `desktop/len_server.py`, `/api/up/*`)
- [Lõi][Máy tính] Tab 1: bấm tên cột số liệu để sắp xếp (cao → thấp, bấm lại: thấp → cao); **lọc theo năm đăng và mức like** (≥ 5k, ≥ 10k, ≥ 20k hoặc tự nhập; chỉ hiện video khớp, tự tích video chưa tải; hàng **Điều kiện lấy** nằm ngay trên *Lấy danh sách video*, đặt trước khi lấy thì áp luôn và *Số video tối đa* đếm video khớp); **bấm vào tiêu đề để chép**, chuột phải để chép tiêu đề / link nhiều dòng.
- [Lõi][Máy tính] Tab 1: bảng danh sách đầy đủ: **Like, Bình luận, Lưu, Chia sẻ, Dài, Tiêu đề, Hashtag gốc, Hashtag tiếng Việt** (cột View chỉ hiện khi Douyin có trả số), dòng **tổng hợp** dưới bảng (tổng số liệu, hashtag dùng nhiều) và nút **Xuất báo cáo Excel** (3 trang: Video, Hashtag, Tổng hợp; đúng các dòng đang hiện). **Dịch hashtag** bằng Google, hoặc *Chép để tự dịch* → *Dán bản dịch* khi Google chặn; *Sửa bản dịch...*; bấm ô hashtag để chép. Bản dịch được nhớ trong `hashtags.json`.

**Thay đổi**
- [Lõi][Máy tính][Web] **Sub khớp sub gốc đối chiếu giọng đọc với chữ trên hình:** sửa chữ máy đọc nhầm vì phông trang trí (儿/八, 见/贝, 兄/只...) khi giọng đọc nghe ra đúng chữ đó. Cách sửa dựa trên xác suất từng ký tự của PaddleOCR và cách đọc của hai chữ (khác âm mới sửa), nên áp được cho cặp chữ chưa từng gặp; không có PaddleOCR GPU (bản web) thì chỉ sửa các cặp đã biết. Trên Windows, chữ phồn thể lẻ trong sub giản thể được đổi về giản thể. Chỗ còn chưa chắc được đánh dấu **Nghi đọc sai chữ** trong Soát sub, có nút *Bỏ đánh dấu* (`hanzi.py`, `<sub>.nghi.json`). Bỏ câu Whisper chỉ nghe trùng câu sub bên cạnh hoặc nghe ra từ nhạc / tiếng ồn; nhật ký liệt kê từng chỗ. (`hardsub.fix_by_voice`, `hardsub.clean_spans`)
- [Lõi][Máy tính] Sub khớp sub gốc **chỉ lấy câu có chữ trên hình (bỏ lời hát, nhạc nền)**, tự làm; câu bị bỏ được ghi vào nhật ký. (`hybridsub.drop_unseen`)
- [Máy tính] Tab 3: bỏ ô tích *Tự dò vị trí chữ Trung khi xem thử / xuất*: nay luôn tự dò; chỉ khi bạn tự sửa hai ô vị trí thì tool dùng số đó cho video đang chọn.
- [Lõi][Máy tính] Soát sub: chọn câu là **hiện ngay khung hình** (lấy ở luồng nền, không khựng; bỏ nút *Xem khung hình*); **chuột phải vào ảnh** để lưu vào thư mục video hoặc sao chép ảnh. (`review.save_frame`)
- [Lõi][Máy tính] Soát sub: **sửa được chữ Tiếng Trung** ngay trong cửa sổ (giữ `.bak`, giữ mốc giờ); chưa dịch vẫn thấy câu bị đánh dấu nghi đọc sai. (`review.save_zh`)
- [Máy tính][Web] Bỏ ô **Tải kèm thumbnail PNG**: nay luôn tải thumbnail.
- [Lõi][Máy tính][Web] **Tên video ngắn:** `<ngày>_<ID>_<tên truyện>` (ví dụ `20260807_7671151749335355750_水莽鬼`) thay vì chép cả tiêu đề; tiêu đề đầy đủ, hashtag và link gốc ghi vào `<tên>.txt` cạnh video. Video tải từ trước được **rút tên cùng cả bộ file** (sub, bản .bak, ảnh thẻ mở đầu, ảnh đã dịch, thumbnail, video đã xuất) khi làm việc với nó ở tab 3 / 4, hoặc bấm **Rút gọn tên video, sub và ảnh** ở tab 3; có file đang mở thì giữ nguyên toàn bộ tên cũ.
- [Web] Xoá video trên web thì xoá luôn thumbnail đi kèm.
- [Máy tính] Soát sub: khung hình lớn hơn (bấm vào hình để phóng to, đổi câu thì hình đổi theo); chép được tiếng Trung (bôi đen, nút *Chép*, Ctrl+C hoặc chuột phải trên bảng, chép cả loạt câu đang hiện); mỗi câu có dòng giải thích vì sao bị báo.

**Sửa lỗi**
- [Lõi][Máy tính][Web] **Video có sub trên hình mà báo "không thấy sub cứng"** (video ngắn, sub chỉ hiện vài lúc, chữ nhỏ): nay tìm dải sub bằng khung hình đúng lúc có lời, đối chiếu chữ với lời. Tự dò vị trí chữ Trung khi xuất (và nút *Tự dò*) dùng sub Trung đã có nên cũng tìm ra. (`compile.detect_cn_region(hints=...)`, `pipeline.find_region`)
- [Lõi] Cảnh báo lệch số câu giữa sub Trung và sub Việt lúc xuất không hiện với video đã gom vào thư mục riêng.
- [Lõi][Máy tính][Web] **Dòng sub dài bị mất chữ ở hai đầu** khi đọc chữ trên hình (tool chỉ đọc phần giữa, theo bề ngang dò trên vài khung mẫu): nay đọc gần hết bề ngang; chữ lẻ ngoài rìa (watermark) và chữ trang trí lệch dòng vẫn bị bỏ. Đọc chữ trên GPU chậm hơn: thường khoảng 10–50%, có lần đo gần gấp đôi.
- [Lõi][Máy tính][Web] Thanh tiến độ dừng lưng chừng sau khi lấy danh sách kênh (kênh báo nhiều video hơn số lấy được, ví dụ 18/22): làm xong thì thanh đầy 100%.
- [Lõi] Soát sub báo "Dài, đọc không kịp" sai: trước chỉ chia số ký tự cho thời gian chữ hiện. Nay tách hai việc: **Giọng đọc không kịp** (tính theo thời gian giọng đọc đo thật, kể cả khoảng lặng tới câu sau) và **Chữ hiện nhanh** (người xem khó đọc kịp). Cả hai đều chỉ xét câu tiếng Việt.

## 6.5.0

**Thêm**
- [Lõi] Xuất video **tự dùng phần cứng**: card NVIDIA (NVENC) nếu chạy được; không thì chip đồ họa Intel (Quick Sync) cho khung từ 720p trở lên; còn lại CPU. Phần cứng lỗi thì tự làm lại bằng CPU. Đo trên máy phát triển với 1080p: nhanh hơn khoảng 16%, file to hơn khoảng 14%.
- [Lõi][Máy tính] **Soát sub** (tab 3): bảng Trung / Việt từng câu, lọc câu có vấn đề (thiếu, trống, không phải chữ, còn chữ Trung, dài đọc không kịp), sửa tại chỗ, xem khung hình, lưu `.vi.srt` (giữ `.bak`). (`review.py`, `desktop/soat_sub.py`)
- [Lõi][Máy tính] Tab **"4. Làm hàng loạt"**: chọn nhiều video hoặc cả thư mục → *Chuẩn bị tất cả* (gom thư mục, tạo sub Trung, cắt ảnh thẻ, dịch) → soát → *Xuất tất cả*. Một video lỗi thì làm tiếp video sau; Google chặn thì thôi gửi. (`batch.py`, `desktop/hang_loat.py`)
- Bộ **kiểm thử** trong `tests/`; bấm `Chay kiem thu.bat` để chạy (không cần mạng, không đụng dữ liệu thật).
- [Máy tính] Nút **Dịch sang tiếng Việt (Google)** ở Bước 1 tab "3. Sub Douyin": dịch sub tiếng Trung thành `.vi.srt` ngay trong tool, báo các câu còn chữ Trung hoặc không phải chữ. Lời thoại được gửi lên Google.
- [Lõi][Web][Máy tính] Câu sub Việt **không phải chữ** (chỉ ♪, ký hiệu, thẻ định dạng hoặc bỏ trống) thì không chèn phụ đề, không thuyết minh, giữ nguyên hình và tiếng gốc; báo chi tiết số câu, mốc giờ, nội dung. Cả file không có chữ thì không xử lý.
- [Lõi][Máy tính] Tab "1b" **tải kèm thumbnail PNG** (theo ô *Tải kèm thumbnail* ở tab 1, bật sẵn). Gom video ở tab 3 thì thumbnail đi theo (`<tên>_thumbnail.png`); tải lại link của video đã gom thì thumbnail được thêm vào cạnh video.
- [Lõi][Web][Máy tính] Ảnh thay thẻ chữ mở đầu: tự **xóa dấu ✦** (dấu Gemini đóng ở góc dưới bên phải ảnh) khi chèn vào video. File ảnh của bạn không bị sửa. Máy tính luôn bật; bản web có ô tích (bật sẵn).
- [Lõi][Máy tính] Tab "3. Sub Douyin": **mỗi video một thư mục** `<ngày đăng>_<tên truyện>_<6 số cuối ID>`. Video được chuyển vào đó cùng phụ đề Trung / Việt, ảnh thẻ gốc, ảnh đã dịch và video xuất, không có thư mục con; file cũ ở `subtitles/`, `the_chu/`, `sub_viet/` được chuyển theo. Tab 1 / 1b vẫn nhận là đã tải. (`douyin_core/workspace.py`)
- [Lõi][Web][Máy tính] Tab "1b. Tải video từ link": hiện **kênh đăng video** (tên kênh, ID kênh, username, link trang kênh). Nút **Xem tên kênh** (không tải gì) và **Tải cả kênh này** (điền link sang tab 1).
- [Lõi][Web][Máy tính] Tab 1 và 1b: tải vào **thư mục con của từng kênh** `<tên kênh>_<ID kênh>_<username>` (mặc định bật, tắt được). Video đã tải trước đó được nhận ra, không tải lại, không bị dời. Kênh đổi tên vẫn dùng lại thư mục cũ (nhận theo ID kênh). Thư mục quá sâu trên Windows thì tiêu đề trong tên file được rút ngắn.
- [Web] Danh sách video của một thư mục gồm cả video trong thư mục kênh bên trong; khách xem được video trong thư mục kênh nằm trong thư mục công khai; thông báo "Em bé" tính cả thư mục kênh. Tab 1 để trống tên thư mục thì mỗi kênh có thư mục riêng ngay trong media.
- [Máy tính] Khi tạo sub ở Bước 1 (cả "Tạo sub tiếng Trung" lẫn "Tạo sub khớp sub gốc"), tool **dò luôn thẻ chữ Trung mở đầu** và điền sẵn giây vào thẻ "Thẻ chữ mở đầu", khỏi bấm "Tự dò" riêng. Máy tính luôn bật.
- [Máy tính] Đường dẫn **ảnh thẻ gốc đã lưu** hiện ở Bước 1 và thẻ "Thẻ chữ mở đầu", bấm vào để mở thư mục.
- [Máy tính] Bước 3: video có thẻ chữ mở đầu mà chưa chọn ảnh thì có dòng báo màu cam (bấm để chọn ảnh), và **khi xuất tool hỏi có thay không** (Yes: chọn ảnh rồi xuất / No: giữ nguyên / Cancel: chưa xuất). Video chưa dò lần nào thì được dò ngay lúc xuất.
- [Máy tính] Dò ra thẻ chữ mở đầu thì **cắt luôn ảnh thẻ gốc** (giữ nguyên độ phân giải video, lưu trong thư mục `the_chu/` cạnh video). Bạn chỉ việc dịch chữ Trung trên ảnh đó sang tiếng Việt rồi chọn nó làm "Ảnh thay thế" — kích thước khớp sẵn, dán vào là vừa khung. Ảnh đã có thì không bị ghi đè khi dò lại.

**Thay đổi**
- [Máy tính] Dọn lại giao diện cho gọn, dễ nhìn:
  - Cửa sổ tự vừa màn hình (không còn bị tràn xuống dưới thanh taskbar), **nhớ cỡ, vị trí và tab** của lần dùng trước.
  - Tab nào dài hơn cửa sổ thì có **thanh cuộn** (lăn chuột được), không bị cắt mất nút ở cuối.
  - Nút chính của mỗi tab (Lấy danh sách, Tải video, Render, Xuất sub...) tô **nền tím** cho nổi, mờ đi khi đang chạy.
  - Tab "3. Sub Douyin" gộp phần tùy chỉnh (phụ đề / thẻ chữ mở đầu / thuyết minh) vào **3 thẻ nhỏ**, thẻ đang chọn tô nền tím giống thanh tab trên; thẻ "Thẻ chữ mở đầu" hiện dấu ✔ và báo ngay cạnh nút xuất khi đã chọn ảnh.
  - Nút **Phóng to / Thu nhỏ nhật ký** để xem log dài hơn khi cần.

- [Lõi][Web][Máy tính] Mức tiếng gốc giữ lại khi đọc thuyết minh: mặc định **20%** (trước là 10%). Vẫn chỉnh được ở ô "Giữ lại tiếng gốc khi đang đọc (%)".

**Cập nhật trên server:** như thường (`git pull && docker compose build && docker compose up -d`).

## 6.4.0

**Thêm**
- [Lõi][Web][Máy tính] Thay **thẻ chữ Trung mở đầu** (nền đen, chữ sáng) bằng ảnh của bạn (`.jpg` `.png` `.webp`). Tool tự dò thẻ hiện từ giây nào đến giây nào trong 90 giây đầu, giữ hiệu ứng mờ vào / mờ ra, che luôn phụ đề trong đoạn đó; dò không đúng thì điền giây bằng tay. Chỉ thuyết minh mà có ảnh thì hình được dựng lại.
- [Lõi] `introcard.py` (dò thẻ chữ, chuẩn bị ảnh); `compile.run_compile` nhận `cfg["intro"]`.
- [Web] `POST /api/sub/card` (chỉ quản trị): dò thẻ chữ và trả khung hình tìm được.

**Thay đổi**
- [Web][Máy tính] Phụ đề Việt: cỡ chữ mặc định **7%** (trước là 8%); font mặc định **Tahoma nét thanh**, không đậm (máy tính trước là Segoe UI đậm; bản web cần máy chủ có file font, chưa có thì dùng DejaVu Sans thanh).
- [Lõi][Web] Thư mục font tự thêm `data/fonts/`: chép `tahoma.ttf` (thêm `tahomabd.ttf` nếu muốn có bản đậm để chọn) từ `C:\Windows\Fonts` vào đó. Chưa có thì tab 6 báo.

**Sửa lỗi**
- [Lõi] Phụ đề Việt xuống hàng quá sớm (còn dư chỗ vẫn đẩy một chữ xuống dòng dưới): bề rộng chữ bị đo lớn hơn thực tế khoảng 20%.

**Cập nhật trên server:** `git pull && docker compose build && docker compose up -d`, rồi chép file font (xem `docs/HUONG_DAN.md`).

## 6.3.0

**Thêm**
- [Web] Extension Chrome / Edge (bản thử, thư mục `extension/`): mở một video trên douyin.com, bấm **Sub Việt**, máy chủ tải video, đọc sub chữ Trung in sẵn trên hình, dịch rồi extension hiện tiếng Việt đè lên đúng dải chữ. Sub về dần theo từng đoạn; máy chủ chưa kịp thì video tạm dừng chờ (tắt được trong Cài đặt). Video đã dịch được lưu ở `data/app/livesub/`.
- [Web] Tab "7. Extension xem sub Việt": tải extension dạng `.zip` (điền sẵn địa chỉ máy chủ), xem / chép / đổi mã truy cập. Extension chỉ dùng mã này và chỉ gọi được `/api/ext/ping`, `/api/ext/sub`, `/api/ext/stop`.
- [Lõi] `livesub.py`: đọc + dịch video theo từng đoạn. `hardsub.ocr_cues` đọc được một đoạn của video (`start`, `length`).

**Thay đổi**
- [Lõi] Lồng thuyết minh: tiếng gốc giữ nhỏ tới **hết câu thoại gốc** (theo mốc phụ đề), không bật to lại khi giọng Việt đọc xong sớm. Câu không được đọc (trống, chưa dịch) thì tiếng gốc giữ nguyên.
- [Lõi][Web][Máy tính] Mức tiếng gốc giữ lại khi đọc: mặc định **10%** (trước là 30%). Ô đổi tên thành "Giữ lại tiếng gốc khi đang đọc (%)", chọn 5 nếu muốn nhỏ hơn.

**Cập nhật trên server:** `git pull && docker compose build && docker compose up -d` (phải build lại vì có thư mục mới `extension/`).

## 6.2.2

**Sửa lỗi**
- [Lõi] Tải model Whisper `tiny` / `base` / `small` / `medium` báo `lỗi mạng (HTTP 404)` rồi thất bại: tool hỏi nhầm bộ file của `large-v3`. Lỗi gặp trên máy không có card NVIDIA, kể cả bản web (*Tạo phụ đề SRT*, *Tạo sub khớp sub gốc*). Phần đã tải được giữ lại, không tải lại.
- [Lõi] Trên Hugging Face thiếu file thì báo ngay, không thử lại vô ích.

## 6.2.1

**Sửa lỗi**
- [Web] Bấm **Tạo sub khớp sub gốc** không có gì xảy ra trên server: Cloudflare đã đệm file giao diện cũ ở địa chỉ `?v=6.2.0`. Đổi số phiên bản để trình duyệt nạp file mới; mã chức năng không đổi.

## 6.2.0

**Thêm**
- [Web] Tab "6. Sub Việt + thuyết minh": nút **Tạo sub khớp sub gốc (Whisper + OCR)** cho video trên server hoặc tải từ máy lên, chọn được model nghe giọng; xong thì tải file `.srt` tiếng Trung về máy. Chọn lại video đã làm thì hiện sẵn file; tạo lại thì có hỏi, bản cũ giữ `.bak`. Server không có card NVIDIA nên chạy Whisper + RapidOCR bằng CPU (video 47 giây, model `large-v3`, mất 1 phút 30 giây trên máy phát triển).
- [Lõi] `pipeline.zh_sub`, `pipeline.zh_srt_path`: bản máy tính và bản web dùng chung.

**Thay đổi**
- [Máy tính] Nút *Tạo sub khớp sub gốc* gọi `pipeline.zh_sub`; nhật ký ghi tên bản `.bak` được giữ lại.

**Sửa lỗi**
- [Web] Tab 6: tải video từ máy lên nay hiện % ngay tại tab này (trước đó chữ % ghi sang tab 4 nên không thấy).
- [Web] Tab 6 trên điện thoại không còn tràn ngang khi máy chủ chưa có giọng đọc.

## 6.1.0

**Thêm**
- [Lõi][Máy tính][Web] **Nền đen bo góc sau sub Việt**, ôm sát chữ của từng câu; ô *Nền đen sau chữ (%)* chỉnh độ đậm, mặc định **100**, đặt **0** để không vẽ nền.
- [Máy tính][Web] Ô tích **Làm mờ chữ Trung** (Sub Douyin, tab web số 6).
- [Lõi] `compile.ass_scale`, `compile.ass_round_rect`; `pipeline.vsub_cfg(..., bg=100, blur=False)`; kiểu khung che mới `"none"` (không làm mờ).

**Thay đổi**
- [Máy tính][Web] Sub Việt **mặc định không làm mờ chữ Trung** nữa, vì nền đen đã che. Muốn nền trong mờ (ví dụ 75) thì tích *Làm mờ chữ Trung* để chữ Trung không hiện xuyên qua.

**Sửa lỗi**
- [Lõi][Máy tính] Xuất lại video khi file cũ đang mở (VLC, trình xem video) báo `[WinError 5] Access is denied` và mất bản vừa xuất. Nay tool **đóng trình xem video đang mở file đó rồi ghi đè** (hộp thoại *Ghi đè?* nói rõ sẽ đóng chương trình nào).
- [Lõi] **Không ghi đè khi file còn đang mở.** Chương trình khác (không phải trình xem video) đang mở: tool báo tên chương trình và chưa làm; nếu bị mở giữa chừng thì chờ bạn đóng rồi mới lưu (bấm **Dừng** để thôi, video mới nằm ở file `.part.mp4`).
- [Lõi] Ghép / chèn sub ghi ra file tạm `.part.mp4` rồi mới thay file cũ: bấm **Dừng** hoặc lỗi giữa chừng không làm mất video đã có.
- [Lõi] Mới: `openfiles.py` (`is_open`, `users`, `close_players`, `require_closed`, `finish_file`).

## 6.0.0

**Bỏ**
- [Máy tính] Tab "3. Phụ đề SRT" (đã có tab Sub Douyin). Bản web vẫn giữ tab Phụ đề SRT.
- [Máy tính] Bước dịch cũ trong Sub Douyin (Google, API Claude, dán qua chat) và [Lõi] `chatflow.py`. Dịch ở ngoài rồi đưa file `.vi.srt` vào.

**Thêm**
- [Web] Tab "6. Sub Việt + thuyết minh": chọn video trên server hoặc tải từ máy lên, tải lên file `.vi.srt`, che chữ Trung + chèn sub Việt (xem thử 1 khung), lồng thuyết minh, tải video về. Giọng đọc lấy từ `data/models/tts` trên server (cần `docker compose build` để cài `piper-tts`).
- [Máy tính] **Kéo thả** video / file `.srt` vào cửa sổ (`tkinterdnd2`, file `.bat` tự cài).
- [Máy tính] Tên file sub (số câu, giờ tạo) hiện ngay dưới hàng nút Bước 1, có icon **✕** để xóa (giữ `.bak`); tên video đã xuất hiện dưới hàng nút Bước 2; bấm tên để mở thư mục.
- [Máy tính] Cảnh báo đỏ khi sub Trung và sub Việt **lệch số câu** (kèm mốc giây thiếu); file `.srt` toàn chữ Trung thì hỏi lại trước khi dùng làm sub Việt.
- [Máy tính][Web] Chọn **font chữ** cho sub Việt (máy tính chọn thêm được file `.ttf`, kiểm tra đủ chữ tiếng Việt).
- [Máy tính] Nút **Xóa nhật ký**.
- [Web] Tab 3: hiện tên các file sub vừa tạo ngay dưới nút, bấm để tải về.
- [Lõi] `pipeline.vsub_cfg`, `pipeline.sub_video`, `compile.sub_fonts`, `compile.srt_mismatch`.

**Thay đổi**
- [Máy tính] Tab đổi tên thành **3. Sub Douyin**, còn 2 bước: 1. sub tiếng Trung và chọn file `.vi.srt`; 2. xuất video với 3 nút **Xuất sub + thuyết minh** / **Chỉ sub** / **Chỉ thuyết minh**.
- [Lõi] Làm cả sub lẫn thuyết minh thì ra MỘT file `<tên>_vi_thuyetminh.mp4` (cả bản web).
- [Máy tính][Web] Mặc định: watermark tắt, cỡ chữ sub 8%, tiếng gốc khi đang đọc 30%; máy tính dùng font Segoe UI đậm.
- [Máy tính] Mở lại tool, Sub Douyin chỉ nhớ đường dẫn video; các lựa chọn khác về mặc định.

**Sửa lỗi**
- [Lõi] "Tạo sub khớp sub gốc" quét OCR **cả video**. Trước đó chỉ quét trong khoảng Whisper nghe thấy tiếng, nên đoạn có sub trên hình mà Whisper không nghe ra (mở đầu có nhạc) bị mất câu.
- [Máy tính][Web] Xem thử / xuất sub tự dò vị trí chữ Trung (bỏ tích được để đặt tay), tránh chữ Trung lộ ra trên sub Việt.

## 5.19.0

**Thêm**
- [Lõi] `hardsub.py`: đọc phụ đề CỨNG trên hình bằng OCR (PaddleOCR PP-OCRv5 server chạy GPU, không có thì RapidOCR) để lấy đúng mốc và mặt chữ của sub gốc; `merge_spans_ocr` ghép với câu Whisper nghe được (câu nào OCR không đọc được thì dùng chữ Whisper).
- [Lõi] `subtitles.whisper_spans`: lấy mốc thời gian + chữ Whisper không ngắt câu theo độ dài.
- [Lõi] `hybridsub.run_hybrid`: faster-whisper (đủ câu, mốc thời gian) + PaddleOCR (mặt chữ) ở hai tiến trình riêng; có Dừng.
- [Máy tính] Tab "Sub Douyin", bước 1: nút "Tạo sub khớp sub gốc (Whisper + OCR)" (ghi đè sub tiếng Trung, bản cũ giữ .bak).
- [Lõi] `chatflow.py`: dịch phụ đề bằng chat AI ở ngoài (chat.deepseek.com...) bằng cách dán qua lại, KHÔNG cần API key và không dùng token đăng nhập: xuất khối câu lệnh + câu cần dịch, nhận câu trả lời lộn xộn (khối mã, `1.`, dấu `｜`), nhớ phần đã dịch, đủ câu thì ghi `.vi.srt` giữ nguyên mốc thời gian.
- [Máy tính] Tab "Sub Douyin", bước 2: khung "Dịch bằng chat AI" với MỘT nút "Nhập trả lời + chép khối kế tiếp" (lần đầu chép khối đầu; các lần sau nhập câu trả lời đang nằm trong bộ nhớ tạm rồi chép luôn khối kế; đủ câu thì ghi `.vi.srt`).
- [Web] Tab "1b": lựa chọn **Chỉ tải về máy này (không lưu trên server)** ở ô "Lưu vào thư mục": máy chủ tải video vào thư mục tạm, trình duyệt tự lưu về máy bạn; không lưu vào thư mục media, không dịch/ghi tiêu đề, file tạm tự xoá sau 30 phút (hoặc khi khởi động lại).
- [Lõi] `voiceover.py`: lồng thuyết minh tiếng Việt từ `.vi.srt` bằng giọng đọc Piper chạy trên máy (cặp `<tên>.onnx` + `.onnx.json`, mặc định ở thư mục `tts-model` cạnh dự án, đổi bằng `DOUYIN_TTS_DIR`): câu dài thì tăng tốc tối đa 1,35 lần, không đọc chồng, giảm tiếng gốc khi đọc, giữ nguyên hình.
- [Máy tính] Tab "Sub Douyin", **Bước 4: Lồng thuyết minh** (chọn giọng, nghe thử, mức tiếng gốc, lồng lên video đã chèn sub nếu có) -> `sub_viet/<tên>_thuyetminh.mp4`.
- [Máy tính] Sửa chú thích Bước 1 bị cắt bên phải.
- [Tool riêng] `tools/sub_hybrid.py` (dòng lệnh, gọi `run_hybrid`): ghi thêm `.whisper.srt` và `.so_sanh.txt` để so sánh.

- [Lõi] Tự chọn thiết bị: có card NVIDIA thì Whisper + PaddleOCR chạy GPU, không có thì Whisper CPU + RapidOCR (CPU); nhật ký ghi rõ tên card hoặc CPU. Đo trên đoạn 75 giây: GPU 28 giây, CPU 110 giây, 33/34 câu giống hệt.

**Thay đổi**
- [Lõi] RapidOCR cho dải sub mỏng giới hạn cạnh dài 960px (`get_ocr_engine(strip=True)`): nhanh gấp ~6,7 lần trên CPU.
- [Lõi] Chỉ dùng MỘT bộ RapidOCR chung cho cả tiến trình (`compile.get_ocr_engine`); `detect_cn_region` nhận thêm bộ đọc chữ tuỳ chọn.

## 5.18.0

**Thêm**
- [Web] Thư mục `VocabImage Studio`: khách xem và tải được; bấm tải có hộp chọn watermark, điền sẵn `@VocabImage Studio`.

## 5.17.0

**Thêm**
- [Web] Tab "1b": nút "Dán" thay ô link bằng nội dung đang sao chép (xoá chữ cũ).

## 5.16.1

**Sửa lỗi**
- [Web] Tab "1b": bấm "Tải video" thì nút đổi ngay thành "Đang gửi..." (trước đây mạng chậm thì không thấy gì); quá 30 giây hoặc mất mạng thì báo lỗi tiếng Việt.

## 5.16.0

**Thêm**
- [Lõi] Kiểu watermark **wm-chim**: chữ đứng yên giữa phía dưới, mờ, chuyển màu (`wm.mode="static"`). Kiểu di chuyển cũ gọi là **wm-chay**.
- [Web] Hộp tải video chọn được kiểu Chạy hoặc Chìm.

## 5.15.0

**Thêm**
- [Web] Thư mục `NimoKids` (tự tạo): khách xem và tải được; bấm tải có hộp chọn watermark, điền sẵn `@nimokids`.

## 5.14.0

**Thay đổi**
- [Web] Bấm tải video ở `HoatHinh`, `Video TH97` hiện hộp: điền chữ watermark (điền sẵn `@TH97`), hoặc tải không watermark. Ai cũng chọn được, kể cả khách. Giới hạn 12 bản mới/giờ mỗi địa chỉ, giữ tối đa 60 bản.

## 5.13.0

**Thêm**
- [Web] Tải video ở `HoatHinh` và `Video TH97` từ trang xem thì được chèn watermark chữ `@TH97` di chuyển (như watermark nimokids). Có nút tải trên từng thẻ, hiện % khi máy chủ đang làm; bản đã làm được giữ 7 ngày trong `data/app/wm`.
- [Lõi] `pipeline.add_watermark`.

## 5.12.0

**Thêm**
- [Web] Tải ở tab "1b" thì tiêu đề video được dịch sang tiếng Việt và lưu (`data/app/titles_vi.json`). Có `ANTHROPIC_API_KEY` trong `.env` thì dùng Claude, không thì Google miễn phí. Tiêu đề được gửi ra dịch vụ dịch.
- [Web] Trên điện thoại hiện tiêu đề tiếng Việt, có nút biểu tượng để sao chép; tìm kiếm được theo tiêu đề Việt.
- [Lõi] `translate.translate_titles`.

## 5.11.0

**Thêm**
- [Web] Tự tạo thư mục `Video TH97` và `HoatHinh`, có trong ô "Lưu vào thư mục".

**Thay đổi**
- [Web] Khách (không đăng nhập) và tab "5. Video Douyin" xem được `em_be`, `HoatHinh`, `Video TH97`; **không còn xem `video_le`**. Thanh dưới trên điện thoại: Trang chủ (luôn về Em bé) · nút thư mục bật danh sách · Đăng nhập, thêm thư mục không bị tràn.

## 5.10.0

**Thay đổi**
- [Web] Khung phát cao/thấp theo tỉ lệ video (không viền đen, không cắt hình).
- [Web] Chạm để phát/dừng không còn hiện chữ.

**Thêm**
- [Web] Vòng xoay khi đang tải; nếu bị nghẽn thì đệm trước 10 giây rồi mới phát tiếp.

## 5.9.1

**Sửa lỗi**
- [Web] Giảm tải giao diện khi xem video trên Android yếu: bỏ hiệu ứng làm mờ ảnh thu nhỏ; thanh điều khiển đã ẩn thì không còn được vẽ. (Chưa kiểm chứng trên máy bị giật.)

## 5.9.0

**Thay đổi**
- [Web] Nút trình phát và nút trong danh sách to hơn; trên khung hẹp "trước / phát / sau" là nút lớn giữa hình.
- [Web] Công tắc Auto play nằm trong khung video, không kèm chữ.

## 5.8.0

**Thêm**
- [Web] Toàn màn hình: vuốt ngang để sang video sau / trước, nút xoay ngang. iPhone dùng khung toàn màn hình riêng (thay trình phát của Apple) nên vẫn vuốt và xoay được.

**Thay đổi**
- [Web] Trên điện thoại, chạm một lần vào video là phát / tạm dừng; chạm đúp hai bên vẫn tua.

## 5.7.0

**Thay đổi**
- [Web] Trang xem video trên điện thoại giống app xem video: trang chủ là thẻ có ảnh thu nhỏ và thời lượng, bấm thẻ mở màn xem (video dính trên cùng), thanh dưới chuyển Em bé / Video lẻ, nút tìm kiếm và chuông ở đầu trang. Màn rộng giữ như cũ.
- [Web] Server tự tạo ảnh thu nhỏ bằng ffmpeg, lưu trong `data/app/thumbs`.

## 5.6.0

**Thêm**
- [Web] Trình phát có thanh điều khiển riêng: thanh thời gian (kèm phần đã tải), phát/dừng, trước/sau, tua, âm lượng, phụ đề (khi có `.srt`), tốc độ phát, chế độ rạp, toàn màn hình; phím tắt (cách, ← →, F, M, T, C); chạm đúp hai bên để tua trên điện thoại.

## 5.5.0

**Thay đổi**
- [Web] Không cần đăng nhập vẫn bật được thông báo (nút chuông ở trang khách). Chống spam: tối đa 10 lần đăng ký/giờ mỗi địa chỉ, 200 thiết bị.

## 5.4.0

**Thay đổi**
- [Web] Trang khách trên điện thoại: tab "5. Video Douyin" nằm giữa "Douyin Tool" và "Đăng nhập" trên một dòng.

**Thêm**
- [Web] Thông báo đẩy khi thư mục `em_be` có video mới (nút "Thông báo" ở đầu trang quản trị). Cần thư viện `pywebpush` (có trong requirements, phải build lại image).

## 5.3.0

**Thay đổi**
- [Web] Nút tải video cạnh nút "sau"; **khách tải được video** trong `em_be`, `video_le`.
- [Web] "Auto play" dạng công tắc; trên điện thoại ô thư mục nằm cạnh công tắc; bỏ dòng "Bấm một video để xem".
- [Web] Vào trang xem video là chọn sẵn video đầu tiên (không tự phát); thư mục chưa có video thì ẩn khung xem.
- [Web] Tab "1b" trên màn rộng chia đôi: tiến độ và nhật ký nằm dưới phần tải ở nửa trái, khung xem video chiếm cả nửa phải.

## 5.2.0

**Thay đổi**
- [Web] Tab "5. Video Douyin" chỉ chọn được `em_be` và `video_le`; khách bị chặn ở máy chủ với mọi thư mục khác.

**Thêm**
- [Web] Danh sách video (tab "1b" và tab "5. Video Douyin") có ô tìm kiếm (không cần gõ dấu, tìm được theo STT), số thứ tự, thời gian tải về; mới tải nhất đứng đầu.

## 5.1.0

**Thay đổi**
- [Web] Tab "1b": "Lưu vào thư mục" là danh sách chọn (video_le, em_be và các thư mục đã có); tự tạo `video_le`, `em_be` nếu chưa có.
- [Web] Tab "5. Video Douyin" mặc định mở thư mục `em_be`.
- [Web] Nút trình phát và nút tải/xóa trong danh sách video nhỏ gọn, dạng biểu tượng.

## 5.0.0

**Thay đổi lớn**
- [Web] Phải đăng nhập (`/login`) mới dùng được các chức năng. Chưa đăng nhập thì `/` chỉ có tab **5. Video Douyin** (xem video); quản trị cũng có tab này.

**Thêm**
- [Web] Một tài khoản quản trị; mật khẩu lưu dạng băm PBKDF2, đổi qua `.env` (`ADMIN_USER`, `ADMIN_PASSWORD_HASH`). Sai 5 lần khoá 5 phút.

**Sửa lỗi**
- [Web] Chuyển tab thì video đang phát tự dừng.

## 4.9.0

**Thay đổi**
- [Web] Trên điện thoại: nút ☰ góc trên trái mở menu các tab, chọn tab nào chỉ hiện tab đó. Màn hình rộng giữ thanh tab như cũ.

## 4.8.0

**Thay đổi**
- [Web] Nhật ký mặc định ẩn, bấm nút để hiện/ẩn; đang ẩn mà có lỗi thì nút đổi màu đỏ. Chuyển tab thì dọn nhật ký và thanh tiến độ (trừ khi đang có việc chạy).

## 4.7.0

**Thêm**
- [Web] Tab "4. Watermark + nền": dán link Douyin → tải → đóng watermark (kèm video nền nếu có) → tự lưu về máy đang dùng. Không lưu vào thư mục video của server; file tạm tự xoá sau 30 phút.
- [Lõi] `pipeline.link_to_watermarked` ghép bước tải và bước đóng watermark.

## 4.6.0

**Thêm**
- [Web] Cài web như app (PWA): biểu tượng ngoài màn hình chính, mở toàn màn hình. Không chạy offline (không dùng service worker).
- [Web] Trên điện thoại nút và ô tích to hơn, ô nhập không làm iPhone tự phóng to.

## 4.5.0

**Thêm**
- [Web] Tab "1b": tích chọn nhiều video để tải về một lần (tải lần lượt từng file).
- [Web] Trình phát có nút video trước / sau, tua lùi / tới 10 giây, xem lại; tuỳ chọn tự phát video kế tiếp.

## 4.4.0

**Thêm**
- [Web] Nút **Xóa** ở danh sách video (tab "1b"), có hộp xác nhận; xóa hẳn file trên server kèm `.json` và thumbnail. Không xóa được khi đang có việc chạy.

## 4.3.1

**Sửa lỗi**
- [Lõi] Dán 1 link mà tải 2 video: link chứa hai ID (ví dụ `/video/<A>?modal_id=<B>`) bị tính là hai. Giờ mỗi link một video, ưu tiên `modal_id` (video đang mở).

**Thay đổi**
- [Web] [Máy tính] Tab "Tải video từ link" chỉ lưu đúng file video (không kèm `.json`, thumbnail; web vẫn tích được thumbnail).

## 4.3.0

**Thêm**
- [Web] Tab "1b. Tải video từ link" có khung bên phải: xem video trên server ngay trong trang (tự hiện video vừa tải), danh sách video mới nhất, nút tải về.

**Sửa lỗi**
- [Web] Trên điện thoại thanh tab vuốt ngang được, nhật ký thu gọn.

## 4.2.1

**Sửa lỗi**
- [Web] Sau khi cập nhật server, Cloudflare vẫn trả `app.js`/`styles.css` bản cũ nên nút mới bấm không phản hồi. Giờ đường dẫn kèm `?v=<phiên bản>`.

## 4.2.0

**Thêm**
- [Web] Tab "1b. Tải video từ link": dán link, bấm một nút để tải video không logo Douyin, có link tải về máy.

**Sửa lỗi**
- [Web] Khung "cần đăng nhập / captcha" hiện được ở mọi tab; đường link trong trang dễ đọc hơn trên nền tối.

## 4.1.0

**Thêm**
- [Lõi] Video nền nằm phía sau (`cfg["bg"]`: video, độ đậm, tỉ lệ thu video chính); nền tự lặp cho đủ độ dài, không lấy tiếng nền.
- [Web] Tab "4. Watermark + nền": tải 1 video (và video nền) lên theo từng khúc 8MB, xử lý rồi tải về. File nằm trong `media/upload/`, tool chưa tự xoá.

## 4.0.0

**Thêm**
- [Máy tính] Tab mới "Sub Douyin", làm trọn một video: tạo sub tiếng Trung → có sub tiếng Việt → che mờ chữ Trung và xuất video (vào thư mục `sub_viet/`).
- [Lõi] `translate.py`: dịch SRT bằng Google Translate (gộp nhiều câu mỗi lần gọi, báo rõ khi bị chặn 429) hoặc API Claude (lời thoại được gửi ra dịch vụ ngoài), hoặc người dùng tự đưa file `.vi.srt`. API key không được lưu.
- [Lõi] Lệnh ghép nhận được đúng 1 file video làm nguồn.

**Bỏ**
- [Máy tính] Khung "Thẻ chữ / chữ tiêu đề trong video" ở tab "2. Ghép video + watermark". Phần lõi (`titles.py`) vẫn giữ.

## 3.1.0

**Thay đổi**
- [Lõi] Che chữ cũ kiểu "Làm mờ": mép vùng mờ tan dần vào hình (viền mềm), không làm tối nền nữa. Áp dụng cả khung bám theo câu lẫn khung cố định.

**Sửa lỗi**
- [Lõi] Chữ Trung còn lọt mờ qua vùng làm mờ (mặt nạ chỉ đục khoảng 92%).

## [3.0.0] – 28/11/2026

### Thay đổi
- Đổi tên dự án **Nimo Kids Tool → Douyin Tool** ở mọi nơi: tiêu đề cửa sổ, trang web, nhật ký, tài liệu. "Nimo Kids" giờ chỉ còn là tên kênh YouTube (watermark "nimokids", logo `nimokids_logo.png`, nút "Tạo logo Nimo Kids" giữ nguyên).
- **[Lõi]** Gói lõi đổi tên `nimokids_core` → `douyin_core` (mọi `import` đổi theo).
- **[Lõi]** Thư mục dữ liệu `%LOCALAPPDATA%\NimoKidsTool` → `%LOCALAPPDATA%\DouyinTool`: lần mở đầu tiên tự chuyển thư mục cũ sang tên mới, giữ nguyên đăng nhập Douyin, model Whisper và cài đặt.
- **[Lõi] [Web]** Biến môi trường `NIMOKIDS_DATA_DIR` → `DOUYIN_TOOL_DATA_DIR` (tên cũ vẫn được nhận).
- **[Máy tính]** File đổi tên: `nimokids_tool.py` → `douyin_tool.py`, `Mo Nimo Kids Tool.bat` → `Mo Douyin Tool.bat`, `nimokids.ico` → `douyin_tool.ico`, log lỗi `douyin_tool_error.log`. Bấm file `.bat` mới một lần: tạo icon "Douyin Tool" ngoài Desktop và xoá icon "Nimo Kids Tool" cũ.
- File nén phát hành đổi thành `DouyinTool_vX.Y.Z.zip`.

## [2.13.0] – 28/11/2026

### Thêm
- **[Lõi]** `douyin.parse_video_links` + `douyin.fetch_videos`: tải video lẻ từ link. Nhận `douyin.com/video/<id>`, link có `modal_id=<id>` (ví dụ `user/self?...&modal_id=...`), `vid=`, link chia sẻ `v.douyin.com/...` hoặc chỉ số ID; nhiều link mỗi dòng một link. Mở trang từng video bằng Chrome thật, lấy dữ liệu `aweme/detail` (link phát `play_addr`/`bit_rate`, bản KHÔNG watermark; không dùng `download_addr` có watermark), không có thì lấy link từ trình phát. Tải bằng `download_items` như tab kênh (tên file, thumbnail, bỏ qua video đã có).
- **[Máy tính]** Tab mới "1b. Tải video từ link": ô dán nhiều link, đếm số video nhận ra, thư mục lưu, nút "Tải video" và nút tiếp tục khi Douyin bắt đăng nhập.

## [2.12.2] – 25/11/2026

### Sửa lỗi
- **[Lõi]** Lấy danh sách thiếu video: khi chỉ đọc được một phần từ trang kênh, tool không còn báo xong và đóng Chrome mà giữ Chrome mở chờ đăng nhập, sau đó lấy tiếp phần còn lại. Dữ liệu API không còn bị danh sách đọc từ trang ghi đè.
- **[Lõi]** Đọc lưới video: ưu tiên khung bài đăng của kênh, tránh lẫn video gợi ý.
- **[Web]** Dòng trạng thái ghi rõ còn thiếu bao nhiêu video.

## [2.12.1] – 25/11/2026

### Thêm
- **[Lõi]** Khung che bám câu hiện sớm và tắt trễ hơn câu phụ đề (`cover["pad"]`, mặc định 0,5 giây mỗi đầu), tránh lộ chữ Trung cũ khi mốc phụ đề Việt lệch hoặc ngắn hơn mốc chữ Trung; hai câu liền nhau thì chia đôi khoảng hở (khung nối liền, chữ không chồng nhau). Chữ phụ đề Việt dùng chính mốc đã kéo dài này nên khung che và chữ xuất hiện, biến mất cùng một lúc.
- **[Máy tính]** Tab 2: ô "Che sớm/trễ thêm (giây)" cạnh ô tích khung che bám câu.

## [2.12.0] – 25/11/2026

### Thêm
- **[Lõi]** Khung che chữ Trung bám theo từng câu phụ đề Việt (`cover["fit"]`): mỗi câu có khung rộng/cao vừa chữ của câu đó, chỉ hiện đúng lúc câu hiện, thay cho một khung cố định theo câu dài nhất. Hộp đen vẽ trong file ASS; làm mờ dùng mặt nạ ASS + `maskedmerge` (chỉ làm mờ một lần cho cả vùng, không tăng tải theo số câu). Chiều cao tối thiểu = chiều cao dòng chữ Trung; có thể đặt `cover["min_width"]` (%) làm chiều rộng tối thiểu.
- **[Máy tính]** Tab 2: ô tích "Khung che bám theo chữ phụ đề Việt" (mặc định bật).

## [2.11.0] – 25/11/2026

### Thêm
- **[Lõi]** `douyin.open_for_login`: mở Chrome (cùng profile) tới douyin.com để người dùng tự đăng nhập một lần, đăng nhập được lưu cho các lần sau.
- **[Web]** Nút "Đăng nhập Douyin (1 lần)": mở Chrome trên màn ảo, xem và quét mã QR qua noVNC rồi bấm Tiếp tục. Cần thiết vì khi Douyin trả danh sách rỗng cho trình duyệt tự động, tool chỉ đọc được vài video đầu từ trang và không còn tự dừng chờ đăng nhập.

### Thay đổi
- **[Web]** Giao diện vừa khít khung hình, không cuộn cả trang; danh sách video dài thì cuộn bên trong khung danh sách.

## [2.10.1] – 25/11/2026

### Sửa lỗi
- **[Web]** Bản web dùng Google Chrome thật (như bản máy tính) thay cho Chromium bundled: Chromium bundled bị Douyin trả danh sách rỗng (HTTP 200, 0 byte) nên chỉ đọc được 8/21 video từ trang. Image cài thêm Chrome (`playwright install chrome`), đổi bằng biến `BROWSER_CHANNEL` (chrome | chromium).

## [2.10.0] – 25/11/2026

### Thêm
- **[Lõi]** Lấy danh sách video KHÔNG cần đăng nhập: khi Douyin không trả danh sách qua API (hay gặp với Chromium trên server), tool đọc thẳng lưới video trên trang kênh (link /video/<id>, tiêu đề, ảnh bìa), tự cuộn đến hết và luôn chạy khi có link kênh. Ngày đăng lấy từ ID video nên tên file giữ nguyên dạng ngày_ID_tiêu đề.
- **[Lõi]** Khi tải, video đọc từ trang chưa có link tải nên tool mở từng trang video bằng trình duyệt để lấy link mp4 rồi tải. Chỉ khi không đọc được gì từ trang mới quay lại cách cũ (chờ đăng nhập/captcha).
- **[Web]** `entrypoint.sh` xóa file khóa profile Chromium (Singleton*) còn sót từ container cũ, tránh treo ở bước "Đang mở Chrome".

### Sửa lỗi
- **[Lõi]** Khung đăng nhập Douyin: chỉ tính khi đang hiện, tự bấm nút X (kể cả khi không có mã nhận diện quen thuộc, tìm theo góc phải-trên của khung), nhật ký không lặp từng 0,5 giây; thêm dòng [Chẩn đoán] khi không lấy được danh sách.

## [2.9.4] – 25/11/2026

### Sửa lỗi
- **[Lõi]** Khung đăng nhập Douyin không có mã nhận diện nút X quen thuộc: tool tìm thẻ đăng nhập rồi bấm phần tử nhỏ ở góc phải-trên; nếu vẫn không đóng được thì ghi cấu trúc HTML vào nhật ký để chỉnh tiếp.

### Thêm
- **[Lõi]** [Chẩn đoán] ghi thêm nội dung phản hồi aweme/post khi không phải JSON, số video thấy trong trang, có RENDER_DATA không, navigator.webdriver, ngôn ngữ và user-agent.

## [2.9.3] – 25/11/2026

### Sửa lỗi
- **[Web]** Bấm "Lấy danh sách" chỉ hiện "Đang mở Chrome..." rồi đứng mãi: Chromium treo vì file khóa profile cũ (Singleton*) còn sót từ container trước. `entrypoint.sh` giờ xóa file khóa này mỗi lần container khởi động.

## [2.9.2] – 25/11/2026

### Sửa lỗi
- **[Lõi]** Khung đăng nhập Douyin: chỉ tính khi khung đang hiện thật (trước đây vẫn báo "đã đóng" liên tục dù khung ẩn), nhật ký không còn lặp từng 0,5 giây, và việc tự tải lại trang để lấy danh sách giờ chạy đúng.

### Thêm
- **[Lõi]** Khi không lấy được danh sách, nhật ký in dòng [Chẩn đoán]: địa chỉ/tiêu đề trang, có captcha không, và mã phản hồi của aweme/post, để biết Douyin chặn kiểu gì.

## [2.9.1] – 25/11/2026

### Sửa lỗi
- **[Lõi]** Lấy danh sách video: khi Douyin bật khung "Log in to Douyin" che trang, tool tự bấm X để đóng (kiểm tra liên tục, cả lúc đang cuộn). Nếu đóng xong mà chưa có danh sách thì tự tải lại trang để lấy lại (tối đa 2 lần), không còn dừng chờ người dùng.

## [2.9.0] – 25/11/2026

### Thêm
- **[Lõi]** Thẻ chữ / chữ tiêu đề: dịch chữ Trung nằm trong video (không phải phụ đề cuối khung). Quy trình 3 bước:
  1. \"Dò chữ\": quét ~1 khung hình/giây bằng OCR, gộp thành từng chữ có vị trí và thời gian, xuất `titles/tên_video.titles.srt` (chữ Trung, đánh số) và `.titles.json` (vị trí, màu nền, màu chữ).
  2. Người dùng dịch file SRT, lưu thành `tên_video.titles.<ngôn ngữ>.srt` (ví dụ `.titles.vi.srt`). Mốc thời gian trong file dịch có thể lệch vài giây: tool chỉ lấy chữ, ghép theo thứ tự (cùng số dòng) hoặc theo mốc gần nhất (trong 6 giây) khi số dòng khác nhau.
  3. Khi ghép video: che chữ cũ bằng màu nền lấy mẫu quanh chữ và viết bản dịch đúng chỗ, đúng thời gian; màu chữ lấy theo chữ gốc, cỡ chữ tự co cho vừa, tự xuống dòng.
- **[Lõi]** Tự bỏ qua chữ cố định suốt video (watermark kênh), chữ không có ký tự Hán, chữ chớp 1 khung, và chữ ở dải phụ đề dưới cùng.
- **[Máy tính]** Tab 2: khung \"Thẻ chữ / chữ tiêu đề trong video\" với nút \"Dò chữ, xuất danh sách để dịch\", ô đuôi ngôn ngữ, thư mục danh sách chữ. \"Xem thử 1 khung hình\" hiện cả chữ tiêu đề đã thay.

## [2.8.0] – 24/11/2026

### Thêm
- **[Lõi]** Tự dò vị trí dòng phụ đề chữ Trung cứng trong video bằng OCR (RapidOCR, chạy CPU): lấy mẫu ~12 khung hình mỗi video, chỉ xét nửa dưới, chỉ nhận ô chữ có ký tự Hán xuất hiện ở nhiều khung (dòng tiếng Anh hay chữ trong cảnh không bị che nhầm).
- **[Lõi]** Xem thử 1 khung hình với đúng khung che, phụ đề Việt và watermark đang chọn (chọn câu Việt dài nhất để kiểm tra khung đủ rộng).
- **[Máy tính]** Tab 2: nút "Tự dò vị trí chữ Trung" và "Xem thử 1 khung hình"; thêm ô "Rộng (%)" cho khung che. Thư viện nhận dạng chữ tự cài ở lần dò đầu tiên.

### Thay đổi
- **[Lõi]** Khung che giờ rộng vừa chữ Trung (không còn che hết chiều ngang khung) và luôn rộng, cao hơn cả dòng phụ đề Việt dài nhất. Phụ đề Việt tự ngắt dòng, đặt giữa khung che.
- **[Lõi]** Phụ đề Việt dựng bằng file ASS với kích thước tính bằng pixel của video, thay cho bộ lọc `subtitles` của SRT.

## [2.7.0] – 24/11/2026

### Thêm
- **[Lõi]** Che phụ đề cũ (chữ Trung) ở dải dưới video: kiểu "Làm mờ" hoặc "Hộp đen", chỉnh được vị trí (% từ mép trên) và độ cao.
- **[Lõi]** Chèn phụ đề tiếng Việt vào video từ file SRT: khớp theo tên video (`tên.vi.srt`, rồi `tên.srt`), tự gộp mốc thời gian theo thứ tự ghép, tự bỏ file SRT tiếng Trung, chữ nằm đúng dải đã che.
- **[Máy tính]** Tab 2: ô tích "Chèn watermark di chuyển" để bật/tắt watermark; khung "Chữ trong video" cho hai tính năng trên.

## [2.6.0] – 24/11/2026

### Thêm
- [Máy tính] Nhật ký có màu và giờ ở đầu mỗi dòng `[HH:MM:SS]`: đỏ = lỗi, xanh lá = xong/thành công, cam = cảnh báo/chờ, xanh dương = đang làm, tím = dòng tổng kết thời gian.

### Thay đổi
- [Lõi] Thông báo sau khi lấy danh sách nói rõ hơn khi số video chênh với số kênh báo (video ẩn/riêng tư/đã gỡ hoặc đã tải từ trước). Danh sách vẫn luôn được lấy đầy đủ, kể cả video đã tải rồi (hiện trạng thái "đã tải").

## [2.5.1] – 24/11/2026
### Thay đổi
- **[Máy tính]** Trở lại giao diện kiểu v2.4 (dùng theme mặc định của Windows, không còn kiểu phẳng). Vì vậy tab đang chọn không còn tô màu xanh — đổi màu tab cần theme "clam" làm cả giao diện trông phẳng. Vẫn giữ ô tích "chọn tất cả" đứng trước chữ "Chọn" ở tiêu đề cột.
- **[Máy tính]** Đổi chỗ hai nút: "Chỉ chọn video chưa tải" lên hàng trên (cạnh "1. Lấy danh sách video"); "2. Tải video đã chọn" xuống hàng dưới danh sách (cạnh "Đảo chọn dòng").
- **[Máy tính]** Dòng thời gian (Bắt đầu / Kết thúc / Thời gian thực hiện) chỉ hiện khi tải video, ghép video và tạo phụ đề xong; không hiện khi "Lấy danh sách video".

## [2.5.0] – 24/11/2026
### Thêm
- **[Máy tính]** Thanh tiến độ:
  - Chưa có %: hiện vạch chạy qua lại kèm dòng "Đang chạy…" và đồng hồ.
  - Có %: hiện dạng `37% • 1:25` (phần trăm và thời gian đã chạy).
  - Làm xong: giữ lại % cuối.
- **[Máy tính]** Tab đang chọn có nền xanh, chữ trắng đậm để phân biệt với các tab khác. Giao diện chuyển sang theme "clam", vì theme mặc định của Windows không cho đổi màu tab.
### Thay đổi
- **[Máy tính]** Ô tích "chọn tất cả" đứng trước chữ "Chọn" ở tiêu đề cột.
- **[Máy tính]** Hàng nút "1. Lấy danh sách / 2. Tải video đã chọn" về lại phía trên danh sách (bản 2.4.0 đã đặt nhầm xuống dưới).

## [2.4.0] – 24/11/2026
### Thay đổi
- **[Máy tính]** % tiến độ hiện ngay giữa thanh tiến độ, không hiện trên nút Dừng nữa. Làm xong vẫn giữ % cuối để xem lại.
- **[Máy tính]** Tab 1 xếp lại theo thứ tự: danh sách video → nút chọn → hàng nút "1. Lấy danh sách / 2. Tải video đã chọn".
### Thêm
- **[Máy tính]** Ô tích ở tiêu đề cột **Chọn**: bấm để chọn hoặc bỏ chọn tất cả. Ô này có 3 trạng thái: tích hết, bỏ hết, chọn một phần.
### Bỏ
- **[Máy tính]** Nút "Chọn tất cả" và "Bỏ chọn tất cả" (đã thay bằng ô tích ở tiêu đề cột).

## [2.3.0] – 24/11/2026
### Thay đổi
- **[Lõi]** Tách toàn bộ nghiệp vụ ra gói `nimokids_core/` (gồm `douyin.py`, `compile.py`, `subtitles.py`, `common.py`). Gói này dùng chung cho bản máy tính và bản web trên server sau này, xem `ARCHITECTURE.md`.
- **[Lõi]** Số phiên bản duy nhất cho cả hai bản giờ nằm ở `nimokids_core/__init__.py`. Thư mục dữ liệu chọn được qua biến môi trường `NIMOKIDS_DATA_DIR` (dùng cho Docker).
- **[Máy tính]** `nimokids_tool.py` chỉ còn phần giao diện. Cách dùng, icon Desktop và các tính năng giữ nguyên.

## [2.2.0] – 24/11/2026
### Sửa lỗi
- Lỗi `open() got an unexpected keyword argument 'metadata_errors'` khi tạo phụ đề. Nguyên nhân: faster-whisper 1.2.1 không tương thích với thư viện `av` 19. Tool giờ đọc âm thanh bằng ffmpeg, không dùng `av` nữa.
### Thay đổi
- Phụ đề ngắt câu theo mốc thời gian từng từ, giống TurboScribe: câu ngắn, có dấu câu, đúng thời gian.
- Tắt lọc khoảng lặng (VAD), vì khi thử trên video thật của kênh, VAD làm mất các câu ngắn ("Whoops.", "Stop the cart.").
- Ngôn ngữ mặc định đổi thành **Tự nhận dạng**. Bỏ câu gợi ý tiếng Trung, vì ép sai ngôn ngữ làm Whisper bịa ra câu `请不吝点赞 订阅 转发…`.
- Tự loại các câu Whisper hay bịa ra khi gặp đoạn nhạc ("请不吝点赞", "字幕由", "Thanks for watching"…).

## [2.1.0] – 24/11/2026
### Thêm
- Tool tự tải model Whisper, không dùng bộ tải của huggingface_hub (bộ này hay treo với file lớn). Nhật ký hiện %, tốc độ và thời gian còn lại; nếu mất mạng, tool tải tiếp từ chỗ dừng. Model lưu tại `%LOCALAPPDATA%\NimoKidsTool\models`.
- Nút **Dừng** hiện % tiến độ, ví dụ `Dừng (37%)`.
- Giá trị mặc định cho link kênh và thư mục lưu. Tool nhớ các đường dẫn đã dùng lần trước (`settings.json`).

## [2.0.0] – 24/11/2026
### Bỏ
- Tab **Ảnh bìa PNG**. Thumbnail đã được tải kèm khi tải video ở tab 1.
### Thêm
- Danh sách video có ô tích chọn, chỉ tải những video được tích. Có nút "Chọn tất cả", "Bỏ chọn tất cả", "Chỉ chọn video chưa tải", và có thể bôi đen nhiều dòng rồi bấm Space.
- Cột **Trạng thái** hiện "Đã tải" cho video đã có trong thư mục.
### Thay đổi
- Còn 3 tab: 1. Tải kênh Douyin, 2. Ghép video + watermark, 3. Phụ đề SRT.

## [1.7.1] – 24/11/2026
### Sửa lỗi
- Cài faster-whisper thất bại do chạy bằng Python 3.15 (thư viện `av` chưa hỗ trợ). File `.bat` giờ ưu tiên Python 3.13 → 3.10.
- Tool có thể bị lỗi khi mở bằng icon (pythonw không có cửa sổ lệnh) lúc thư viện ghi tiến độ.

## [1.7.0] – 24/11/2026
### Thêm
- Mỗi lần chạy đều ghi thời gian bắt đầu, kết thúc và tổng thời gian thực hiện. Phụ đề có thêm thời gian xử lý của từng video.
- Phụ đề chạy bằng GPU NVIDIA: tool tự cài cuBLAS và cuDNN, tự chọn model large-v3 khi có GPU, gặp lỗi GPU thì tự chuyển sang CPU.

## [1.6.0] – 24/11/2026
### Thêm
- Tab **Phụ đề SRT**: tạo phụ đề bằng Whisper chạy trên máy. Hỗ trợ tiếng Trung giản thể, dịch sang tiếng Anh, xuất thêm `.txt`.
- Nút **Mở** cạnh mọi nút "Chọn...", để mở thư mục hoặc file trong Explorer.

## [1.5.0] – 24/11/2026
### Thay đổi
- Tải theo 2 bước: **Lấy danh sách video** xong mới bấm được **Bắt đầu tải**.
### Sửa lỗi
- Chạy ẩn Chrome chỉ lấy được 18/88 video (Chrome "ngủ" khi cửa sổ bị ẩn; cuộn không trúng khung danh sách).
- Nhật ký lặp nhiều dòng "Đã thấy N video". Giờ chỉ ghi khi số video tăng, dạng `36/88`.

## [1.4.1] – 24/11/2026
### Sửa lỗi
- Thumbnail tải nhầm khung hình cắt từ video. Giờ lấy đúng ảnh minh hoạ tác giả đặt, giữ nguyên kích thước.
- Thư mục `browser_profile` chuyển ra `%LOCALAPPDATA%\NimoKidsTool`, không còn nằm trong thư mục video.

## [1.4.0] – 24/11/2026
### Thêm
- Chạy ẩn Chrome: tool tự nhận danh sách video, chỉ hiện cửa sổ khi Douyin bắt đăng nhập hoặc captcha.

## [1.3.0] – 24/11/2026
### Thêm
- Mở bằng 1 click: `Mo Nimo Kids Tool.bat` tự cài thư viện và tạo icon ngoài Desktop. Lỗi khi mở được ghi vào `nimokids_error.log`.

## [1.2.0] – 24/11/2026
### Thêm
- Tự nhận dạng link kênh: tách mã kênh từ link dài có tham số, link rút gọn `v.douyin.com` hoặc đoạn chữ chia sẻ.

## [1.1.0] – 24/11/2026
### Thêm
- Tải kèm thumbnail PNG vào thư mục `thumbnails/`, không còn file `.cover.jpg`.
### Thay đổi
- Watermark chậm hơn khoảng 3 lần (tốc độ 0.15) và mờ hơn (độ đậm 0.35).

## [1.0.0] – 24/11/2026
### Thêm
- Phiên bản giao diện đầu tiên, gồm 3 tab: tải kênh Douyin, ghép video có watermark di chuyển (chữ hoặc logo PNG), tạo ảnh bìa PNG.
