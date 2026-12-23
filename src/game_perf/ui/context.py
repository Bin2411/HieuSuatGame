"""Những thứ dùng chung giữa các trang: cài đặt, bộ theo dõi, danh sách game, cấu hình máy."""

from __future__ import annotations

from dataclasses import dataclass, field
from typing import Optional

from PySide6.QtCore import QObject, Signal

from game_perf.core.games import perfdb
from game_perf.core.games.hardware import PCSpec, detect
from game_perf.core.games.store import GameStore
from game_perf.core.monitor.models import Snapshot
from game_perf.core.monitor.service import Monitor, default_sources
from game_perf.core.paths import data_dir
from game_perf.core.settings import Settings


class Bridge(QObject):
    """Chuyển số đo từ luồng nền sang luồng giao diện."""
    snapshot = Signal(object)
    spec_changed = Signal()
    open_tuning_for = Signal(str)  # id game
    status_message = Signal(str)


@dataclass
class AppContext:
    settings: Settings
    monitor: Monitor
    games: GameStore
    demo: bool = False
    bridge: Bridge = field(default_factory=Bridge)
    _spec: Optional[PCSpec] = None

    @property
    def spec(self) -> PCSpec:
        if self._spec is None:
            self.refresh_spec()
        return self._spec  # type: ignore[return-value]

    def refresh_spec(self) -> PCSpec:
        if self.demo:
            self._spec = PCSpec("Intel Core i5-13400F", "NVIDIA GeForce RTX 3060", 32, 12, 10, 16,
                                "Windows 11 (mẫu)").resolve()
        else:
            self._spec = detect(self.settings.get("cpu_name_override"), self.settings.get("gpu_name_override"))
        self.bridge.spec_changed.emit()
        return self._spec

    def latest(self) -> Optional[Snapshot]:
        return self.monitor.history[-1] if self.monitor.history else None


def build_context(demo: bool = False, settings: Settings | None = None) -> AppContext:
    settings = settings or Settings()
    perfdb.load_overrides(data_dir() / "perf_scores.json")
    monitor = Monitor(default_sources(settings, demo), settings.get("interval_ms") / 1000,
                      fps_process=settings.get("fps_process"))
    if demo:
        from game_perf.core.games.store import demo_games
        store = GameStore(data_dir() / "games-demo.json")
        if not store.games:
            for g in demo_games():
                store.add(g)
    else:
        store = GameStore()
    ctx = AppContext(settings, monitor, store, demo)
    monitor.listeners.append(ctx.bridge.snapshot.emit)
    return ctx
