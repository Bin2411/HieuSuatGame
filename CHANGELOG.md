# Ghi chú thay đổi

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
