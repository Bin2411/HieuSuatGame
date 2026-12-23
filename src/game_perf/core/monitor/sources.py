"""Các nguồn cảm biến. Mỗi nguồn điền những chỉ số nó đọc được vào Snapshot.

- PsutilSource: tải CPU, RAM (thư viện psutil, mã nguồn mở).
- NvmlSource: GPU NVIDIA qua NVML (thư viện chính thức nvidia-ml-py của NVIDIA).
- LhmSource: nhiệt độ CPU, xung thật, công suất qua LibreHardwareMonitor (mã nguồn mở).
  Windows không cho đọc nhiệt độ CPU nếu không có driver; LibreHardwareMonitor làm việc đó.
"""

from __future__ import annotations

import json
import re
import sys
import threading
import time
import urllib.request
from typing import Any, Optional

from game_perf.core.monitor.models import Snapshot


class Source:
    name = "Nguồn"
    available = False
    status = "Chưa bật"

    def start(self) -> None:  # noqa: B027
        pass

    def read(self, snap: Snapshot) -> None:
        raise NotImplementedError

    def stop(self) -> None:  # noqa: B027
        pass


# ---------------- psutil ----------------

class PsutilSource(Source):
    name = "CPU, RAM (psutil)"

    def start(self) -> None:
        try:
            import psutil  # noqa: F401
            self._ps = psutil
            psutil.cpu_percent(interval=None)  # lần đầu luôn trả 0, gọi trước
            self.available = True
            self.status = "Đang chạy"
        except ImportError:
            self.status = "Thiếu thư viện psutil"

    def read(self, snap: Snapshot) -> None:
        ps = self._ps
        snap.cpu_load = ps.cpu_percent(interval=None)
        vm = ps.virtual_memory()
        snap.ram_used = float(vm.total - vm.available)
        snap.ram_total = float(vm.total)
        if snap.cpu_clock is None:
            try:
                f = ps.cpu_freq()
                # Trên Windows psutil thường chỉ trả xung cơ bản; LibreHardwareMonitor cho xung thật.
                if f and f.current:
                    snap.cpu_clock = float(f.current)
            except Exception:
                pass
        if snap.cpu_temp is None and hasattr(ps, "sensors_temperatures"):
            try:
                temps = ps.sensors_temperatures()
                for key in ("coretemp", "k10temp", "zenpower", "cpu_thermal"):
                    if temps.get(key):
                        snap.cpu_temp = max(t.current for t in temps[key])
                        break
            except Exception:
                pass


# ---------------- NVIDIA NVML ----------------

class NvmlSource(Source):
    name = "GPU NVIDIA (NVML)"

    def __init__(self, index: int = 0):
        self.index = index
        self.handle = None

    def start(self) -> None:
        try:
            import pynvml
        except ImportError:
            self.status = "Thiếu thư viện nvidia-ml-py"
            return
        try:
            pynvml.nvmlInit()
            if pynvml.nvmlDeviceGetCount() <= self.index:
                self.status = "Không thấy GPU NVIDIA"
                return
            self.nv = pynvml
            self.handle = pynvml.nvmlDeviceGetHandleByIndex(self.index)
            name = pynvml.nvmlDeviceGetName(self.handle)
            self.gpu_name = name.decode() if isinstance(name, bytes) else str(name)
            self.available = True
            self.status = f"Đang chạy: {self.gpu_name}"
        except Exception as exc:
            self.status = f"Không có GPU NVIDIA hoặc driver ({exc.__class__.__name__})"

    def driver_version(self) -> Optional[str]:
        if not self.available:
            return None
        try:
            v = self.nv.nvmlSystemGetDriverVersion()
            return v.decode() if isinstance(v, bytes) else str(v)
        except Exception:
            return None

    def read(self, snap: Snapshot) -> None:
        nv, h = self.nv, self.handle
        snap.gpu_name = self.gpu_name

        def safe(fn, *a):
            try:
                return fn(*a)
            except Exception:
                return None

        util = safe(nv.nvmlDeviceGetUtilizationRates, h)
        if util is not None:
            snap.gpu_load = float(util.gpu)
        t = safe(nv.nvmlDeviceGetTemperature, h, nv.NVML_TEMPERATURE_GPU)
        if t is not None:
            snap.gpu_temp = float(t)
        c = safe(nv.nvmlDeviceGetClockInfo, h, nv.NVML_CLOCK_GRAPHICS)
        if c is not None:
            snap.gpu_clock = float(c)
        m = safe(nv.nvmlDeviceGetClockInfo, h, nv.NVML_CLOCK_MEM)
        if m is not None:
            snap.gpu_mem_clock = float(m)
        mem = safe(nv.nvmlDeviceGetMemoryInfo, h)
        if mem is not None:
            snap.vram_used = float(mem.used)
            snap.vram_total = float(mem.total)
        p = safe(nv.nvmlDeviceGetPowerUsage, h)
        if p is not None:
            snap.gpu_power = p / 1000.0
        f = safe(nv.nvmlDeviceGetFanSpeed, h)
        if f is not None:
            snap.gpu_fan = float(f)

    def stop(self) -> None:
        if self.available:
            try:
                self.nv.nvmlShutdown()
            except Exception:
                pass


