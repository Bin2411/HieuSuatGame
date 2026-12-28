"""Phần dùng chung cho các trang."""

from __future__ import annotations

from PySide6.QtCore import Qt
from PySide6.QtWidgets import QFrame, QHBoxLayout, QPushButton, QScrollArea, QVBoxLayout, QWidget

from game_perf.ui.effects import MotionButton


class ScrollPage(QScrollArea):
    """Trang cuộn dọc, nội dung đặt trong self.body (QVBoxLayout)."""

    def __init__(self, parent=None):
        super().__init__(parent)
        self.setWidgetResizable(True)
        self.setFrameShape(QFrame.NoFrame)
        self.inner = QWidget()
        self.inner.setObjectName("root")
        self.body = QVBoxLayout(self.inner)
        self.body.setContentsMargins(8, 12, 12, 16)
        self.body.setSpacing(12)
        self.setWidget(self.inner)
        self.setHorizontalScrollBarPolicy(Qt.ScrollBarAlwaysOff)


def button(text: str, slot=None, primary: bool = False, tooltip: str = "") -> QPushButton:
    b = MotionButton()
    if primary:
        b.setProperty("primary", True)
    b.setText(text)
    if slot:
        b.clicked.connect(slot)
    if tooltip:
        b.setToolTip(tooltip)
    b.setCursor(Qt.PointingHandCursor)
    return b


def hrow(*widgets, stretch_end: bool = True) -> QHBoxLayout:
    lay = QHBoxLayout()
    lay.setSpacing(8)
    for w in widgets:
        if w is None:
            lay.addStretch()
        else:
            lay.addWidget(w)
    if stretch_end:
        lay.addStretch()
    return lay


def open_url(url: str) -> None:
    from PySide6.QtCore import QUrl
    from PySide6.QtGui import QDesktopServices
    QDesktopServices.openUrl(QUrl(url))


def open_folder_of(path: str) -> None:
    import os
    import subprocess
    import sys
    if sys.platform == "win32":
        subprocess.Popen(["explorer", "/select,", os.path.normpath(path)])
    else:
        from PySide6.QtCore import QUrl
        from PySide6.QtGui import QDesktopServices
        QDesktopServices.openUrl(QUrl.fromLocalFile(os.path.dirname(path)))


def open_url_local(path: str) -> None:
    from PySide6.QtCore import QUrl
    from PySide6.QtGui import QDesktopServices
    QDesktopServices.openUrl(QUrl.fromLocalFile(path))
