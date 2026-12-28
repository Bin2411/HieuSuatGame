"""Hộp thoại xác nhận trước khi xóa: liệt kê đúng những gì sẽ bị dọn."""

from __future__ import annotations

from PySide6.QtWidgets import (
    QCheckBox, QDialog, QHBoxLayout, QLabel, QPlainTextEdit, QVBoxLayout,
)

from game_perf.core.util import fmt_bytes
from game_perf.ui.effects import MotionButton
from game_perf.ui.widgets import fit_height, item, make_table, set_row


class ConfirmDeleteDialog(QDialog):
    """rows: [(tên, số file, dung lượng)]; files: danh sách đường dẫn để xem chi tiết."""

    def __init__(self, title: str, rows: list[tuple[str, int, int]], files: list[str],
                 allow_permanent: bool = False, permanent_label: str = "", parent=None):
        super().__init__(parent)
        self.setWindowTitle(title)
        self.setMinimumSize(640, 420)
        lay = QVBoxLayout(self)
        total_size = sum(r[2] for r in rows)
        total_n = sum(r[1] for r in rows)
        head = QLabel(f"Sẽ dọn <b>{total_n:,}</b> mục, khoảng <b>{fmt_bytes(total_size)}</b>.".replace(",", "."))
        lay.addWidget(head)
        t = make_table(["Mục", "Số file", "Dung lượng"], 0, {1: 110, 2: 130})
        for r, (name, n, size) in enumerate(rows):
            set_row(t, r, [item(name, bold=True), item(f"{n:,}".replace(",", "."), align_right=True),
                           item(fmt_bytes(size), align_right=True)])
        fit_height(t, 8)
        lay.addWidget(t)
        self.where = QLabel("File được chuyển vào Thùng rác, lấy lại được nếu cần.")
        lay.addWidget(self.where)
        self.permanent = QCheckBox(permanent_label or "Xóa hẳn, không qua Thùng rác")
        self.permanent.setVisible(allow_permanent)
        self.permanent.toggled.connect(self._toggle)
        lay.addWidget(self.permanent)
        self.list_view = QPlainTextEdit()
        self.list_view.setObjectName("log")
        self.list_view.setReadOnly(True)
        shown = files[:3000]
        self.list_view.setPlainText("\n".join(shown) + (f"\n... và {len(files) - len(shown)} file nữa" if len(files) > len(shown) else ""))
        self.list_view.hide()
        lay.addWidget(self.list_view, 1)
        row = QHBoxLayout()
        show = MotionButton("Xem danh sách file")
        show.clicked.connect(lambda: self.list_view.setVisible(not self.list_view.isVisible()))
        row.addWidget(show)
        row.addStretch()
        cancel = MotionButton("Hủy")
        cancel.clicked.connect(self.reject)
        ok = MotionButton("Dọn")
        ok.setProperty("primary", True)
        ok.clicked.connect(self.accept)
        row.addWidget(cancel)
        row.addWidget(ok)
        lay.addLayout(row)

    def _toggle(self, on: bool) -> None:
        self.where.setText("Bộ nhớ đệm sẽ bị xóa hẳn (tự tạo lại được). Các file khác vẫn vào Thùng rác."
                           if on else "File được chuyển vào Thùng rác, lấy lại được nếu cần.")
