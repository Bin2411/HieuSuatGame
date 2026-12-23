"""Gộp các nguồn cảm biến, đo theo chu kỳ ở luồng nền, giữ lịch sử để vẽ biểu đồ."""

from __future__ import annotations

import csv
import threading
import time
from collections import deque
from dataclasses import fields
from pathlib import Path
from typing import Callable, Optional

from game_perf.core.monitor.models import METRICS, Snapshot, metric_value
from game_perf.core.monitor.presentmon import FrameStats, PresentMonRunner, find_presentmon
from game_perf.core.monitor.sources import LhmSource, NvmlSource, PsutilSource, RtssSource, Source


class MetricStats:
    """Thấp nhất / cao nhất / trung bình từ lúc bắt đầu phiên."""

    def __init__(self):
        self.reset()

    def reset(self) -> None:
        self.min: dict[str, float] = {}
        self.max: dict[str, float] = {}
        self.sum: dict[str, float] = {}
        self.count: dict[str, int] = {}

    def add(self, snap: Snapshot) -> None:
        for key in METRICS:
            v = metric_value(snap, key)
            if v is None:
                continue
            self.min[key] = min(v, self.min.get(key, v))
            self.max[key] = max(v, self.max.get(key, v))
            self.sum[key] = self.sum.get(key, 0.0) + v
            self.count[key] = self.count.get(key, 0) + 1

    def avg(self, key: str) -> Optional[float]:
        n = self.count.get(key)
        return self.sum[key] / n if n else None


class Monitor:
    def __init__(self, sources: list[Source], interval_s: float = 1.0, history_s: int = 600,
                 frame_stats: FrameStats | None = None, fps_process: str = ""):
        self.sources = sources
        self.interval_s = max(0.25, interval_s)
        self.history: deque[Snapshot] = deque(maxlen=max(10, int(history_s / self.interval_s)))
        self.stats = MetricStats()
        self.frame_stats = frame_stats or FrameStats()
        self.fps_process = fps_process
        self.listeners: list[Callable[[Snapshot], None]] = []
        self.presentmon: PresentMonRunner | None = None
        self._stop = threading.Event()
        self._thread: threading.Thread | None = None
        self._log_writer = None
        self._log_file = None
        self.log_path: Path | None = None

    # ----- vòng đo -----
    def start(self) -> None:
        for s in self.sources:
            try:
                s.start()
            except Exception as exc:
                s.available = False
                s.status = f"Lỗi: {exc}"
        self._stop.clear()
        self._thread = threading.Thread(target=self._loop, name="monitor", daemon=True)
        self._thread.start()

    def stop(self) -> None:
        self._stop.set()
        self.stop_fps()
        self.stop_log()
        for s in self.sources:
            try:
                s.stop()
            except Exception:
                pass

    def sample(self) -> Snapshot:
        snap = Snapshot()
        for s in self.sources:
            if s.available:
                try:
                    s.read(snap)
                except Exception as exc:
                    s.status = f"Lỗi khi đọc: {exc.__class__.__name__}"
        # PresentMon (nếu đang chạy) cho số chi tiết hơn, kể cả 1% thấp: ưu tiên hơn số của RivaTuner.
        proc = self.frame_stats.pick_process(self.fps_process)
        if proc:
            fps, ft, low = self.frame_stats.stats(proc)
            if fps is not None:
                snap.fps, snap.frametime, snap.fps_low1, snap.fps_process = fps, ft, low, proc
        return snap

    def _loop(self) -> None:
        next_t = time.monotonic()
        while not self._stop.is_set():
            snap = self.sample()
            self.history.append(snap)
            self.stats.add(snap)
            self._write_log(snap)
            for fn in list(self.listeners):
                try:
                    fn(snap)
                except Exception:
                    pass
            next_t += self.interval_s
            self._stop.wait(max(0.05, next_t - time.monotonic()))

    def series(self, key: str, seconds: float | None = None) -> list[tuple[float, Optional[float]]]:
        items = list(self.history)
        if seconds and items:
            limit = items[-1].t - seconds
            items = [s for s in items if s.t >= limit]
        return [(s.t, metric_value(s, key)) for s in items]

    # ----- FPS -----
    def start_fps(self, exe_path: str, args: list[str]) -> None:
        exe = find_presentmon(exe_path)
        if exe is None:
            raise FileNotFoundError("Chưa có PresentMon.exe")
        self.stop_fps()
        self.presentmon = PresentMonRunner(exe, args, self.frame_stats)
        self.presentmon.start()

    def stop_fps(self) -> None:
        if self.presentmon:
            self.presentmon.stop()
            self.presentmon = None

    # ----- ghi log CSV -----
    def start_log(self, folder: Path) -> Path:
        self.stop_log()
        path = Path(folder) / time.strftime("phien-%Y%m%d-%H%M%S.csv")
        self._log_file = open(path, "w", newline="", encoding="utf-8")
        self._log_writer = csv.writer(self._log_file)
        self._log_writer.writerow([f.name for f in fields(Snapshot)])
        self.log_path = path
        return path

    def _write_log(self, snap: Snapshot) -> None:
        if self._log_writer is not None:
            d = snap.as_dict()
            d["t"] = time.strftime("%Y-%m-%d %H:%M:%S", time.localtime(snap.t))
            self._log_writer.writerow(["" if v is None else (round(v, 2) if isinstance(v, float) else v)
                                       for v in d.values()])
            self._log_file.flush()

    def stop_log(self) -> None:
        if self._log_file:
            self._log_file.close()
        self._log_file = None
        self._log_writer = None


def default_sources(settings, demo: bool = False) -> list[Source]:
    if demo:
        from game_perf.core.monitor.demo import DemoSource
        return [DemoSource()]
    return [
        NvmlSource(),
        LhmSource(settings.get("lhm_url"), settings.get("lhm_wmi")),
        PsutilSource(),
        RtssSource(settings.get("fps_process")),
    ]
