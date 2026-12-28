"""Các widget nhỏ dùng chung: bảng kẻ ô, bảng 2 cột, thẻ số liệu, nhãn mức độ."""

from __future__ import annotations

from PySide6.QtCore import QRectF, Qt
from PySide6.QtGui import QColor, QPainter, QPen
from PySide6.QtWidgets import (
    QAbstractItemView, QFrame, QHBoxLayout, QHeaderView, QLabel, QSizePolicy, QTableWidget,
    QTableWidgetItem, QVBoxLayout,
)

from game_perf.core.thermal import Level
from game_perf.ui import theme
from game_perf.ui.effects import HoverFader, install_hover

ROW_HEIGHT = 40


def style_table(table, stretch_col: int | None = None, hover: bool = True) -> None:
    """Bảng kẻ ô rõ ràng, các dòng cao bằng nhau, chữ căn giữa theo chiều dọc."""
    table.setShowGrid(True)
    table.setWordWrap(False)
    table.setTextElideMode(Qt.ElideRight)
    table.setAlternatingRowColors(True)
    table.setSelectionBehavior(QAbstractItemView.SelectRows)
    table.setEditTriggers(QAbstractItemView.NoEditTriggers)
    vh = table.verticalHeader()
    vh.setVisible(False)
    vh.setSectionResizeMode(QHeaderView.Fixed)
    vh.setDefaultSectionSize(ROW_HEIGHT)
    hh = table.horizontalHeader()
    hh.setDefaultAlignment(Qt.AlignLeft | Qt.AlignVCenter)
    hh.setFixedHeight(ROW_HEIGHT)
    hh.setHighlightSections(False)
    if stretch_col is not None:
        hh.setSectionResizeMode(stretch_col, QHeaderView.Stretch)
    if hover:
        install_hover(table)


def make_table(headers: list[str], stretch_col: int | None = None, widths: dict[int, int] | None = None) -> QTableWidget:
    t = QTableWidget(0, len(headers))
    t.setHorizontalHeaderLabels(headers)
    style_table(t, stretch_col)
    for col, w in (widths or {}).items():
        t.setColumnWidth(col, w)
    return t


def item(text, color: str | None = None, bold: bool = False, align_right: bool = False,
         data=None, checkable: bool = False, checked: bool = False, tooltip: str = "") -> QTableWidgetItem:
    it = QTableWidgetItem("" if text is None else str(text))
    flags = Qt.ItemIsEnabled | Qt.ItemIsSelectable
    if checkable:
        flags |= Qt.ItemIsUserCheckable
        it.setCheckState(Qt.Checked if checked else Qt.Unchecked)
    it.setFlags(flags)
    if color:
        it.setForeground(QColor(color))
    if bold:
        f = it.font()
        f.setBold(True)
        it.setFont(f)
    it.setTextAlignment((Qt.AlignRight if align_right else Qt.AlignLeft) | Qt.AlignVCenter)
    if data is not None:
        it.setData(Qt.UserRole, data)
    if tooltip:
        it.setToolTip(tooltip)
    return it


def set_row(table: QTableWidget, row: int, items: list[QTableWidgetItem]) -> None:
    if row >= table.rowCount():
        table.setRowCount(row + 1)
    for col, it in enumerate(items):
        table.setItem(row, col, it)
        head = table.horizontalHeaderItem(col)
        if row == 0 and head is not None:       # tiêu đề cột căn theo số liệu bên dưới
            head.setTextAlignment(Qt.AlignmentFlag(it.textAlignment()))


def fit_height(table: QTableWidget, max_rows: int | None = None) -> None:
    """Đặt chiều cao bảng vừa đúng số dòng (không thanh cuộn thừa)."""
    rows = table.rowCount() if max_rows is None else min(table.rowCount(), max_rows)
    header = ROW_HEIGHT if not table.horizontalHeader().isHidden() else 0
    table.setFixedHeight(max(1, rows) * ROW_HEIGHT + header + 2)