# ---------------- LibreHardwareMonitor ----------------

_NUM = re.compile(r"-?\d[\d.,]*")


def parse_number(text: Any) -> Optional[float]:
    """'4,600.0 MHz' -> 4600.0 ; '45,5 °C' -> 45.5 ; 47 -> 47.0"""
    if isinstance(text, (int, float)):
        return float(text)
    if not text:
        return None
    m = _NUM.search(str(text))
    if not m:
        return None
    s = m.group(0)
    if "," in s and "." in s:
        s = s.replace(",", "") if s.rfind(".") > s.rfind(",") else s.replace(".", "").replace(",", ".")
    elif "," in s:
        head, _, tail = s.rpartition(",")
        s = s.replace(",", "") if len(tail) == 3 and head else s.replace(",", ".")
    try:
        return float(s)
    except ValueError:
        return None


def _hw_kind(node: dict) -> str:
    img = str(node.get("ImageURL", "")).lower()
    text = str(node.get("Text", "")).lower()
    hid = str(node.get("HardwareId", node.get("SensorId", ""))).lower()
    if "cpu" in img or "cpu" in hid or any(k in text for k in ("intel core", "ryzen", "intel(r) core")):
        return "cpu"
    if "nvidia" in img or "ati" in img or "gpu" in hid or any(k in text for k in ("geforce", "radeon", "rtx", "gtx")):
        return "gpu"
    return ""


def parse_lhm_tree(data: dict) -> dict[str, float]:
    """Đọc cây JSON của LibreHardwareMonitor (Options > Remote Web Server, /data.json).

    Trả về: cpu_temp, cpu_clock, cpu_power, gpu_hotspot (những gì tìm thấy)."""
    out: dict[str, float] = {}
    core_clocks: list[float] = []
    core_temps: list[float] = []

    def walk(node: dict, hw: str, group: str) -> None:
        kind = _hw_kind(node) or hw
        text = str(node.get("Text", ""))
        children = node.get("Children") or []
        lower = text.lower()
        g = group
        if children and lower in ("temperatures", "clocks", "powers", "load", "fans"):
            g = lower
        if not children:
            val = parse_number(node.get("Value"))
            if val is None:
                return
            if kind == "cpu":
                if g == "temperatures":
                    if lower in ("cpu package", "package", "core (tctl/tdie)", "tctl/tdie", "core max"):
                        if lower in ("cpu package", "package", "core (tctl/tdie)", "tctl/tdie"):
                            out["cpu_temp"] = val
                        else:
                            out.setdefault("cpu_temp_max", val)
                    elif re.search(r"core #\d+$", lower) and "distance" not in lower:
                        core_temps.append(val)
                elif g == "clocks" and re.search(r"core #\d+$", lower):
                    core_clocks.append(val)
                elif g == "powers" and lower in ("cpu package", "package"):
                    out["cpu_power"] = val
            elif kind == "gpu" and g == "temperatures" and "hot spot" in lower:
                out["gpu_hotspot"] = val
            return
        for ch in children:
            walk(ch, kind, g)

    walk(data, "", "")
    if "cpu_temp" not in out:
        if "cpu_temp_max" in out:
            out["cpu_temp"] = out["cpu_temp_max"]
        elif core_temps:
            out["cpu_temp"] = max(core_temps)
    out.pop("cpu_temp_max", None)
    if core_clocks:
        out["cpu_clock"] = sum(core_clocks) / len(core_clocks)
    return out


