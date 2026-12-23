"""Nguồn dữ liệu giả lập để xem thử giao diện (chạy với --demo). Không phải số đo thật."""

from __future__ import annotations

import math
import random
import time

from game_perf.core.monitor.models import Snapshot
from game_perf.core.monitor.sources import Source


class DemoSource(Source):
    name = "Dữ liệu mẫu (giả lập)"

    def __init__(self, seed: int = 7):
        self.rng = random.Random(seed)
        self.t0 = time.time()

    def start(self) -> None:
        self.available = True
        self.status = "Đang giả lập, không phải số đo thật"

    def read(self, snap: Snapshot) -> None:
        r = self.rng
        x = snap.t - self.t0
        wave = math.sin(x / 9)
        snap.gpu_name = "NVIDIA GeForce RTX 3060"
        snap.cpu_load = max(5, min(100, 46 + 12 * wave + r.uniform(-6, 6)))
        snap.cpu_clock = 4400 + r.uniform(-150, 100)
        snap.cpu_temp = 66 + 6 * wave + r.uniform(-2, 2)
        snap.cpu_power = 62 + 10 * wave + r.uniform(-4, 4)
        snap.ram_total = 32 * 1024 ** 3
        snap.ram_used = (13.5 + wave) * 1024 ** 3
        snap.gpu_load = max(10, min(99, 93 + 4 * wave + r.uniform(-4, 3)))
        snap.gpu_clock = 1860 + r.uniform(-45, 30)
        snap.gpu_mem_clock = 7501
        snap.gpu_temp = 70 + 5 * wave + r.uniform(-1, 1)
        snap.gpu_hotspot = snap.gpu_temp + 11
        snap.gpu_power = 158 + 8 * wave + r.uniform(-5, 5)
        snap.gpu_fan = 58 + 8 * wave
        snap.vram_total = 12 * 1024 ** 3
        snap.vram_used = (8.4 + 0.4 * wave) * 1024 ** 3
        fps = 96 - 14 * wave + r.uniform(-6, 6)
        snap.fps = fps
        snap.frametime = 1000 / fps
        snap.fps_low1 = fps * 0.72
        snap.fps_process = "game-mau.exe"
