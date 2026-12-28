"""Kiểm tra thiết lập Windows liên quan đến chơi game và gợi ý tinh chỉnh.

Phần kiểm tra chỉ ĐỌC. Thay đổi thì mở đúng trang Cài đặt của Windows để người dùng tự bật/tắt,
trừ đổi chế độ nguồn (powercfg) là thao tác người dùng bấm nút và xác nhận."""

from __future__ import annotations

import json
import re
import sys
from dataclasses import dataclass, field
from typing import Callable, Optional

from game_perf.core.games.hardware import PCSpec
from game_perf.core.games.requirements import Estimate

HIGH_PERF_GUID = "8c5e7fda-e8bf-4a96-9a85-a6e23a8c635c"
BALANCED_GUID = "381b4222-f694-41f0-9685-ff5bb260df2e"
ULTIMATE_GUID = "e9a42b02-d5df-448d-aa00-03f14749eb61"
PLANS = {BALANCED_GUID: "Cân bằng", HIGH_PERF_GUID: "Hiệu suất cao", ULTIMATE_GUID: "Hiệu suất tối đa",
         "a1841308-3541-4fab-bc81-f71556f20b4a": "Tiết kiệm điện"}


@dataclass
class Check:
    name: str
    value: str
    ok: Optional[bool]          # None = không đọc được
    advice: str
    action: str = ""            # ms-settings:... hoặc "powercfg:high"
    action_label: str = ""


# ---------- đọc registry / lệnh (Windows) ----------

def _reg(hive: str, path: str, name: str) -> Optional[int]:
    if sys.platform != "win32":
        return None
    import winreg
    root = winreg.HKEY_CURRENT_USER if hive == "HKCU" else winreg.HKEY_LOCAL_MACHINE
    try:
        with winreg.OpenKey(root, path) as k:
            return int(winreg.QueryValueEx(k, name)[0])
    except (OSError, ValueError):
        return None


def parse_powercfg(output: str) -> tuple[Optional[str], str]:
    """'Power Scheme GUID: 381b...  (Balanced)' -> (guid, 'Balanced')"""
    m = re.search(r"([0-9a-f]{8}-[0-9a-f]{4}-[0-9a-f]{4}-[0-9a-f]{4}-[0-9a-f]{12})\s*\(([^)]*)\)", output, re.I)
    if not m:
        return None, ""
    return m.group(1).lower(), m.group(2).strip()


def check_game_mode() -> Check:
    v = _reg("HKCU", r"Software\Microsoft\GameBar", "AutoGameModeEnabled")
    if v is None:
        v = _reg("HKCU", r"Software\Microsoft\GameBar", "AllowAutoGameMode")
    on = True if v is None and sys.platform == "win32" else (bool(v) if v is not None else None)
    return Check("Game Mode", "Bật" if on else ("Tắt" if on is False else "Không đọc được"), on,
                 "Nên bật: Windows ưu tiên CPU cho game và hoãn cập nhật nền khi đang chơi.",
                 "ms-settings:gaming-gamemode", "Mở cài đặt")


def check_hags() -> Check:
    v = _reg("HKLM", r"SYSTEM\CurrentControlSet\Control\GraphicsDrivers", "HwSchMode")
    on = None if v is None else v == 2
    return Check("Lập lịch GPU tăng tốc phần cứng (HAGS)",
                 {True: "Bật", False: "Tắt", None: "Không đọc được"}[on], on,
                 "Nên bật với card RTX 30/40: giảm độ trễ, cần cho Frame Generation. Cần khởi động lại máy.",
                 "ms-settings:display-advancedgraphics", "Mở cài đặt")


def check_game_dvr() -> Check:
    v = _reg("HKCU", r"System\GameConfigStore", "GameDVR_Enabled")
    cap = _reg("HKCU", r"Software\Microsoft\Windows\CurrentVersion\GameDVR", "AppCaptureEnabled")
    on = None if v is None and cap is None else bool(v or cap)
    return Check("Ghi hình nền của Xbox Game Bar", {True: "Bật", False: "Tắt", None: "Không đọc được"}[on],
                 None if on is None else not on,
                 "Nếu không dùng để quay clip thì tắt 'Record what happened' để bớt tốn tài nguyên.",
                 "ms-settings:gaming-gamedvr", "Mở cài đặt")


def check_power_plan(run: Callable[[list[str]], str] | None = None) -> Check:
    if sys.platform != "win32" and run is None:
        return Check("Chế độ nguồn", "Chỉ có trên Windows", None, "", "", "")
    from game_perf.core.util import run_hidden
    run = run or (lambda args: run_hidden(args, 10).stdout)
    try:
        guid, name = parse_powercfg(run(["powercfg", "/getactivescheme"]))
    except Exception:
        guid, name = None, ""
    name = PLANS.get(guid, name)        # tên Windows trả về bị vỡ dấu tiếng Việt
    ok = None if guid is None else guid in (HIGH_PERF_GUID, ULTIMATE_GUID, BALANCED_GUID)
    advice = ("Balanced (Cân bằng) hoặc High performance đều ổn với máy bàn. Tránh Power saver khi chơi. "
              "High performance giữ xung CPU cao liên tục, tốn điện hơn một chút.")
    if guid and guid not in (HIGH_PERF_GUID, ULTIMATE_GUID, BALANCED_GUID):
        advice = "Đang dùng chế độ tiết kiệm hoặc chế độ riêng: đổi sang High performance khi chơi game."
    return Check("Chế độ nguồn", name or "Không đọc được", ok, advice, "powercfg:high", "High performance")


