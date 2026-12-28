"""Hiệu ứng giao diện: sáng dần khi trỏ chuột, vạch chọn trượt theo tab, trang trượt vào, nút lún khi bấm,
vòng xoay loading, và chạy việc lâu ở luồng nền để app không bị đơ."""

from __future__ import annotations

import math
import time
import traceback
from typing import Any, Callable

from PySide6.QtCore import (
    QEvent, QObject, QRect, QRectF, QRunnable, Qt, QThreadPool, QTimer, Signal,
)
from PySide6.QtGui import QColor, QFont, QIcon, QPainter, QPen, QPixmap
from PySide6.QtWidgets import (
    QAbstractItemView, QPushButton, QStyle, QStyledItemDelegate, QStyleOptionButton, QStylePainter, QTabBar,
    QTabWidget, QWidget,
)

from game_perf.ui import theme


class HoverFader(QObject):
    """Giữ độ 'sáng' (0..1) cho từng khóa (tab, dòng). Khóa đang trỏ sáng dần lên 1,
    khóa vừa rời mờ dần về 0. Gọi on_update mỗi khung hình để vẽ lại."""

    FRAME_MS = 8

    def __init__(self, on_update: Callable[[], None], duration_ms: int = 160, parent=None):
        super().__init__(parent)
        self.on_update = on_update
        self.duration_ms = max(1, duration_ms)
        self.values: dict[Any, float] = {}
        self.targets: dict[Any, float] = {}
        self.last = 0.0
        self.timer = QTimer(self)
        self.timer.setTimerType(Qt.PreciseTimer)
        self.timer.setInterval(self.FRAME_MS)
        self.timer.timeout.connect(self._tick)

    def set_hover(self, key: Any) -> None:
        for k in self.targets:
            self.targets[k] = 0.0
        if key is not None:
            self.targets[key] = 1.0
            self.values.setdefault(key, 0.0)
        if not self.timer.isActive():
            self.last = time.perf_counter()
            self.timer.start()

    def value(self, key: Any) -> float:
        return self.values.get(key, 0.0)

    def _tick(self) -> None:
        now = time.perf_counter()
        ms, self.last = min(50.0, (now - self.last) * 1000), now
        self.step(ms)

    def step(self, ms: float = 16) -> None:
        delta = ms / self.duration_ms
        done = True
        for k in list(self.values):
            target = self.targets.get(k, 0.0)
            v = self.values[k]
            v = min(target, v + delta) if v < target else max(target, v - delta)
            self.values[k] = v
            if v != target:
                done = False
            elif target == 0.0:
                del self.values[k]
                self.targets.pop(k, None)
        if done:
            self.timer.stop()
        self.on_update()


def _color(hex_color: str, alpha: float) -> QColor:
    c = QColor(hex_color)
    c.setAlphaF(max(0.0, min(1.0, alpha)))
    return c


class Glide(QObject):
    """Đưa vài con số tới đích cho êm. Đổi đích giữa chừng thì đi tiếp từ chỗ đang đứng."""

    def __init__(self, on_update: Callable[[], None], tau: float = 0.055, parent=None):
        super().__init__(parent)
        self.on_update, self.tau = on_update, tau
        self.now: list[float] = []
        self.goal: list[float] = []
        self.last = 0.0
        self.timer = QTimer(self)
        self.timer.setTimerType(Qt.PreciseTimer)
        self.timer.setInterval(8)
        self.timer.timeout.connect(self._tick)

    def to(self, *goal: float, jump: bool = False) -> None:
        self.goal = list(goal)
        if jump or len(self.now) != len(goal):
            self.now = list(goal)
            self.timer.stop()
        elif self.now != self.goal and not self.timer.isActive():
            self.last = time.perf_counter()
            self.timer.start()
        self.on_update()

    def _tick(self) -> None:
        t = time.perf_counter()
        keep, self.last = math.exp(-min(0.05, t - self.last) / self.tau), t
        self.now = [g + (n - g) * keep for n, g in zip(self.now, self.goal)]
        if all(abs(n - g) < 0.3 for n, g in zip(self.now, self.goal)):
            self.now = list(self.goal)
            self.timer.stop()
        self.on_update()


