"""Xóa file: mặc định chuyển vào Thùng rác (thư viện Send2Trash), có thể xóa hẳn."""

from __future__ import annotations

import os
import shutil
from dataclasses import dataclass, field
from typing import Callable

from game_perf.core.cleanup.safety import UnsafePath, check_deletable


@dataclass
class RemoveResult:
    removed: int = 0
    freed: int = 0
    skipped: list[tuple[str, str]] = field(default_factory=list)  # (đường dẫn, lý do)


def _size(path: str) -> int:
    try:
        if os.path.isdir(path):
            total = 0
            for root, _dirs, files in os.walk(path):
                for f in files:
                    try:
                        total += os.path.getsize(os.path.join(root, f))
                    except OSError:
                        pass
            return total
        return os.path.getsize(path)
    except OSError:
        return 0


def _trash(path: str) -> None:
    from send2trash import send2trash
    send2trash(path)


def remove_paths(paths: list[str], permanently: bool = False, allowed_roots: list[str] | None = None,
                 progress: Callable[[int, str], None] | None = None,
                 trash: Callable[[str], None] | None = None) -> RemoveResult:
    res = RemoveResult()
    trash = trash or _trash
    total = len(paths)
    for i, p in enumerate(paths):
        if progress and (i % 25 == 0 or i == total - 1):
            progress(int((i + 1) * 100 / max(1, total)), f"Đang dọn {i + 1}/{total}")
        try:
            check_deletable(p, allowed_roots)
        except UnsafePath as exc:
            res.skipped.append((p, str(exc)))
            continue
        if not os.path.lexists(p):
            continue
        size = _size(p)
        try:
            if permanently:
                if os.path.isdir(p) and not os.path.islink(p):
                    shutil.rmtree(p)
                else:
                    os.remove(p)
            else:
                trash(p)
            res.removed += 1
            res.freed += size
        except OSError as exc:
            reason = "Đang được dùng" if getattr(exc, "winerror", 0) in (32, 33) else (exc.strerror or str(exc))
            res.skipped.append((p, reason))
        except Exception as exc:  # send2trash có thể ném lỗi riêng
            res.skipped.append((p, str(exc)))
    return res
