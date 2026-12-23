"""Danh sách mục dọn rác / bộ nhớ đệm trên Windows."""

from __future__ import annotations

from dataclasses import dataclass, field


@dataclass(frozen=True)
class Target:
    id: str
    name: str
    description: str
    paths: tuple[str, ...]            # có thể dùng %BIẾN% và * (glob)
    patterns: tuple[str, ...] = ("*",)  # mẫu tên file cần dọn
    min_age_hours: float = 0          # chỉ dọn file cũ hơn (tránh file đang dùng)
    needs_admin: bool = False
    default: bool = True
    is_cache: bool = True             # bộ nhớ đệm: tự tạo lại được
    special: str = ""                 # "recycle_bin"
    tags: tuple[str, ...] = field(default_factory=tuple)


TARGETS: list[Target] = [
    Target("temp_user", "File tạm của bạn", "Thư mục %TEMP%. Chỉ dọn file cũ hơn 1 ngày để không đụng file đang dùng.",
           (r"%TEMP%",), min_age_hours=24, is_cache=False),
    Target("temp_windows", "File tạm của Windows", "Thư mục Windows\\Temp. Cần chạy app với quyền quản trị.",
           (r"%WINDIR%\Temp",), min_age_hours=24, needs_admin=True, default=False, is_cache=False),
    Target("dx_shader", "Bộ nhớ đệm shader DirectX", "Windows tự tạo lại. Lần đầu mở game sau khi dọn có thể "
           "giật nhẹ vài giây vì phải dựng lại shader.", (r"%LOCALAPPDATA%\D3DSCache",), default=False),
    Target("nvidia_shader", "Bộ nhớ đệm shader NVIDIA", "Driver tự tạo lại. Chỉ nên dọn khi game bị lỗi hình "
           "hoặc giật sau khi cập nhật driver.",
           (r"%LOCALAPPDATA%\NVIDIA\DXCache", r"%LOCALAPPDATA%\NVIDIA\GLCache",
            r"%LOCALAPPDATA%\NVIDIA Corporation\NV_Cache", r"%LOCALAPPDATA%Low\NVIDIA\PerDriverVersion\DXCache"),
           default=False),
    Target("browser_cache", "Bộ nhớ đệm trình duyệt", "Chrome, Edge, Firefox, Cốc Cốc. Không xóa mật khẩu, "
           "lịch sử hay cookie. Đóng trình duyệt trước để dọn được nhiều hơn.",
           (r"%LOCALAPPDATA%\Google\Chrome\User Data\*\Cache\Cache_Data",
            r"%LOCALAPPDATA%\Google\Chrome\User Data\*\Code Cache",
            r"%LOCALAPPDATA%\Google\Chrome\User Data\*\GPUCache",
            r"%LOCALAPPDATA%\Microsoft\Edge\User Data\*\Cache\Cache_Data",
            r"%LOCALAPPDATA%\Microsoft\Edge\User Data\*\Code Cache",
            r"%LOCALAPPDATA%\Microsoft\Edge\User Data\*\GPUCache",
            r"%LOCALAPPDATA%\CocCoc\Browser\User Data\*\Cache\Cache_Data",
            r"%LOCALAPPDATA%\Mozilla\Firefox\Profiles\*\cache2")),
    Target("app_cache", "Bộ nhớ đệm Discord, Steam", "Ảnh và dữ liệu web tạm của Discord và trình duyệt trong Steam.",
           (r"%APPDATA%\discord\Cache\Cache_Data", r"%APPDATA%\discord\Code Cache", r"%APPDATA%\discord\GPUCache",
            r"%LOCALAPPDATA%\Steam\htmlcache\Cache", r"%LOCALAPPDATA%\Steam\htmlcache\Code Cache")),
    Target("crash_dumps", "File báo lỗi và dump", "Báo cáo lỗi Windows (WER) và file dump khi phần mềm bị treo.",
           (r"%LOCALAPPDATA%\CrashDumps", r"%LOCALAPPDATA%\Microsoft\Windows\WER\ReportArchive",
            r"%LOCALAPPDATA%\Microsoft\Windows\WER\ReportQueue"), is_cache=False),
    Target("crash_dumps_system", "Báo lỗi Windows (toàn máy)", "Báo cáo lỗi chung của Windows. Cần quyền quản trị.",
           (r"%PROGRAMDATA%\Microsoft\Windows\WER\ReportArchive", r"%PROGRAMDATA%\Microsoft\Windows\WER\ReportQueue"),
           needs_admin=True, default=False, is_cache=False),
    Target("thumbnails", "Ảnh thu nhỏ của Explorer", "Windows tự tạo lại. File đang dùng sẽ được bỏ qua.",
           (r"%LOCALAPPDATA%\Microsoft\Windows\Explorer",), patterns=("thumbcache_*.db", "iconcache_*.db"),
           default=False),
    Target("windows_update", "File tải về của Windows Update", "Bản cập nhật đã cài xong. Cần quyền quản trị. "
           "Không dọn khi Windows đang cập nhật.", (r"%WINDIR%\SoftwareDistribution\Download",),
           min_age_hours=72, needs_admin=True, default=False),
    Target("recycle_bin", "Thùng rác", "Xóa hẳn mọi thứ trong Thùng rác của tất cả ổ. Không lấy lại được.",
           (), special="recycle_bin", default=False, is_cache=False),
]


def by_id(target_id: str) -> Target:
    for t in TARGETS:
        if t.id == target_id:
            return t
    raise KeyError(target_id)
