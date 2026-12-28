# Hiệu suất game

App Windows theo dõi hiệu suất khi chơi game (kiểu MSI Afterburner), kèm cảnh báo nhiệt độ, dọn rác,
quét ổ đĩa, đo và sửa đường truyền, check cấu hình game, gợi ý tinh chỉnh và quét virus bằng Microsoft Defender.
Mọi dữ liệu chỉ lưu trên máy bạn.

## Chạy thử trên Windows

1. Cài Python 3.11 trở lên từ python.org (khi cài, tick "Add python.exe to PATH").
2. Giải nén thư mục này, bấm đúp `run_demo.bat` để xem app với **số đo giả lập**.
   Lần đầu mất 1-2 phút để cài thư viện vào thư mục `.venv` bên trong.
3. Dùng thật: bấm đúp `run.bat`. Muốn đo FPS hoặc dọn file tạm của Windows: dùng `run_admin.bat`
   (Windows sẽ hỏi quyền quản trị).

Nếu app không mở lên, xem file `loi-khoi-dong.txt` trong thư mục dữ liệu `%APPDATA%\HieuSuatGame`.

### Cài thêm 3 công cụ miễn phí (khuyên dùng)

| Công cụ | Để làm gì | Cách cài |
|---|---|---|
| **RivaTuner Statistics Server (RTSS)** (miễn phí, đi kèm MSI Afterburner) | Lớp phủ hiện trên game ở **mọi chế độ, kể cả Toàn màn hình**. Đo FPS mà không cần quyền quản trị. | Xem mục "Cài RivaTuner" bên dưới. |
| **PresentMon** (Intel, mã nguồn mở) | Đo FPS chi tiết hơn, có 1% thấp (cần quyền quản trị). Không bắt buộc nếu đã có RivaTuner. | Tải `PresentMon-...-x64.exe` ở trang GitHub GameTechDev/PresentMon > Releases. Trong app: menu Tệp > Mở thư mục công cụ, chép file vào đó. |
| **LibreHardwareMonitor** (mã nguồn mở) | Nhiệt độ CPU, xung CPU thật, công suất CPU, điểm nóng GPU | Tải ở trang GitHub LibreHardwareMonitor > Releases, giải nén, chạy `LibreHardwareMonitor.exe` bằng quyền quản trị. Bật Options > Remote Web Server > Run (cổng 8085). App cũng đọc được qua WMI nếu không bật web server. |

Không có các công cụ này app vẫn chạy: GPU NVIDIA đọc trực tiếp qua driver (NVML), CPU và RAM qua psutil.
Windows không cho phần mềm thường đọc nhiệt độ CPU, nên cần LibreHardwareMonitor cho ô Nhiệt độ CPU.

### Cài RivaTuner (để lớp phủ hiện cả khi game toàn màn hình)

1. Tải RivaTuner Statistics Server ở trang của Guru3D (nơi phát hành chính thức):
   https://www.guru3d.com/download/rtss-rivatuner-statistics-server-download
   Trong app có nút "Tải RivaTuner (trang chính thức)" ở tab Theo dõi. Nếu bạn đã cài MSI Afterburner
   kèm RivaTuner thì bỏ qua bước này.
2. Cài đặt và mở RivaTuner. Nó chạy dưới khay hệ thống (góc phải thanh taskbar).
3. Bấm vào biểu tượng RivaTuner để mở cửa sổ của nó, kiểm tra:
   - **Show On-Screen Display**: On.
   - **Application detection level**: Low hoặc Medium (không để None).
   - **Show own statistics**: Off (nếu bật, RivaTuner hiện thêm một dòng FPS riêng, trùng với app).
   - Bấm nút bánh răng (Setup), tick **Start with Windows** để lần sau tự chạy.
4. Mở app Hiệu suất game, tab Theo dõi, bấm **Bật lớp phủ trong game** (hoặc Ctrl+Shift+F10).
   Vào game là thấy chữ ở góc màn hình.
5. Muốn đổi vị trí, cỡ chữ: chỉnh trong RivaTuner (On-Screen Display position, zoom).
   Muốn chọn mục hiện (FPS, nhiệt độ...): Cài đặt > Lớp phủ trong app.

Cách hiện lớp phủ chọn trong Cài đặt > Lớp phủ: **Tự chọn** (mặc định: dùng cửa sổ nổi,
chuyển sang RivaTuner khi game ở Toàn màn hình độc quyền), **Luôn dùng RivaTuner**, hoặc **Cửa sổ nổi**. Khi có RivaTuner, ô FPS tự lấy số
RivaTuner đo cho game đang mở; nếu bạn bật thêm PresentMon thì app dùng số của PresentMon (có 1% thấp).
Một số game có hệ thống chống gian lận chặn RivaTuner: khi đó chuyển game sang Borderless và dùng cửa sổ nổi.

