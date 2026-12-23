"""Quét virus bằng Microsoft Defender có sẵn trong Windows, và gợi ý phần mềm chuyên dụng."""

from __future__ import annotations

import json
import os
import subprocess
import sys
from dataclasses import dataclass
from pathlib import Path
from typing import Callable, Optional

from game_perf.core.util import powershell

SCAN_QUICK, SCAN_FULL, SCAN_CUSTOM = 1, 2, 3


@dataclass
class DefenderStatus:
    available: bool
    antivirus_on: Optional[bool] = None
    realtime_on: Optional[bool] = None
    signature_updated: str = ""
    signature_age_days: Optional[int] = None
    last_quick_scan: str = ""
    last_full_scan: str = ""
    message: str = ""


def _fmt_date(v) -> str:
    if not v:
        return ""
    s = str(v)
    if s.startswith("/Date("):  # PowerShell 5 ConvertTo-Json
        import datetime as dt
        ms = int(s[6:].split(")")[0].split("+")[0].split("-")[0])
        return dt.datetime.fromtimestamp(ms / 1000).strftime("%d/%m/%Y %H:%M")
    return s.replace("T", " ")[:16]


def parse_status(data: dict) -> DefenderStatus:
    return DefenderStatus(
        available=True,
        antivirus_on=data.get("AntivirusEnabled"),
        realtime_on=data.get("RealTimeProtectionEnabled"),
        signature_updated=_fmt_date(data.get("AntivirusSignatureLastUpdated")),
        signature_age_days=data.get("AntivirusSignatureAge"),
        last_quick_scan=_fmt_date(data.get("QuickScanEndTime")),
        last_full_scan=_fmt_date(data.get("FullScanEndTime")),
    )


def get_status() -> DefenderStatus:
    if sys.platform != "win32":
        return DefenderStatus(False, message="Chỉ có trên Windows")
    try:
        out = powershell("Get-MpComputerStatus | Select-Object AntivirusEnabled,RealTimeProtectionEnabled,"
                         "AntivirusSignatureLastUpdated,AntivirusSignatureAge,QuickScanEndTime,FullScanEndTime "
                         "| ConvertTo-Json -Compress", 20)
        return parse_status(json.loads(out))
    except Exception as exc:
        return DefenderStatus(False, message=f"Không đọc được Defender (có thể đang dùng phần mềm diệt virus khác): {exc}")


def mpcmdrun() -> Optional[Path]:
    base = Path(os.environ.get("ProgramFiles", r"C:\Program Files")) / "Windows Defender" / "MpCmdRun.exe"
    if base.exists():
        return base
    plat = Path(os.environ.get("ProgramData", r"C:\ProgramData")) / "Microsoft" / "Windows Defender" / "Platform"
    if plat.is_dir():
        versions = sorted((p for p in plat.iterdir() if (p / "MpCmdRun.exe").exists()), reverse=True)
        if versions:
            return versions[0] / "MpCmdRun.exe"
    return None


def build_scan_args(scan_type: int, path: str = "") -> list[str]:
    args = ["-Scan", "-ScanType", str(scan_type)]
    if scan_type == SCAN_CUSTOM:
        if not path:
            raise ValueError("Chưa chọn thư mục cần quét")
        args += ["-File", path]
    return args


def summarize_output(text: str) -> tuple[Optional[bool], str]:
    """(có mối đe dọa?, câu tóm tắt) từ chữ MpCmdRun in ra."""
    low = text.lower()
    if "found no threats" in low or "no threats" in low:
        return False, "Không phát hiện mối đe dọa."
    if "threat" in low and ("found" in low or "detected" in low):
        return True, "Có phát hiện mối đe dọa. Mở Windows Security > Virus & threat protection > Protection history để xử lý."
    if "cancel" in low:
        return None, "Đã hủy quét."
    return None, "Đã chạy xong. Xem chi tiết bên dưới."


def run_mpcmdrun(args: list[str], on_line: Callable[[str], None] | None = None) -> tuple[int, str]:
    exe = mpcmdrun()
    if exe is None:
        raise FileNotFoundError("Không tìm thấy MpCmdRun.exe của Microsoft Defender.")
    proc = subprocess.Popen([str(exe), *args], stdout=subprocess.PIPE, stderr=subprocess.STDOUT, text=True,
                            encoding="utf-8", errors="replace", creationflags=0x08000000)
    lines = []
    assert proc.stdout is not None
    for line in proc.stdout:
        line = line.rstrip()
        if line:
            lines.append(line)
            if on_line:
                on_line(line)
    return proc.wait(), "\n".join(lines)


# Phần mềm uy tín (trang chủ chính thức). App chỉ mở trang, không tải hay cài gì.
RECOMMENDED_TOOLS: list[tuple[str, str, str, str]] = [
    ("Microsoft Defender", "Có sẵn trong Windows", "Đủ dùng hằng ngày nếu luôn bật và cập nhật. Không cần cài thêm "
     "phần mềm diệt virus chạy nền khác.", "windowsdefender:"),
    ("Malwarebytes Free", "Quét lần hai", "Bản miễn phí chỉ quét khi bạn bấm, chạy chung với Defender được. "
     "Giỏi bắt phần mềm quảng cáo, công cụ crack độc hại.", "https://www.malwarebytes.com/"),
    ("ESET Online Scanner", "Quét một lần", "Không cần cài lâu dài, quét xong gỡ đi.",
     "https://www.eset.com/int/home/online-scanner/"),
    ("Microsoft Safety Scanner", "Quét một lần", "Công cụ của Microsoft, tải về dùng trong 10 ngày.",
     "https://learn.microsoft.com/en-us/defender-endpoint/safety-scanner-download"),
    ("Kaspersky Virus Removal Tool", "Quét một lần", "Miễn phí, không chạy nền, dùng khi nghi máy nhiễm nặng.",
     "https://www.kaspersky.com/downloads/free-virus-removal-tool"),
    ("Autoruns (Sysinternals)", "Kiểm tra khởi động", "Xem mọi thứ tự chạy cùng Windows, tìm thứ lạ. "
     "Dành cho người rành máy.", "https://learn.microsoft.com/en-us/sysinternals/downloads/autoruns"),
]

SAFETY_TIPS = [
    "Không cài hai phần mềm diệt virus chạy nền cùng lúc: máy chậm và dễ xung đột.",
    "Tải game và mod từ Steam, Epic, GOG, Nexus Mods hoặc trang chính thức của nhà làm game.",
    "Cẩn thận với file crack, cheat, 'tool tăng FPS' lạ: đây là nguồn lây phổ biến nhất ở game thủ.",
    "Bật xác minh hai bước cho Steam (Steam Guard), Epic, Discord.",
]
