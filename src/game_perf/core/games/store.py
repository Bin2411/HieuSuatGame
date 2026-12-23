"""Danh sách game trong bảng check, lưu file games.json trong thư mục dữ liệu."""

from __future__ import annotations

import json
import time
import uuid
from dataclasses import asdict, dataclass, field
from pathlib import Path
from typing import Optional

from game_perf.core.games.requirements import Requirement
from game_perf.core.paths import data_dir


@dataclass
class GameEntry:
    name: str
    min_req: Requirement = field(default_factory=Requirement)
    rec_req: Requirement = field(default_factory=Requirement)
    appid: Optional[int] = None
    source: str = "Nhập tay"        # "Steam" / "Nhập tay"
    genres: list[str] = field(default_factory=list)
    notes: str = ""                 # thiết lập tốt nhất bạn tự ghi
    id: str = field(default_factory=lambda: uuid.uuid4().hex[:10])
    added: float = field(default_factory=time.time)
    fetched: Optional[float] = None

    def to_dict(self) -> dict:
        d = asdict(self)
        return d

    @classmethod
    def from_dict(cls, d: dict) -> "GameEntry":
        d = dict(d)
        d["min_req"] = Requirement.from_dict(d.get("min_req"))
        d["rec_req"] = Requirement.from_dict(d.get("rec_req"))
        known = {k: d[k] for k in cls.__dataclass_fields__ if k in d}
        return cls(**known)


class GameStore:
    def __init__(self, path: Path | None = None):
        self.path = Path(path) if path else data_dir() / "games.json"
        self.games: list[GameEntry] = []
        self.load()

    def load(self) -> None:
        try:
            raw = json.loads(self.path.read_text(encoding="utf-8"))
            self.games = [GameEntry.from_dict(x) for x in raw.get("games", [])]
        except (OSError, ValueError, TypeError):
            self.games = []

    def save(self) -> None:
        tmp = self.path.with_suffix(".tmp")
        tmp.write_text(json.dumps({"version": 1, "games": [g.to_dict() for g in self.games]},
                                  ensure_ascii=False, indent=2), encoding="utf-8")
        tmp.replace(self.path)

    def add(self, game: GameEntry) -> GameEntry:
        for i, g in enumerate(self.games):
            if game.appid and g.appid == game.appid:
                game.id, game.notes, game.added = g.id, g.notes or game.notes, g.added
                self.games[i] = game
                self.save()
                return game
        self.games.append(game)
        self.save()
        return game

    def update(self, game: GameEntry) -> None:
        for i, g in enumerate(self.games):
            if g.id == game.id:
                self.games[i] = game
                break
        self.save()

    def remove(self, game_id: str) -> None:
        self.games = [g for g in self.games if g.id != game_id]
        self.save()

    def get(self, game_id: str) -> Optional[GameEntry]:
        return next((g for g in self.games if g.id == game_id), None)


def demo_games() -> list[GameEntry]:
    """Game MẪU tên giả, chỉ để xem giao diện (--demo)."""
    def req(cpu, gpu, ram, storage):
        return Requirement(cpu=cpu, gpu=gpu, ram_gb=ram, storage_gb=storage, os="Windows 10 64-bit")
    return [
        GameEntry("Game mẫu: Đua xe", req("Intel Core i5-8400 / AMD Ryzen 5 2600", "GTX 1060 6GB / RX 580", 8, 70),
                  req("Intel Core i7-8700 / AMD Ryzen 5 3600", "RTX 2070 / RX 5700 XT", 16, 70), source="Mẫu"),
        GameEntry("Game mẫu: Thế giới mở", req("Intel Core i7-6700 / Ryzen 5 1600", "GTX 1070 / RX 5600 XT", 12, 120),
                  req("Intel Core i7-12700 / Ryzen 7 7800X3D", "RTX 3080 / RX 6800 XT", 16, 120), source="Mẫu"),
        GameEntry("Game mẫu: Bắn súng", req("Intel Core i3-4340 / FX-6300", "GTX 660 / HD 7870", 8, 30),
                  req("Intel Core i5-9600K / Ryzen 5 3600", "GTX 1660 Super / RX 5600 XT", 16, 30), source="Mẫu"),
        GameEntry("Game mẫu: Nhẹ nhàng", req("Intel Core i3-2100", "GTX 750 Ti", 4, 10),
                  req("Intel Core i5-4460", "GTX 960", 8, 10), source="Mẫu"),
    ]
