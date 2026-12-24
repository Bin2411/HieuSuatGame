"""Nối với RivaTuner Statistics Server (RTSS, miễn phí, đi kèm MSI Afterburner).

RTSS chèn lớp phủ thẳng vào game nên hiện được ở MỌI chế độ, kể cả Toàn màn hình độc quyền.
App làm hai việc qua vùng nhớ chung "RTSSSharedMemoryV2" mà RTSS công bố cho phần mềm khác:
1. Ghi chữ (FPS, nhiệt độ...) vào một ô OSD riêng, RTSS vẽ chữ đó lên game.
2. Đọc FPS mà RTSS đo được cho từng game, không cần PresentMon hay quyền quản trị.

Bố cục vùng nhớ theo file RTSSSharedMemory.h trong bộ SDK của RTSS. Phần đọc/ghi làm trên một
buffer bất kỳ (memoryview) để kiểm thử được mà không cần Windows.
"""

from __future__ import annotations

import struct
import sys
from dataclasses import dataclass
from typing import Optional

MAPPING_NAME = "RTSSSharedMemoryV2"
SIGNATURE = 0x52545353          # 'RTSS'
OWNER = "HieuSuatGame"
DOWNLOAD_URL = "https://www.guru3d.com/download/rtss-rivatuner-statistics-server-download"

# Phần đầu: 9 DWORD (signature, version, app size/offset/count, osd size/offset/count, osd frame), rồi dwBusy.
HEADER = struct.Struct("<9I")
OFF_OSD_FRAME = 32
OFF_BUSY = 36
# Ô OSD: szOSD[256], szOSDOwner[256], szOSDEx[4096] (từ v2.7)
OSD_TEXT, OSD_OWNER, OSD_TEXT_EX = 0, 256, 512
OSD_TEXT_MAX, OSD_TEXT_EX_MAX = 255, 4095
# Ô ứng dụng: dwProcessID, szName[260], dwFlags, dwTime0, dwTime1, dwFrames, dwFrameTime
APP_PID, APP_NAME, APP_FLAGS, APP_TIME0, APP_TIME1, APP_FRAMES, APP_FRAMETIME = 0, 4, 264, 268, 272, 276, 280


@dataclass
class Header:
    signature: int
    version: int
    app_entry_size: int
    app_arr_offset: int
    app_arr_size: int
    osd_entry_size: int
    osd_arr_offset: int
    osd_arr_size: int
    osd_frame: int

    @property
    def valid(self) -> bool:
        return self.signature == SIGNATURE and self.version >= 0x00020000

    @property
    def version_text(self) -> str:
        return f"{self.version >> 16}.{self.version & 0xFFFF}"

    def needed_size(self) -> int:
        return max(self.app_arr_offset + self.app_arr_size * self.app_entry_size,
                   self.osd_arr_offset + self.osd_arr_size * self.osd_entry_size, OFF_BUSY + 4)


@dataclass
class AppStat:
    pid: int
    name: str
    fps: Optional[float]
    frametime_ms: Optional[float]


def _cstr(buf, off: int, size: int) -> str:
    raw = bytes(buf[off:off + size])
    return raw.split(b"\0", 1)[0].decode("mbcs" if sys.platform == "win32" else "latin-1", "replace")


