"""Nhật ký xóa: mỗi file bị xóa là một dòng JSON, để biết đã mất gì và khôi phục.

Nằm trong thư mục dữ liệu của app, mỗi tháng một file, app không tự xóa nhật ký."""

from __future__ import annotations

import json
from datetime import datetime
from pathlib import Path

from game_perf.core.paths import data_dir

TRASH = "Thùng rác"
PERMANENT = "Xóa hẳn"
EMPTY_BIN = "Dọn sạch Thùng rác"


def journal_dir() -> Path:
    path = data_dir() / "nhat_ky_xoa"
    path.mkdir(parents=True, exist_ok=True)
    return path


class DeleteJournal:
    """Mở được nhật ký rồi mới xóa. Mỗi dòng ghi ra đĩa ngay, app tắt đột ngột cũng không mất."""

    def __init__(self, source: str = ""):
        self.source = source
        self.path = journal_dir() / f"xoa_{datetime.now():%Y-%m}.jsonl"
        self._fh = open(self.path, "a", encoding="utf-8")

    def record(self, path: str, size: int, action: str, kept: str | None = None, **extra) -> None:
        row = {"time": datetime.now().astimezone().isoformat(timespec="seconds"), "path": path, "size": size,
               "action": action, "source": self.source, "kept": kept, **extra}
        # Tên file Windows có thể chứa ký tự UTF-16 lẻ, ensure_ascii giữ được chúng.
        try:
            line = json.dumps(row, ensure_ascii=False)
            line.encode("utf-8")
        except UnicodeEncodeError:
            line = json.dumps(row)
        self._fh.write(line + "\n")
        self._fh.flush()

    def close(self) -> None:
        self._fh.close()

    def __enter__(self) -> "DeleteJournal":
        return self

    def __exit__(self, *exc) -> None:
        self.close()