class AnimatedTabBar(QTabBar):
    """Nền và vạch của tab đang chọn trượt sang tab mới. Tab đang trỏ chuột thì sáng dần."""

    def __init__(self, parent=None):
        super().__init__(parent)
        self.setMouseTracking(True)
        self.setDrawBase(False)
        self.setCursor(Qt.PointingHandCursor)
        self.fader = HoverFader(self.update, 160, self)
        self.mark = Glide(self.update, parent=self)
        self.shown = -1
        self.currentChanged.connect(lambda _i: self._aim())

    def _aim(self) -> None:
        r = self.tabRect(self.currentIndex())
        moved = self.shown not in (-1, self.currentIndex())
        self.shown = self.currentIndex()
        self.mark.to(r.x(), r.y(), r.width(), r.height(), jump=not moved or not self.isVisible())

    def tabLayoutChange(self) -> None:  # noqa: N802 (tên của Qt)
        super().tabLayoutChange()
        self.shown = -1
        self._aim()

    def mouseMoveEvent(self, event) -> None:
        idx = self.tabAt(event.position().toPoint())
        self.fader.set_hover(idx if idx >= 0 else None)
        super().mouseMoveEvent(event)

    def leaveEvent(self, event) -> None:
        self.fader.set_hover(None)
        super().leaveEvent(event)

    def paintEvent(self, event) -> None:
        p = theme.current()
        painter = QPainter(self)
        painter.setRenderHint(QPainter.Antialiasing)
        painter.setPen(Qt.NoPen)
        for idx, v in self.fader.values.items():
            if isinstance(idx, int) and 0 <= idx < self.count() and idx != self.currentIndex():
                painter.setBrush(_color(p.hover, 0.09 * v))
                painter.drawRoundedRect(QRectF(self.tabRect(idx).adjusted(2, 4, -2, -4)), 9, 9)
        if len(self.mark.now) == 4 and self.count():
            x, y, w, h = self.mark.now
            painter.setBrush(_color(p.accent, 0.16))
            painter.drawRoundedRect(QRectF(x + 2, y + 4, w - 4, h - 8), 9, 9)
            painter.setBrush(QColor(p.accent))
            painter.drawRoundedRect(QRectF(x + w / 2 - 11, y + h - 6, 22, 3), 1.5, 1.5)
        painter.end()
        super().paintEvent(event)


class PageSlide(QWidget):
    """Trang mới trượt vào nhẹ và hiện dần. Chỉ là một tấm ảnh phủ lên trên, xong là gỡ."""

    SECONDS = 0.25

    def __init__(self, page: QWidget, direction: int):
        super().__init__(page.parentWidget())
        self.setAttribute(Qt.WA_TransparentForMouseEvents)
        self.shot, self.direction = page.grab(), direction
        self.setGeometry(page.geometry())
        self.start, self.t = time.perf_counter(), 0.0
        self.timer = QTimer(self)
        self.timer.setTimerType(Qt.PreciseTimer)
        self.timer.timeout.connect(self._tick)
        self.timer.start(8)
        self.show()
        self.raise_()

    def _tick(self) -> None:
        self.t = min(1.0, (time.perf_counter() - self.start) / self.SECONDS)
        if self.t >= 1:
            self.timer.stop()
            self.hide()
            self.deleteLater()
        self.update()

    def paintEvent(self, event) -> None:
        ease = 1 - (1 - self.t) ** 4
        painter = QPainter(self)
        painter.fillRect(self.rect(), QColor(theme.current().bg))
        painter.setOpacity(0.3 + 0.7 * ease)        # không bắt đầu từ 0 để khỏi chớp tối
        painter.drawPixmap(round(self.direction * 28 * (1 - ease)), 0, self.shot)
        painter.end()


