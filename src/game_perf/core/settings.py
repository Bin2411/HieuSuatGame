"""Cài đặt của app, lưu file JSON trong thư mục dữ liệu."""

from __future__ import annotations

import json
import threading
from pathlib import Path
from typing import Any

from game_perf.core.paths import data_dir

DEFAULTS: dict[str, Any] = {
    "theme": "dark",
    "interval_ms": 1000,
    # Ngưỡng nhiệt độ (°C). i5-13400F tối đa 100°C, RTX 3060 tự giảm xung khoảng 83°C.
    "cpu_warn": 85, "cpu_crit": 95,
    "gpu_warn": 80, "gpu_crit": 87,
    "cpu_idle_warn": 60, "gpu_idle_warn": 55,
    # Lớp phủ trong game
    "overlay_mode": "auto",        # auto: dùng RivaTuner nếu đang chạy, không thì cửa sổ nổi
    "overlay_rtss_colors": True,
    "overlay_corner": "top-left",
    "overlay_opacity": 0.85,
    "overlay_hotkey": True,
    "overlay_items": ["fps", "frametime", "cpu", "cpu_temp", "gpu", "gpu_temp", "vram", "ram"],
    # Nguồn cảm biến
    "lhm_url": "http://localhost:8085/data.json",
    "lhm_wmi": True,
    "lhm_path": "",                # tự nhớ khi thấy LibreHardwareMonitor đang chạy
    "presentmon_path": "",
    "presentmon_args": ["--output_stdout", "--stop_existing_session", "--v1_metrics"],
    "fps_process": "",
    # Dọn rác
    "cache_delete_permanently": False,
    "stale_days": 180,
    # VPN: đường dẫn các file cấu hình WireGuard đã thêm (không lưu khóa)
    "wg_confs": [],
    # Cấu hình máy (để trống = tự nhận)
    "cpu_name_override": "",
    "gpu_name_override": "",
}


class Settings:
    def __init__(self, path: Path | None = None):
        self.path = Path(path) if path else data_dir() / "settings.json"
        self._lock = threading.Lock()
        self._data: dict[str, Any] = {}
        self.load()

    def load(self) -> None:
        try:
            raw = json.loads(self.path.read_text(encoding="utf-8"))
            self._data = raw if isinstance(raw, dict) else {}
        except (OSError, ValueError):
            self._data = {}

    def get(self, key: str, default: Any = None) -> Any:
        if key in self._data:
            return self._data[key]
        if key in DEFAULTS:
            v = DEFAULTS[key]
            return list(v) if isinstance(v, list) else v
        return default

    def set(self, key: str, value: Any) -> None:
        with self._lock:
            self._data[key] = value
            self.save()

    def update(self, values: dict[str, Any]) -> None:
        with self._lock:
            self._data.update(values)
            self.save()

    def save(self) -> None:
        tmp = self.path.with_suffix(".tmp")
        tmp.write_text(json.dumps(self._data, ensure_ascii=False, indent=2), encoding="utf-8")
        tmp.replace(self.path)