class RtssMemory:
    """Đọc/ghi vùng nhớ RTSS. buf là buffer ghi được (memoryview / bytearray)."""

    def __init__(self, buf):
        self.buf = memoryview(buf).cast("B") if not isinstance(buf, memoryview) else buf.cast("B")
        self.h = Header(*HEADER.unpack_from(self.buf, 0))

    def _u32(self, off: int) -> int:
        return struct.unpack_from("<I", self.buf, off)[0]

    def _osd_entry(self, i: int) -> int:
        return self.h.osd_arr_offset + i * self.h.osd_entry_size

    # ----- OSD -----
    def _find_slot(self, owner: str, claim: bool) -> Optional[int]:
        """Ô 0 để dành cho MSI Afterburner. Lượt 1 tìm ô của mình, lượt 2 lấy ô trống."""
        name = owner.encode("ascii")[:255]
        for i in range(1, self.h.osd_arr_size):
            off = self._osd_entry(i)
            if bytes(self.buf[off + OSD_OWNER:off + OSD_OWNER + 256]).split(b"\0", 1)[0] == name:
                return off
        if not claim:
            return None
        for i in range(1, self.h.osd_arr_size):
            off = self._osd_entry(i)
            if self.buf[off + OSD_OWNER] == 0:
                self.buf[off + OSD_OWNER:off + OSD_OWNER + 256] = name + b"\0" * (256 - len(name))
                return off
        return None

    def _bump_frame(self) -> None:
        struct.pack_into("<I", self.buf, OFF_OSD_FRAME, (self._u32(OFF_OSD_FRAME) + 1) & 0xFFFFFFFF)

    def write_osd(self, text: str, owner: str = OWNER) -> bool:
        """Ghi chữ vào ô OSD của app. Trả về False nếu không còn ô trống hoặc RTSS đang bận."""
        if not self.h.valid:
            return False
        uses_busy = self.h.version >= 0x0002000E
        if uses_busy:
            if self._u32(OFF_BUSY) & 1:
                return False  # RTSS đang vẽ: bỏ lần này, lần đo sau ghi tiếp
            struct.pack_into("<I", self.buf, OFF_BUSY, self._u32(OFF_BUSY) | 1)
        try:
            off = self._find_slot(owner, claim=True)
            if off is None:
                return False
            data = text.encode("ascii", "replace")
            if self.h.version >= 0x00020007 and self.h.osd_entry_size >= OSD_TEXT_EX + 4096:
                data = data[:OSD_TEXT_EX_MAX]
                self.buf[off + OSD_TEXT_EX:off + OSD_TEXT_EX + len(data) + 1] = data + b"\0"
            else:
                data = data[:OSD_TEXT_MAX]
                self.buf[off + OSD_TEXT:off + OSD_TEXT + len(data) + 1] = data + b"\0"
            self._bump_frame()
            return True
        finally:
            if uses_busy:
                struct.pack_into("<I", self.buf, OFF_BUSY, self._u32(OFF_BUSY) & ~1 & 0xFFFFFFFF)

    def release_osd(self, owner: str = OWNER) -> bool:
        """Xóa ô OSD của app (khi tắt lớp phủ hoặc thoát app)."""
        if not self.h.valid:
            return False
        off = self._find_slot(owner, claim=False)
        if off is None:
            return False
        self.buf[off:off + self.h.osd_entry_size] = b"\0" * self.h.osd_entry_size
        self._bump_frame()
        return True

    # ----- FPS do RTSS đo -----
    def apps(self) -> list[AppStat]:
        out = []
        if not self.h.valid:
            return out
        for i in range(self.h.app_arr_size):
            off = self.h.app_arr_offset + i * self.h.app_entry_size
            pid = self._u32(off + APP_PID)
            if not pid:
                continue
            t0, t1 = self._u32(off + APP_TIME0), self._u32(off + APP_TIME1)
            frames = self._u32(off + APP_FRAMES)
            ft = self._u32(off + APP_FRAMETIME)
            fps = 1000.0 * frames / (t1 - t0) if t0 and t1 > t0 and frames else None
            out.append(AppStat(pid, _cstr(self.buf, off + APP_NAME, 260), fps, ft / 1000.0 if ft else None))
        return out


def pick_app(apps: list[AppStat], foreground_pid: Optional[int] = None, preferred: str = "") -> Optional[AppStat]:
    """Chọn game cần hiện: tên người dùng chọn > cửa sổ đang mở trên cùng > game có FPS."""
    live = [a for a in apps if a.fps]
    if preferred:
        p = preferred.lower()
        return next((a for a in live if a.name.lower().endswith(p)), None)
    if foreground_pid:
        fg = next((a for a in live if a.pid == foreground_pid), None)
        if fg:
            return fg
    return live[-1] if live else None


# ---------------- mở vùng nhớ trên Windows ----------------

class RtssConnection:
    """Mở vùng nhớ chung của RTSS (chỉ Windows). Mỗi lần dùng mở lại, vì RTSS có thể tắt/mở bất cứ lúc nào."""

    @staticmethod
    def available() -> bool:
        with RtssConnection.open() as mem:
            return mem is not None

    @staticmethod
    def open():
        return _Mapped()


