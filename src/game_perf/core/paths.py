"""Nơi lưu dữ liệu trên máy."""

from __future__ import annotations

import os
import sys
from pathlib import Path

from game_perf import APP_ID

IS_WINDOWS = sys.platform == "win32"


def data_dir() -> Path:
    """Thư mục dữ liệu. Có thể đổi bằng biến môi trường HIEUSUATGAME_DATA_DIR."""
    override = os.environ.get("HIEUSUATGAME_DATA_DIR")
    if override:
        path = Path(override)
    elif IS_WINDOWS:
        path = Path(os.environ.get("APPDATA", Path.home())) / APP_ID
    else:
        path = Path(os.environ.get("XDG_DATA_HOME", Path.home() / ".local" / "share")) / APP_ID
    path.mkdir(parents=True, exist_ok=True)
    return path


def tools_dir() -> Path:
    """Chỗ đặt công cụ ngoài (PresentMon.exe). Không bị xóa khi cập nhật app."""
    path = data_dir() / "tools"
    path.mkdir(parents=True, exist_ok=True)
    return path


def logs_dir() -> Path:
    path = data_dir() / "logs"
    path.mkdir(parents=True, exist_ok=True)
    return path


def is_admin() -> bool:
    if not IS_WINDOWS:
        try:
            return os.geteuid() == 0
        except AttributeError:
            return False
    try:
        import ctypes
        return bool(ctypes.windll.shell32.IsUserAnAdmin())
    except Exception:
        return False