def parse_lhm_wmi(rows: list[dict]) -> dict[str, float]:
    """Đọc kết quả WMI root/LibreHardwareMonitor (Name, SensorType, Value, Parent)."""
    out: dict[str, float] = {}
    clocks, temps = [], []
    for r in rows:
        name = str(r.get("Name", "")).lower()
        stype = str(r.get("SensorType", "")).lower()
        parent = str(r.get("Parent", "")).lower()
        val = parse_number(r.get("Value"))
        if val is None:
            continue
        is_cpu = "cpu" in parent
        is_gpu = "gpu" in parent
        if is_cpu and stype == "temperature":
            if name in ("cpu package", "core (tctl/tdie)"):
                out["cpu_temp"] = val
            elif re.search(r"core #\d+$", name):
                temps.append(val)
        elif is_cpu and stype == "clock" and re.search(r"core #\d+$", name):
            clocks.append(val)
        elif is_cpu and stype == "power" and name in ("cpu package", "package"):
            out["cpu_power"] = val
        elif is_gpu and stype == "temperature" and "hot spot" in name:
            out["gpu_hotspot"] = val
    if "cpu_temp" not in out and temps:
        out["cpu_temp"] = max(temps)
    if clocks:
        out["cpu_clock"] = sum(clocks) / len(clocks)
    return out


class RtssSource(Source):
    """FPS do RivaTuner Statistics Server đo cho game đang mở (không cần quyền quản trị)."""

    name = "FPS (RivaTuner)"

    def __init__(self, preferred: str = ""):
        self.preferred = preferred
        self.version = ""

    def start(self) -> None:
        self.available = sys.platform == "win32"
        self.status = "Chưa thấy RivaTuner đang chạy" if self.available else "Chỉ có trên Windows"

    def read(self, snap: Snapshot) -> None:
        from game_perf.core.monitor.rtss import RtssConnection, foreground_pid, pick_app
        with RtssConnection.open() as mem:
            if mem is None:
                self.status = "Chưa thấy RivaTuner đang chạy"
                return
            self.version = mem.h.version_text
            app = pick_app(mem.apps(), foreground_pid(), self.preferred)
        if app is None:
            self.status = f"Đang chạy (bản bộ nhớ {self.version}), chưa có game nào"
            return
        self.status = f"Đang đo {app.name.rsplit(chr(92), 1)[-1]}"
        snap.fps = app.fps
        snap.frametime = app.frametime_ms
        snap.fps_process = app.name.rsplit("\\", 1)[-1]


class LhmSource(Source):
    """Đọc LibreHardwareMonitor: thử web server JSON, sau đó WMI (chỉ Windows).

    WMI đọc bằng PowerShell nên chậm: chạy ở luồng riêng, mỗi 3 giây."""

    name = "Nhiệt độ CPU (LibreHardwareMonitor)"

    def __init__(self, url: str = "http://localhost:8085/data.json", use_wmi: bool = True):
        self.url = url
        self.use_wmi = use_wmi and sys.platform == "win32"
        self.latest: dict[str, float] = {}
        self.latest_time = 0.0
        self._stop = threading.Event()
        self._thread: threading.Thread | None = None
        self.mode = ""

    def start(self) -> None:
        self.available = True
        self.status = "Đang tìm LibreHardwareMonitor..."
        self._thread = threading.Thread(target=self._loop, name="lhm", daemon=True)
        self._thread.start()

    def _fetch_web(self) -> Optional[dict]:
        try:
            with urllib.request.urlopen(self.url, timeout=0.8) as resp:  # noqa: S310 (localhost)
                return parse_lhm_tree(json.loads(resp.read().decode("utf-8", "replace")))
        except Exception:
            return None

    def _fetch_wmi(self) -> Optional[dict]:
        from game_perf.core.util import powershell
        try:
            out = powershell(
                "Get-CimInstance -Namespace root/LibreHardwareMonitor -ClassName Sensor "
                "-ErrorAction Stop | Select-Object Name,SensorType,Value,Parent | ConvertTo-Json -Compress",
                timeout=8)
            rows = json.loads(out) if out.strip() else []
            if isinstance(rows, dict):
                rows = [rows]
            return parse_lhm_wmi(rows) or None
        except Exception:
            return None

    def _loop(self) -> None:
        while not self._stop.is_set():
            data = self._fetch_web()
            mode = "web"
            if data is None and self.use_wmi:
                data = self._fetch_wmi()
                mode = "WMI"
            if data:
                self.latest = data
                self.latest_time = time.time()
                self.mode = mode
                self.status = f"Đang chạy (qua {mode})"
            else:
                self.status = "Chưa thấy LibreHardwareMonitor đang chạy"
            self._stop.wait(1.0 if mode == "web" and data else 3.0)

    def read(self, snap: Snapshot) -> None:
        if not self.latest or time.time() - self.latest_time > 10:
            return
        for k, v in self.latest.items():
            setattr(snap, k, v)

    def stop(self) -> None:
        self._stop.set()
