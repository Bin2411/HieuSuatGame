"""Đo FPS bằng PresentMon (Intel, mã nguồn mở, giấy phép MIT).

PresentMon đọc sự kiện "present" của DirectX/Vulkan/OpenGL qua ETW của Windows, giống cách
MSI Afterburner/CapFrameX đo. App chạy PresentMon.exe, đọc CSV từ stdout và tính FPS.
Cần quyền quản trị (hoặc tài khoản thuộc nhóm "Performance Log Users").
Tải PresentMon từ trang GitHub chính thức (GameTechDev/PresentMon), đặt PresentMon.exe vào
thư mục tools trong thư mục dữ liệu của app, hoặc chọn đường dẫn trong Cài đặt.
"""

from __future__ import annotations

import csv
import subprocess
import sys
import threading
import time
from collections import defaultdict, deque
from pathlib import Path
from typing import Optional

from game_perf.core.paths import tools_dir

DOWNLOAD_URL = "https://github.com/GameTechDev/PresentMon/releases"

# Tiến trình không phải game (luôn có present) bị bỏ qua khi tự chọn game.
IGNORED = {
    "dwm.exe", "explorer.exe", "<error>", "<unknown>", "searchhost.exe", "startmenuexperiencehost.exe",
    "textinputhost.exe", "applicationframehost.exe", "shellexperiencehost.exe", "msedgewebview2.exe",
    "chrome.exe", "msedge.exe", "firefox.exe", "discord.exe", "steamwebhelper.exe", "python.exe",
    "pythonw.exe", "nvcontainer.exe", "nvidia overlay.exe", "msiafterburner.exe", "rtss.exe",
    "code.exe", "obs64.exe", "spotify.exe", "teams.exe", "ms-teams.exe", "epicgameslauncher.exe",
}

FRAME_COLUMNS = ("MsBetweenPresents", "msBetweenPresents", "FrameTime", "MsBetweenDisplayChange",
                 "msBetweenDisplayChange", "MsBetweenAppStart")


