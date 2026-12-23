"""Nhận cấu hình máy đang chạy: tên CPU, GPU, RAM, VRAM."""

from __future__ import annotations

import json
import os
import platform
import sys
from dataclasses import dataclass
from typing import Optional

from game_perf.core.games.perfdb import Match, match_cpu, match_gpu


@dataclass
class PCSpec:
    cpu_name: str = ""
    gpu_name: str = ""
    ram_gb: float = 0
    vram_gb: float = 0
    cores: int = 0
    threads: int = 0
    os_name: str = ""
    cpu: Optional[Match] = None
    gpu: Optional[Match] = None

    def resolve(self) -> "PCSpec":
        self.cpu = match_cpu(self.cpu_name) if self.cpu_name else None
        self.gpu = match_gpu(self.gpu_name) if self.gpu_name else None
        if self.gpu and not self.vram_gb and self.gpu.vram:
            self.vram_gb = self.gpu.vram
        return self

    @property
    def is_rtx(self) -> bool:
        return "rtx" in self.gpu_name.lower()


def _cpu_name() -> str:
    if sys.platform == "win32":
        try:
            import winreg
            with winreg.OpenKey(winreg.HKEY_LOCAL_MACHINE, r"HARDWARE\DESCRIPTION\System\CentralProcessor\0") as k:
                return str(winreg.QueryValueEx(k, "ProcessorNameString")[0]).strip()
        except OSError:
            pass
    try:
        with open("/proc/cpuinfo", encoding="utf-8") as fh:
            for line in fh:
                if line.lower().startswith("model name"):
                    return line.split(":", 1)[1].strip()
    except OSError:
        pass
    return platform.processor() or ""


def _gpu_from_nvml() -> tuple[str, float]:
    try:
        import pynvml
        pynvml.nvmlInit()
        try:
            h = pynvml.nvmlDeviceGetHandleByIndex(0)
            name = pynvml.nvmlDeviceGetName(h)
            name = name.decode() if isinstance(name, bytes) else str(name)
            vram = pynvml.nvmlDeviceGetMemoryInfo(h).total / 1024 ** 3
            return name, round(vram)
        finally:
            pynvml.nvmlShutdown()
    except Exception:
        return "", 0


def _gpu_from_windows() -> str:
    if sys.platform != "win32":
        return ""
    from game_perf.core.util import powershell
    try:
        out = powershell("Get-CimInstance Win32_VideoController | Select-Object -ExpandProperty Name | ConvertTo-Json")
        names = json.loads(out)
        names = [names] if isinstance(names, str) else list(names)
        # ưu tiên card rời
        names.sort(key=lambda n: (not any(k in n.lower() for k in ("nvidia", "radeon rx", "arc")), n))
        return names[0] if names else ""
    except Exception:
        return ""


def detect(cpu_override: str = "", gpu_override: str = "") -> PCSpec:
    spec = PCSpec()
    spec.cpu_name = cpu_override or _cpu_name()
    gpu, vram = ("", 0) if gpu_override else _gpu_from_nvml()
    spec.gpu_name = gpu_override or gpu or _gpu_from_windows()
    spec.vram_gb = vram
    try:
        import psutil
        spec.ram_gb = round(psutil.virtual_memory().total / 1024 ** 3)
        spec.cores = psutil.cpu_count(logical=False) or 0
        spec.threads = psutil.cpu_count(logical=True) or 0
    except Exception:
        spec.threads = os.cpu_count() or 0
    spec.os_name = f"{platform.system()} {platform.release()}"
    return spec.resolve()
