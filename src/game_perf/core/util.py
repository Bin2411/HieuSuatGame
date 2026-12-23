"""Hàm nhỏ dùng chung."""

from __future__ import annotations

import os
import re
import subprocess
import sys


def fmt_bytes(n: float | int | None) -> str:
    if n is None:
        return "-"
    n = float(n)
    for unit in ("B", "KB", "MB", "GB", "TB"):
        if abs(n) < 1024 or unit == "TB":
            return f"{n:.0f} {unit}" if unit in ("B", "KB") else f"{n:.1f} {unit}"
        n /= 1024
    return f"{n:.1f} TB"


def fmt_num(v: float | None, unit: str = "", digits: int = 0) -> str:
    if v is None:
        return "-"
    return f"{v:.{digits}f}{(' ' + unit) if unit else ''}"


def run_hidden(args: list[str], timeout: float = 30) -> subprocess.CompletedProcess:
    """Chạy lệnh không bật cửa sổ console (Windows)."""
    kwargs = {}
    if sys.platform == "win32":
        kwargs["creationflags"] = 0x08000000  # CREATE_NO_WINDOW
    return subprocess.run(args, capture_output=True, text=True, timeout=timeout,
                          encoding="utf-8", errors="replace", **kwargs)


def powershell(command: str, timeout: float = 30) -> str:
    """Chạy một lệnh PowerShell, trả về stdout. Chỉ dùng trên Windows."""
    if sys.platform != "win32":
        raise OSError("PowerShell chỉ có trên Windows")
    res = run_hidden(["powershell", "-NoProfile", "-NonInteractive", "-ExecutionPolicy", "Bypass",
                      "-Command", command], timeout=timeout)
    if res.returncode != 0 and not res.stdout.strip():
        raise OSError(res.stderr.strip() or f"PowerShell lỗi {res.returncode}")
    return res.stdout


_WINVAR = re.compile(r"%([^%]+)%")


def expand(path: str) -> str:
    """Thay %BIẾN% (kiểu Windows, trên mọi hệ điều hành) và ~. Biến không có thì giữ nguyên."""
    path = _WINVAR.sub(lambda m: os.environ.get(m.group(1), m.group(0)), path)
    return os.path.expandvars(os.path.expanduser(path))
