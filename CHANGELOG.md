# Ghi chú thay đổi

## v0.3.1 (28/12/2026)
- Sửa mũi tên tăng giảm ở các ô số bị mất hình.

## v0.3.0 (28/12/2026)
- Giao diện mới gam trầm ấm: nền nâu cà phê, nhấn màu đồng, bảng thoáng hơn, ô tích và thanh dung lượng dễ nhìn hơn.
- Chuyển động mới: vạch chọn trượt theo tab, trang trượt vào nhẹ, nút lún khi bấm. Việc xong nhanh không còn chớp màn chờ.
- Tab Mạng: đo Wi-Fi, ping, jitter, mất gói, DNS, độ trễ tới 6 vùng máy chủ và tốc độ tải. Chỉ ra lỗi nằm trong nhà hay
  phía nhà mạng, kèm nút sửa.
- Tab Mạng nhận ra Steam bị chặn kiểu nào rồi chọn cách sửa hợp: đổi DNS có mã hóa, hoặc bật VPN. Trả DNS cũ bằng một nút.
- Bật tắt Cloudflare WARP và WireGuard ngay trong app. WireGuard dùng file cấu hình của bạn, để chơi ở vùng khác.
- Tab App đã cài: chỉ ra game và app lâu không dùng, kèm dung lượng và lý do. App chỉ đề xuất, không tự gỡ.
- Quét ổ đĩa bỏ qua dữ liệu riêng của app trong thư mục người dùng và kho model của Javis. File .CHK không còn được tự tick.
- Sửa tên chế độ nguồn bị vỡ chữ ở tab Tinh chỉnh.

## v0.2.4 (28/12/2026)
- Cài gọn hơn: chỉ dùng phần PySide6 cần thiết. Không đổi tính năng.
- Dọn code thừa.
- Cập nhật app không cần token GitHub nữa. Hướng dẫn trong cửa sổ "Token GitHub..." ghi rõ token là tùy chọn.

## v0.2.3 (25/12/2026)
- "Chọn tất cả" và "Chọn bản trùng" giờ chỉ tự tick loại file chắc chắn an toàn (file tạm, tải dở, log, ảnh, phim, nhạc,
  tài liệu trùng, bộ cài .exe/.msi). File nén (vd bản Việt hóa đã tải), .bak, .old, dữ liệu game, mod và đuôi lạ phải
  tự tick từng file.
- Không đề xuất và không xóa file trong thư mục save game (Saved Games, My Games...).
- Nhận ra cả game để file chạy trong thư mục con (vd Hades II), nên bản sao lưu của game đó cũng được bảo vệ.
- File không vừa Thùng rác thì app bỏ qua và báo lý do. Trước đây Windows có thể xóa hẳn, hoặc đẩy file cũ trong
  Thùng rác đi.

## v0.2.2 (25/12/2026)
- Sửa lỗi nghiêm trọng ở tab Quét ổ đĩa: "Chọn bản trùng" có thể chọn cả file của game (vd hai game có cùng một
  file .dll), xóa đi thì game không chạy được.
- File thuộc game (Steam, Epic, GOG, Xbox, EA, Ubisoft..., ở mọi ổ) và phần mềm đã cài không còn được đề xuất ở bất kỳ
  mục nào, và app từ chối xóa. "Thư mục lớn" vẫn tính dung lượng của game.
- File .dll, .exe, .sys, .pak, .assets và tương tự không bao giờ được tự chọn là bản trùng. "Chọn tất cả" cũng bỏ qua
  chúng, trừ mục Bộ cài cũ.
- Thư mục liên kết (junction) không còn bị quét hai lần rồi báo nhầm là file trùng.
- Trước khi xóa bản trùng, app kiểm tra bản được giữ lại vẫn còn.
- Thêm nhật ký xóa: thời gian, đường dẫn, dung lượng, bản được giữ lại. Mở bằng nút "Nhật ký xóa" ở tab Quét ổ đĩa.

## v0.2.1 (24/12/2026)
- Tab Theo dõi: nút "Tải ..." không còn hiện khi công cụ đã có trên máy. Có mà chưa chạy thì đổi thành
  "Mở RivaTuner" / "Mở LibreHardwareMonitor", đang chạy thì ẩn.
- Sửa lỗi bật lớp phủ mà trong game không thấy gì (vd Ori and the Blind Forest): RivaTuner không vẽ được lên một
  số game. "Tự chọn" giờ dùng cửa sổ nổi, chỉ chuyển sang RivaTuner khi game ở Toàn màn hình độc quyền, và tự đổi
  khi game đổi chế độ.
- Cửa sổ nổi tự lên lại trên cùng khi game che nó.

## v0.2.0 (23/12/2026)
- Lớp phủ trong game qua RivaTuner Statistics Server: hiện ở mọi chế độ, kể cả Toàn màn hình độc quyền.
  Cài đặt > Lớp phủ có 3 cách: Tự chọn, Luôn dùng RivaTuner, Cửa sổ nổi.
- Đo FPS qua RivaTuner, không cần quyền quản trị. PresentMon vẫn dùng được và được ưu tiên khi đang chạy.
- Nút "Tải RivaTuner (trang chính thức)" ở tab Theo dõi, README có hướng dẫn cài từng bước.

## v0.1.0 (23/12/2026)
Bản đầu tiên.
- Tab Theo dõi: FPS (qua PresentMon), tải và xung CPU/GPU, nhiệt độ, VRAM, RAM, công suất; biểu đồ 2 phút;
  bảng thấp nhất/cao nhất/trung bình; ghi log CSV.
- Lớp phủ trong game (Borderless/Windowed), bật/tắt bằng Ctrl+Shift+F10.
- Tab Nhiệt độ: đánh giá CPU/GPU khi tải nặng và khi rảnh, gợi ý vệ sinh, thay keo, chỉnh quạt, undervolt.
- Tab Dọn rác: file tạm, bộ nhớ đệm shader/trình duyệt/Discord, báo lỗi, Windows Update, Thùng rác.
  Xem trước, xác nhận, mặc định vào Thùng rác.
- Tab Quét ổ đĩa: file lớn, file rác, bộ cài cũ, file lâu không dùng, file trùng, thư mục lớn.
- Tab Cấu hình game: lấy yêu cầu từ Steam hoặc nhập tay, so với máy, ước lượng chơi tốt ở mức nào.
- Tab Tinh chỉnh: kiểm tra Game Mode, HAGS, chế độ nguồn, ghi hình nền, tốc độ RAM, tần số quét;
  gợi ý thiết lập trong game.
- Tab Quét virus: Microsoft Defender (quét nhanh, toàn bộ, thư mục, cập nhật), gợi ý phần mềm chuyên dụng.
- Theme sáng/tối, hiệu ứng trỏ chuột, vòng xoay chờ, nút Kiểm tra cập nhật.