class KeyValueTable(QTableWidget):
    """Bảng 2 cột (Mục | Giá trị) có kẻ ô."""

    def __init__(self, parent=None, label_width: int = 220):
        super().__init__(0, 2, parent)
        self.setObjectName("kvTable")
        style_table(self, stretch_col=1)
        self.horizontalHeader().setVisible(False)
        self.horizontalHeader().setSectionResizeMode(0, QHeaderView.Fixed)
        self.setColumnWidth(0, label_width)
        self.setAlternatingRowColors(False)
        self.setVerticalScrollBarPolicy(Qt.ScrollBarAlwaysOff)
        self.setHorizontalScrollBarPolicy(Qt.ScrollBarAlwaysOff)
        self.setSizePolicy(QSizePolicy.Expanding, QSizePolicy.Fixed)

    def set_rows(self, rows) -> None:
        """rows: list[(nhãn, giá trị)] hoặc (nhãn, giá trị, màu chữ)."""
        self.setRowCount(0)
        for row in rows:
            label, value = row[0], row[1]
            color = row[2] if len(row) > 2 else None
            r = self.rowCount()
            self.insertRow(r)
            self.setItem(r, 0, item(label, bold=True))
            self.setItem(r, 1, item(value if value not in (None, "") else "-", color=color, bold=bool(color)))
        self.setFixedHeight(max(1, self.rowCount()) * ROW_HEIGHT + 2)

    def value_text(self, label: str) -> str | None:
        for r in range(self.rowCount()):
            if self.item(r, 0).text() == label:
                return self.item(r, 1).text()
        return None


def section_title(text: str) -> QLabel:
    lab = QLabel(text)
    lab.setObjectName("sectionTitle")
    return lab


class HoverCard(QFrame):
    """Khung thẻ bo góc, viền sáng dần khi trỏ chuột vào."""

    def __init__(self, parent=None):
        super().__init__(parent)
        self.setObjectName("card")
        self.fader = HoverFader(self.update, 180, self)

    def enterEvent(self, event) -> None:
        self.fader.set_hover(1)
        super().enterEvent(event)

    def leaveEvent(self, event) -> None:
        self.fader.set_hover(None)
        super().leaveEvent(event)

    def paintEvent(self, event) -> None:
        super().paintEvent(event)
        v = self.fader.value(1)
        if v <= 0:
            return
        p = theme.current()
        painter = QPainter(self)
        painter.setRenderHint(QPainter.Antialiasing)
        c = QColor(p.accent)
        c.setAlphaF(0.85 * v)
        painter.setPen(QPen(c, 1.6))
        painter.setBrush(Qt.NoBrush)
        painter.drawRoundedRect(QRectF(self.rect()).adjusted(1, 1, -1, -1), 14, 14)
        painter.end()


class MetricCard(HoverCard):
    """Thẻ số liệu lớn: nhãn, giá trị, đơn vị, dòng phụ."""

    def __init__(self, label: str, unit: str = "", parent=None):
        super().__init__(parent)
        lay = QVBoxLayout(self)
        lay.setContentsMargins(16, 12, 16, 12)
        lay.setSpacing(2)
        self.label = QLabel(label)
        self.label.setObjectName("cardLabel")
        lay.addWidget(self.label)
        row = QHBoxLayout()
        row.setSpacing(6)
        self.value = QLabel("-")
        self.value.setObjectName("cardValue")
        self.unit = QLabel(unit)
        self.unit.setObjectName("cardUnit")
        row.addWidget(self.value)
        row.addWidget(self.unit, 0, Qt.AlignBottom)
        row.addStretch()
        lay.addLayout(row)
        self.sub = QLabel("")
        self.sub.setObjectName("cardLabel")
        lay.addWidget(self.sub)
        self.setMinimumWidth(130)
        self.setSizePolicy(QSizePolicy.Expanding, QSizePolicy.Fixed)

    def set_value(self, text: str, color: str | None = None, sub: str | None = None) -> None:
        self.value.setText(text)
        self.value.setStyleSheet(f"color:{color};" if color else "")
        if sub is not None:
            self.sub.setText(sub)


class Badge(QLabel):
    def __init__(self, text: str = "", color: str = "#8a93a6", parent=None):
        super().__init__(parent)
        self.set(text, color)

    def set(self, text: str, color: str) -> None:
        self.setText(f" {text} ")
        self.setStyleSheet(f"background:{color}; color:{theme.current().bg}; border-radius:10px; padding:3px 12px; font-weight:600;")


def level_color(level: Level) -> str:
    p = theme.current()
    return {Level.OK: p.good, Level.WARN: p.warn, Level.CRIT: p.bad}.get(level, p.text_muted)


def temp_color(temp: float | None, warn: float, crit: float) -> str | None:
    if temp is None:
        return None
    p = theme.current()
    if temp >= crit:
        return p.bad
    if temp >= warn:
        return p.warn
    return None
