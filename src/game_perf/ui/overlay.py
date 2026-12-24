"""Lớp phủ hiện FPS, nhiệt độ... đè lên game.

Là một cửa sổ luôn nằm trên cùng, trong suốt và không nhận chuột (bấm xuyên qua được).
Hiện được trên game chạy Borderless/Windowed. Game ở chế độ Toàn màn hình độc quyền
(exclusive fullscreen) sẽ che mất cửa sổ này: khi đó hãy dùng RivaTuner Statistics Server.
Phím tắt toàn hệ thống Ctrl+Shift+F10 để bật/tắt (chỉ Windows)."""

from __future__ import annotations

import sys

from PySide6.QtCore import QAbstractNativeEventFilter, QObject, QRectF, Qt, Signal
from PySide6.QtGui import QColor, QFont, QGuiApplication, QPainter
from PySide6.QtWidgets import QApplication, QWidget

from game_perf.core.monitor.models import Snapshot
from game_perf.core.util import fmt_num

ITEM_LABELS = {
    "fps": "FPS", "frametime": "Khung hình", "cpu": "CPU", "cpu_temp": "CPU °C", "gpu": "GPU",
    "gpu_temp": "GPU °C", "vram": "VRAM", "ram": "RAM", "gpu_power": "GPU W", "gpu_clock": "Xung GPU",
}


def overlay_lines(s: Snapshot, items: list[str]) -> list[tuple[str, str]]:
    gb = 1024 ** 3
    values = {
        "fps": fmt_num(s.fps) + (f"  (1%: {s.fps_low1:.0f})" if s.fps_low1 else ""),
        "frametime": fmt_num(s.frametime, "ms", 1),
        "cpu": fmt_num(s.cpu_load, "%"),
        "cpu_temp": fmt_num(s.cpu_temp, "°C"),
        "gpu": fmt_num(s.gpu_load, "%"),
        "gpu_temp": fmt_num(s.gpu_temp, "°C"),
        "vram": f"{s.vram_used / gb:.1f}/{s.vram_total / gb:.0f} GB" if s.vram_used and s.vram_total else "-",
        "ram": f"{s.ram_used / gb:.1f}/{s.ram_total / gb:.0f} GB" if s.ram_used and s.ram_total else "-",
        "gpu_power": fmt_num(s.gpu_power, "W"),
        "gpu_clock": fmt_num(s.gpu_clock, "MHz"),
    }
    return [(ITEM_LABELS[k], values[k]) for k in items if k in values]


class RtssOverlay:
    """Lớp phủ qua RivaTuner: ghi chữ vào ô OSD của RTSS mỗi lần đo. Hiện được cả khi game toàn màn hình."""

    def __init__(self, items: list[str], colors: bool = True):
        self.items = items
        self.colors = colors
        self.active = False
        self.last_ok = False

    @staticmethod
    def rtss_running() -> bool:
        from game_perf.core.monitor.rtss import RtssConnection
        return RtssConnection.available()

    def show(self) -> None:
        self.active = True

    def update_snapshot(self, s: Snapshot) -> bool:
        if not self.active:
            return False
        from game_perf.core.monitor.rtss import RtssConnection, osd_text
        with RtssConnection.open() as mem:
            self.last_ok = bool(mem is not None and mem.write_osd(osd_text(overlay_lines(s, self.items), self.colors)))
        return self.last_ok

    def hide(self) -> None:
        self.active = False
        from game_perf.core.monitor.rtss import RtssConnection
        with RtssConnection.open() as mem:
            if mem is not None:
                mem.release_osd()

    def isVisible(self) -> bool:  # noqa: N802 (cùng tên với QWidget để dùng chung)
        return self.active

    def close(self) -> None:
        if self.active:
            self.hide()