class AnimatedTabWidget(QTabWidget):
    def __init__(self, parent=None):
        super().__init__(parent)
        self.setTabBar(AnimatedTabBar(self))
        self.before = 0
        self.slide = None
        self.currentChanged.connect(self._changed)

    def setDocumentMode(self, enabled: bool) -> None:  # noqa: N802 (tên của Qt)
        super().setDocumentMode(enabled)
        self.tabBar().setDrawBase(False)

    def _changed(self, index: int) -> None:
        side, self.before = 1 if index >= self.before else -1, index
        # Đợi Qt xếp xong trang mới rồi mới chụp
        QTimer.singleShot(0, self, lambda: self._slide(index, side))

    def _slide(self, index: int, side: int) -> None:
        page = self.widget(index)
        if page is None or index != self.currentIndex() or not self.isVisible() or page.width() < 2:
            return
        try:
            if self.slide is not None:
                self.slide.hide()
        except RuntimeError:        # tấm cũ đã chạy xong và bị Qt gỡ
            pass
        self.slide = PageSlide(page, side)


# Ký hiệu đứng đầu chữ của nút (vd "🔍  Quét") được vẽ thành biểu tượng một màu hợp với theme
SYMBOLS = {"🔍": 0xE721, "🔎": 0xE721, "🧹": 0xEA99, "📂": 0xE838, "📁": 0xE8B7, "📜": 0xE81C, "🗑": 0xE74D, "🌐": 0xE774,
           "🖵": 0xE7F4, "▶": 0xE768, "■": 0xE71A, "⏺": 0xE7C8, "↺": 0xE777, "⟳": 0xE72C, "⬇": 0xE896, "☀": 0xE706, "🌙": 0xE708,
           "✎": 0xE70F, "⚙": 0xE9E9, "⚡": 0xE945}


class MotionButton(QPushButton):
    """Nút sáng dần khi trỏ chuột và lún nhẹ khi bấm."""

    radius = 7

    def __init__(self, text: str = "", parent=None):
        super().__init__(parent)
        self.code = 0
        self.setText(text)
        self.setCursor(Qt.PointingHandCursor)
        self.fader = HoverFader(self.update, 130, self)
        self.sink = Glide(self.update, 0.035, self)
        self.sink.to(0.0, jump=True)
        self.pressed.connect(lambda: self.sink.to(100.0))
        self.released.connect(lambda: self.sink.to(0.0))

    def setText(self, text: str) -> None:  # noqa: N802 (tên của Qt)
        head, gap, rest = text.partition("  ")
        self.code = SYMBOLS.get(head.rstrip("\ufe0f"), 0) if gap else 0
        super().setText(f" {rest}" if self.code else text)
        self._paint_icon()

    def _paint_icon(self) -> None:
        if self.code:
            p = theme.current()
            self.setIcon(glyph(self.code, 16, p.accent_text if self.property("primary") else p.text))

    def changeEvent(self, event) -> None:
        super().changeEvent(event)
        if event.type() == QEvent.StyleChange:
            self._paint_icon()

    def enterEvent(self, event) -> None:
        self.fader.set_hover("hover")
        super().enterEvent(event)

    def leaveEvent(self, event) -> None:
        self.fader.set_hover(None)
        super().leaveEvent(event)

    def paintEvent(self, event) -> None:
        painter = QStylePainter(self)
        painter.setRenderHint(QPainter.Antialiasing)
        painter.setRenderHint(QPainter.SmoothPixmapTransform)
        down = self.sink.now[0] / 100
        if down > 0:
            k, c = 1 - 0.03 * down, QRectF(self.rect()).center()
            painter.translate(c)
            painter.scale(k, k)
            painter.translate(-c)
        opt = QStyleOptionButton()
        self.initStyleOption(opt)
        painter.drawControl(QStyle.CE_PushButton, opt)
        glow = 0.08 * self.fader.value("hover") + 0.06 * down
        if glow > 0 and self.isEnabled():
            painter.setPen(Qt.NoPen)
            painter.setBrush(_color(theme.current().text, glow))
            in_table = isinstance(getattr(self.parentWidget(), "parentWidget", lambda: None)(), QAbstractItemView)
            dx, dy = (7, 5) if in_table else (1, 1)         # nút trong bảng có lề riêng (xem theme)
            painter.drawRoundedRect(QRectF(self.rect()).adjusted(dx, dy, -dx, -dy), self.radius, self.radius)
        painter.end()


