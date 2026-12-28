"""Biểu đồ đường tự vẽ (nhẹ, theo theme), có vạch dò khi trỏ chuột."""

from __future__ import annotations

import math
from dataclasses import dataclass, field
from typing import Optional

from PySide6.QtCore import QPointF, QRectF, Qt
from PySide6.QtGui import QColor, QFont, QLinearGradient, QPainter, QPainterPath, QPen
from PySide6.QtWidgets import QSizePolicy, QWidget

from game_perf.ui import theme
from game_perf.ui.effects import HoverFader


@dataclass
class Series:
    name: str
    color_index: int
    unit: str = ""
    points: list[tuple[float, Optional[float]]] = field(default_factory=list)


class LineChart(QWidget):
    def __init__(self, title: str, y_min: float | None = 0, y_max: float | None = None, seconds: int = 120,
                 parent=None):
        super().__init__(parent)
        self.title = title
        self.y_min_fixed = y_min
        self.y_max_fixed = y_max
        self.seconds = seconds
        self.series: list[Series] = []
        self.hover_x: float | None = None
        self.fader = HoverFader(self.update, 160, self)
        self.setMouseTracking(True)
        self.setMinimumHeight(170)
        self.setSizePolicy(QSizePolicy.Expanding, QSizePolicy.Expanding)

    def set_series(self, series: list[Series]) -> None:
        self.series = series
        self.update()

    def mouseMoveEvent(self, event) -> None:
        self.hover_x = event.position().x()
        self.fader.set_hover(1)
        self.update()

    def leaveEvent(self, event) -> None:
        self.fader.set_hover(None)

    def _range(self) -> tuple[float, float]:
        vals = [v for s in self.series for _t, v in s.points if v is not None]
        lo = self.y_min_fixed if self.y_min_fixed is not None else (min(vals) if vals else 0)
        hi = self.y_max_fixed if self.y_max_fixed is not None else (max(vals) if vals else 1)
        if self.y_max_fixed is None and vals:
            hi = hi + max(1.0, hi - lo) * 0.15
            raw = (hi - lo) / 4
            mag = 10 ** math.floor(math.log10(raw)) if raw > 0 else 1
            step = next(m * mag for m in (1, 2, 2.5, 5, 10) if m * mag >= raw)
            hi = lo + step * 4
        if hi <= lo:
            hi = lo + 1
        return lo, hi

    def paintEvent(self, event) -> None:
        p = theme.current()
        qp = QPainter(self)
        qp.setRenderHint(QPainter.Antialiasing)
        r = QRectF(self.rect()).adjusted(0.5, 0.5, -0.5, -0.5)
        qp.setPen(QPen(QColor(p.border), 1))
        qp.setBrush(QColor(p.surface))
        qp.drawRoundedRect(r, 14, 14)

        title_font = QFont(self.font())
        title_font.setBold(True)
        qp.setFont(title_font)
        qp.setPen(QColor(p.text))
        qp.drawText(QRectF(14, 8, r.width() - 28, 22), Qt.AlignLeft | Qt.AlignVCenter, self.title)

        # chú thích: tên + giá trị mới nhất
        qp.setFont(self.font())
        x_leg = r.width() - 14
        for s in reversed(self.series):
            last = next((v for _t, v in reversed(s.points) if v is not None), None)
            txt = f"{s.name}: {'-' if last is None else f'{last:.0f}'}{s.unit}"
            w = qp.fontMetrics().horizontalAdvance(txt)
            x_leg -= w
            qp.setPen(QColor(p.series[s.color_index % len(p.series)]))
            qp.drawText(QRectF(x_leg, 8, w, 22), Qt.AlignVCenter, txt)
            qp.setBrush(QColor(p.series[s.color_index % len(p.series)]))
            qp.setPen(Qt.NoPen)
            qp.drawEllipse(QPointF(x_leg - 9, 19), 4, 4)
            x_leg -= 24

        plot = QRectF(48, 38, r.width() - 62, r.height() - 60)
        lo, hi = self._range()
        blank = not any(v is not None for s in self.series for _t, v in s.points)
        # lưới ngang
        qp.setPen(QPen(QColor(p.grid), 1, Qt.DashLine))
        small = QFont(self.font())
        small.setPointSizeF(max(7.0, self.font().pointSizeF() - 1.5))
        qp.setFont(small)
        for i in range(5):
            y = plot.top() + plot.height() * i / 4
            qp.setPen(QPen(QColor(p.grid), 1, Qt.DashLine))
            qp.drawLine(QPointF(plot.left(), y), QPointF(plot.right(), y))
            val = hi - (hi - lo) * i / 4
            qp.setPen(QColor(p.text_muted))
            if not blank:
                qp.drawText(QRectF(4, y - 9, 40, 18), Qt.AlignRight | Qt.AlignVCenter, f"{val:.0f}")
        if blank:
            qp.setFont(self.font())
            back = QRectF(plot.center().x() - 90, plot.center().y() - 14, 180, 28)
            qp.fillRect(back, QColor(p.surface))
            qp.drawText(back, Qt.AlignCenter, "Chưa có số đo")
            qp.setFont(small)
        qp.setPen(QColor(p.text_muted))
        qp.drawText(QRectF(plot.left(), plot.bottom() + 2, 120, 18), Qt.AlignLeft, f"-{self.seconds}s")
        qp.drawText(QRectF(plot.right() - 120, plot.bottom() + 2, 120, 18), Qt.AlignRight, "bây giờ")

        t_end = max((s.points[-1][0] for s in self.series if s.points), default=0)
        t_start = t_end - self.seconds

        def to_xy(t: float, v: float) -> QPointF:
            x = plot.left() + (t - t_start) / self.seconds * plot.width()
            y = plot.bottom() - (min(max(v, lo), hi) - lo) / (hi - lo) * plot.height()
            return QPointF(x, y)

        for idx, s in enumerate(self.series):
            color = QColor(p.series[s.color_index % len(p.series)])
            pts = [(t, v) for t, v in s.points if t >= t_start]
            path = QPainterPath()
            started = False
            first = last = None
            for t, v in pts:
                if v is None:
                    started = False
                    continue
                pt = to_xy(t, v)
                if not started:
                    path.moveTo(pt)
                    started = True
                    first = first or pt
                else:
                    path.lineTo(pt)
                last = pt
            if idx == 0 and first is not None and last is not None:
                fill = QPainterPath(path)
                fill.lineTo(QPointF(last.x(), plot.bottom()))
                fill.lineTo(QPointF(first.x(), plot.bottom()))
                fill.closeSubpath()
                grad = QLinearGradient(0, plot.top(), 0, plot.bottom())
                c1 = QColor(color)
                c1.setAlphaF(0.28)
                c2 = QColor(color)
                c2.setAlphaF(0.0)
                grad.setColorAt(0, c1)
                grad.setColorAt(1, c2)
                qp.fillPath(fill, grad)
            qp.setPen(QPen(color, 2.0, Qt.SolidLine, Qt.RoundCap, Qt.RoundJoin))
            qp.setBrush(Qt.NoBrush)
            qp.drawPath(path)

        # vạch dò khi trỏ chuột
        a = self.fader.value(1)
        if a > 0 and self.hover_x is not None and plot.left() <= self.hover_x <= plot.right() and t_end:
            t_h = t_start + (self.hover_x - plot.left()) / plot.width() * self.seconds
            line = QColor(p.text_muted)
            line.setAlphaF(0.8 * a)
            qp.setPen(QPen(line, 1))
            qp.drawLine(QPointF(self.hover_x, plot.top()), QPointF(self.hover_x, plot.bottom()))
            texts = []
            for s in self.series:
                near = min(((abs(t - t_h), t, v) for t, v in s.points if v is not None), default=None)
                if near:
                    pt = to_xy(near[1], near[2])
                    c = QColor(p.series[s.color_index % len(p.series)])
                    c.setAlphaF(a)
                    qp.setBrush(c)
                    qp.setPen(QPen(QColor(p.surface), 2))
                    qp.drawEllipse(pt, 4.5, 4.5)
                    texts.append(f"{s.name}: {near[2]:.0f}{s.unit}")
            if texts:
                qp.setFont(self.font())
                fm = qp.fontMetrics()
                w = max(fm.horizontalAdvance(t) for t in texts) + 16
                h = len(texts) * 18 + 10
                bx = self.hover_x + 10 if self.hover_x + 10 + w < plot.right() else self.hover_x - 10 - w
                box = QRectF(bx, plot.top() + 6, w, h)
                bg = QColor(p.surface_alt)
                bg.setAlphaF(0.95 * a)
                qp.setBrush(bg)
                qp.setPen(QPen(QColor(p.border), 1))
                qp.drawRoundedRect(box, 6, 6)
                qp.setPen(QColor(p.text))
                for i, t in enumerate(texts):
                    qp.drawText(QRectF(box.left() + 8, box.top() + 5 + i * 18, w, 18), Qt.AlignVCenter, t)
        qp.end()
