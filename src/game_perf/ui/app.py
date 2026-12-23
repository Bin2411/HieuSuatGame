"""Khởi động app."""

from __future__ import annotations

from PySide6.QtWidgets import QApplication

from game_perf import APP_NAME
from game_perf.ui import theme
from game_perf.ui.context import build_context


def run(argv=None) -> int:
    from game_perf.ui.main_window import MainWindow
    app = QApplication.instance() or QApplication(argv or [])
    app.setApplicationName(APP_NAME)
    demo = "--demo" in (argv or [])
    ctx = build_context(demo)
    theme.apply_theme(app, ctx.settings.get("theme"))
    win = MainWindow(ctx)
    win.show()
    ctx.monitor.start()
    code = app.exec()
    ctx.monitor.stop()
    return code