def glyph(code: int, size: int = 18, color: str = "") -> QIcon:
    """Biểu tượng một màu từ font có sẵn của Windows. Tab đang chọn thì đổi sang màu nhấn."""
    p, icon = theme.current(), QIcon()
    for ink, state in ((color or p.text_muted, QIcon.Off), (color or p.accent, QIcon.On)):
        pix = QPixmap(size * 3, size * 3)
        pix.setDevicePixelRatio(3)
        pix.fill(Qt.transparent)
        painter = QPainter(pix)
        font = QFont()
        font.setFamilies(["Segoe Fluent Icons", "Segoe MDL2 Assets"])
        font.setPixelSize(size - 1)
        painter.setFont(font)
        painter.setPen(QColor(ink))
        painter.drawText(QRectF(0, 0, size, size), Qt.AlignCenter, chr(code))
        painter.end()
        icon.addPixmap(pix, QIcon.Normal, state)
    return icon


class HoverRowDelegate(QStyledItemDelegate):
    """Dòng trong bảng / danh sách sáng dần khi trỏ chuột, kèm vạch màu nhấn bên trái."""

    def __init__(self, view: QAbstractItemView):
        super().__init__(view)
        self.view = view
        view.setMouseTracking(True)
        view.viewport().setMouseTracking(True)
        view.viewport().installEventFilter(self)
        self.fader = HoverFader(view.viewport().update, 150, self)

    def eventFilter(self, obj, event) -> bool:
        if event.type() == QEvent.MouseMove:
            idx = self.view.indexAt(event.position().toPoint())
            self.fader.set_hover(idx.row() if idx.isValid() else None)
        elif event.type() == QEvent.Leave:
            self.fader.set_hover(None)
        return False

    def paint(self, painter: QPainter, option, index) -> None:
        v = self.fader.value(index.row())
        if v > 0:
            p = theme.current()
            painter.save()
            painter.setRenderHint(QPainter.Antialiasing)
            painter.setPen(Qt.NoPen)
            painter.setBrush(_color(p.hover, 0.12 * v))
            painter.drawRect(option.rect)
            if index.column() == 0:
                bar = QRect(option.rect.left(), option.rect.top() + 3, 3, option.rect.height() - 6)
                painter.setBrush(_color(p.accent, v))
                painter.drawRoundedRect(QRectF(bar), 1.5, 1.5)
            painter.restore()
        super().paint(painter, option, index)


def install_hover(view: QAbstractItemView) -> HoverRowDelegate:
    delegate = HoverRowDelegate(view)
    view.setItemDelegate(delegate)
    return delegate


