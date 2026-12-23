import pytest

pytest.importorskip("PySide6")

from PySide6.QtWidgets import QApplication  # noqa: E402

from game_perf.core.settings import Settings  # noqa: E402
from game_perf.ui import theme  # noqa: E402
from game_perf.ui.context import build_context  # noqa: E402


@pytest.fixture(scope="module")
def app():
    return QApplication.instance() or QApplication([])


@pytest.fixture
def window(app, tmp_path):
    from game_perf.ui.main_window import MainWindow
    ctx = build_context(True, Settings(tmp_path / "s.json"))
    theme.apply_theme(app, "dark")
    w = MainWindow(ctx)
    w.show()
    for src in ctx.monitor.sources:
        src.start()
    snap = ctx.monitor.sample()
    ctx.monitor.history.append(snap)
    ctx.monitor.stats.add(snap)
    ctx.bridge.snapshot.emit(snap)
    yield w
    w.close()
    ctx.monitor.stop()


def test_all_tabs_open(window, app):
    for i in range(window.tabs.count()):
        window.tabs.setCurrentIndex(i)
        app.processEvents()
    assert window.tabs.count() == 7
    assert window.monitor_page.cards["fps"].value.text() != "-"


def test_theme_toggle(window):
    window.toggle_theme()
    assert theme.current().name == "light"
    window.toggle_theme()
    assert theme.current().name == "dark"


def test_overlay_toggle(window):
    page = window.monitor_page
    page.toggle_overlay()
    assert page.overlay.isVisible() and page.overlay.lines[0][0] == "FPS"
    page.toggle_overlay()
    assert not page.overlay.isVisible()


def test_games_page_rows_and_tuning_link(window, app):
    gp = window.games_page
    assert gp.table.rowCount() == 4
    gp.table.selectRow(3)
    assert gp.detail_kv.value_text("Chơi tốt ở").startswith("4K")
    gp.open_tuning()
    app.processEvents()
    assert window.tabs.currentWidget() is window.tuning_page
    assert window.tuning_page.combo.currentData() == window.ctx.games.games[3].id


def test_thermal_page_refresh(window):
    window.thermal_page.refresh()
    assert window.thermal_page.cpu.kv.value_text("Hiện tại") != "-"


def test_tables_have_grid_and_fixed_rows(window):
    t = window.monitor_page.table
    assert t.showGrid() and t.verticalHeader().defaultSectionSize() == 34


def test_overlay_mode_rtss(window):
    from game_perf.ui.overlay import RtssOverlay
    page = window.monitor_page
    window.ctx.settings.set("overlay_mode", "rtss")
    page.toggle_overlay()
    assert isinstance(page.overlay, RtssOverlay) and page.overlay.isVisible()
    assert page.overlay.last_ok is False          # không có RivaTuner trên máy kiểm thử
    page._refresh_sources()
    page.toggle_overlay()
    assert not page.overlay.isVisible()
    window.ctx.settings.set("overlay_mode", "window")
    page.toggle_overlay()
    assert not isinstance(page.overlay, RtssOverlay)
    page.toggle_overlay()
