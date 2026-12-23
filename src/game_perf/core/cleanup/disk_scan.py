"""Quét ổ đĩa (C, D...) tìm: thư mục/file lớn, file rác, bộ cài cũ, file trùng, file lâu không dùng.

Chỉ đọc, không xóa. Bỏ qua thư mục hệ thống (Windows, Program Files, ProgramData, AppData...).
Kết quả để người dùng xem và tự chọn file chuyển vào Thùng rác."""

from __future__ import annotations

import fnmatch
import hashlib
import heapq
import os
import threading
import time
from collections import defaultdict
from dataclasses import dataclass, field
from typing import Callable, Optional

from game_perf.core.cleanup.safety import is_deletable, skip_dir_in_scan

JUNK_PATTERNS = ("*.tmp", "*.temp", "~$*", "*.dmp", "*.old", "*.bak", "*.chk", "thumbs.db", "*.crdownload",
                 "*.part", "*.partial")
LOG_PATTERNS = ("*.log",)
INSTALLER_EXT = (".exe", ".msi", ".msix", ".iso", ".zip", ".rar", ".7z")
JUNK_LABELS = {
    "*.tmp": "File tạm", "*.temp": "File tạm", "~$*": "File tạm của Office", "*.dmp": "File dump khi lỗi",
    "*.old": "File cũ", "*.bak": "File sao lưu cũ", "*.chk": "Mảnh file do chkdsk khôi phục",
    "thumbs.db": "Ảnh thu nhỏ cũ", "*.crdownload": "Tải dở (Chrome)", "*.part": "Tải dở", "*.partial": "Tải dở",
    "*.log": "Log cũ",
}


@dataclass
class FileItem:
    path: str
    size: int
    mtime: float
    reason: str = ""


@dataclass
class DiskScanResult:
    roots: list[str]
    files_seen: int = 0
    bytes_seen: int = 0
    folders: list[tuple[str, int]] = field(default_factory=list)   # thư mục lớn nhất
    big_files: list[FileItem] = field(default_factory=list)
    junk: list[FileItem] = field(default_factory=list)
    installers: list[FileItem] = field(default_factory=list)
    stale: list[FileItem] = field(default_factory=list)
    duplicates: list[list[FileItem]] = field(default_factory=list)
    errors: int = 0
    cancelled: bool = False
    seconds: float = 0.0

    @property
    def duplicate_waste(self) -> int:
        return sum(g[0].size * (len(g) - 1) for g in self.duplicates)


@dataclass
class ScanOptions:
    big_file_mb: int = 500
    stale_days: int = 180
    stale_min_mb: int = 50
    log_days: int = 30
    installer_days: int = 60
    dup_min_mb: int = 5
    top_n: int = 200
    folder_depth: int = 2


def _match(name: str, patterns) -> Optional[str]:
    low = name.lower()
    for pat in patterns:
        if fnmatch.fnmatch(low, pat):
            return pat
    return None


def _in_downloads(path: str) -> bool:
    return (os.sep + "downloads" + os.sep) in path.lower()


def quick_hash(path: str, size: int, full: bool = False) -> Optional[str]:
    h = hashlib.blake2b(digest_size=16)
    try:
        with open(path, "rb") as fh:
            if full:
                for chunk in iter(lambda: fh.read(1024 * 1024), b""):
                    h.update(chunk)
            else:
                h.update(fh.read(64 * 1024))
                if size > 128 * 1024:
                    fh.seek(-64 * 1024, os.SEEK_END)
                    h.update(fh.read(64 * 1024))
    except OSError:
        return None
    return h.hexdigest()


def find_duplicates(candidates: dict[int, list[FileItem]], cancel: threading.Event | None = None,
                    progress: Callable[[int, str], None] | None = None) -> list[list[FileItem]]:
    groups: list[list[FileItem]] = []
    sizes = [s for s, items in candidates.items() if len(items) > 1]
    for i, size in enumerate(sorted(sizes, reverse=True)):
        if cancel is not None and cancel.is_set():
            break
        if progress and i % 20 == 0:
            progress(90 + int(i * 9 / max(1, len(sizes))), "Đang so sánh file trùng")
        by_quick: dict[str, list[FileItem]] = defaultdict(list)
        for it in candidates[size]:
            q = quick_hash(it.path, size)
            if q:
                by_quick[q].append(it)
        for same in by_quick.values():
            if len(same) < 2:
                continue
            by_full: dict[str, list[FileItem]] = defaultdict(list)
            for it in same:
                f = quick_hash(it.path, size, full=True)
                if f:
                    by_full[f].append(it)
            for grp in by_full.values():
                if len(grp) > 1:
                    groups.append(sorted(grp, key=lambda x: x.mtime))
    groups.sort(key=lambda g: g[0].size * (len(g) - 1), reverse=True)
    return groups


