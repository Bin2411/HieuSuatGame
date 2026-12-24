"""PHẦN TEST - dùng cho tính năng: lớp phủ tự chọn giữa cửa sổ nổi và RivaTuner.
Sẽ xóa sau khi người dùng xác nhận tính năng đó đã hoàn chỉnh."""

import os

os.environ.setdefault("QT_QPA_PLATFORM", "offscreen")

import pytest

from game_perf.core.monitor.models import Snapshot
from game_perf.ui.overlay import OverlayWindow, RtssOverlay
from game_perf.ui.pages import monitor_page as mp
from test_ui import app, window  # noqa: F401


@pytest.mark.parametrize("mode,full,running,rtss", [
    ("auto", False, True, False), ("auto", True, True, True), ("auto", True, False, False),
    ("rtss", False, False, True), ("window", True, True, False)])
def test_choice(window, monkeypatch, mode, full, running, rtss):  # noqa: F811
    page = window.monitor_page
    monkeypatch.setattr(mp, "exclusive_fullscreen", lambda: full)
    monkeypatch.setattr(RtssOverlay, "rtss_running", staticmethod(lambda: running))
    window.ctx.settings.set("overlay_mode", mode)
    assert page._use_rtss() is rtss


def test_switches_while_visible(window, monkeypatch):  # noqa: F811
    page = window.monitor_page
    full = [False]
    monkeypatch.setattr(mp, "exclusive_fullscreen", lambda: full[0])
    monkeypatch.setattr(RtssOverlay, "rtss_running", staticmethod(lambda: True))
    monkeypatch.setattr(RtssOverlay, "update_snapshot", lambda self, s: True)
    window.ctx.settings.set("overlay_mode", "auto")
    page.toggle_overlay()
    assert isinstance(page.overlay, OverlayWindow)
    full[0] = True
    page.on_snapshot(Snapshot())
    assert isinstance(page.overlay, RtssOverlay) and page.overlay.isVisible()
    full[0] = False
    page.on_snapshot(Snapshot())
    assert isinstance(page.overlay, OverlayWindow) and page.overlay.isVisible()
    page.toggle_overlay()
    assert not page.overlay.isVisible()