def set_high_performance() -> str:
    from game_perf.core.util import run_hidden
    res = run_hidden(["powercfg", "/setactive", HIGH_PERF_GUID], 10)
    if res.returncode != 0:
        # Một số máy ẩn sẵn High performance: dùng lại Balanced là an toàn
        raise OSError(res.stderr.strip() or res.stdout.strip() or "Không đổi được chế độ nguồn")
    return "Đã chuyển sang High performance"


def check_ram_speed(ram_speed: Optional[int], ddr: Optional[int]) -> Check:
    if not ram_speed:
        return Check("Tốc độ RAM (XMP/EXPO)", "Không đọc được", None,
                     "Kiểm tra trong Task Manager > Performance > Memory > Speed.", "", "")
    low = (ddr == 5 and ram_speed <= 4800) or (ddr != 5 and ram_speed <= 2666)
    gen = f"DDR{ddr}" if ddr else "RAM"
    return Check("Tốc độ RAM (XMP/EXPO)", f"{gen} {ram_speed} MT/s", not low,
                 "RAM đang chạy tốc độ mặc định thấp: vào BIOS bật XMP (Intel) hoặc EXPO (AMD) để chạy đúng tốc độ "
                 "ghi trên thanh RAM, thường tăng 5-15% FPS ở game nặng CPU." if low else
                 "Tốc độ RAM đã ổn.", "", "")


def read_ram_speed() -> tuple[Optional[int], Optional[int]]:
    if sys.platform != "win32":
        return None, None
    from game_perf.core.util import powershell
    try:
        out = powershell("Get-CimInstance Win32_PhysicalMemory | Select-Object ConfiguredClockSpeed,Speed,SMBIOSMemoryType "
                         "| ConvertTo-Json -Compress", 15)
        rows = json.loads(out)
        rows = [rows] if isinstance(rows, dict) else rows
        speed = min(int(r.get("ConfiguredClockSpeed") or r.get("Speed") or 0) for r in rows) or None
        mtype = int(rows[0].get("SMBIOSMemoryType") or 0)
        ddr = {26: 4, 34: 5, 24: 3}.get(mtype)
        return speed, ddr
    except Exception:
        return None, None


def check_refresh(rate: Optional[float]) -> Check:
    if not rate:
        return Check("Tần số quét màn hình", "Không đọc được", None, "", "ms-settings:display", "Mở cài đặt")
    ok = rate >= 100 or rate < 61
    return Check("Tần số quét màn hình", f"{rate:.0f} Hz", None if rate < 61 else ok,
                 "Màn hình 144 Hz trở lên phải chỉnh trong Settings > Display > Advanced display, nếu không Windows "
                 "có thể để 60 Hz. Cắm cáp DisplayPort hoặc HDMI 2.0 trở lên.",
                 "ms-settings:display-advanceddisplay", "Mở cài đặt")


def check_driver(version: Optional[str]) -> Check:
    return Check("Driver NVIDIA", version or "Không đọc được", None,
                 "Cập nhật 1-2 tháng một lần qua NVIDIA App, hoặc khi game mới ra mắt.", "", "")


def check_disk_space(free_pct: Optional[float]) -> Check:
    if free_pct is None:
        return Check("Dung lượng trống ổ hệ thống", "Không đọc được", None, "", "", "")
    ok = free_pct >= 15
    return Check("Dung lượng trống ổ hệ thống", f"Còn {free_pct:.0f}%", ok,
                 "SSD gần đầy chạy chậm hơn. Dùng tab Dọn rác và Quét ổ đĩa để giải phóng." if not ok else
                 "Còn đủ chỗ trống.", "", "")


def heavy_processes(limit: int = 8) -> list[tuple[str, float, float]]:
    """Tiến trình đang tốn RAM nhiều nhất: (tên, RAM MB, CPU %)."""
    import psutil
    procs = []
    for p in psutil.process_iter(["name", "memory_info", "cpu_percent"]):
        try:
            mem = p.info["memory_info"].rss / 1024 ** 2 if p.info["memory_info"] else 0
            procs.append((p.info["name"] or "?", mem, p.info["cpu_percent"] or 0.0))
        except (psutil.Error, AttributeError):
            continue
    agg: dict[str, list[float]] = {}
    for name, mem, cpu in procs:
        a = agg.setdefault(name, [0.0, 0.0])
        a[0] += mem
        a[1] += cpu
    rows = sorted(((n, v[0], v[1]) for n, v in agg.items() if n.lower() not in ("system idle process", "idle")),
                  key=lambda r: r[1], reverse=True)
    return rows[:limit]


