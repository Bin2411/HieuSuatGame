"""Tab Dọn rác: file tạm, bộ nhớ đệm, báo lỗi, Thùng rác."""

from __future__ import annotations

from PySide6.QtCore import Qt
from PySide6.QtWidgets import QHBoxLayout, QLabel, QMessageBox

from game_perf.core.cleanup.junk import TargetScan, clean, scan_all
from game_perf.core.cleanup.targets import TARGETS
from game_perf.core.paths import is_admin
from game_perf.core.util import fmt_bytes
from game_perf.ui.context import AppContext
from game_perf.ui.effects import LoadingOverlay, run_task
from game_perf.ui.pages.common import ScrollPage, button
from game_perf.ui.pages.confirm import ConfirmDeleteDialog
from game_perf.ui.widgets import fit_height, item, make_table, section_title, set_row


class CleanerPage(ScrollPage):
    def __init__(self, ctx: AppContext):
        super().__init__()
        self.ctx = ctx
        self.scans: dict[str, TargetScan] = {}
        row = QHBoxLayout()
        self.btn_scan = button("🔍  Quét", self.scan, primary=True)
        self.btn_clean = button("🧹  Dọn mục đã chọn", self.clean)
        self.btn_clean.setEnabled(False)
        row.addWidget(self.btn_scan)
        row.addWidget(self.btn_clean)
        row.addStretch()
        self.summary = QLabel("Bấm Quét để xem mỗi mục chiếm bao nhiêu dung lượng. Chưa có gì bị xóa.")
        row.addWidget(self.summary)
        self.body.addLayout(row)

        self.body.addWidget(section_title("Mục dọn dẹp"))
        self.table = make_table(["Mục", "Dung lượng", "Số file", "Tình trạng"], 0, {1: 130, 2: 110, 3: 260})
        admin = is_admin()
        for r, t in enumerate(TARGETS):
            name = item(t.name, bold=True, checkable=True, checked=t.default, data=t.id, tooltip=t.description)
            state = "Cần quyền quản trị" if t.needs_admin and not admin else ""
            set_row(self.table, r, [name, item("-", align_right=True), item("-", align_right=True), item(state)])
        fit_height(self.table)
        self.table.itemChanged.connect(lambda _i: self._update_summary())
        self.table.itemSelectionChanged.connect(self._show_desc)
        self.body.addWidget(self.table)
        self.desc = QLabel("Bấm vào một mục để xem nó là gì.")
        self.desc.setWordWrap(True)
        self.body.addWidget(self.desc)
        self.body.addStretch()
        self.overlay = LoadingOverlay(self.inner)

    def _show_desc(self) -> None:
        r = self.table.currentRow()
        if 0 <= r < len(TARGETS):
            t = TARGETS[r]
            self.desc.setText(f"<b>{t.name}:</b> {t.description}")

    def _checked(self) -> list[str]:
        ids = []
        for r in range(self.table.rowCount()):
            it = self.table.item(r, 0)
            if it.checkState() == Qt.Checked:
                ids.append(it.data(Qt.UserRole))
        return ids

    def scan(self) -> None:
        self.btn_scan.setEnabled(False)
        run_task(lambda progress: scan_all(TARGETS, progress), self._on_scanned,
                 self._on_error, overlay=self.overlay, message="Đang quét...", with_progress=True)

    def _on_scanned(self, scans: list[TargetScan]) -> None:
        self.btn_scan.setEnabled(True)
        self.scans = {s.target.id: s for s in scans}
        admin = is_admin()
        self.table.blockSignals(True)
        for r, t in enumerate(TARGETS):
            sc = self.scans.get(t.id)
            if sc is None:
                continue
            state = sc.note or ("Cần quyền quản trị" if t.needs_admin and not admin else "")
            if not state and sc.skipped_locked:
                state = f"{sc.skipped_locked} file đang dùng, sẽ bỏ qua"
            self.table.setItem(r, 1, item(fmt_bytes(sc.size), align_right=True, bold=sc.size > 500 * 1024 ** 2))
            self.table.setItem(r, 2, item(f"{sc.count:,}".replace(",", "."), align_right=True))
            self.table.setItem(r, 3, item(state or "Sẵn sàng"))
        self.table.blockSignals(False)
        self._update_summary()

    def _update_summary(self) -> None:
        if not self.scans:
            return
        chosen = [self.scans[i] for i in self._checked() if i in self.scans]
        total = sum(s.size for s in chosen)
        self.summary.setText(f"Đã chọn: {fmt_bytes(total)}")
        self.btn_clean.setEnabled(any(s.count for s in chosen))

    def clean(self) -> None:
        chosen = [self.scans[i] for i in self._checked() if i in self.scans and self.scans[i].count]
        if not chosen:
            return
        files = [f for s in chosen for f in s.files if f != "<recycle-bin>"]
        has_cache = any(s.target.is_cache for s in chosen)
        dlg = ConfirmDeleteDialog("Xác nhận dọn rác", [(s.target.name, s.count, s.size) for s in chosen], files,
                                  allow_permanent=has_cache,
                                  permanent_label="Xóa hẳn bộ nhớ đệm (không qua Thùng rác, giải phóng chỗ ngay)",
                                  parent=self)
        dlg.permanent.setChecked(bool(self.ctx.settings.get("cache_delete_permanently")) and has_cache)
        if any(s.target.special == "recycle_bin" for s in chosen):
            dlg.where.setText(dlg.where.text() + " Riêng Thùng rác sẽ bị xóa hẳn.")
        if not dlg.exec():
            return
        permanent = dlg.permanent.isChecked()
        self.btn_clean.setEnabled(False)
        run_task(lambda progress: clean(chosen, permanent, progress), self._on_cleaned, self._on_error,
                 overlay=self.overlay, message="Đang dọn...", with_progress=True)

    def _on_cleaned(self, res) -> None:
        msg = f"Đã dọn {res.removed:,} mục, giải phóng khoảng {fmt_bytes(res.freed)}.".replace(",", ".")
        if res.skipped:
            locked = sum(1 for _p, why in res.skipped if "dùng" in why)
            msg += f"\nBỏ qua {len(res.skipped)} mục" + (f" ({locked} đang được dùng)" if locked else "") + "."
        QMessageBox.information(self, "Dọn xong", msg)
        self.scan()

    def _on_error(self, msg: str) -> None:
        self.btn_scan.setEnabled(True)
        QMessageBox.warning(self, "Lỗi", msg)
