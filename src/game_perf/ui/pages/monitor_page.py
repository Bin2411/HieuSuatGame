"""Tab Theo dõi: FPS, CPU, GPU, nhiệt độ theo thời gian thực, lớp phủ trong game, ghi log."""

from __future__ import annotations

import os
import time
from pathlib import Path

from PySide6.QtCore import QTimer
from PySide6.QtWidgets import QGridLayout, QHBoxLayout, QMessageBox

from game_perf.core.monitor.external import find_lhm, find_rtss, running_lhm_path
from game_perf.core.monitor.models import METRICS, Snapshot, metric_value
from game_perf.core.monitor.presentmon import DOWNLOAD_URL, find_presentmon
from game_perf.core.monitor.sources import LhmSource
from game_perf.core.paths import logs_dir, tools_dir
from game_perf.core.util import fmt_num
from game_perf.ui.charts import LineChart, Series
from game_perf.ui.context import AppContext
from game_perf.core.monitor.rtss import DOWNLOAD_URL as RTSS_URL, exclusive_fullscreen
from game_perf.ui.overlay import GlobalHotkey, OverlayWindow, RtssOverlay
from game_perf.ui.pages.common import ScrollPage, button, open_url
from game_perf.ui.widgets import MetricCard, fit_height, item, make_table, section_title, set_row, temp_color

TABLE_KEYS = ["fps", "fps_low1", "frametime", "cpu_load", "cpu_clock", "cpu_temp", "cpu_power", "gpu_load",
              "gpu_clock", "gpu_mem_clock", "gpu_temp", "gpu_hotspot", "gpu_power", "gpu_fan", "vram_gb", "ram_gb"]