class FrameStats:
    """Nhận thời gian khung hình theo tiến trình, tính FPS trung bình 1 giây và 1% thấp."""

    def __init__(self, window_s: float = 1.0, low_window_s: float = 20.0):
        self.window_ms = window_s * 1000
        self.low_window_ms = low_window_s * 1000
        self.frames: dict[str, deque] = defaultdict(deque)  # tên -> deque[(time, ms)]
        self.lock = threading.Lock()

    def add(self, process: str, frametime_ms: float, now: float | None = None) -> None:
        if frametime_ms <= 0 or frametime_ms > 5000:
            return
        now = time.time() if now is None else now
        with self.lock:
            q = self.frames[process.lower()]
            q.append((now, frametime_ms))
            limit = now - self.low_window_ms / 1000
            while q and q[0][0] < limit:
                q.popleft()

    def pick_process(self, preferred: str = "", now: float | None = None) -> Optional[str]:
        now = time.time() if now is None else now
        with self.lock:
            if preferred:
                p = preferred.lower()
                return p if self.frames.get(p) else None
            best, best_n = None, 0
            for name, q in self.frames.items():
                if name in IGNORED:
                    continue
                n = sum(1 for t, _ in q if now - t <= 2)
                if n > best_n:
                    best, best_n = name, n
            return best

    def stats(self, process: str, now: float | None = None) -> tuple[Optional[float], Optional[float], Optional[float]]:
        """Trả về (fps, frametime trung bình ms, fps 1% thấp)."""
        now = time.time() if now is None else now
        with self.lock:
            q = list(self.frames.get(process.lower(), ()))
        if not q:
            return None, None, None
        recent: list[float] = []
        total = 0.0
        for _t, ms in reversed(q):
            if total >= self.window_ms:
                break
            recent.append(ms)
            total += ms
        if not recent or now - q[-1][0] > 2:
            return None, None, None
        fps = len(recent) * 1000.0 / total
        avg_ft = total / len(recent)
        all_ms = sorted((ms for _t, ms in q), reverse=True)
        n = max(1, len(all_ms) // 100)
        worst = all_ms[:n]
        low1 = 1000.0 / (sum(worst) / len(worst))
        return fps, avg_ft, low1


class CsvFrameParser:
    """Đọc từng dòng CSV của PresentMon (bản 1.x và 2.x), tìm cột tên tiến trình và thời gian khung."""

    def __init__(self):
        self.header: list[str] | None = None
        self.i_app = -1
        self.i_ft = -1

    def feed(self, line: str) -> Optional[tuple[str, float]]:
        line = line.strip()
        if not line:
            return None
        row = next(csv.reader([line]))
        if self.header is None:
            if "Application" not in row:
                return None
            self.header = row
            self.i_app = row.index("Application")
            for col in FRAME_COLUMNS:
                if col in row:
                    self.i_ft = row.index(col)
                    break
            return None
        if row == self.header or self.i_ft < 0 or len(row) <= max(self.i_app, self.i_ft):
            return None
        try:
            ft = float(row[self.i_ft])
        except ValueError:
            return None
        return row[self.i_app], ft


def find_presentmon(configured: str = "") -> Optional[Path]:
    if configured:
        p = Path(configured)
        return p if p.is_file() else None
    for p in sorted(tools_dir().glob("PresentMon*.exe"), reverse=True):
        return p
    return None


class PresentMonRunner:
    """Chạy PresentMon ở luồng riêng. Chỉ Windows."""

    def __init__(self, exe: Path, args: list[str], stats: FrameStats):
        self.exe = Path(exe)
        self.args = list(args)
        self.stats = stats
        self.proc: subprocess.Popen | None = None
        self.thread: threading.Thread | None = None
        self.error = ""
        self.lines = 0

    @property
    def running(self) -> bool:
        return self.proc is not None and self.proc.poll() is None

    def start(self) -> None:
        if sys.platform != "win32":
            raise OSError("PresentMon chỉ chạy trên Windows.")
        self.error = ""
        self.thread = threading.Thread(target=self._run, name="presentmon", daemon=True)
        self.thread.start()

    def _spawn(self, args: list[str]) -> subprocess.Popen:
        return subprocess.Popen([str(self.exe), *args], stdout=subprocess.PIPE, stderr=subprocess.PIPE,
                                text=True, encoding="utf-8", errors="replace", bufsize=1,
                                creationflags=0x08000000)

    def _run(self) -> None:
        tries = [self.args]
        # PresentMon 1.x dùng một gạch: thử lại nếu bản 2.x không nhận tham số.
        legacy = [a[1:] if a.startswith("--") else a for a in self.args if a != "--v1_metrics"]
        if legacy != self.args:
            tries.append(legacy)
        for args in tries:
            parser = CsvFrameParser()
            try:
                self.proc = self._spawn(args)
            except OSError as exc:
                self.error = f"Không chạy được PresentMon: {exc}"
                return
            assert self.proc.stdout is not None
            for line in self.proc.stdout:
                got = parser.feed(line)
                if got:
                    self.lines += 1
                    self.stats.add(*got)
            code = self.proc.wait()
            err = (self.proc.stderr.read() if self.proc.stderr else "").strip()
            if self.lines or code == 0:
                return
            self.error = explain_presentmon_error(err, code)
        return

    def stop(self) -> None:
        if self.proc and self.proc.poll() is None:
            self.proc.terminate()
            try:
                self.proc.wait(3)
            except subprocess.TimeoutExpired:
                self.proc.kill()


def explain_presentmon_error(stderr: str, code: int) -> str:
    low = stderr.lower()
    if "access" in low or "elevat" in low or "administrator" in low or code == 5:
        return ("PresentMon cần quyền quản trị. Mở app bằng run_admin.bat, hoặc thêm tài khoản Windows "
                "vào nhóm Performance Log Users.")
    if "session" in low:
        return "Một phiên đo FPS khác đang chạy (có thể là PresentMon hoặc app khác). Tắt nó rồi thử lại."
    return f"PresentMon dừng (mã {code}). {stderr[:200]}".strip()
