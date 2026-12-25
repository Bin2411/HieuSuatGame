"""Tab Quét ổ đĩa: tìm file lớn, file rác, bộ cài cũ, file trùng, file lâu không dùng ở các ổ."""

from __future__ import annotations

import threading
from datetime import datetime

from PySide6.QtCore import Qt
from PySide6.QtWidgets import (
    QHBoxLayout, QLabel, QMessageBox, QProgressBar, QSpinBox, QTableWidget, QTabWidget, QVBoxLayout, QWidget,
)

from game_perf.core.cleanup import journal
from game_perf.core.cleanup.disk_scan import DiskScanResult, FileItem, ScanOptions, auto_pick, list_drives, scan
from game_perf.core.cleanup.remover import remove_paths
from game_perf.core.util import fmt_bytes
from game_perf.ui.context import AppContext
from game_perf.ui.effects import AnimatedTabWidget, LoadingOverlay, run_task
from game_perf.ui.pages.common import ScrollPage, button, open_folder_of, open_url_local
from game_perf.ui.pages.confirm import ConfirmDeleteDialog
from game_perf.ui.widgets import fit_height, item, make_table, section_title, set_row

TABS = [("big_files", "File lớn"), ("junk", "File rác"), ("installers", "Bộ cài cũ"), ("stale", "Lâu không dùng"),
        ("duplicates", "File trùng"), ("folders", "Thư mục lớn")]


def _date(ts: float) -> str:
    return datetime.fromtimestamp(ts).strftime("%d/%m/%Y")


def _count(n: int) -> str:
    return f"{n:,}".replace(",", ".")