class MonitorPage(ScrollPage):
    def __init__(self, ctx: AppContext):
        super().__init__()
        self.ctx = ctx
        s = ctx.settings
        # --- hàng nút ---
        self.btn_fps = button("▶  Bắt đầu đo FPS", self.toggle_fps, primary=True,
                              tooltip="Dùng PresentMon để đo FPS của game đang chạy")
        self.btn_overlay = button("🖵  Bật lớp phủ trong game", self.toggle_overlay,
                                  tooltip=f"Hiện FPS, nhiệt độ đè lên game. Phím tắt {GlobalHotkey.label}")
        self.btn_log = button("⏺  Ghi log CSV", self.toggle_log, tooltip="Lưu số đo mỗi giây ra file CSV")
        self.btn_reset = button("↺  Đặt lại thống kê", self.reset_stats)
        row = QHBoxLayout()
        for b in (self.btn_fps, self.btn_overlay, self.btn_log, self.btn_reset):
            row.addWidget(b)
        row.addStretch()
        self.body.addLayout(row)

        # --- thẻ số liệu ---
        grid = QGridLayout()
        grid.setSpacing(10)
        self.cards = {
            "fps": MetricCard("FPS"), "cpu_load": MetricCard("Tải CPU", "%"),
            "cpu_temp": MetricCard("Nhiệt độ CPU", "°C"), "gpu_load": MetricCard("Tải GPU", "%"),
            "gpu_temp": MetricCard("Nhiệt độ GPU", "°C"), "vram": MetricCard("VRAM", "GB"),
            "ram": MetricCard("RAM", "GB"),
        }
        for i, c in enumerate(self.cards.values()):
            grid.addWidget(c, 0, i)
        self.body.addLayout(grid)

        # --- biểu đồ ---
        self.chart_fps = LineChart("FPS", 0, None)
        self.chart_load = LineChart("Tải CPU và GPU (%)", 0, 100)
        self.chart_temp = LineChart("Nhiệt độ (°C)", 20, 100)
        charts = QGridLayout()
        charts.setSpacing(10)
        charts.addWidget(self.chart_fps, 0, 0, 1, 2)
        charts.addWidget(self.chart_load, 1, 0)
        charts.addWidget(self.chart_temp, 1, 1)
        for c in (self.chart_fps, self.chart_load, self.chart_temp):
            c.setMinimumHeight(210)
        self.body.addLayout(charts)

        # --- bảng chi tiết ---
        self.body.addWidget(section_title("Chi tiết cảm biến"))
        self.table = make_table(["Cảm biến", "Hiện tại", "Thấp nhất", "Cao nhất", "Trung bình"], 0,
                                {1: 150, 2: 150, 3: 150, 4: 150})
        self.table.setRowCount(len(TABLE_KEYS))
        for r, key in enumerate(TABLE_KEYS):
            self.table.setItem(r, 0, item(METRICS[key][0], bold=True))
        fit_height(self.table)
        self.body.addWidget(self.table)

        self.body.addWidget(section_title("Nguồn dữ liệu"))
        self.sources_table = make_table(["Nguồn", "Trạng thái"], 1, {0: 320})
        self.body.addWidget(self.sources_table)
        self.btn_get_pm = button("Tải PresentMon (trang chính thức)", lambda: open_url(DOWNLOAD_URL))
        self.btn_tools = button("Mở thư mục đặt PresentMon.exe", self._open_tools)
        self.btn_rtss = button("Tải RivaTuner (trang chính thức)", self._get_or_open_rtss,
                               tooltip="Để lớp phủ hiện cả khi game chạy toàn màn hình, và đo FPS không cần quyền quản trị")
        self.btn_lhm = button("Tải LibreHardwareMonitor (trang chính thức)",
                              self._get_or_open_lhm)
        self._rtss_exe: Path | None = None
        self._lhm_exe: Path | None = None
        self._tools_checked = 0.0
        r2 = QHBoxLayout()
        for b in (self.btn_rtss, self.btn_lhm, self.btn_get_pm, self.btn_tools):
            r2.addWidget(b)
        r2.addStretch()
        self.body.addLayout(r2)
        self.body.addStretch()

        self.overlay: OverlayWindow | RtssOverlay | None = None
        self.hotkey = GlobalHotkey(self)
        self.hotkey.triggered.connect(self.toggle_overlay)
        if s.get("overlay_hotkey"):
            self.hotkey.register()
        ctx.bridge.snapshot.connect(self.on_snapshot)
        self.chart_timer = QTimer(self)
        self.chart_timer.timeout.connect(self.refresh_charts)
        self.chart_timer.start(1000)
        self._refresh_sources()

    # ----- cập nhật số liệu -----
    def on_snapshot(self, s: Snapshot) -> None:
        st = self.ctx.settings
        gb = 1024 ** 3
        self.cards["fps"].set_value(fmt_num(s.fps), sub=(f"1% thấp: {s.fps_low1:.0f}" if s.fps_low1 else
                                                         (s.fps_process or "Chưa đo")))
        self.cards["cpu_load"].set_value(fmt_num(s.cpu_load), sub=fmt_num(s.cpu_clock, "MHz"))
        self.cards["cpu_temp"].set_value(fmt_num(s.cpu_temp), temp_color(s.cpu_temp, st.get("cpu_warn"), st.get("cpu_crit")),
                                         sub=fmt_num(s.cpu_power, "W"))
        self.cards["gpu_load"].set_value(fmt_num(s.gpu_load), sub=fmt_num(s.gpu_clock, "MHz"))
        self.cards["gpu_temp"].set_value(fmt_num(s.gpu_temp), temp_color(s.gpu_temp, st.get("gpu_warn"), st.get("gpu_crit")),
                                         sub=fmt_num(s.gpu_power, "W"))
        self.cards["vram"].set_value(f"{s.vram_used / gb:.1f}" if s.vram_used is not None else "-",
                                     sub=f"/ {s.vram_total / gb:.0f} GB" if s.vram_total else "")
        self.cards["ram"].set_value(f"{s.ram_used / gb:.1f}" if s.ram_used is not None else "-",
                                    sub=f"/ {s.ram_total / gb:.0f} GB" if s.ram_total else "")
        stats = self.ctx.monitor.stats
        for r, key in enumerate(TABLE_KEYS):
            _name, unit, digits = METRICS[key]
            vals = [metric_value(s, key), stats.min.get(key), stats.max.get(key), stats.avg(key)]
            for c, v in enumerate(vals, start=1):
                self.table.setItem(r, c, item(fmt_num(v, unit, digits)))
        if self.overlay is not None and self.overlay.isVisible():
            if self._use_rtss() != isinstance(self.overlay, RtssOverlay):  # game vừa đổi chế độ màn hình
                self.overlay.close()
                self.overlay = self._make_overlay()
                self.overlay.show()
            self.overlay.update_snapshot(s)
        self._refresh_sources()

    def refresh_charts(self) -> None:
        if not self.isVisible():
            return
        m = self.ctx.monitor
        sec = 120
        self.chart_fps.seconds = self.chart_load.seconds = self.chart_temp.seconds = sec
        self.chart_fps.set_series([Series("FPS", 1, "", m.series("fps", sec)),
                                   Series("1% thấp", 2, "", m.series("fps_low1", sec))])
        self.chart_load.set_series([Series("CPU", 0, "%", m.series("cpu_load", sec)),
                                    Series("GPU", 1, "%", m.series("gpu_load", sec))])
        self.chart_temp.set_series([Series("CPU", 2, "°", m.series("cpu_temp", sec)),
                                    Series("GPU", 3, "°", m.series("gpu_temp", sec))])

    def _refresh_sources(self) -> None:
        rows = [(s.name, s.status) for s in self.ctx.monitor.sources]
        pm = self.ctx.monitor.presentmon
        if self.ctx.demo:
            pm_status = "Dữ liệu mẫu"
        elif pm is None:
            exe = find_presentmon(self.ctx.settings.get("presentmon_path"))
            pm_status = "Đã có, bấm Bắt đầu đo FPS" if exe else "Chưa có PresentMon.exe"
        elif pm.error:
            pm_status = pm.error
        elif pm.running:
            pm_status = f"Đang đo ({pm.lines} khung hình đã nhận)"
        else:
            pm_status = "Đã dừng"
        rows.append(("FPS (PresentMon)", pm_status))
        if self.overlay is not None:
            if isinstance(self.overlay, RtssOverlay):
                state = ("Đang gửi qua RivaTuner (không thấy chữ thì chọn Cửa sổ nổi trong Cài đặt)" if self.overlay.last_ok else
                         "Đang chờ RivaTuner (hãy mở RivaTuner)") if self.overlay.isVisible() else "Đang ẩn"
            else:
                state = "Đang hiện (cửa sổ nổi)" if self.overlay.isVisible() \
                    else "Đang ẩn"
            rows.append(("Lớp phủ trong game", state))
        if self.ctx.monitor.log_path:
            rows.append(("Ghi log", str(self.ctx.monitor.log_path)))
        self.sources_table.setRowCount(len(rows))
        for r, (a, b) in enumerate(rows):
            set_row(self.sources_table, r, [item(a, bold=True), item(b)])
        fit_height(self.sources_table)
        if pm is not None and pm.error and self.btn_fps.text().startswith("■"):
            self.btn_fps.setText("▶  Bắt đầu đo FPS")

        self._refresh_tool_buttons()

    def _lhm_running(self) -> bool:
        return any(isinstance(s, LhmSource) and s.latest and time.time() - s.latest_time <= 10
                   for s in self.ctx.monitor.sources)

    def _refresh_tool_buttons(self) -> None:
        """Chưa có công cụ: hiện nút Tải. Có mà chưa chạy: nút Mở. Đang chạy: ẩn nút."""
        lhm_on = self._lhm_running()
        now = time.monotonic()
        if not self._tools_checked or now - self._tools_checked >= 5:
            self._tools_checked = now
            st = self.ctx.settings
            self._rtss_exe = find_rtss()
            self._lhm_exe = find_lhm(st.get("lhm_path"))
            if lhm_on and self._lhm_exe is None:
                self._lhm_exe = running_lhm_path()
                if self._lhm_exe is not None:
                    st.set("lhm_path", str(self._lhm_exe))
            has_pm = find_presentmon(st.get("presentmon_path")) is not None
            self.btn_get_pm.setVisible(not has_pm)
            self.btn_tools.setVisible(not has_pm)
        self.btn_rtss.setText("Mở RivaTuner" if self._rtss_exe else "Tải RivaTuner (trang chính thức)")
        self.btn_rtss.setVisible(not RtssOverlay.rtss_running())
        self.btn_lhm.setText("Mở LibreHardwareMonitor" if self._lhm_exe
                             else "Tải LibreHardwareMonitor (trang chính thức)")
        self.btn_lhm.setVisible(not lhm_on)

    # ----- nút -----
    def _open_tool(self, exe: Path) -> None:
        try:
            os.startfile(str(exe), cwd=str(exe.parent))
        except OSError as exc:  # người dùng bấm No ở hộp xin quyền quản trị, hoặc file hỏng
            self.ctx.bridge.status_message.emit(f"Không mở được {exe.name}: {exc.strerror or exc}")

    def _get_or_open_rtss(self) -> None:
        if self._rtss_exe:
            self._open_tool(self._rtss_exe)
        else:
            open_url(RTSS_URL)

    def _get_or_open_lhm(self) -> None:
        if self._lhm_exe:
            self._open_tool(self._lhm_exe)
        else:
            open_url("https://github.com/LibreHardwareMonitor/LibreHardwareMonitor/releases")

    def toggle_fps(self) -> None:
        m = self.ctx.monitor
        if m.presentmon is not None:
            m.stop_fps()
            self.btn_fps.setText("▶  Bắt đầu đo FPS")
            self._refresh_sources()
            return
        if self.ctx.demo:
            QMessageBox.information(self, "Đo FPS", "Đang ở chế độ dữ liệu mẫu, FPS là số giả lập.")
            return
        if os.name != "nt":
            QMessageBox.information(self, "Đo FPS", "Đo FPS bằng PresentMon chỉ chạy trên Windows.")
            return
        try:
            m.start_fps(self.ctx.settings.get("presentmon_path"), self.ctx.settings.get("presentmon_args"))
        except FileNotFoundError:
            box = QMessageBox(self)
            box.setWindowTitle("Cần PresentMon")
            box.setText("App đo FPS bằng PresentMon (miễn phí, mã nguồn mở của Intel).\n\n"
                        "1. Bấm 'Mở trang tải', tải file PresentMon-...-x64.exe bản mới nhất.\n"
                        "2. Bấm 'Mở thư mục tools' và chép file đó vào.\n"
                        "3. Mở app bằng run_admin.bat (PresentMon cần quyền quản trị) rồi bấm lại.")
            b_dl = box.addButton("Mở trang tải", QMessageBox.ActionRole)
            b_tools = box.addButton("Mở thư mục tools", QMessageBox.ActionRole)
            box.addButton("Đóng", QMessageBox.RejectRole)
            box.exec()
            if box.clickedButton() is b_dl:
                open_url(DOWNLOAD_URL)
            elif box.clickedButton() is b_tools:
                self._open_tools()
            return
        self.btn_fps.setText("■  Dừng đo FPS")
        self._refresh_sources()

    def _use_rtss(self) -> bool:
        """Tự chọn: RivaTuner không vẽ được lên một số game và không báo lỗi, nên chỉ dùng nó khi
        cửa sổ nổi chắc chắn bị che (Toàn màn hình độc quyền)."""
        mode = self.ctx.settings.get("overlay_mode")
        return mode == "rtss" or (mode == "auto" and exclusive_fullscreen() and RtssOverlay.rtss_running())

    def _make_overlay(self):
        st = self.ctx.settings
        if self._use_rtss():
            return RtssOverlay(st.get("overlay_items"), bool(st.get("overlay_rtss_colors")))
        return OverlayWindow(st.get("overlay_items"), st.get("overlay_corner"), st.get("overlay_opacity"))

    def toggle_overlay(self) -> None:
        if self.overlay is not None and self.overlay.isVisible():
            self.overlay.hide()
            self.btn_overlay.setText("🖵  Bật lớp phủ trong game")
            self._refresh_sources()
            return
        # Chọn lại cách hiện mỗi lần bật: RivaTuner có thể vừa được mở hoặc tắt.
        if self.overlay is not None:
            self.overlay.close()
        self.overlay = self._make_overlay()
        self.overlay.show()
        latest = self.ctx.latest()
        if latest:
            self.overlay.update_snapshot(latest)
        self.btn_overlay.setText("🖵  Tắt lớp phủ")
        if (isinstance(self.overlay, OverlayWindow) and self.ctx.settings.get("overlay_mode") == "auto"
                and not self.ctx.demo and not RtssOverlay.rtss_running()):
            self.ctx.bridge.status_message.emit("Chưa thấy RivaTuner: dùng cửa sổ nổi, chỉ hiện khi game ở Borderless/Windowed.")
        self._refresh_sources()

    def toggle_log(self) -> None:
        m = self.ctx.monitor
        if m.log_path:
            m.stop_log()
            path, m.log_path = m.log_path, None
            self.btn_log.setText("⏺  Ghi log CSV")
            QMessageBox.information(self, "Ghi log", f"Đã lưu: {path}")
        else:
            m.start_log(logs_dir())
            self.btn_log.setText("■  Dừng ghi log")
        self._refresh_sources()

    def reset_stats(self) -> None:
        self.ctx.monitor.stats.reset()

    def _open_tools(self) -> None:
        from PySide6.QtCore import QUrl
        from PySide6.QtGui import QDesktopServices
        QDesktopServices.openUrl(QUrl.fromLocalFile(str(tools_dir())))

    def apply_settings(self) -> None:
        st = self.ctx.settings
        self.ctx.monitor.fps_process = st.get("fps_process")
        for s in self.ctx.monitor.sources:
            if hasattr(s, "preferred"):
                s.preferred = st.get("fps_process")
        if self.overlay is not None:
            vis = self.overlay.isVisible()
            self.overlay.close()
            self.overlay = self._make_overlay()
            if vis:
                self.overlay.show()
        if st.get("overlay_hotkey"):
            self.hotkey.register()
        else:
            self.hotkey.unregister()

    def shutdown(self) -> None:
        self.hotkey.unregister()
        if self.overlay is not None:
            self.overlay.close()
