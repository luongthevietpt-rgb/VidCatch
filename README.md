# VidCatch – Tải video từ mọi trang web (kiểu IDM)

Gồm 2 phần chạy cùng nhau:

| Phần | Việc nó làm |
|---|---|
| **VidCatch.exe** (app Windows) | Chạy nền ở khay hệ thống, nhận lệnh từ trình duyệt, tải video bằng **yt-dlp** + **ffmpeg**, hiện danh sách tải, tiến độ, tốc độ. |
| **Tiện ích trình duyệt** (thư mục `extension`) | Hiện nút **⬇ Tải video** ngay góc trên video khi rê chuột / khi video bắt đầu phát. Có menu chọn chất lượng, menu chuột phải, và bảng liệt kê các luồng media (m3u8, mp4…) bắt được trên tab. |

Hỗ trợ: YouTube (cả Shorts), TikTok, Douyin, Facebook, Instagram, X/Twitter, Threads, Vimeo, Bilibili, Twitch, Reddit… (hơn 1.000 trang mà yt-dlp hỗ trợ) và hầu hết web có video mp4/m3u8 thông thường.
Không tải được: video có DRM (Netflix, Disney+, FPT Play, VieON gói trả phí…).

---

## 1. Tạo file VidCatch.exe

**Cách A – trên máy bạn (cần Python 3.10+):**
1. Cài Python từ python.org, nhớ tick **Add python.exe to PATH**.
2. Bấm đúp **`build.bat`** → chờ 1–2 phút → file nằm ở `dist\VidCatch.exe`.

**Cách B – tải bản cài sẵn:** vào mục **Releases** của repo GitHub và tải `VidCatch-Setup-x.y.z.exe`.

Chạy thử không cần build: bấm đúp `run-dev.bat`.
Tạo bộ cài đặt (VidCatch-Setup.exe, đã kèm yt-dlp + ffmpeg): bấm đúp `make-setup.bat`.

## 2. Chạy app lần đầu

- Mở `VidCatch.exe`. App sẽ hỏi tải **yt-dlp** và **ffmpeg** từ GitHub → bấm **Yes** (khoảng 100 MB, chỉ một lần).
- Công cụ được lưu ở `%APPDATA%\VidCatch`. Video lưu mặc định ở `Downloads\VidCatch` (đổi được trong app).
- Tick **Khởi động cùng Windows** để app luôn sẵn sàng giống IDM.
- Bấm X sẽ thu xuống khay hệ thống (góc phải thanh taskbar), không tắt hẳn. Muốn thoát: chuột phải biểu tượng → **Thoát**.

> Windows SmartScreen/Defender có thể cảnh báo vì exe chưa ký số. Bấm **More info → Run anyway**.

## 3. Cài tiện ích vào trình duyệt (Chrome, Edge, Cốc Cốc, Brave…)

1. Mở `chrome://extensions` (Edge: `edge://extensions`, Cốc Cốc: `coccoc://extensions`).
2. Bật **Developer mode / Chế độ nhà phát triển**.
3. Bấm **Load unpacked / Tải tiện ích đã giải nén** → chọn thư mục **`extension`**.
4. Ghim biểu tượng VidCatch lên thanh công cụ. Biểu tượng hiện **số** khi bắt được luồng video trên trang.
5. Tải lại (F5) các tab đang mở.

## 4. Cách dùng

