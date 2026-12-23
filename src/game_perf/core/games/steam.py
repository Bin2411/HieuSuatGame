"""Lấy yêu cầu cấu hình từ cửa hàng Steam (API công khai của store.steampowered.com).

Chạy trên máy người dùng khi bấm nút, không gói sẵn dữ liệu trong app."""

from __future__ import annotations

import json
import re
import urllib.parse
import urllib.request
from dataclasses import dataclass
from typing import Callable, Optional

from game_perf.core.games.requirements import Requirement, split_steam_requirements

STORE = "https://store.steampowered.com"


@dataclass
class SteamHit:
    appid: int
    name: str


@dataclass
class SteamGame:
    appid: int
    name: str
    min_req: Requirement
    rec_req: Requirement
    header_image: str = ""
    genres: list[str] | None = None


Opener = Callable[[str, float], bytes]


def _default_open(url: str, timeout: float) -> bytes:
    req = urllib.request.Request(url, headers={"User-Agent": "HieuSuatGame/0.1", "Accept-Language": "en"})
    with urllib.request.urlopen(req, timeout=timeout) as resp:  # noqa: S310 (chỉ store.steampowered.com)
        return resp.read()


def parse_appid(text: str) -> Optional[int]:
    """Nhận '1091500', 'https://store.steampowered.com/app/1091500/...' -> 1091500."""
    text = text.strip()
    m = re.search(r"store\.steampowered\.com/app/(\d+)", text)
    if m:
        return int(m.group(1))
    if text.isdigit() and 3 <= len(text) <= 9:
        return int(text)
    return None


class SteamClient:
    def __init__(self, opener: Opener | None = None):
        self.open = opener or _default_open

    def search(self, term: str, limit: int = 10) -> list[SteamHit]:
        q = urllib.parse.urlencode({"term": term, "l": "english", "cc": "US"})
        data = json.loads(self.open(f"{STORE}/api/storesearch/?{q}", 15).decode("utf-8"))
        return [SteamHit(int(it["id"]), it.get("name", "")) for it in data.get("items", [])[:limit]
                if it.get("type", "app") == "app"]

    def details(self, appid: int) -> SteamGame:
        q = urllib.parse.urlencode({"appids": appid, "l": "english", "cc": "US"})
        data = json.loads(self.open(f"{STORE}/api/appdetails?{q}", 20).decode("utf-8"))
        entry = data.get(str(appid)) or {}
        if not entry.get("success"):
            raise LookupError("Steam không có thông tin cho game này.")
        d = entry["data"]
        mn, rc = split_steam_requirements(d.get("pc_requirements"))
        return SteamGame(int(appid), d.get("name", ""), mn, rc, d.get("header_image", ""),
                         [g.get("description", "") for g in d.get("genres", [])])


def store_url(appid: int) -> str:
    return f"{STORE}/app/{int(appid)}"


def benchmark_search_url(game: str, gpu: str, cpu: str = "") -> str:
    q = f"{game} {gpu} {cpu} benchmark 1080p 1440p".strip()
    return "https://www.google.com/search?" + urllib.parse.urlencode({"q": re.sub(r"\s+", " ", q)})
