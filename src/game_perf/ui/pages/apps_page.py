"""Tab App đã cài: cái nào nên giữ, cái nào lâu không dùng. App không tự gỡ gì."""

from __future__ import annotations

import os
import time

from PySide6.QtWidgets import QComboBox, QHBoxLayout, QLabel, QLineEdit, QMessageBox

from game_perf.core.cleanup import apps
from game_perf.core.util import fmt_bytes
from game_perf.ui import theme
from game_perf.ui.context import AppContext
from game_perf.ui.effects import LoadingOverlay, run_task
from game_perf.ui.pages.common import ScrollPage, button, open_url
from game_perf.ui.widgets import fit_height, item, make_table, section_title, set_row


class AppsPage(ScrollPage):
    def __init__(self, ctx: AppContext):
        super().__init__()
        self.ctx, self.loaded, self.found, self.shown = ctx, False, [], []
        head = QHBoxLayout()
        self.title = section_title("App đã cài")
        head.addWidget(self.title)
        head.addStretch()
        self.search = QLineEdit()
        self.search.setPlaceholderText("Tìm app")
        self.search.setClearButtonEnabled(True)
        self.search.setFixedWidth(220)
        self.search.textChanged.connect(self.fill)
        head.addWidget(self.search)
        self.kind = QComboBox()
        for key, label in ((apps.REVIEW, "Nên xem lại"), (apps.UNKNOWN, "Chưa rõ"), (apps.USED, "Đang dùng"), (apps.KEEP, "Nên giữ"), ("", "Tất cả")):
            self.kind.addItem(label, key)
        self.kind.currentIndexChanged.connect(self.fill)
        head.addWidget(self.kind)
        head.addWidget(button("Quét lại", self.scan, primary=True))
        self.body.addLayout(head)
        self.note = QLabel("App chỉ đề xuất. Bấm Gỡ sẽ mở trình gỡ của chính phần mềm đó để bạn tự quyết.")
        self.note.setProperty("hint", True)
        self.note.setWordWrap(True)
        self.body.addWidget(self.note)
        self.table = make_table(["Tên", "Dung lượng", "Nhóm", "Lý do", ""], 3, {0: 330, 1: 110, 2: 120, 4: 150})
        self.body.addWidget(self.table)
        self.body.addStretch()
        self.overlay = LoadingOverlay(self.inner)

    def on_show(self) -> None:
        if not self.loaded:
            self.loaded = True
            if not self.ctx.demo:
                self.scan()

    def scan(self) -> None:
        days = self.ctx.settings.get("stale_days")
        run_task(lambda progress: apps.scan(progress, days), self._scanned, lambda m: QMessageBox.warning(self, "App đã cài", m), overlay=self.overlay, message="Đang quét", with_progress=True)

    def _scanned(self, found: list[apps.App]) -> None:
        self.found = found
        self.fill()

    def fill(self) -> None:
        want, find, p = self.kind.currentData(), self.search.text().strip().lower(), theme.current()
        self.shown = [a for a in self.found if (not want or a.group == want) and find in a.name.lower()]
        size = sum(a.size or 0 for a in self.shown)
        self.title.setText(f"{len(self.shown)} app, {fmt_bytes(size)}" if self.found else "App đã cài")
        color = {apps.REVIEW: p.warn, apps.USED: p.good}
        self.table.setUpdatesEnabled(False)
        self.table.setRowCount(len(self.shown))
        for i, a in enumerate(self.shown):
            tip = "\n".join(x for x in (a.publisher, a.folder, f"Cài ngày {time.strftime('%d/%m/%Y', time.localtime(a.installed))}" if a.installed else "") if x)
            set_row(self.table, i, [item(a.name, bold=True, tooltip=tip), item(fmt_bytes(a.size) if a.size else "-", align_right=True), item(apps.LABEL[a.group], color.get(a.group)), item(a.why, tooltip=a.why), item("")])
            self.table.setCellWidget(i, 4, None if a.group == apps.KEEP or not (a.steam or a.uninstall) else
                                     button("Vì sao" if a.source else "Gỡ...", lambda _=False, a=a: self.act(a)))
        fit_height(self.table)
        self.table.setUpdatesEnabled(True)

    def act(self, a: apps.App) -> None:
        text = f"Mở trình gỡ của {a.name}?\n{a.why}\n\n" + ("Steam sẽ hỏi lại một lần nữa. Save game thường còn trên Steam Cloud, nhưng không phải game nào cũng có: kiểm tra trước khi gỡ." if a.steam else
                                                              "Windows sẽ mở danh sách ứng dụng, bạn tìm tên app và bấm Gỡ cài đặt ở đó.")
        box = QMessageBox(QMessageBox.Question, "Gỡ app", text, QMessageBox.Yes | QMessageBox.No, self)
        box.setDefaultButton(QMessageBox.No)
        if a.source:
            box.addButton("Đọc nguồn", QMessageBox.HelpRole)
        got = box.exec()
        if got == QMessageBox.Yes:
            os.startfile(f"steam://uninstall/{int(a.steam)}" if a.steam else "ms-settings:appsfeatures")  # noqa: S606
        elif a.source and box.clickedButton() is not None and box.buttonRole(box.clickedButton()) == QMessageBox.HelpRole:
            open_url(a.source)
