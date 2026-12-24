"""Quét các mục dọn rác: tìm file, tính dung lượng, rồi dọn những gì người dùng chọn."""

from __future__ import annotations

import fnmatch
import glob
import os
import sys
import time
from dataclasses import dataclass, field
from typing import Callable, Optional

from game_perf.core.cleanup import journal
from game_perf.core.cleanup.remover import RemoveResult, remove_paths
from game_perf.core.cleanup.safety import is_deletable
from game_perf.core.cleanup.targets import TARGETS, Target
from game_perf.core.util import expand


@dataclass
class TargetScan:
    target: Target
    roots: list[str] = field(default_factory=list)
    files: list[str] = field(default_factory=list)
    size: int = 0
    skipped_locked: int = 0
    note: str = ""

    @property
    def count(self) -> int:
        return len(self.files)


def resolve_roots(target: Target) -> list[str]:
    roots = []
    for raw in target.paths:
        p = expand(raw)
        if "%" in p:  # biến môi trường không tồn tại
            continue
        matches = glob.glob(p) if any(c in p for c in "*?[") else [p]
        roots += [m for m in matches if os.path.isdir(m)]
    return roots


def scan_target(target: Target, now: float | None = None, max_files: int = 200_000) -> TargetScan:
    res = TargetScan(target)
    if target.special == "recycle_bin":
        size, count = recycle_bin_info()
        res.size = size or 0
        res.note = "" if size is not None else "Chỉ có trên Windows"
        res.files = ["<recycle-bin>"] * (count or 0)
        return res
    now = time.time() if now is None else now
    min_age = target.min_age_hours * 3600
    res.roots = resolve_roots(target)
    for root in res.roots:
        for dirpath, _dirs, files in os.walk(root, onerror=lambda e: None):
            for f in files:
                if not any(fnmatch.fnmatch(f.lower(), pat.lower()) for pat in target.patterns):
                    continue
                path = os.path.join(dirpath, f)
                try:
                    st = os.stat(path)
                except OSError:
                    res.skipped_locked += 1
                    continue
                if min_age and now - st.st_mtime < min_age:
                    continue
                if not is_deletable(path, res.roots):
                    continue
                res.files.append(path)
                res.size += st.st_size
                if len(res.files) >= max_files:
                    res.note = f"Dừng ở {max_files} file, dọn xong hãy quét lại"
                    return res
    if not res.roots:
        res.note = "Không có trên máy này"
    return res


def scan_all(targets: list[Target] | None = None,
             progress: Callable[[int, str], None] | None = None) -> list[TargetScan]:
    targets = targets or TARGETS
    out = []
    for i, t in enumerate(targets):
        if progress:
            progress(int(i * 100 / len(targets)), f"Đang quét: {t.name}")
        out.append(scan_target(t))
    if progress:
        progress(100, "Xong")
    return out


def clean(scans: list[TargetScan], permanently_cache: bool = False,
          progress: Callable[[int, str], None] | None = None) -> RemoveResult:
    """Dọn các mục đã quét. File bộ nhớ đệm có thể xóa hẳn nếu người dùng chọn, còn lại vào Thùng rác."""
    total = RemoveResult()
    for i, sc in enumerate(scans):
        if progress:
            progress(int(i * 100 / max(1, len(scans))), f"Đang dọn: {sc.target.name}")
        if sc.target.special == "recycle_bin":
            try:
                log = journal.DeleteJournal(sc.target.name)
            except OSError:
                total.skipped.append(("Thùng rác", "Không ghi được nhật ký xóa nên chưa dọn"))
                continue
            with log:
                emptied = empty_recycle_bin()
                if emptied:
                    total.removed += sc.count
                    total.freed += sc.size
                    try:
                        log.record("Thùng rác", sc.size, journal.EMPTY_BIN, count=sc.count)
                    except OSError:
                        total.skipped.append(("Thùng rác", "Đã dọn nhưng không ghi được nhật ký xóa"))
            if not emptied:
                total.skipped.append(("Thùng rác", "Không dọn được"))
            continue
        r = remove_paths(sc.files, permanently=permanently_cache and sc.target.is_cache, allowed_roots=sc.roots,
                         source=sc.target.name)
        total.removed += r.removed
        total.freed += r.freed
        total.skipped += r.skipped
    if progress:
        progress(100, "Xong")
    return total


# ---------- Thùng rác (Windows API) ----------

def recycle_bin_info() -> tuple[Optional[int], Optional[int]]:
    if sys.platform != "win32":
        return None, None
    import ctypes
    from ctypes import wintypes

    class SHQUERYRBINFO(ctypes.Structure):
        _fields_ = [("cbSize", wintypes.DWORD), ("i64Size", ctypes.c_longlong), ("i64NumItems", ctypes.c_longlong)]

    info = SHQUERYRBINFO()
    info.cbSize = ctypes.sizeof(info)
    if ctypes.windll.shell32.SHQueryRecycleBinW(None, ctypes.byref(info)) != 0:
        return None, None
    return int(info.i64Size), int(info.i64NumItems)


def empty_recycle_bin() -> bool:
    if sys.platform != "win32":
        return False
    import ctypes
    flags = 0x1 | 0x2 | 0x4  # không hỏi lại, không thanh tiến trình, không âm thanh
    res = ctypes.windll.shell32.SHEmptyRecycleBinW(None, None, flags)
    return res in (0, -2147418113)  # S_OK hoặc thùng rác đã trống
