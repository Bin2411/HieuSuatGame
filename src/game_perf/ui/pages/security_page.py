"""Tab Quét virus: dùng Microsoft Defender có sẵn, và gợi ý phần mềm chuyên dụng."""

from __future__ import annotations

import sys

from PySide6.QtCore import QObject, Qt, Signal
from PySide6.QtWidgets import QFileDialog, QHBoxLayout, QLabel, QMessageBox, QPlainTextEdit

from game_perf.core import security
from game_perf.ui import theme
from game_perf.ui.context import AppContext
from game_perf.ui.effects import LoadingOverlay, MotionButton, run_task
from game_perf.ui.pages.common import ScrollPage, button, open_url
from game_perf.ui.widgets import KeyValueTable, fit_height, item, make_table, section_title, set_row


class _LineSignal(QObject):
    line = Signal(str)


class SecurityPage(ScrollPage):
    def __init__(self, ctx: AppContext):
        super().__init__()
        self.ctx = ctx
        self.loaded = False
        self.running = False
        head = QHBoxLayout()
        head.addWidget(section_title("Microsoft Defender"))
        head.addStretch()
        head.addWidget(button("⟳  Làm mới", self.load_status))
        self.body.addLayout(head)
        self.kv = KeyValueTable(label_width=230)
        self.body.addWidget(self.kv)

        row = QHBoxLayout()
        self.btn_quick = button("⚡  Quét nhanh", lambda: self.scan(security.SCAN_QUICK), primary=True)
        self.btn_full = button("🔎  Quét toàn bộ", lambda: self.scan(security.SCAN_FULL),
                               tooltip="Có thể mất 1-2 giờ")
        self.btn_custom = button("📁  Quét thư mục...", self.scan_folder,
                                 tooltip="Ví dụ thư mục game, mod hoặc Downloads")
        self.btn_sig = button("⬇  Cập nhật định nghĩa virus", self.update_signatures)
        self.btn_open = button("Mở Windows Security", lambda: open_url("windowsdefender:"))
        for b in (self.btn_quick, self.btn_full, self.btn_custom, self.btn_sig, self.btn_open):
            row.addWidget(b)
        row.addStretch()
        self.body.addLayout(row)
        self.result = QLabel("")
        self.result.setWordWrap(True)
        self.body.addWidget(self.result)
        self.log = QPlainTextEdit()
        self.log.setObjectName("log")
        self.log.setReadOnly(True)
        self.log.setFixedHeight(150)
        self.log.setPlaceholderText("Kết quả quét hiện ở đây.")
        self.body.addWidget(self.log)

        self.body.addWidget(section_title("Phần mềm chuyên dụng nên dùng khi cần"))
        t = make_table(["Phần mềm", "Dùng để", "Ghi chú", ""], 2, {0: 230, 1: 180, 3: 130})
        for r, (name, use, note, url) in enumerate(security.RECOMMENDED_TOOLS):
            set_row(t, r, [item(name, bold=True), item(use), item(note, tooltip=note), item("")])
            b = MotionButton("Mở trang")
            b.setCursor(Qt.PointingHandCursor)
            b.clicked.connect(lambda _c=False, u=url: open_url(u))
            t.setCellWidget(r, 3, b)
        fit_height(t)
        self.body.addWidget(t)

        self.body.addWidget(section_title("Giữ máy chơi game an toàn"))
        tips = make_table(["Lời khuyên"], 0)
        for r, tip in enumerate(security.SAFETY_TIPS):
            set_row(tips, r, [item(tip, tooltip=tip)])
        fit_height(tips)
        self.body.addWidget(tips)
        self.body.addStretch()
        self.overlay = LoadingOverlay(self.inner)
        self.sig = _LineSignal()
        self.sig.line.connect(self.log.appendPlainText)
        self._enable(sys.platform == "win32")

    def _enable(self, on: bool) -> None:
        for b in (self.btn_quick, self.btn_full, self.btn_custom, self.btn_sig, self.btn_open):
            b.setEnabled(on)

    def on_show(self) -> None:
        if not self.loaded:
            self.loaded = True
            self.load_status()

    def load_status(self) -> None:
        run_task(security.get_status, self._on_status, lambda m: self.kv.set_rows([("Trạng thái", m)]),
                 overlay=self.overlay, message="Đang đọc trạng thái Defender...")

    def _on_status(self, st: security.DefenderStatus) -> None:
        p = theme.current()
        if not st.available:
            self.kv.set_rows([("Trạng thái", st.message or "Không đọc được")])
            return

        def onoff(v):
            return ({True: "Đang bật", False: "Đang tắt", None: "Không rõ"}[v],
                    {True: p.good, False: p.bad, None: None}[v])
        av = onoff(st.antivirus_on)
        rt = onoff(st.realtime_on)
        age = st.signature_age_days
        sig_color = p.bad if age is not None and age > 3 else None
        self.kv.set_rows([
            ("Diệt virus", av[0], av[1]),
            ("Bảo vệ thời gian thực", rt[0], rt[1]),
            ("Định nghĩa virus cập nhật", st.signature_updated + (f"  ({age} ngày trước)" if age is not None else ""), sig_color),
            ("Quét nhanh gần nhất", st.last_quick_scan or "Chưa có"),
            ("Quét toàn bộ gần nhất", st.last_full_scan or "Chưa có"),
        ])

    # ----- quét -----
    def scan_folder(self) -> None:
        path = QFileDialog.getExistingDirectory(self, "Chọn thư mục cần quét")
        if path:
            self.scan(security.SCAN_CUSTOM, path)

    def scan(self, scan_type: int, path: str = "") -> None:
        if self.running:
            return
        try:
            args = security.build_scan_args(scan_type, path)
        except ValueError as exc:
            QMessageBox.warning(self, "Quét", str(exc))
            return
        label = {1: "quét nhanh", 2: "quét toàn bộ", 3: f"quét {path}"}[scan_type]
        self._run(args, f"Đang {label}... Bạn vẫn dùng app bình thường.")

    def update_signatures(self) -> None:
        self._run(["-SignatureUpdate"], "Đang cập nhật định nghĩa virus...")

    def _run(self, args: list[str], message: str) -> None:
        self.running = True
        self._enable(False)
        self.log.clear()
        self.result.setText(message)
        run_task(lambda: security.run_mpcmdrun(args, self.sig.line.emit), self._on_done, self._on_fail)

    def _on_done(self, res) -> None:
        self.running = False
        self._enable(True)
        code, text = res
        threat, summary = security.summarize_output(text)
        p = theme.current()
        color = p.bad if threat else (p.good if threat is False else p.text)
        self.result.setText(f"<span style='color:{color}; font-weight:600'>{summary}</span>")
        self.load_status()

    def _on_fail(self, msg: str) -> None:
        self.running = False
        self._enable(True)
        self.result.setText(msg)
