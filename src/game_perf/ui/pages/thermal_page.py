"""Tab Nhiệt độ: tình trạng CPU/GPU, lý do, việc nên làm khi quá nóng."""

from __future__ import annotations

from PySide6.QtCore import QTimer
from PySide6.QtWidgets import QGridLayout, QHBoxLayout, QLabel, QVBoxLayout

from game_perf.core.thermal import MAINTENANCE_TIPS, Level, PartReport, Thresholds, analyze
from game_perf.core.util import fmt_num
from game_perf.ui.charts import LineChart, Series
from game_perf.ui.context import AppContext
from game_perf.ui.pages.common import ScrollPage
from game_perf.ui.widgets import Badge, HoverCard, KeyValueTable, fit_height, item, level_color, make_table, section_title, set_row


class PartPanel(HoverCard):
    def __init__(self, part: str):
        super().__init__()
        lay = QVBoxLayout(self)
        lay.setContentsMargins(14, 12, 14, 12)
        head = QHBoxLayout()
        t = QLabel(part)
        t.setObjectName("pageTitle")
        head.addWidget(t)
        head.addStretch()
        self.badge = Badge(Level.UNKNOWN.label, level_color(Level.UNKNOWN))
        head.addWidget(self.badge)
        lay.addLayout(head)
        self.kv = KeyValueTable(label_width=230)
        lay.addWidget(self.kv)
        self.reasons = QLabel("")
        self.reasons.setWordWrap(True)
        lay.addWidget(self.reasons)

    def show_report(self, r: PartReport, warn: float, crit: float) -> None:
        self.badge.set(r.level.label, level_color(r.level))
        self.kv.set_rows([
            ("Hiện tại", fmt_num(r.current, "°C"), level_color(r.level) if r.level >= Level.WARN else None),
            ("Trung bình khi tải nặng", fmt_num(r.avg_load_temp, "°C")),
            ("Trung bình khi máy rảnh", fmt_num(r.avg_idle_temp, "°C")),
            ("Cao nhất phiên này", fmt_num(r.peak, "°C")),
            ("Ngưỡng nóng / quá nóng", f"{warn:.0f}°C / {crit:.0f}°C"),
        ])
        self.reasons.setText("\n".join(r.reasons) if r.reasons else
                             ("Nhiệt độ ổn." if r.level == Level.OK else
                              "Chưa đọc được nhiệt độ. Xem mục Nguồn dữ liệu ở tab Theo dõi."))


class ThermalPage(ScrollPage):
    def __init__(self, ctx: AppContext):
        super().__init__()
        self.ctx = ctx
        grid = QGridLayout()
        grid.setSpacing(10)
        self.cpu = PartPanel("CPU")
        self.gpu = PartPanel("GPU")
        grid.addWidget(self.cpu, 0, 0)
        grid.addWidget(self.gpu, 0, 1)
        self.body.addLayout(grid)

        self.chart = LineChart("Nhiệt độ 10 phút gần nhất (°C)", 20, 100, seconds=600)
        self.chart.setMinimumHeight(220)
        self.body.addWidget(self.chart)

        self.body.addWidget(section_title("Việc nên làm"))
        self.sugg = make_table(["Ưu tiên", "Linh kiện", "Việc nên làm", "Cách làm"], 3, {0: 80, 1: 90, 2: 260})
        self.body.addWidget(self.sugg)
        self.detail = QLabel("")
        self.detail.setWordWrap(True)
        self.body.addWidget(self.detail)
        self.sugg.itemSelectionChanged.connect(self._show_detail)
        self.empty = QLabel("Chưa có gì cần làm. Khi máy nóng, app sẽ liệt kê cách xử lý ở đây.")
        self.body.addWidget(self.empty)

        self.body.addWidget(section_title("Lịch bảo dưỡng nên theo"))
        tips = make_table(["Việc", "Bao lâu một lần", "Ghi chú"], 2, {0: 260, 1: 150})
        for r, (a, b, c) in enumerate(MAINTENANCE_TIPS):
            set_row(tips, r, [item(a, bold=True), item(b), item(c)])
        fit_height(tips)
        self.body.addWidget(tips)
        self.body.addStretch()

        self.timer = QTimer(self)
        self.timer.timeout.connect(self.refresh)
        self.timer.start(5000)

    def _show_detail(self) -> None:
        r = self.sugg.currentRow()
        if r >= 0 and self.sugg.item(r, 3):
            self.detail.setText(f"<b>{self.sugg.item(r, 2).text()}:</b> {self.sugg.item(r, 3).text()}")

    def on_show(self) -> None:
        self.refresh()

    def refresh(self) -> None:
        st = self.ctx.settings
        th = Thresholds.from_settings(st)
        cpu, gpu = analyze(self.ctx.monitor.history, th)
        self.cpu.show_report(cpu, th.cpu_warn, th.cpu_crit)
        self.gpu.show_report(gpu, th.gpu_warn, th.gpu_crit)
        rows = [(s, "CPU") for s in cpu.suggestions] + [(s, "GPU") for s in gpu.suggestions]
        rows.sort(key=lambda x: x[0].priority)
        self.sugg.setRowCount(len(rows))
        for r, (s, part) in enumerate(rows):
            set_row(self.sugg, r, [item(str(max(1, s.priority))), item(part), item(s.title, bold=True),
                                   item(s.detail, tooltip=s.detail)])
        self.sugg.setVisible(bool(rows))
        self.detail.setVisible(bool(rows))
        if rows and not self.detail.text():
            self.detail.setText("Bấm vào một dòng để xem đầy đủ cách làm.")
        self.empty.setVisible(not rows)
        fit_height(self.sugg)
        m = self.ctx.monitor
        self.chart.set_series([Series("CPU", 2, "°", m.series("cpu_temp", 600)),
                               Series("GPU", 3, "°", m.series("gpu_temp", 600))])
