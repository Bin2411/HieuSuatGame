"""Hiệu ứng giao diện: sáng dần khi trỏ chuột vào tab / dòng dữ liệu, vòng xoay loading,
và chạy việc lâu ở luồng nền để app không bị đơ."""

from __future__ import annotations

import traceback
from typing import Any, Callable

from PySide6.QtCore import (
    QEvent, QObject, QRect, QRectF, QRunnable, Qt, QThreadPool, QTimer, Signal,
)
from PySide6.QtGui import QColor, QPainter, QPen
from PySide6.QtWidgets import (
    QAbstractItemView, QStyledItemDelegate, QTabBar, QTabWidget, QWidget,
)

from game_perf.ui import theme


class HoverFader(QObject):
    """Giữ độ 'sáng' (0..1) cho từng khóa (tab, dòng). Khóa đang trỏ sáng dần lên 1,
    khóa vừa rời mờ dần về 0. Gọi on_update mỗi khung hình để vẽ lại."""

    FRAME_MS = 16

    def __init__(self, on_update: Callable[[], None], duration_ms: int = 160, parent=None):
        super().__init__(parent)
        self.on_update = on_update
        self.duration_ms = max(1, duration_ms)
        self.values: dict[Any, float] = {}
        self.targets: dict[Any, float] = {}
        self.timer = QTimer(self)
        self.timer.setInterval(self.FRAME_MS)
        self.timer.timeout.connect(self.step)

    def set_hover(self, key: Any) -> None:
        for k in self.targets:
            self.targets[k] = 0.0
        if key is not None:
            self.targets[key] = 1.0
            self.values.setdefault(key, 0.0)
        if not self.timer.isActive():
            self.timer.start()

    def value(self, key: Any) -> float:
        return self.values.get(key, 0.0)

    def step(self) -> None:
        delta = self.FRAME_MS / self.duration_ms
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


class AnimatedTabBar(QTabBar):
    """Tab sáng dần và có gạch chân chạy ra khi trỏ chuột vào."""

    def __init__(self, parent=None):
        super().__init__(parent)
        self.setMouseTracking(True)
        self.setDrawBase(False)
        self.fader = HoverFader(self.update, 180, self)

    def mouseMoveEvent(self, event) -> None:
        idx = self.tabAt(event.position().toPoint())
        self.fader.set_hover(idx if idx >= 0 else None)
        super().mouseMoveEvent(event)

    def leaveEvent(self, event) -> None:
        self.fader.set_hover(None)
        super().leaveEvent(event)

    def paintEvent(self, event) -> None:
        super().paintEvent(event)
        if not self.fader.values:
            return
        p = theme.current()
        painter = QPainter(self)
        painter.setRenderHint(QPainter.Antialiasing)
        for idx, v in self.fader.values.items():
            if not (0 <= idx < self.count()) or v <= 0:
                continue
            r = self.tabRect(idx)
            painter.setPen(Qt.NoPen)
            painter.setBrush(_color(p.hover, 0.10 * v))
            painter.drawRoundedRect(QRectF(r.adjusted(2, 3, -2, -3)), 7, 7)
            if idx != self.currentIndex():
                w = r.width() * 0.7 * v
                line = QRectF(r.center().x() - w / 2, r.bottom() - 2, w, 2)
                painter.setBrush(_color(p.accent, 0.8 * v))
                painter.drawRoundedRect(line, 1, 1)
        painter.end()


class AnimatedTabWidget(QTabWidget):
    def __init__(self, parent=None):
        super().__init__(parent)
        self.setTabBar(AnimatedTabBar(self))

    def setDocumentMode(self, enabled: bool) -> None:  # noqa: N802 (tên của Qt)
        super().setDocumentMode(enabled)
        self.tabBar().setDrawBase(False)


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
        self.angle = (self.angle + 6) % 360
        self.update()

    def paintEvent(self, event) -> None:
        p = theme.current()
        painter = QPainter(self)
        painter.setRenderHint(QPainter.Antialiasing)
        painter.fillRect(self.rect(), _color(p.bg, 0.72))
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
