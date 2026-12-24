"""PHẦN TEST - dùng cho tính năng: nút Tải/Mở công cụ ngoài ở tab Theo dõi.
Sẽ xóa sau khi người dùng xác nhận tính năng đó đã hoàn chỉnh."""

import time

import pytest

from game_perf.core.monitor import external


def test_find_lhm(tmp_path):
    assert external.find_lhm("", [tmp_path]) is None
    exe = tmp_path / "LibreHardwareMonitor" / external.LHM_EXE
    exe.parent.mkdir()
    exe.touch()
    assert external.find_lhm("", [tmp_path]) == exe
    assert external.find_lhm(str(exe), []) == exe
    assert external.find_lhm(str(tmp_path / "da-xoa.exe"), []) is None


@pytest.mark.parametrize("have,running,visible,word", [
    (False, False, True, "Tải"), (True, False, True, "Mở"), (True, True, False, "Mở")])
def test_tool_buttons(tmp_path, monkeypatch, have, running, visible, word):
    pytest.importorskip("PySide6")
    from PySide6.QtWidgets import QApplication
    from game_perf.core.monitor.sources import LhmSource
    from game_perf.core.settings import Settings
    from game_perf.ui.context import build_context
    from game_perf.ui.pages import monitor_page as mp
    app = QApplication.instance() or QApplication([])
    exe = tmp_path / "x.exe"
    found = exe if have else None
    monkeypatch.setattr(mp, "find_rtss", lambda: found)
    monkeypatch.setattr(mp, "find_lhm", lambda _p: found)
    monkeypatch.setattr(mp, "find_presentmon", lambda _p: found)
    monkeypatch.setattr(mp.RtssOverlay, "rtss_running", staticmethod(lambda: running))
    ctx = build_context(True, Settings(tmp_path / "s.json"))
    src = LhmSource()
    if running:
        src.latest, src.latest_time = {"cpu_temp": 50.0}, time.time()
    ctx.monitor.sources.append(src)
    page = mp.MonitorPage(ctx)
    app.processEvents()
    for b in (page.btn_rtss, page.btn_lhm):
        assert b.isHidden() is (not visible)
        assert b.text().startswith(word)
    assert page.btn_get_pm.isHidden() is have and page.btn_tools.isHidden() is have
    page.shutdown()