class OverlayWindow(QWidget):
    def __init__(self, items: list[str], corner: str = "top-left", opacity: float = 0.85):
        flags = (Qt.FramelessWindowHint | Qt.WindowStaysOnTopHint | Qt.Tool | Qt.WindowTransparentForInput
                 | Qt.WindowDoesNotAcceptFocus)
        super().__init__(None, flags)
        self.setAttribute(Qt.WA_TranslucentBackground)
        self.setAttribute(Qt.WA_ShowWithoutActivating)
        self.items = items
        self.corner = corner
        self.bg_opacity = opacity
        self.lines: list[tuple[str, str]] = []
        self.font_ = QFont("Consolas", 11)
        self.font_.setStyleHint(QFont.Monospace)
        self.font_.setBold(True)

    def update_snapshot(self, s: Snapshot) -> None:
        self.lines = overlay_lines(s, self.items)
        self._resize()
        self.update()
        self._keep_on_top()

    def _keep_on_top(self) -> None:
        """Có game tự đặt mình luôn trên cùng (vd Ori) và che lớp phủ: đưa lớp phủ lên lại, không lấy tiêu điểm."""
        if sys.platform != "win32" or not self.isVisible() or QGuiApplication.platformName() != "windows":
            return
        import ctypes
        from ctypes import wintypes
        HWND_TOPMOST, NOSIZE_NOMOVE_NOACTIVATE = -1, 0x13
        ctypes.windll.user32.SetWindowPos(wintypes.HWND(int(self.winId())), wintypes.HWND(HWND_TOPMOST),
                                          0, 0, 0, 0, NOSIZE_NOMOVE_NOACTIVATE)

    def _resize(self) -> None:
        from PySide6.QtGui import QFontMetrics
        fm = QFontMetrics(self.font_)
        w = max((fm.horizontalAdvance(f"{a:<11}{b}") for a, b in self.lines), default=160) + 24
        h = max(1, len(self.lines)) * (fm.height() + 2) + 16
        self.resize(w, h)
        screen = QGuiApplication.primaryScreen().availableGeometry()
        m = 12
        x = screen.left() + m if "left" in self.corner else screen.right() - w - m
        y = screen.top() + m if "top" in self.corner else screen.bottom() - h - m
        self.move(x, y)

    def paintEvent(self, event) -> None:
        qp = QPainter(self)
        qp.setRenderHint(QPainter.Antialiasing)
        bg = QColor(10, 12, 16)
        bg.setAlphaF(max(0.0, min(1.0, self.bg_opacity)))
        qp.setBrush(bg)
        qp.setPen(Qt.NoPen)
        qp.drawRoundedRect(QRectF(self.rect()), 8, 8)
        qp.setFont(self.font_)
        fm = qp.fontMetrics()
        y = 8
        for label, value in self.lines:
            qp.setPen(QColor("#9fb3ff"))
            qp.drawText(12, y + fm.ascent(), label)
            qp.setPen(QColor("#ffffff") if label != "FPS" else QColor("#7CFC9A"))
            qp.drawText(12 + fm.horizontalAdvance("W" * 11), y + fm.ascent(), value)
            y += fm.height() + 2
        qp.end()


# ---------------- phím tắt toàn hệ thống (Windows) ----------------

class _HotkeyFilter(QAbstractNativeEventFilter):
    def __init__(self, callback):
        super().__init__()
        self.callback = callback

    def nativeEventFilter(self, event_type, message):  # noqa: N802 (tên của Qt)
        if event_type in (b"windows_generic_MSG", "windows_generic_MSG"):
            import ctypes.wintypes
            msg = ctypes.wintypes.MSG.from_address(int(message))
            if msg.message == 0x0312 and msg.wParam == GlobalHotkey.HOTKEY_ID:  # WM_HOTKEY
                self.callback()
                return True, 0
        return False, 0


class GlobalHotkey(QObject):
    """Đăng ký Ctrl+Shift+F10. Trên hệ điều hành khác không làm gì."""

    triggered = Signal()
    HOTKEY_ID = 0xB00B
    MOD_CONTROL, MOD_SHIFT, MOD_NOREPEAT = 0x2, 0x4, 0x4000
    VK_F10 = 0x79
    label = "Ctrl+Shift+F10"

    def __init__(self, parent=None):
        super().__init__(parent)
        self.registered = False
        self._filter = None

    def register(self) -> bool:
        if sys.platform != "win32" or self.registered:
            return self.registered
        import ctypes
        ok = ctypes.windll.user32.RegisterHotKey(None, self.HOTKEY_ID,
                                                 self.MOD_CONTROL | self.MOD_SHIFT | self.MOD_NOREPEAT, self.VK_F10)
        if ok:
            self._filter = _HotkeyFilter(self.triggered.emit)
            QApplication.instance().installNativeEventFilter(self._filter)
            self.registered = True
        return self.registered

    def unregister(self) -> None:
        if self.registered and sys.platform == "win32":
            import ctypes
            ctypes.windll.user32.UnregisterHotKey(None, self.HOTKEY_ID)
            QApplication.instance().removeNativeEventFilter(self._filter)
            self.registered = False