- **Rê chuột lên video** → bấm **⬇ Tải video** (dùng chất lượng mặc định) hoặc bấm **▾** để chọn 1080p / 720p / 480p / MP3.
- **Chuột phải** lên video, link hoặc trang → *Tải bằng VidCatch*.
- **Bấm biểu tượng tiện ích** → xem trạng thái kết nối, chọn chất lượng mặc định, tải cả trang hoặc từng luồng m3u8/mp4 bắt được.
- **Dán link** trực tiếp vào ô trên cùng của app → **Tải**.
- **Tải cả kênh / playlist:** vào mục **Tải cả kênh** trong app → dán link kênh (vd. `https://www.youtube.com/@tenkenh`, `https://www.tiktok.com/@tenkenh`) hoặc playlist → chọn loại (Video / Shorts / Live) và số lượng → **Lấy danh sách video** → tick chọn → **Tải**. Video lưu vào thư mục con theo tên kênh; lần sau tải lại kênh, video đã có sẽ tự bỏ qua. Cũng có thể bấm **Tải cả kênh / playlist** trong bảng tiện ích hoặc chuột phải trên trang kênh.
- Trong app: bấm đúp để mở file, chuột phải để mở thư mục / hủy / thử lại / xem lỗi.

## 5. Tự động cập nhật

- Mỗi lần mở (và cứ 6 giờ), VidCatch hỏi GitHub Releases xem có bản mới không. Có bản mới → hiện thanh màu cam **“Có phiên bản mới”** → bấm **Cập nhật ngay**: app tải bộ cài, kiểm tra mã SHA-256, tự đóng, cài và mở lại.
- yt-dlp được tự cập nhật mỗi ngày (chọn bản Ổn định hoặc Nightly trong Cài đặt).
- Tắt/bật trong **Cài đặt → Cập nhật**.

### Phát hành bản mới (cho người phát triển)

1. Sửa code, đổi `VERSION` trong `app/core.py` (vd `1.2.1`), commit và push.
2. Tạo tag và đẩy lên: `git tag v1.2.1 && git push origin v1.2.1`
   (hoặc trên GitHub: **Releases → Draft a new release → tag v1.2.1**, hoặc **Actions → Release VidCatch → Run workflow**).
3. GitHub Actions tự build `VidCatch-Setup-1.2.1.exe` (kèm yt-dlp + ffmpeg) và đăng Release – mọi máy đang dùng VidCatch sẽ thấy thông báo cập nhật.

## 6. Khi tải lỗi

1. Bấm **Cập nhật công cụ** trong app (các trang như YouTube, TikTok đổi cách chặn thường xuyên, yt-dlp cập nhật gần như mỗi tuần).
2. Thử chọn **luồng m3u8/mp4** trong bảng của tiện ích thay vì nút trên video.
3. Chuột phải dòng lỗi → **Xem lỗi** để biết lý do (cần đăng nhập, giới hạn vùng, DRM…).

## Cách nó hoạt động (cho dev)

```
[Trang web] --content.js: nút trên <video>--> [background.js] --POST http://127.0.0.1:47821/download--> [VidCatch.exe]
                                                  ^ bắt link media qua webRequest                          |
                                                                                                           v
                                                                                     yt-dlp.exe (+ffmpeg) -> file .mp4/.mp3
```

- App chỉ mở cổng trên `127.0.0.1` và chỉ nhận lệnh có `Origin` là tiện ích trình duyệt + `Host` cục bộ, nên trang web lạ không thể tự ra lệnh tải.
- Thứ tự thử nguồn: link trang (nếu là trang yt-dlp hỗ trợ riêng) → link trực tiếp của thẻ `<video>` → luồng m3u8/mpd/mp4 bắt được → link trang (trình trích xuất chung). Nguồn nào lỗi thì tự thử nguồn tiếp theo.
- File chính: `app/core.py` (tải + server), `app/main.py` (giao diện), `extension/content.js` (nút trên video), `extension/background.js` (bắt luồng, gửi lệnh).
- Đổi cổng: sửa `PORT` trong `core.py` và `APP` trong `background.js`.

## Lưu ý bản quyền

Chỉ tải video bạn có quyền dùng (video của chính bạn, được tác giả cho phép, hoặc để xem cá nhân). Đăng lại video của người khác lên kênh có thể bị TikTok/YouTube đánh bản quyền hoặc khóa kiếm tiền.