class DiskPage(ScrollPage):
    def __init__(self, ctx: AppContext):
        super().__init__()
        self.ctx = ctx
        self.result: DiskScanResult | None = None
        self.cancel = threading.Event()

        self.body.addWidget(section_title("Ổ đĩa"))
        self.drives = make_table(["Ổ", "Định dạng", "Dung lượng", "Còn trống", "Đã dùng"], 4, {0: 160, 1: 100, 2: 130, 3: 130})
        self.body.addWidget(self.drives)

        opt = QHBoxLayout()
        opt.addWidget(QLabel("File lớn từ"))
        self.spin_big = QSpinBox()
        self.spin_big.setRange(50, 50000)
        self.spin_big.setValue(500)
        self.spin_big.setSuffix(" MB")
        opt.addWidget(self.spin_big)
        opt.addSpacing(16)
        opt.addWidget(QLabel("Lâu không dùng: không sửa trong"))
        self.spin_stale = QSpinBox()
        self.spin_stale.setRange(30, 3650)
        self.spin_stale.setValue(int(ctx.settings.get("stale_days")))
        self.spin_stale.setSuffix(" ngày")
        opt.addWidget(self.spin_stale)
        opt.addSpacing(16)
        self.btn_scan = button("🔍  Quét ổ đã chọn", self.start_scan, primary=True)
        self.btn_stop = button("■  Dừng", self.stop_scan)
        self.btn_stop.setEnabled(False)
        opt.addWidget(self.btn_scan)
        opt.addWidget(self.btn_stop)
        opt.addStretch()
        self.body.addLayout(opt)
        self.state = QLabel("Quét chỉ đọc, không xóa gì. Bỏ qua Windows, Program Files, ProgramData, AppData "
                            "và mọi file thuộc game, phần mềm đã cài.")
        self.body.addWidget(self.state)

        self.tabs = AnimatedTabWidget()
        self.tables: dict[str, QTableWidget] = {}
        for key, label in TABS:
            page = QWidget()
            lay = QVBoxLayout(page)
            lay.setContentsMargins(8, 8, 8, 8)
            if key == "folders":
                t = make_table(["Thư mục", "Dung lượng"], 0, {1: 140})
            elif key == "duplicates":
                t = make_table(["File", "Nhóm", "Dung lượng", "Sửa lần cuối"], 0, {1: 70, 2: 120, 3: 120})
            else:
                t = make_table(["File", "Loại", "Dung lượng", "Sửa lần cuối"], 0, {1: 220, 2: 120, 3: 120})
            t.setMinimumHeight(360)
            self.tables[key] = t
            lay.addWidget(t)
            self.tabs.addTab(page, label)
        self.body.addWidget(self.tabs)

        act = QHBoxLayout()
        self.btn_all = button("Chọn tất cả file an toàn", lambda: self._check_all(True))
        self.btn_all.setToolTip("Không tick file nén, bản sao lưu, dữ liệu game, mod và đuôi lạ. Muốn xóa thì tự tick.")
        self.btn_none = button("Bỏ chọn", lambda: self._check_all(False))
        self.btn_dups = button("Chọn bản trùng (giữ bản cũ nhất)", self._select_dups)
        self.btn_open = button("📂  Mở vị trí", self._open_selected)
        self.btn_journal = button("📜  Nhật ký xóa", self.open_journal)
        self.btn_trash = button("🗑  Chuyển file đã chọn vào Thùng rác", self.trash_selected, primary=True)
        for b in (self.btn_all, self.btn_none, self.btn_dups, self.btn_open):
            act.addWidget(b)
        act.addWidget(self.btn_journal)
        act.addStretch()
        act.addWidget(self.btn_trash)
        self.body.addLayout(act)
        self.tabs.currentChanged.connect(self._sync_buttons)
        self.overlay = LoadingOverlay(self.inner)
        self.progress = QProgressBar()
        self.progress.hide()
        self.body.insertWidget(4, self.progress)
        self.refresh_drives()
        self._sync_buttons()

    def on_show(self) -> None:
        if not self.overlay.running:
            self.refresh_drives()

    def refresh_drives(self) -> None:
        checked = {self.drives.item(r, 0).data(Qt.UserRole) for r in range(self.drives.rowCount())
                   if self.drives.item(r, 0) and self.drives.item(r, 0).checkState() == Qt.Checked}
        try:
            drives = list_drives()
        except Exception:
            drives = []
        self.drives.setRowCount(len(drives))
        for r, d in enumerate(drives):
            name = item(d["mount"], bold=True, checkable=True, checked=(d["mount"] in checked) if checked else r == 0,
                        data=d["mount"])
            bar = QProgressBar()
            bar.setRange(0, 100)
            bar.setValue(int(d["percent"]))
            bar.setFormat(f"{d['percent']:.0f}%  ({fmt_bytes(d['used'])})")
            set_row(self.drives, r, [name, item(d["fstype"]), item(fmt_bytes(d["total"]), align_right=True),
                                     item(fmt_bytes(d["free"]), align_right=True), item("")])
            self.drives.setCellWidget(r, 4, bar)
        fit_height(self.drives)

    # ----- quét -----
    def start_scan(self) -> None:
        roots = [self.drives.item(r, 0).data(Qt.UserRole) for r in range(self.drives.rowCount())
                 if self.drives.item(r, 0).checkState() == Qt.Checked]
        if not roots:
            QMessageBox.information(self, "Quét ổ đĩa", "Hãy tick ít nhất một ổ.")
            return
        self.ctx.settings.set("stale_days", self.spin_stale.value())
        opts = ScanOptions(big_file_mb=self.spin_big.value(), stale_days=self.spin_stale.value())
        self.cancel.clear()
        self.btn_scan.setEnabled(False)
        self.btn_stop.setEnabled(True)
        self.progress.setValue(0)
        self.progress.show()
        self.state.setText("Đang quét... Ổ lớn có thể mất vài phút. Bạn vẫn dùng các tab khác được.")
        run_task(lambda prog: scan(roots, opts, self.cancel, prog), self._on_done, self._on_error,
                 with_progress=True, on_progress=self._on_progress)

    def _on_progress(self, pct: int, msg: str) -> None:
        self.progress.setValue(pct)
        self.progress.setFormat(f"{msg}  %p%")

    def stop_scan(self) -> None:
        self.cancel.set()
        self.state.setText("Đang dừng...")

    def _on_error(self, msg: str) -> None:
        self.btn_scan.setEnabled(True)
        self.btn_stop.setEnabled(False)
        self.progress.hide()
        QMessageBox.warning(self, "Lỗi", msg)

    def _on_done(self, res: DiskScanResult) -> None:
        self.result = res
        self.btn_scan.setEnabled(True)
        self.btn_stop.setEnabled(False)
        self.progress.hide()
        junk_size = sum(f.size for f in res.junk)
        status = "Đã dừng giữa chừng. " if res.cancelled else ""
        self.state.setText(
            f"{status}Đã xem {_count(res.files_seen)} file ({fmt_bytes(res.bytes_seen)}) trong {res.seconds:.0f} giây. "
            f"File rác: {fmt_bytes(junk_size)}. File trùng thừa: {fmt_bytes(res.duplicate_waste)}. "
            f"Không đề xuất {_count(res.protected_files)} file thuộc game, phần mềm đã cài.")
        self._fill("big_files", res.big_files)
        self._fill("junk", res.junk)
        self._fill("installers", res.installers)
        self._fill("stale", res.stale)
        t = self.tables["duplicates"]
        rows = [(gi + 1, f) for gi, g in enumerate(res.duplicates) for f in g]
        t.setRowCount(len(rows))
        for r, (gi, f) in enumerate(rows):
            set_row(t, r, [item(f.path, checkable=True, data=f.path, tooltip=f.path), item(str(gi), align_right=True),
                           item(fmt_bytes(f.size), align_right=True), item(_date(f.mtime))])
        t = self.tables["folders"]
        t.setRowCount(len(res.folders))
        for r, (path, size) in enumerate(res.folders):
            set_row(t, r, [item(path, data=path, tooltip=path), item(fmt_bytes(size), align_right=True)])
        for key, label in TABS:
            idx = [k for k, _ in TABS].index(key)
            n = self.tables[key].rowCount()
            self.tabs.setTabText(idx, f"{label} ({n})")

    def _fill(self, key: str, files: list[FileItem]) -> None:
        t = self.tables[key]
        t.setRowCount(len(files))
        for r, f in enumerate(files):
            set_row(t, r, [item(f.path, checkable=True, data=f.path, tooltip=f.path), item(f.reason),
                           item(fmt_bytes(f.size), align_right=True), item(_date(f.mtime))])

    # ----- chọn / xóa -----
    def _current_key(self) -> str:
        return TABS[self.tabs.currentIndex()][0]

    def _sync_buttons(self) -> None:
        key = self._current_key()
        self.btn_dups.setVisible(key == "duplicates")
        for b in (self.btn_all, self.btn_none, self.btn_trash):
            b.setVisible(key != "folders")

    def _check_all(self, on: bool) -> None:
        key = self._current_key()
        t = self.tables[key]
        for r in range(t.rowCount()):
            it = t.item(r, 0)
            if it.flags() & Qt.ItemIsUserCheckable:
                pick = on and auto_pick(key, it.data(Qt.UserRole))
                it.setCheckState(Qt.Checked if pick else Qt.Unchecked)

    def _select_dups(self) -> None:
        t = self.tables["duplicates"]
        seen: set[str] = set()
        for r in range(t.rowCount()):  # mỗi nhóm đã xếp bản cũ nhất lên đầu
            grp = t.item(r, 1).text()
            it = t.item(r, 0)
            pick = grp in seen and auto_pick("duplicates", it.data(Qt.UserRole))
            it.setCheckState(Qt.Checked if pick else Qt.Unchecked)
            seen.add(grp)

    def _kept_copies(self) -> dict[str, str]:
        """File trùng đang tick -> bản được giữ lại (bản đầu tiên không tick trong nhóm)."""
        t = self.tables["duplicates"]
        groups: dict[str, list] = {}
        for r in range(t.rowCount()):
            groups.setdefault(t.item(r, 1).text(), []).append(t.item(r, 0))
        kept = {}
        for items in groups.values():
            keep = next((i.data(Qt.UserRole) for i in items if i.checkState() != Qt.Checked), None)
            if keep:
                kept.update({i.data(Qt.UserRole): keep for i in items if i.checkState() == Qt.Checked})
        return kept

    def open_journal(self) -> None:
        open_url_local(str(journal.journal_dir()))

    def _open_selected(self) -> None:
        t = self.tables[self._current_key()]
        r = t.currentRow()
        if r >= 0:
            path = t.item(r, 0).data(Qt.UserRole)
            if self._current_key() == "folders":
                open_url_local(path)
            else:
                open_folder_of(path)

    def trash_selected(self) -> None:
        key = self._current_key()
        t = self.tables[key]
        chosen = []
        for r in range(t.rowCount()):
            it = t.item(r, 0)
            if it.checkState() == Qt.Checked:
                size_text = t.item(r, 2).text()
                chosen.append((it.data(Qt.UserRole), r, size_text))
        if not chosen:
            QMessageBox.information(self, "Chưa chọn", "Tick vào các file muốn chuyển vào Thùng rác.")
            return
        if key == "duplicates":
            groups = {}
            for r in range(t.rowCount()):
                g = t.item(r, 1).text()
                groups.setdefault(g, []).append(t.item(r, 0).checkState() == Qt.Checked)
            if any(all(v) for v in groups.values()):
                QMessageBox.warning(self, "File trùng", "Có nhóm bạn đã chọn hết mọi bản. Hãy để lại ít nhất một bản.")
                return
        paths = [c[0] for c in chosen]
        kept = self._kept_copies() if key == "duplicates" else None
        sizes = {f.path: f.size for f in self._all_items()}
        total = sum(sizes.get(p, 0) for p in paths)
        label = dict(TABS)[key]
        dlg = ConfirmDeleteDialog("Chuyển vào Thùng rác", [(label, len(paths), total)], paths, parent=self)
        if not dlg.exec():
            return
        run_task(lambda prog: remove_paths(paths, permanently=False, progress=prog, kept=kept,
                                           source=f"Quét ổ đĩa > {label}"),
                 lambda res: self._on_removed(res, key), self._on_error,
                 overlay=self.overlay, message="Đang chuyển vào Thùng rác...", with_progress=True)

    def _all_items(self) -> list[FileItem]:
        if not self.result:
            return []
        r = self.result
        return r.big_files + r.junk + r.installers + r.stale + [f for g in r.duplicates for f in g]

    def _on_removed(self, res, key: str) -> None:
        removed = set()
        t = self.tables[key]
        skipped = {p for p, _ in res.skipped}
        for r in range(t.rowCount() - 1, -1, -1):
            it = t.item(r, 0)
            if it.checkState() == Qt.Checked and it.data(Qt.UserRole) not in skipped:
                removed.add(it.data(Qt.UserRole))
                t.removeRow(r)
        msg = f"Đã chuyển {res.removed} file vào Thùng rác ({fmt_bytes(res.freed)})."
        if res.skipped:
            msg += f"\nBỏ qua {len(res.skipped)} file:\n" + "\n".join(f"- {p}: {why}" for p, why in res.skipped[:8])
        msg += "\nDung lượng chỉ được trả lại khi bạn dọn Thùng rác."
        QMessageBox.information(self, "Xong", msg)
        self.refresh_drives()