class LoadingOverlay(QWidget):
    """Lớp phủ mờ với vòng xoay, che widget cha khi đang chạy việc lâu."""

    def __init__(self, parent: QWidget):
        super().__init__(parent)
        self.setAttribute(Qt.WA_TransparentForMouseEvents, False)
        self.angle = 0
        self.message = ""
        self.progress: int | None = None
        self.since = self.last = 0.0
        self.timer = QTimer(self)
        self.timer.setInterval(16)
        self.timer.timeout.connect(self._tick)
        parent.installEventFilter(self)
        self.hide()

    def eventFilter(self, obj, event) -> bool:
        if obj is self.parent() and event.type() in (QEvent.Resize, QEvent.Show):
            self.setGeometry(self.parent().rect())
        return False

    def start(self, message: str = "Đang xử lý...") -> None:
        self.message = message
        self.progress = None
        self.setGeometry(self.parent().rect())
        self.since = self.last = time.perf_counter()
        self.raise_()
        self.show()
        self.timer.start()

    def set_progress(self, percent: int | None, message: str | None = None) -> None:
        self.progress = percent
        if message:
            self.message = message
        self.update()

    def stop(self) -> None:
        self.timer.stop()
        self.hide()

    @property
    def running(self) -> bool:
        return self.timer.isActive()

    def _tick(self) -> None:
        now = time.perf_counter()
        self.angle, self.last = (self.angle + 400 * (now - self.last)) % 360, now
        self.update()

    def paintEvent(self, event) -> None:
        p = theme.current()
        painter = QPainter(self)
        painter.setRenderHint(QPainter.Antialiasing)
        # Việc xong trong 0,15 giây thì không phủ gì, tránh chớp tối
        painter.setOpacity(max(0.0, min(1.0, (time.perf_counter() - self.since - 0.15) / 0.2)))
        painter.fillRect(self.rect(), _color(p.bg, 0.78))
        size = 44
        cx, cy = self.width() / 2, self.height() / 2 - 14
        arc = QRectF(cx - size / 2, cy - size / 2, size, size)
        pen = QPen(_color(p.border, 1.0), 5)
        pen.setCapStyle(Qt.RoundCap)
        painter.setPen(pen)
        painter.drawEllipse(arc)
        pen.setColor(QColor(p.accent))
        painter.setPen(pen)
        span = 360 * (self.progress / 100) if self.progress is not None else 100
        start = 90 if self.progress is not None else -self.angle
        painter.drawArc(arc, int(start * 16), int(-span * 16))
        painter.setPen(QColor(p.text))
        text = self.message + (f"  {self.progress}%" if self.progress is not None else "")
        painter.drawText(QRectF(0, cy + size / 2 + 10, self.width(), 24), Qt.AlignHCenter, text)
        painter.end()


class _TaskSignals(QObject):
    done = Signal(object)
    failed = Signal(str)
    progress = Signal(int, str)


class _Task(QRunnable):
    def __init__(self, fn: Callable, with_progress: bool):
        super().__init__()
        self.fn = fn
        self.with_progress = with_progress
        self.signals = _TaskSignals()

    def run(self) -> None:
        try:
            if self.with_progress:
                result = self.fn(lambda pct, msg="": self.signals.progress.emit(int(pct), msg))
            else:
                result = self.fn()
        except Exception as exc:  # báo lỗi về giao diện, không làm sập app
            traceback.print_exc()
            self.signals.failed.emit(str(exc) or exc.__class__.__name__)
            return
        self.signals.done.emit(result)


_running: set[_Task] = set()


def run_task(
    fn: Callable,
    on_done: Callable[[Any], None],
    on_error: Callable[[str], None] | None = None,
    overlay: LoadingOverlay | None = None,
    message: str = "Đang xử lý...",
    with_progress: bool = False,
    on_progress: Callable[[int, str], None] | None = None,
) -> _Task:
    """Chạy fn ở luồng nền. Nếu with_progress, fn nhận hàm progress(phần_trăm, thông_báo)."""
    task = _Task(fn, with_progress)
    _running.add(task)
    if overlay is not None:
        overlay.start(message)

    def finish():
        _running.discard(task)
        if overlay is not None:
            overlay.stop()

    def done(result):
        finish()
        on_done(result)

    def failed(msg):
        finish()
        if on_error:
            on_error(msg)

    def progress(pct, msg):
        if overlay is not None:
            overlay.set_progress(pct, msg or None)
        if on_progress:
            on_progress(pct, msg)

    task.signals.done.connect(done)
    task.signals.failed.connect(failed)
    task.signals.progress.connect(progress)
    QThreadPool.globalInstance().start(task)
    return task
