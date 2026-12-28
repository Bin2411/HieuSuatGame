"""PHẦN TEST: dùng cho giao diện mới gam ấm và chuyển động (v0.3.0).
Sẽ xóa sau khi người dùng xác nhận giao diện đã hoàn chỉnh."""
import time

import pytest

pytest.importorskip("PySide6")

from PySide6.QtWidgets import QApplication, QLabel  # noqa: E402

from game_perf.ui import theme  # noqa: E402
from game_perf.ui.effects import AnimatedTabWidget, Glide, LoadingOverlay, MotionButton  # noqa: E402


@pytest.fixture(scope="module")
def app():
    return QApplication.instance() or QApplication([])


def _wait(app, seconds):
    end = time.time() + seconds
    while time.time() < end:
        app.processEvents()
        time.sleep(0.002)


def _light(h):
    c = [int(h[i:i + 2], 16) / 255 for i in (1, 3, 5)]
    r, g, b = (x / 12.92 if x <= 0.03928 else ((x + 0.055) / 1.055) ** 2.4 for x in c)
    return 0.2126 * r + 0.7152 * g + 0.0722 * b


def _ratio(a, b):
    a, b = sorted((_light(a), _light(b)), reverse=True)
    return (a + 0.05) / (b + 0.05)


@pytest.mark.parametrize("p", [theme.DARK, theme.LIGHT], ids=["tối", "sáng"])
def test_text_is_readable(p):
    for back in (p.bg, p.surface, p.surface_alt, p.row_alt, p.selection):
        for ink in (p.text, p.text_muted, p.accent, p.good, p.warn, p.bad):
            assert _ratio(ink, back) >= 4.5, (ink, back)
    assert _ratio(p.accent_text, p.accent) >= 4.5 and _ratio(p.line, p.surface) >= 3


def test_tab_mark_slides_then_rests(app):
    theme.apply_theme(app, "dark")
    tabs = AnimatedTabWidget()
    for name in ("Một", "Hai", "Ba"):
        tabs.addTab(QLabel(name), name)
    tabs.resize(500, 300)
    tabs.show()
    _wait(app, 0.1)
    bar = tabs.tabBar()
    start = bar.mark.now[0]
    tabs.setCurrentIndex(2)
    _wait(app, 0.04)
    middle = bar.mark.now[0]
    _wait(app, 0.8)
    assert start < middle < bar.tabRect(2).x() and bar.mark.now[0] == bar.tabRect(2).x()
    assert not bar.mark.timer.isActive()            # xong là nghỉ, không tốn máy
    tabs.close()


def test_glide_turns_back_from_where_it_is(app):
    g = Glide(lambda: None)
    g.to(0.0, jump=True)
    g.to(100.0)
    _wait(app, 0.05)
    here = g.now[0]
    g.to(0.0)
    assert g.now[0] == here and 0 < here < 100


def test_button_symbol_becomes_icon(app):
    b = MotionButton("🔍  Quét")
    assert b.text().strip() == "Quét" and not b.icon().isNull()
    b.setText("Mở  thư mục")
    assert b.text() == "Mở  thư mục"


def test_overlay_does_not_flash_for_quick_work(app):
    host = QLabel()
    host.resize(200, 200)
    over = LoadingOverlay(host)
    host.show()
    over.start("Đang tải")
    before = over.grab().toImage().pixelColor(100, 86).alpha()
    assert over.running
    over.stop()
    assert before in (0, 255) and not over.running
    host.close()