## Các tab

| Tab | Có gì |
|---|---|
| Theo dõi | FPS và 1% thấp, tải/xung/nhiệt độ/công suất CPU và GPU, VRAM, RAM. Biểu đồ 2 phút (trỏ chuột để xem số). Bảng thấp nhất / cao nhất / trung bình. Ghi log CSV. |
| Lớp phủ trong game | Bấm "Bật lớp phủ" hoặc **Ctrl+Shift+F10**. Có RivaTuner: hiện ở mọi chế độ, kể cả Toàn màn hình. Không có RivaTuner: app dùng cửa sổ nổi, chỉ thấy khi game chạy Borderless hoặc Windowed. Chọn mục hiện trong Cài đặt. |
| Nhiệt độ | Đánh giá CPU, GPU khi tải nặng và khi rảnh. Nóng thì liệt kê việc nên làm theo thứ tự: vệ sinh bụi, kiểm tra tản, thay keo, chỉnh quạt, undervolt... Ngưỡng chỉnh trong Cài đặt (mặc định CPU 85/95°C, GPU 80/87°C). |
| Mạng | Đo Wi-Fi, ping, jitter, mất gói, DNS, độ trễ tới 6 vùng, xem Steam và các trang hay bị chặn có vào được không. Chỉ ra lỗi nằm trong nhà hay phía nhà mạng, có nút sửa. Bật tắt VPN. Xem mục "Mạng và VPN" bên dưới. |
| Dọn rác | File tạm, bộ nhớ đệm shader DirectX/NVIDIA, trình duyệt, Discord/Steam, báo lỗi, Windows Update, Thùng rác. Bấm Quét để xem dung lượng, tick mục muốn dọn, xem danh sách file, rồi xác nhận. |
| Quét ổ đĩa | Chọn ổ C, D... để tìm file lớn, file rác, bộ cài cũ trong Downloads, file lâu không sửa, file trùng, thư mục lớn. Chỉ đọc, bạn tự chọn file chuyển vào Thùng rác. |
| App đã cài | Chia app thành: nên xem lại, chưa rõ, đang dùng, nên giữ. Game Steam lấy đúng ngày chơi gần nhất. Bấm Gỡ sẽ mở trình gỡ của Steam hoặc của Windows, app không tự gỡ. |
| Cấu hình game | Gõ tên game (hoặc link/ID Steam), app lấy cấu hình tối thiểu và đề nghị từ Steam, so với máy, cho biết chơi tốt ở mức nào (ví dụ "2K Cao đến Max khoảng 60 FPS"). Nút "Tìm benchmark trên web" mở kết quả tìm kiếm FPS thật với card của bạn. Game không có trên Steam: Nhập tay hoặc dán đoạn yêu cầu cấu hình. |
| Tinh chỉnh | Kiểm tra Game Mode, HAGS, chế độ nguồn, ghi hình nền Xbox Game Bar, tốc độ RAM (XMP), tần số quét, driver, dung lượng trống. Gợi ý preset theo từng game và thứ tự hạ thiết lập để tăng FPS. |
| Quét virus | Trạng thái Microsoft Defender, quét nhanh / toàn bộ / thư mục, cập nhật định nghĩa virus. Danh sách phần mềm quét chuyên dụng uy tín (chỉ mở trang chủ, app không tự tải). |

## Mạng và VPN

- App chỉ đổi thiết lập mạng khi bạn bấm và xác nhận, Windows sẽ hỏi quyền quản trị. DNS cũ được nhớ lại, bấm
  "Trả DNS về như cũ" là xong.
- **Bị chặn vì DNS** (nhà mạng trả sai địa chỉ): app đổi sang DNS công cộng có mã hóa.
- **Bị chặn theo tên trang** (đổi DNS không ăn thua): bật **Cloudflare WARP**, miễn phí. WARP không đổi được vùng.
- **Chơi máy chủ vùng khác**: dùng **WireGuard** (mã nguồn mở) với file `.conf` lấy từ nhà cung cấp VPN của bạn, vd
  Proton VPN có gói miễn phí. App chỉ nhớ đường dẫn file, không chép và không gửi khóa đi đâu.
- Đổi vùng có thể trái quy định của game và cửa hàng. Steam cấm dùng VPN để đổi vùng mua hàng.
- "Đo tốc độ" tải và gửi dữ liệu thử với speed.cloudflare.com khoảng 12 giây, mạng nhanh có thể tốn vài trăm MB.

## An toàn khi dọn dẹp

- Không xóa gì khi chưa bấm xác nhận. Hộp xác nhận ghi rõ số file, dung lượng và có nút xem danh sách file.
- Mặc định chuyển vào **Thùng rác**. Chỉ bộ nhớ đệm (tự tạo lại được) mới có tùy chọn xóa hẳn.
  Riêng mục "Thùng rác" là xóa hẳn, mặc định không tick.
