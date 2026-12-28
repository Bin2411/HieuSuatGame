"""Cửa sổ chính: thanh trên cùng và các tab."""

from __future__ import annotations

from PySide6.QtCore import QUrl
from PySide6.QtGui import QAction, QActionGroup, QDesktopServices
from PySide6.QtWidgets import (
    QApplication, QHBoxLayout, QLabel, QMainWindow, QMessageBox, QVBoxLayout, QWidget,
)

from game_perf import APP_NAME, __version__
from game_perf.core.paths import data_dir, is_admin, tools_dir
from game_perf.ui import theme
from game_perf.ui.context import AppContext
from game_perf.ui.effects import AnimatedTabWidget, LoadingOverlay, MotionButton, glyph
from game_perf.ui.pages.apps_page import AppsPage
from game_perf.ui.pages.cleaner_page import CleanerPage
from game_perf.ui.pages.disk_page import DiskPage
from game_perf.ui.pages.games_page import GamesPage
from game_perf.ui.pages.monitor_page import MonitorPage
from game_perf.ui.pages.network_page import NetworkPage
from game_perf.ui.pages.security_page import SecurityPage
from game_perf.ui.pages.thermal_page import ThermalPage
from game_perf.ui.pages.tuning_page import TuningPage
from game_perf.ui.settings_dialog import SettingsDialog
from game_perf.ui.update_dialog import UpdateDialog


