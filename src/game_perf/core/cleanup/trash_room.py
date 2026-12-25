"""Thùng rác còn nhận được file không.

Windows xóa hẳn file lớn hơn sức chứa Thùng rác, và khi đầy thì đẩy file cũ nhất ra, đều không báo.
Vì app hứa "lấy lại được", file nào không vừa thì bỏ qua. Chỉ đọc cấu hình, không đổi gì."""

from __future__ import annotations

import os
import sys
from typing import Callable, Optional

from game_perf.core.util import fmt_bytes

_KEY = r"Software\Microsoft\Windows\CurrentVersion\Explorer\BitBucket\Volume"
_DRIVE_FIXED = 3


def read_state(root: str) -> tuple[bool, Optional[int], int]:
    """(ổ có Thùng rác, sức chứa hoặc None nếu không biết, đang dùng), tính bằng byte. root: 'D:\\'."""
    if sys.platform != "win32":
        return True, None, 0
    import ctypes
    import winreg
    from ctypes import wintypes

    class INFO(ctypes.Structure):
        _fields_ = [("cbSize", wintypes.DWORD), ("i64Size", ctypes.c_longlong), ("i64NumItems", ctypes.c_longlong)]

    kernel = ctypes.windll.kernel32
    if kernel.GetDriveTypeW(root) != _DRIVE_FIXED:
        return False, None, 0
    capacity = None
    name = ctypes.create_unicode_buffer(64)
    if kernel.GetVolumeNameForVolumeMountPointW(root, name, 64):
        guid = name.value[name.value.find("{"):name.value.find("}") + 1]
        try:
            with winreg.OpenKey(winreg.HKEY_CURRENT_USER, _KEY + "\\" + guid) as key:
                try:
                    if winreg.QueryValueEx(key, "NukeOnDelete")[0]:
                        return False, None, 0
                except OSError:
                    pass
                capacity = int(winreg.QueryValueEx(key, "MaxCapacity")[0]) * 1024 ** 2
        except OSError:
            pass
    info = INFO()
    info.cbSize = ctypes.sizeof(info)
    used = int(info.i64Size) if ctypes.windll.shell32.SHQueryRecycleBinW(root, ctypes.byref(info)) == 0 else 0
    return True, capacity, used


class TrashRoom:
    """Đọc cấu hình mỗi ổ một lần, rồi tự cộng dung lượng đã chuyển vào."""

    def __init__(self, read: Callable[[str], tuple[bool, Optional[int], int]] = read_state):
        self._read = read
        self._drives: dict[str, list] = {}

    def _drive(self, path: str) -> list:
        root = os.path.splitdrive(os.path.abspath(path))[0].upper() + os.sep
        if root not in self._drives:
            self._drives[root] = list(self._read(root))
        return self._drives[root]

    def refuse(self, path: str, size: int) -> Optional[str]:
        """Lý do không chuyển được vào Thùng rác, hoặc None."""
        enabled, capacity, used = self._drive(path)
        if not enabled:
            return "Ổ này không có Thùng rác nên file sẽ mất hẳn, chưa xóa"
        if capacity is None:
            return None
        if size > capacity:
            return f"Lớn hơn sức chứa Thùng rác ({fmt_bytes(capacity)}) nên sẽ mất hẳn, chưa xóa"
        if used + size > capacity:
            return "Thùng rác sắp đầy, Windows sẽ đẩy file cũ ra. Hãy dọn Thùng rác trước, chưa xóa"
        return None

    def add(self, path: str, size: int) -> None:
        self._drive(path)[2] += size
