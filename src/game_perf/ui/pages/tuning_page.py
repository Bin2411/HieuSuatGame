"""Tab Tinh chỉnh: kiểm tra thiết lập Windows, tiến trình nặng, gợi ý thiết lập trong game."""

from __future__ import annotations

import sys

import psutil
from PySide6.QtCore import Qt
from PySide6.QtGui import QGuiApplication
from PySide6.QtWidgets import QComboBox, QHBoxLayout, QLabel, QMessageBox

from game_perf.core.games.requirements import estimate
from game_perf.core.tuning import (
    GAME_SETTING_TIPS, Check, check_disk_space, check_driver, check_game_dvr, check_game_mode, check_hags,
    check_power_plan, check_ram_speed, check_refresh, heavy_processes, plan_for_game, read_ram_speed,
    set_high_performance,
)
from game_perf.ui import theme
from game_perf.ui.context import AppContext
from game_perf.ui.effects import LoadingOverlay, MotionButton, run_task
from game_perf.ui.pages.common import ScrollPage, button, open_url
from game_perf.ui.widgets import KeyValueTable, fit_height, item, make_table, section_title, set_row


class TuningPage(ScrollPage):
    def __init__(self, ctx: AppContext):
        super().__init__()
        self.ctx = ctx
        self.loaded = False
        head = QHBoxLayout()
        head.addWidget(section_title("Thiết lập Windows cho chơi game"))
        head.addStretch()
        head.addWidget(button("⟳  Kiểm tra lại", self.run_checks))
        self.body.addLayout(head)
        self.checks = make_table(["Mục", "Hiện tại", "Đánh giá", "Gợi ý", ""], 3, {0: 300, 1: 160, 2: 100, 4: 170})
        self.checks.itemSelectionChanged.connect(self._show_advice)
        self.body.addWidget(self.checks)
        self.advice = QLabel("Bấm vào một dòng để xem đầy đủ gợi ý.")
        self.advice.setWordWrap(True)
        self.body.addWidget(self.advice)

        self.body.addWidget(section_title("Ứng dụng đang tốn RAM nhiều nhất"))
        self.procs = make_table(["Ứng dụng", "RAM", "CPU"], 0, {1: 120, 2: 100})
        self.body.addWidget(self.procs)

        self.body.addWidget(section_title("Gợi ý cho từng game"))
        row = QHBoxLayout()
        row.addWidget(QLabel("Game"))
        self.combo = QComboBox()
        self.combo.setMinimumWidth(320)
        self.combo.currentIndexChanged.connect(self.show_plan)
        row.addWidget(self.combo)
        row.addStretch()
        self.body.addLayout(row)
        self.plan_kv = KeyValueTable(label_width=180)
        self.body.addWidget(self.plan_kv)
        self.plan_steps = make_table(["Bước", "Việc nên làm"], 1, {0: 70})
        self.body.addWidget(self.plan_steps)

        self.body.addWidget(section_title("Thứ tự hạ thiết lập để tăng FPS"))
        tips = make_table(["Thiết lập", "Ảnh hưởng FPS", "Gợi ý"], 2, {0: 300, 1: 150})
        for r, t in enumerate(GAME_SETTING_TIPS):
            set_row(tips, r, [item(t.setting, bold=True), item(t.impact), item(t.advice, tooltip=t.advice)])
        fit_height(tips)
        self.body.addWidget(tips)
        self.body.addStretch()
        self.overlay = LoadingOverlay(self.inner)
        ctx.bridge.spec_changed.connect(self.reload_games)

    def on_show(self) -> None:
        if not self.loaded:
            self.loaded = True
            self.run_checks()
        self.reload_games()

    # ----- kiểm tra Windows -----
    def run_checks(self) -> None:
        nv_driver = None
        for s in self.ctx.monitor.sources:
            if hasattr(s, "driver_version"):
                nv_driver = s.driver_version()
        screen = QGuiApplication.primaryScreen()
        rate = screen.refreshRate() if screen else None
        sys_drive = "C:\\" if sys.platform == "win32" else "/"

        def work():
            speed, ddr = read_ram_speed()
            try:
                u = psutil.disk_usage(sys_drive)
                free_pct = u.free * 100 / u.total
            except OSError:
                free_pct = None
            checks = [check_game_mode(), check_hags(), check_power_plan(), check_game_dvr(),
                      check_ram_speed(speed, ddr), check_refresh(rate), check_driver(nv_driver),
                      check_disk_space(free_pct)]
            psutil.cpu_percent(None)
            return checks, heavy_processes()

        run_task(work, self._on_checks, lambda m: QMessageBox.warning(self, "Lỗi", m),
                 overlay=self.overlay, message="Đang kiểm tra...")

    def _on_checks(self, result) -> None:
        checks, procs = result
        self._checks: list[Check] = checks
        p = theme.current()
        self.checks.setRowCount(len(checks))
        for r, c in enumerate(checks):
            verdict = {True: ("Tốt", p.good), False: ("Nên chỉnh", p.warn), None: ("Tham khảo", None)}[c.ok]
            set_row(self.checks, r, [item(c.name, bold=True), item(c.value), item(verdict[0], verdict[1], bold=c.ok is not None),
                                     item(c.advice, tooltip=c.advice), item("")])
            if c.action:
                b = MotionButton(c.action_label)
                b.setCursor(Qt.PointingHandCursor)
                b.clicked.connect(lambda _c=False, a=c.action: self._do_action(a))
                b.setEnabled(sys.platform == "win32")
                self.checks.setCellWidget(r, 4, b)
        fit_height(self.checks)
        self.procs.setRowCount(len(procs))
        for r, (name, mem, cpu) in enumerate(procs):
            set_row(self.procs, r, [item(name, bold=True), item(f"{mem / 1024:.1f} GB" if mem >= 1024 else f"{mem:.0f} MB",
                                                                 align_right=True), item(f"{cpu:.0f}%", align_right=True)])
        fit_height(self.procs)

    def _show_advice(self) -> None:
        r = self.checks.currentRow()
        if 0 <= r < len(getattr(self, "_checks", [])):
            c = self._checks[r]
            self.advice.setText(f"<b>{c.name}:</b> {c.advice}")

    def _do_action(self, action: str) -> None:
        if action == "powercfg:high":
            if QMessageBox.question(self, "Chế độ nguồn", "Chuyển Windows sang chế độ High performance?\n"
                                    "Đổi lại được trong Control Panel > Power Options.") != QMessageBox.Yes:
                return
            try:
                QMessageBox.information(self, "Chế độ nguồn", set_high_performance())
            except OSError as exc:
                QMessageBox.warning(self, "Chế độ nguồn", f"{exc}\nMở Control Panel > Power Options để chọn tay.")
            self.run_checks()
        else:
            open_url(action)

    # ----- gợi ý theo game -----
    def reload_games(self) -> None:
        cur = self.combo.currentData()
        self.combo.blockSignals(True)
        self.combo.clear()
        self.combo.addItem("Chung (chưa chọn game)", None)
        for g in self.ctx.games.games:
            self.combo.addItem(g.name, g.id)
        idx = self.combo.findData(cur)
        self.combo.setCurrentIndex(max(0, idx))
        self.combo.blockSignals(False)
        self.show_plan()

    def select_game(self, game_id: str) -> None:
        self.reload_games()
        idx = self.combo.findData(game_id)
        if idx >= 0:
            self.combo.setCurrentIndex(idx)

    def show_plan(self) -> None:
        gid = self.combo.currentData()
        g = self.ctx.games.get(gid) if gid else None
        spec = self.ctx.spec
        est = estimate(g.min_req, g.rec_req, spec) if g else None
        plan = plan_for_game(g.name if g else "", est, spec)
        rows = [("Độ phân giải nên chơi", plan.target), ("Preset gợi ý", plan.preset)]
        if est:
            rows.append(("Ước lượng", est.tier))
        if g and g.notes:
            rows.append(("Ghi chú của bạn", g.notes))
        self.plan_kv.set_rows(rows)
        self.plan_steps.setRowCount(len(plan.lines))
        for r, line in enumerate(plan.lines):
            set_row(self.plan_steps, r, [item(str(r + 1), align_right=True), item(line, tooltip=line)])
        fit_height(self.plan_steps)
