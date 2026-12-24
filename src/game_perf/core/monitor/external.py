"""Tìm RivaTuner và LibreHardwareMonitor đã có trên máy chưa, để app không nhắc tải lại."""

from __future__ import annotations

import os
import sys
from pathlib import Path
from typing import Iterable, Optional

from game_perf.core.paths import tools_dir

LHM_EXE = "LibreHardwareMonitor.exe"
APP_ROOT = Path(__file__).resolve().parents[4]


def _first_file(paths: Iterable[Path]) -> Optional[Path]:
    for p in paths:
        try:
            if p.is_file():
                return p
        except OSError:
            continue
    return None


def _rtss_from_registry() -> Optional[Path]:
    if sys.platform != "win32":
        return None
    import winreg
    for key in (r"SOFTWARE\WOW6432Node\Unwinder\RTSS", r"SOFTWARE\Unwinder\RTSS"):
        try:
            with winreg.OpenKey(winreg.HKEY_LOCAL_MACHINE, key) as k:
                return Path(winreg.QueryValueEx(k, "InstallPath")[0])
        except OSError:
            continue
    return None


def find_rtss() -> Optional[Path]:
    reg = _rtss_from_registry()
    default = Path(os.environ.get("ProgramFiles(x86)", r"C:\Program Files (x86)")) \
        / "RivaTuner Statistics Server" / "RTSS.exe"
    return _first_file([reg, default] if reg else [default])


def find_lhm(remembered: str = "", roots: Iterable[Path] | None = None) -> Optional[Path]:
    """LibreHardwareMonitor là bản giải nén, không có trong registry: tìm ở nơi đã nhớ, thư mục tools
    và thư mục CongCu đặt cạnh app."""
    if roots is None:
        roots = (tools_dir(), APP_ROOT.parent / "CongCu")
    paths = [Path(remembered)] if remembered else []
    for root in roots:
        paths += [root / LHM_EXE, root / "LibreHardwareMonitor" / LHM_EXE]
    return _first_file(paths)


def running_lhm_path() -> Optional[Path]:
    """Đường dẫn LibreHardwareMonitor đang chạy (để nhớ cho lần sau)."""
    import psutil
    for p in psutil.process_iter(["name"]):
        if (p.info["name"] or "").lower() == LHM_EXE.lower():
            try:
                return Path(p.exe())
            except (psutil.Error, OSError):
                return None
    return None