class MainWindow(QMainWindow):
    def __init__(self, ctx: AppContext):
        super().__init__()
        self.ctx = ctx
        title = f"{APP_NAME} v{__version__}"
        if ctx.demo:
            title += "  [DỮ LIỆU MẪU]"
        self.setWindowTitle(title)
        self.resize(1280, 820)

        root = QWidget()
        root.setObjectName("root")
        outer = QVBoxLayout(root)
        outer.setContentsMargins(0, 0, 0, 0)
        outer.setSpacing(0)
        outer.addWidget(self._build_top_bar())
        body = QWidget()
        body_lay = QVBoxLayout(body)
        body_lay.setContentsMargins(16, 10, 16, 8)
        self.tabs = AnimatedTabWidget()
        self.tabs.setObjectName("mainTabs")
        self.tabs.setDocumentMode(True)
        self.tabs.setUsesScrollButtons(True)
        body_lay.addWidget(self.tabs)
        outer.addWidget(body, 1)
        self.setCentralWidget(root)
        self.overlay = LoadingOverlay(root)

        self.monitor_page = MonitorPage(ctx)
        self.thermal_page = ThermalPage(ctx)
        self.network_page = NetworkPage(ctx)
        self.apps_page = AppsPage(ctx)
        self.cleaner_page = CleanerPage(ctx)
        self.disk_page = DiskPage(ctx)
        self.games_page = GamesPage(ctx)
        self.tuning_page = TuningPage(ctx)
        self.security_page = SecurityPage(ctx)
        self.tab_icons = []
        for page, label, code in ((self.monitor_page, "Theo dõi", 0xE9D9), (self.thermal_page, "Nhiệt độ", 0xE9CA),
                                  (self.network_page, "Mạng", 0xE701), (self.cleaner_page, "Dọn rác", 0xEA99),
                                  (self.disk_page, "Quét ổ đĩa", 0xEDA2), (self.apps_page, "App đã cài", 0xE71D),
                                  (self.games_page, "Cấu hình game", 0xE7FC), (self.tuning_page, "Tinh chỉnh", 0xE9E9),
                                  (self.security_page, "Quét virus", 0xEA18)):
            self.tabs.addTab(page, label)
            self.tab_icons.append(code)
        self.tabs.currentChanged.connect(self._on_tab)
        ctx.bridge.open_tuning_for.connect(self._open_tuning)
        ctx.bridge.status_message.connect(lambda m: self.statusBar().showMessage(m, 10000))
        self._build_menu()
        admin = "Có" if is_admin() else "Không (đo FPS và một số mục dọn rác cần quyền này)"
        self.statusBar().showMessage(f"Quyền quản trị: {admin}")
        self._sync_theme_ui()

    def _build_top_bar(self) -> QWidget:
        bar = QWidget()
        bar.setObjectName("topBar")
        lay = QHBoxLayout(bar)
        lay.setContentsMargins(24, 14, 24, 14)
        title = QLabel(APP_NAME)
        title.setObjectName("appTitle")
        lay.addWidget(title)
        ver = QLabel(f"v{__version__}")
        ver.setProperty("hint", True)
        lay.addWidget(ver)
        lay.addStretch()
        self.btn_update = MotionButton("⟳  Kiểm tra cập nhật")
        self.btn_update.clicked.connect(self.check_updates)
        lay.addWidget(self.btn_update)
        self.btn_theme = MotionButton()
        self.btn_theme.setObjectName("iconButton")
        self.btn_theme.clicked.connect(self.toggle_theme)
        lay.addWidget(self.btn_theme)
        return bar

    def _build_menu(self) -> None:
        m = self.menuBar().addMenu("Tệp")
        act = QAction("Mở thư mục dữ liệu", self)
        act.triggered.connect(lambda: QDesktopServices.openUrl(QUrl.fromLocalFile(str(data_dir()))))
        m.addAction(act)
        act = QAction("Mở thư mục công cụ (đặt PresentMon.exe)", self)
        act.triggered.connect(lambda: QDesktopServices.openUrl(QUrl.fromLocalFile(str(tools_dir()))))
        m.addAction(act)
        m.addSeparator()
        act = QAction("Thoát", self)
        act.triggered.connect(self.close)
        m.addAction(act)

        m = self.menuBar().addMenu("Giao diện")
        group = QActionGroup(self)
        self.theme_actions: dict[str, QAction] = {}
        for key, label in (("light", "Theme sáng"), ("dark", "Theme tối")):
            act = QAction(label, self, checkable=True)
            act.triggered.connect(lambda _c=False, k=key: self.set_theme(k))
            group.addAction(act)
            m.addAction(act)
            self.theme_actions[key] = act

        m = self.menuBar().addMenu("Công cụ")
        act = QAction("Cài đặt...", self)
        act.triggered.connect(self.open_settings)
        m.addAction(act)

        m = self.menuBar().addMenu("Trợ giúp")
        act = QAction("Kiểm tra cập nhật...", self)
        act.triggered.connect(self.check_updates)
        m.addAction(act)
        act = QAction("Giới thiệu", self)
        act.triggered.connect(lambda: QMessageBox.about(
            self, APP_NAME,
            f"<b>{APP_NAME}</b> v{__version__}<br>Theo dõi hiệu suất chơi game, nhiệt độ, dọn rác, check cấu hình game.<br>"
            "Dùng thư viện mã nguồn mở: PySide6, psutil, nvidia-ml-py, Send2Trash. "
            "Công cụ ngoài tùy chọn: RivaTuner Statistics Server, PresentMon (Intel), LibreHardwareMonitor."))
        m.addAction(act)

    # ----- theme -----
    def set_theme(self, name: str) -> None:
        self.ctx.settings.set("theme", name)
        app = QApplication.instance()
        if app is not None:
            theme.apply_theme(app, name)
        self._sync_theme_ui()

    def toggle_theme(self) -> None:
        self.set_theme("light" if self.ctx.settings.get("theme") == "dark" else "dark")

    def _sync_theme_ui(self) -> None:
        name = self.ctx.settings.get("theme")
        self.btn_theme.setText("☀  Sáng" if name == "dark" else "🌙  Tối")
        for i, code in enumerate(self.tab_icons):
            self.tabs.setTabIcon(i, glyph(code))
        self.btn_theme.setToolTip("Đổi sang theme sáng" if name == "dark" else "Đổi sang theme tối")
        if name in self.theme_actions:
            self.theme_actions[name].setChecked(True)

    def _on_tab(self, index: int) -> None:
        w = self.tabs.widget(index)
        if hasattr(w, "on_show"):
            w.on_show()

    def _open_tuning(self, game_id: str) -> None:
        self.tabs.setCurrentWidget(self.tuning_page)
        self.tuning_page.select_game(game_id)

    def open_settings(self) -> None:
        if SettingsDialog(self.ctx, self).exec():
            self.set_theme(self.ctx.settings.get("theme"))
            self.monitor_page.apply_settings()
            self.ctx.refresh_spec()

    def check_updates(self) -> None:
        UpdateDialog(self).exec()

    def closeEvent(self, event) -> None:
        self.monitor_page.shutdown()
        super().closeEvent(event)
