"""Hộp thoại Cài đặt."""

from __future__ import annotations

from PySide6.QtWidgets import (
    QCheckBox, QComboBox, QDialog, QDoubleSpinBox, QFileDialog, QFormLayout, QHBoxLayout, QLineEdit,
    QSpinBox, QTabWidget, QVBoxLayout, QWidget,
)

from game_perf.ui.context import AppContext
from game_perf.ui.effects import MotionButton
from game_perf.ui.overlay import ITEM_LABELS, GlobalHotkey

MODES = [("auto", "Tự chọn: cửa sổ nổi, sang RivaTuner khi game toàn màn hình độc quyền"),
         ("rtss", "Luôn dùng RivaTuner (một số game không hiện)"),
         ("window", "Cửa sổ nổi của app (chỉ Borderless/Windowed)")]
CORNERS = [("top-left", "Trên trái"), ("top-right", "Trên phải"), ("bottom-left", "Dưới trái"),
           ("bottom-right", "Dưới phải")]


def _spin(lo, hi, val, suffix="") -> QSpinBox:
    s = QSpinBox()
    s.setRange(lo, hi)
    s.setValue(int(val))
    s.setSuffix(suffix)
    return s


class SettingsDialog(QDialog):
    def __init__(self, ctx: AppContext, parent=None):
        super().__init__(parent)
        self.ctx = ctx
        st = ctx.settings
        self.setWindowTitle("Cài đặt")
        self.setMinimumWidth(560)
        lay = QVBoxLayout(self)
        tabs = QTabWidget()
        lay.addWidget(tabs)

        # Chung
        w = QWidget()
        f = QFormLayout(w)
        self.theme = QComboBox()
        self.theme.addItem("Tối", "dark")
        self.theme.addItem("Sáng", "light")
        self.theme.setCurrentIndex(max(0, self.theme.findData(st.get("theme"))))
        self.interval = _spin(250, 5000, st.get("interval_ms"), " ms")
        self.interval.setSingleStep(250)
        f.addRow("Theme", self.theme)
        f.addRow("Đo mỗi (áp dụng khi mở lại app)", self.interval)
        tabs.addTab(w, "Chung")

        # Nhiệt độ
        w = QWidget()
        f = QFormLayout(w)
        self.th = {}
        for key, label in (("cpu_warn", "CPU nóng từ"), ("cpu_crit", "CPU quá nóng từ"), ("gpu_warn", "GPU nóng từ"),
                           ("gpu_crit", "GPU quá nóng từ"), ("cpu_idle_warn", "CPU lúc rảnh nên dưới"),
                           ("gpu_idle_warn", "GPU lúc rảnh nên dưới")):
            self.th[key] = _spin(30, 110, st.get(key), " °C")
            f.addRow(label, self.th[key])
        tabs.addTab(w, "Nhiệt độ")

        # Lớp phủ
        w = QWidget()
        f = QFormLayout(w)
        self.mode = QComboBox()
        for k, label in MODES:
            self.mode.addItem(label, k)
        self.mode.setCurrentIndex(max(0, self.mode.findData(st.get("overlay_mode"))))
        self.rtss_colors = QCheckBox("Tô màu chữ trên lớp phủ RivaTuner")
        self.rtss_colors.setChecked(bool(st.get("overlay_rtss_colors")))
        f.addRow("Cách hiện", self.mode)
        f.addRow("", self.rtss_colors)
        self.corner = QComboBox()
        for k, label in CORNERS:
            self.corner.addItem(label, k)
        self.corner.setCurrentIndex(max(0, self.corner.findData(st.get("overlay_corner"))))
        self.opacity = QDoubleSpinBox()
        self.opacity.setRange(0.2, 1.0)
        self.opacity.setSingleStep(0.05)
        self.opacity.setValue(float(st.get("overlay_opacity")))
        self.hotkey = QCheckBox(f"Bật/tắt lớp phủ bằng {GlobalHotkey.label}")
        self.hotkey.setChecked(bool(st.get("overlay_hotkey")))
        f.addRow("Vị trí cửa sổ nổi", self.corner)
        f.addRow("Độ đậm nền", self.opacity)
        f.addRow("", self.hotkey)
        self.items = {}
        chosen = set(st.get("overlay_items"))
        for key, label in ITEM_LABELS.items():
            cb = QCheckBox(label)
            cb.setChecked(key in chosen)
            self.items[key] = cb
            f.addRow("Hiện" if key == "fps" else "", cb)
        tabs.addTab(w, "Lớp phủ")

        # Nguồn cảm biến
        w = QWidget()
        f = QFormLayout(w)
        self.pm_path = QLineEdit(st.get("presentmon_path"))
        self.pm_path.setPlaceholderText("Để trống: tự tìm trong thư mục tools")
        browse = MotionButton("Chọn...")
        browse.clicked.connect(self._browse_pm)
        row = QHBoxLayout()
        row.addWidget(self.pm_path, 1)
        row.addWidget(browse)
        self.pm_args = QLineEdit(" ".join(st.get("presentmon_args")))
        self.fps_proc = QLineEdit(st.get("fps_process"))
        self.fps_proc.setPlaceholderText("Để trống: tự chọn game đang chạy. VD: cs2.exe")
        self.lhm_url = QLineEdit(st.get("lhm_url"))
        self.lhm_wmi = QCheckBox("Đọc LibreHardwareMonitor qua WMI nếu web server tắt")
        self.lhm_wmi.setChecked(bool(st.get("lhm_wmi")))
        f.addRow("PresentMon.exe", row)
        f.addRow("Tham số PresentMon", self.pm_args)
        f.addRow("Tiến trình game", self.fps_proc)
        f.addRow("LibreHardwareMonitor", self.lhm_url)
        f.addRow("", self.lhm_wmi)
        tabs.addTab(w, "Nguồn cảm biến")

        # Dọn rác + cấu hình máy
        w = QWidget()
        f = QFormLayout(w)
        self.cache_perm = QCheckBox("Mặc định xóa hẳn bộ nhớ đệm (không qua Thùng rác)")
        self.cache_perm.setChecked(bool(st.get("cache_delete_permanently")))
        self.cpu_name = QLineEdit(st.get("cpu_name_override"))
        self.cpu_name.setPlaceholderText("Để trống: tự nhận. VD: Intel Core i5-13400F")
        self.gpu_name = QLineEdit(st.get("gpu_name_override"))
        self.gpu_name.setPlaceholderText("Để trống: tự nhận. VD: RTX 3060")
        f.addRow("", self.cache_perm)
        f.addRow("Tên CPU", self.cpu_name)
        f.addRow("Tên GPU", self.gpu_name)
        tabs.addTab(w, "Dọn rác, cấu hình máy")

        row = QHBoxLayout()
        row.addStretch()
        cancel = MotionButton("Hủy")
        cancel.clicked.connect(self.reject)
        ok = MotionButton("Lưu")
        ok.setProperty("primary", True)
        ok.clicked.connect(self._save)
        row.addWidget(cancel)
        row.addWidget(ok)
        lay.addLayout(row)

    def _browse_pm(self) -> None:
        path, _ = QFileDialog.getOpenFileName(self, "Chọn PresentMon.exe", "", "PresentMon (*.exe)")
        if path:
            self.pm_path.setText(path)

    def _save(self) -> None:
        values = {
            "theme": self.theme.currentData(),
            "interval_ms": self.interval.value(),
            "overlay_mode": self.mode.currentData(),
            "overlay_rtss_colors": self.rtss_colors.isChecked(),
            "overlay_corner": self.corner.currentData(),
            "overlay_opacity": round(self.opacity.value(), 2),
            "overlay_hotkey": self.hotkey.isChecked(),
            "overlay_items": [k for k, cb in self.items.items() if cb.isChecked()],
            "presentmon_path": self.pm_path.text().strip(),
            "presentmon_args": self.pm_args.text().split(),
            "fps_process": self.fps_proc.text().strip(),
            "lhm_url": self.lhm_url.text().strip(),
            "lhm_wmi": self.lhm_wmi.isChecked(),
            "cache_delete_permanently": self.cache_perm.isChecked(),
            "cpu_name_override": self.cpu_name.text().strip(),
            "gpu_name_override": self.gpu_name.text().strip(),
        }
        values.update({k: s.value() for k, s in self.th.items()})
        self.ctx.settings.update(values)
        self.accept()