- App từ chối xóa trong Windows, Program Files, ProgramData, gốc ổ đĩa, thư mục người dùng, file hệ thống
  (pagefile.sys, hiberfil.sys...) và chính thư mục của app. Dọn rác chỉ xóa được bên trong thư mục của mục dọn đó.
- File thuộc game (Steam, Epic, GOG, Xbox, EA, Ubisoft..., ở mọi ổ) và phần mềm đã cài không được đề xuất và không
  xóa được, kể cả khi trùng nội dung với file khác. File trong thư mục save game cũng vậy.
- "Chọn tất cả file an toàn" và "Chọn bản trùng" chỉ tự tick file tạm, tải dở, log, ảnh, phim, nhạc, tài liệu trùng
  và bộ cài .exe/.msi. File nén, .bak, .old, dữ liệu game, mod và đuôi lạ phải tự tick từng file.
- File không vừa Thùng rác được bỏ qua và báo lý do, vì Windows sẽ xóa hẳn nó hoặc đẩy file cũ trong Thùng rác đi.
- Mỗi file bị xóa được ghi lại (thời gian, đường dẫn, dung lượng, bản được giữ lại) trong
  `%APPDATA%\HieuSuatGame\nhat_ky_xoa`. Mở bằng nút **Nhật ký xóa** ở tab Quét ổ đĩa.
- File đang được dùng sẽ được bỏ qua và báo lại.

## Ước lượng "chơi tốt ở mức nào" tính ra sao

App có bảng điểm hiệu năng tương đối cho khoảng 150 GPU và 190 CPU (RTX 3060 = 100, i5-13400F = 100).
Đây là **số ước lượng gần đúng** do người làm app soạn, không phải số FPS đo được. App so điểm máy với linh kiện
trong yêu cầu "Đề nghị" của game, coi mức đề nghị tương đương 1080p Cao 60 FPS, rồi xếp mức chơi được.
Phần yếu hơn (CPU hoặc GPU) quyết định kết quả. Luôn xem thêm benchmark thật bằng nút "Tìm benchmark trên web".
Muốn sửa hoặc thêm điểm: tạo file `perf_scores.json` trong thư mục dữ liệu, ví dụ
`{"gpu": {"RTX 3060": [100, 12]}, "cpu": {"13400": 100}}`.

## Cập nhật app

Bấm **⟳ Kiểm tra cập nhật** (góc trên, hoặc menu Trợ giúp). App hỏi GitHub bản mới nhất, hiện ghi chú thay đổi;
bấm **Cập nhật** để tự tải, sao lưu bản cũ vào thư mục `backup`, thay bản mới và khởi động lại.
Dữ liệu và cài đặt trong `%APPDATA%\HieuSuatGame` (kể cả PresentMon trong thư mục tools) được giữ nguyên.

Không cần đăng nhập hay token. GitHub chỉ cho mỗi mạng hỏi 60 lần một giờ khi không đăng nhập; nếu app báo
"GitHub từ chối" thì thử lại sau. Hay gặp lỗi này thì cài token chỉ đọc (không bắt buộc):

1. Vào github.com, bấm ảnh đại diện > Settings > Developer settings > Personal access tokens
   > Fine-grained tokens > Generate new token.
2. Repository access: Public repositories. Không bật quyền nào.
3. Copy token, mở app, bấm Kiểm tra cập nhật > Token GitHub..., dán vào rồi Lưu.

Nếu bạn tải app bằng `git clone`, hãy cập nhật bằng `git pull` thay vì nút này.

Cách ra bản mới (cho người làm app): sửa `__version__` trong `src/game_perf/__init__.py`, ghi `CHANGELOG.md`,
đẩy code lên rồi tạo release trên GitHub với tag dạng `v0.1.0`. Nút cập nhật chỉ thấy bản đã có release.

## Thư viện dùng

PySide6 (giao diện), psutil (CPU, RAM, ổ đĩa), nvidia-ml-py (GPU NVIDIA, thư viện chính thức của NVIDIA),
Send2Trash (chuyển vào Thùng rác). Công cụ ngoài tùy chọn: RivaTuner Statistics Server, PresentMon, LibreHardwareMonitor.
Yêu cầu cấu hình game lấy từ API công khai của cửa hàng Steam, khi bạn bấm tìm.

## Dành cho người làm app

```
cd src
python -m game_perf          # chạy thật
python -m game_perf --demo   # số đo giả lập
cd ..
python -m pytest -q          # kiểm thử
```

Mã nguồn: `src/game_perf/core` (cảm biến, nhiệt độ, mạng, dọn rác, quét ổ, app đã cài, game, tinh chỉnh, Defender, cập nhật),
`src/game_perf/ui` (giao diện, mỗi tab một file trong `ui/pages`).
