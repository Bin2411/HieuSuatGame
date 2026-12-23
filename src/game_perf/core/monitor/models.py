"""Một lần đo (snapshot) các chỉ số của máy."""

from __future__ import annotations

import time
from dataclasses import asdict, dataclass, field
from typing import Optional


@dataclass
class Snapshot:
    t: float = field(default_factory=time.time)
    # CPU
    cpu_load: Optional[float] = None       # %
    cpu_clock: Optional[float] = None      # MHz
    cpu_temp: Optional[float] = None       # °C
    cpu_power: Optional[float] = None      # W
    # RAM
    ram_used: Optional[float] = None       # bytes
    ram_total: Optional[float] = None
    # GPU
    gpu_name: Optional[str] = None
    gpu_load: Optional[float] = None       # %
    gpu_clock: Optional[float] = None      # MHz
    gpu_mem_clock: Optional[float] = None  # MHz
    gpu_temp: Optional[float] = None       # °C
    gpu_hotspot: Optional[float] = None    # °C (chỉ có khi dùng LibreHardwareMonitor)
    gpu_power: Optional[float] = None      # W
    gpu_fan: Optional[float] = None        # %
    vram_used: Optional[float] = None      # bytes
    vram_total: Optional[float] = None
    # Khung hình
    fps: Optional[float] = None
    frametime: Optional[float] = None      # ms
    fps_low1: Optional[float] = None       # 1% low
    fps_process: Optional[str] = None

    @property
    def ram_pct(self) -> Optional[float]:
        if self.ram_used is None or not self.ram_total:
            return None
        return self.ram_used * 100 / self.ram_total

    @property
    def vram_pct(self) -> Optional[float]:
        if self.vram_used is None or not self.vram_total:
            return None
        return self.vram_used * 100 / self.vram_total

    def as_dict(self) -> dict:
        return asdict(self)


# Các chỉ số dạng số để vẽ biểu đồ / thống kê: khóa -> (tên hiển thị, đơn vị, số lẻ)
METRICS: dict[str, tuple[str, str, int]] = {
    "fps": ("FPS", "", 0),
    "fps_low1": ("FPS 1% thấp", "", 0),
    "frametime": ("Thời gian khung hình", "ms", 1),
    "cpu_load": ("Tải CPU", "%", 0),
    "cpu_clock": ("Xung CPU", "MHz", 0),
    "cpu_temp": ("Nhiệt độ CPU", "°C", 0),
    "cpu_power": ("Công suất CPU", "W", 0),
    "gpu_load": ("Tải GPU", "%", 0),
    "gpu_clock": ("Xung GPU", "MHz", 0),
    "gpu_mem_clock": ("Xung VRAM", "MHz", 0),
    "gpu_temp": ("Nhiệt độ GPU", "°C", 0),
    "gpu_hotspot": ("Điểm nóng GPU", "°C", 0),
    "gpu_power": ("Công suất GPU", "W", 0),
    "gpu_fan": ("Quạt GPU", "%", 0),
    "vram_gb": ("VRAM đã dùng", "GB", 1),
    "ram_gb": ("RAM đã dùng", "GB", 1),
}


def metric_value(s: Snapshot, key: str) -> Optional[float]:
    if key == "vram_gb":
        return s.vram_used / 1024 ** 3 if s.vram_used is not None else None
    if key == "ram_gb":
        return s.ram_used / 1024 ** 3 if s.ram_used is not None else None
    return getattr(s, key, None)