class _Mapped:
    def __init__(self):
        self.handle = None
        self.addr = None
        self.mem: Optional[RtssMemory] = None

    def __enter__(self) -> Optional[RtssMemory]:
        if sys.platform != "win32":
            return None
        import ctypes
        from ctypes import wintypes
        k32 = ctypes.WinDLL("kernel32", use_last_error=True)
        k32.OpenFileMappingW.restype = wintypes.HANDLE
        k32.OpenFileMappingW.argtypes = [wintypes.DWORD, wintypes.BOOL, wintypes.LPCWSTR]
        k32.MapViewOfFile.restype = ctypes.c_void_p
        k32.MapViewOfFile.argtypes = [wintypes.HANDLE, wintypes.DWORD, wintypes.DWORD, wintypes.DWORD, ctypes.c_size_t]
        FILE_MAP_ALL_ACCESS = 0xF001F
        self.handle = k32.OpenFileMappingW(FILE_MAP_ALL_ACCESS, False, MAPPING_NAME)
        if not self.handle:
            return None
        self.addr = k32.MapViewOfFile(self.handle, FILE_MAP_ALL_ACCESS, 0, 0, 0)
        if not self.addr:
            return None
        head = (ctypes.c_char * HEADER.size).from_address(self.addr)
        h = Header(*HEADER.unpack_from(bytes(head), 0))
        if not h.valid:
            return None
        full = (ctypes.c_char * h.needed_size()).from_address(self.addr)
        self.mem = RtssMemory(memoryview(full))
        return self.mem

    def __exit__(self, *exc) -> None:
        if sys.platform != "win32":
            return
        import ctypes
        k32 = ctypes.WinDLL("kernel32")
        if self.mem is not None:
            self.mem.buf.release()
        if self.addr:
            k32.UnmapViewOfFile(ctypes.c_void_p(self.addr))
        if self.handle:
            k32.CloseHandle(self.handle)


def foreground_pid() -> Optional[int]:
    if sys.platform != "win32":
        return None
    import ctypes
    from ctypes import wintypes
    user32 = ctypes.windll.user32
    hwnd = user32.GetForegroundWindow()
    if not hwnd:
        return None
    pid = wintypes.DWORD()
    user32.GetWindowThreadProcessId(hwnd, ctypes.byref(pid))
    return pid.value or None


def exclusive_fullscreen() -> bool:
    """Có game đang ở Toàn màn hình độc quyền không. Khi đó cửa sổ nổi bị che, chỉ RivaTuner hiện được."""
    if sys.platform != "win32":
        return False
    import ctypes
    QUNS_RUNNING_D3D_FULL_SCREEN = 3
    state = ctypes.c_int()
    hr = ctypes.windll.shell32.SHQueryUserNotificationState(ctypes.byref(state))
    return hr == 0 and state.value == QUNS_RUNNING_D3D_FULL_SCREEN


# ---------------- chữ hiện trên game ----------------

def osd_text(lines: list[tuple[str, str]], colors: bool = True) -> str:
    """Dựng chữ cho RTSS. Thẻ <C=RRGGBB> đổi màu, <C> trả về màu mặc định (định dạng của RTSS).
    Chỉ dùng chữ không dấu vì RTSS vẽ chữ theo bảng mã ANSI."""
    out = []
    for label, value in lines:
        label = _ascii(label)
        value = _ascii(value)
        if colors:
            vcol = "7CFC9A" if label == "FPS" else "FFFFFF"
            out.append(f"<C=9FB3FF>{label:<6}<C> <C={vcol}>{value}<C>")
        else:
            out.append(f"{label:<6} {value}")
    return "\n".join(out)


_VN = str.maketrans("àáạảãâầấậẩẫăằắặẳẵèéẹẻẽêềếệểễìíịỉĩòóọỏõôồốộổỗơờớợởỡùúụủũưừứựửữỳýỵỷỹđ"
                    "ÀÁẠẢÃÂẦẤẬẨẪĂẰẮẶẲẴÈÉẸẺẼÊỀẾỆỂỄÌÍỊỈĨÒÓỌỎÕÔỒỐỘỔỖƠỜỚỢỞỠÙÚỤỦŨƯỪỨỰỬỮỲÝỴỶỸĐ",
                    "aaaaaaaaaaaaaaaaaeeeeeeeeeeeiiiiiooooooooooooooooouuuuuuuuuuuyyyyyd"
                    "AAAAAAAAAAAAAAAAAEEEEEEEEEEEIIIIIOOOOOOOOOOOOOOOOOUUUUUUUUUUUYYYYYD")


def _ascii(s: str) -> str:
    s = s.translate(_VN).replace("°C", "C").replace("°", "")
    return s.encode("ascii", "replace").decode("ascii")