# ---------- gợi ý thiết lập trong game ----------

@dataclass
class SettingTip:
    setting: str
    impact: str        # Rất cao / Cao / Vừa / Thấp
    advice: str


GAME_SETTING_TIPS: list[SettingTip] = [
    SettingTip("Ray tracing (dò tia)", "Rất cao", "Tắt, hoặc chỉ để Thấp. RTX 3060 chỉ nên bật kèm DLSS."),
    SettingTip("DLSS / FSR / XeSS", "Tăng FPS mạnh", "Bật DLSS Chất lượng (Quality) ở 1440p, Cân bằng nếu cần thêm FPS."),
    SettingTip("Bóng đổ (Shadows)", "Cao", "Để Trung bình. Khác biệt hình ảnh so với Cao rất ít."),
    SettingTip("Sương mù, mây, ánh sáng thể tích", "Cao", "Trung bình hoặc Thấp."),
    SettingTip("Phản chiếu (Reflections / SSR)", "Vừa đến cao", "Trung bình."),
    SettingTip("Khử răng cưa (Anti-aliasing)", "Vừa đến cao", "Dùng TAA hoặc DLSS/DLAA. Tránh MSAA 4x-8x."),
    SettingTip("Che khuất môi trường (AO)", "Vừa", "Trung bình. HBAO+ đẹp hơn SSAO, tốn hơn chút."),
    SettingTip("Khoảng cách nhìn, mật độ cỏ, đám đông", "Vừa (nặng CPU)", "Hạ nếu CPU 100% mà GPU dưới 90%."),
    SettingTip("Chất lượng texture", "Thấp nếu đủ VRAM", "12 GB VRAM: để Cao hoặc Max. Hạ nếu VRAM gần đầy."),
    SettingTip("Lọc bất đẳng hướng (Anisotropic)", "Rất thấp", "Để 16x."),
    SettingTip("Mờ chuyển động, nhiễu hạt, quang sai", "Thấp", "Tắt cho hình rõ hơn."),
    SettingTip("V-Sync", "Tăng độ trễ", "Tắt trong game. Dùng G-Sync/FreeSync và giới hạn FPS thấp hơn tần số quét 3 FPS."),
    SettingTip("NVIDIA Reflex", "Giảm độ trễ", "Bật On (hoặc On + Boost) với game bắn súng, đối kháng."),
    SettingTip("Chế độ hiển thị", "Vừa", "Toàn màn hình hoặc Borderless. Lớp phủ của app hiện được ở Borderless/Windowed."),
]


@dataclass
class GamePlan:
    target: str
    preset: str
    lines: list[str] = field(default_factory=list)


def plan_for_game(name: str, est: Optional[Estimate], spec: PCSpec) -> GamePlan:
    """Gợi ý mục tiêu độ phân giải và thứ tự chỉnh cho một game, dựa vào kết quả ước lượng."""
    r = est.ratio if est else None
    if r is None:
        target, preset = "Chưa rõ", "Bắt đầu với preset Cao rồi chỉnh theo FPS thực tế"
    elif r >= 1.6:
        target, preset = "2K (1440p)", "Cao hoặc Max"
    elif r >= 1.25:
        target, preset = "1080p, thử 2K", "Max ở 1080p, Cao ở 2K"
    elif r >= 1.0:
        target, preset = "1080p", "Cao"
    elif r >= 0.75:
        target, preset = "1080p", "Trung bình"
    else:
        target, preset = "1080p", "Thấp, có thể cần FSR/DLSS Hiệu năng"
    if r is None:
        lines = ["Bắt đầu với preset Cao ở 1080p, rồi đo FPS 5-10 phút bằng tab Theo dõi. "
                 "Thêm game vào tab Cấu hình game để có gợi ý riêng."]
    else:
        lines = [f"Chọn preset {preset} ở {target}, rồi đo FPS 5-10 phút bằng tab Theo dõi."]
    if spec.is_rtx:
        lines.append("Bật DLSS Chất lượng nếu game có. Nếu game có Frame Generation (chỉ RTX 40 trở lên) thì RTX 30 không dùng được, "
                     "thay bằng FSR 3 Frame Generation nếu có.")
    lines.append("Nếu tải GPU dưới 90% và tải CPU cao: game đang nghẽn CPU, hạ khoảng cách nhìn, mật độ đám đông; "
                 "tăng độ phân giải hoặc thiết lập hình không làm giảm FPS.")
    lines.append("Nếu tải GPU 97-99%: game đang nghẽn GPU, hạ theo thứ tự bảng bên dưới (ray tracing, bóng đổ, sương mù...).")
    if spec.vram_gb:
        lines.append(f"Theo dõi VRAM: card có {spec.vram_gb:.0f} GB. Trên 90% thì hạ texture một bậc.")
    if est and est.meets_min is False:
        lines.insert(0, "Máy chưa đạt mức tối thiểu: dùng preset Thấp, độ phân giải 1080p và upscaler chế độ Hiệu năng.")
    return GamePlan(target, preset, lines)