def scan(roots: list[str], opts: ScanOptions | None = None, cancel: threading.Event | None = None,
         progress: Callable[[int, str], None] | None = None, now: float | None = None) -> DiskScanResult:
    opts = opts or ScanOptions()
    now = time.time() if now is None else now
    t0 = time.time()
    res = DiskScanResult(list(roots))
    big_heap: list[tuple[int, str, float]] = []
    folder_sizes: dict[str, int] = defaultdict(int)
    dup_cand: dict[int, list[FileItem]] = defaultdict(list)
    big_b = opts.big_file_mb * 1024 ** 2
    stale_s = opts.stale_days * 86400
    stale_b = opts.stale_min_mb * 1024 ** 2
    dup_b = opts.dup_min_mb * 1024 ** 2

    for root in roots:
        root = os.path.abspath(root)
        root_depth = root.rstrip("\\/").count(os.sep)
        stack = [root]
        while stack:
            if cancel is not None and cancel.is_set():
                res.cancelled = True
                break
            d = stack.pop()
            try:
                it = os.scandir(d)
            except OSError:
                res.errors += 1
                continue
            with it:
                for e in it:
                    try:
                        if e.is_symlink():
                            continue
                        if e.is_dir(follow_symlinks=False):
                            if not skip_dir_in_scan(e.path):
                                stack.append(e.path)
                            continue
                        st = e.stat(follow_symlinks=False)
                    except OSError:
                        res.errors += 1
                        continue
                    size, mtime = st.st_size, st.st_mtime
                    path = e.path
                    res.files_seen += 1
                    res.bytes_seen += size
                    # cộng dung lượng cho thư mục ở độ sâu 1..folder_depth
                    rel_parts = os.path.dirname(path)[len(root):].strip("\\/").split(os.sep)
                    for depth in range(1, opts.folder_depth + 1):
                        if len(rel_parts) >= depth and rel_parts[0]:
                            folder_sizes[os.path.join(root, *rel_parts[:depth])] += size
                    if size >= big_b:
                        heapq.heappush(big_heap, (size, path, mtime))
                        if len(big_heap) > opts.top_n:
                            heapq.heappop(big_heap)
                    pat = _match(e.name, JUNK_PATTERNS)
                    if pat:
                        res.junk.append(FileItem(path, size, mtime, JUNK_LABELS.get(pat, "File rác")))
                    elif _match(e.name, LOG_PATTERNS) and now - mtime > opts.log_days * 86400:
                        res.junk.append(FileItem(path, size, mtime, JUNK_LABELS["*.log"]))
                    elif _in_downloads(path) and e.name.lower().endswith(INSTALLER_EXT) \
                            and now - mtime > opts.installer_days * 86400:
                        res.installers.append(FileItem(path, size, mtime, "Bộ cài / file nén cũ trong Downloads"))
                    elif size >= stale_b and now - mtime > stale_s:
                        res.stale.append(FileItem(path, size, mtime, f"Không sửa từ {opts.stale_days} ngày"))
                    if size >= dup_b:
                        dup_cand[size].append(FileItem(path, size, mtime))
                    if progress and res.files_seen % 5000 == 0:
                        progress(min(89, 5 + res.files_seen // 20000), f"Đã xem {res.files_seen:,} file".replace(",", "."))
        if res.cancelled:
            break

    res.big_files = [FileItem(p, s, m, "File lớn") for s, p, m in sorted(big_heap, reverse=True)]
    res.folders = heapq.nlargest(opts.top_n, folder_sizes.items(), key=lambda kv: kv[1])
    res.junk = [f for f in res.junk if is_deletable(f.path)]
    res.installers = [f for f in res.installers if is_deletable(f.path)]
    res.stale = sorted((f for f in res.stale if is_deletable(f.path)), key=lambda f: f.size, reverse=True)[:opts.top_n * 5]
    if not res.cancelled:
        res.duplicates = find_duplicates(dup_cand, cancel, progress)
    res.seconds = time.time() - t0
    if progress:
        progress(100, "Xong")
    return res


def list_drives() -> list[dict]:
    """Các ổ đĩa cố định: tên, dung lượng, đã dùng, còn trống."""
    import psutil
    out = []
    for part in psutil.disk_partitions(all=False):
        if "cdrom" in part.opts or not part.fstype or part.fstype in ("squashfs", "tmpfs", "overlay"):
            continue
        if os.name != "nt" and not (part.mountpoint == "/" or part.mountpoint.startswith(("/home", "/mnt", "/media"))):
            continue
        try:
            u = psutil.disk_usage(part.mountpoint)
        except OSError:
            continue
        out.append({"mount": part.mountpoint, "fstype": part.fstype, "total": u.total, "used": u.used,
                    "free": u.free, "percent": u.percent})
    return out
