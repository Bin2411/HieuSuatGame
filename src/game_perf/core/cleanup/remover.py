"""Xóa file: mặc định chuyển vào Thùng rác (thư viện Send2Trash), có thể xóa hẳn.
Mỗi file bị xóa đều được ghi vào nhật ký (journal.py)."""

from __future__ import annotations

import os
import shutil
from dataclasses import dataclass, field
from typing import Callable

from game_perf.core.cleanup import installed, journal, trash_room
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
                 trash: Callable[[str], None] | None = None, kept: dict[str, str] | None = None,
                 source: str = "", room: trash_room.TrashRoom | None = None) -> RemoveResult:
    """kept: với file trùng, file bị xóa -> bản được giữ lại. source: tên tab/mục, ghi vào nhật ký."""
    res = RemoveResult()
    if not paths:
        return res
    try:
        log = journal.DeleteJournal(source)
    except OSError as exc:
        why = f"Không ghi được nhật ký xóa nên chưa xóa ({exc.strerror or exc})"
        res.skipped = [(p, why) for p in paths]
        return res
    with log:
        _remove_all(res, log, paths, permanently, allowed_roots, progress, trash, kept or {},
                    room or trash_room.TrashRoom())
    return res


def _remove_all(res: RemoveResult, log: journal.DeleteJournal, paths: list[str], permanently: bool,
                allowed_roots: list[str] | None, progress: Callable[[int, str], None] | None,
                trash: Callable[[str], None] | None, kept: dict[str, str],
                room: trash_room.TrashRoom) -> None:
    installed.clear_cache()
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
        keep = kept.get(p)
        if keep is not None and not os.path.isfile(keep):
            res.skipped.append((p, f"Bản được giữ lại không còn: {keep}"))
            continue
        size = _size(p)
        why = None if permanently else room.refuse(p, size)
        if why:
            res.skipped.append((p, why))
            continue
        try:
            if permanently:
                if os.path.isdir(p) and not os.path.islink(p):
                    shutil.rmtree(p)
                else:
                    os.remove(p)
            else:
                trash(p)
                room.add(p, size)
            res.removed += 1
            res.freed += size
        except OSError as exc:
            reason = "Đang được dùng" if getattr(exc, "winerror", 0) in (32, 33) else (exc.strerror or str(exc))
            res.skipped.append((p, reason))
        except Exception as exc:  # send2trash có thể ném lỗi riêng
            res.skipped.append((p, str(exc)))
        else:
            try:
                log.record(p, size, journal.PERMANENT if permanently else journal.TRASH, keep)
            except OSError as exc:
                why = f"Không ghi được nhật ký xóa ({exc.strerror or exc})"
                res.skipped.append((p, f"Đã xóa nhưng chưa ghi lại. {why}"))
                res.skipped += [(q, f"Chưa xóa. {why}") for q in paths[i + 1:]]
                return
