"""Nhận ra thư mục game và phần mềm đã cài để không bao giờ đề xuất hay xóa file bên trong.

Hai game có thể chứa file giống hệt nhau (UnityPlayer.dll, mono-2.0-bdwgc.dll...), bản nào cũng cần thiết.
Dùng 3 cách, chỉ cần một cách khớp là chặn:
1. Tên thư mục thư viện game ở bất kỳ ổ nào (steamapps, Epic Games, XboxGames...).
2. Đường dẫn do launcher và Windows ghi lại (libraryfolders.vdf, manifest Epic, .GamingRoot, registry).
3. Dấu hiệu bên trong thư mục (unins000.exe, steam_api64.dll, có .exe kèm .dll...).

Chỉ đọc, không ghi gì."""

from __future__ import annotations

import json
import os
import re
import sys
import tempfile
import threading
import time
from pathlib import Path
from typing import Iterable, Optional

IS_WINDOWS = sys.platform == "win32"

LIBRARY_DIR_NAMES = {
    "steamapps", "steamlibrary",
    "epic games", "epicgames",
    "gog games", "gog galaxy",
    "xboxgames", "windowsapps", "modifiablewindowsapps",
    "ea games", "origin games", "electronic arts",
    "ubisoft", "ubisoft games", "ubisoft game launcher",
    "riot games", "rockstar games", "battle.net", "amazon games", "hoyoplay",
    "program files", "program files (x86)",
}

# Thư mục save game: file .bak, .old bên trong là bản lưu dự phòng của game, không phải rác.
SAVE_DIR_NAMES = {"saved games", "my games", "savegames", "savedgames", "saves"}

_ENGINE_DATA_EXT = {".pak", ".assets", ".ucas", ".utoc", ".vpk", ".rpf", ".forge", ".wad", ".bdt", ".pck", ".cas",
                    ".bsa", ".ba2", ".psarc", ".bundle"}
_LIB_EXT = {".dll", ".pyd", ".ocx"}
_MARKER_FILES = {
    "steam_api.dll", "steam_api64.dll", "steam_appid.txt", "unityplayer.dll", "gameassembly.dll",
    "microsoftgame.config", "microsoftgame.xvc", "appxmanifest.xml", "uninstall.exe", "uninst.exe", "pyvenv.cfg",
    "eossdk-win64-shipping.dll", "galaxy64.dll", "uplay_install.manifest", "libraryfolder.vdf",
}
_MARKER_DIRS = {".egstore", "__installer", "_commonredist", "monobleedingedge"}
_MARKER_RE = re.compile(r"^(unins\d*\.(exe|dat)|goggame-\d+\.(info|id|dll))$")
# .exe đứng cạnh một trong các thư mục này thì coi là phần mềm.
_APP_SUBDIRS = {"engine", "binaries", "bin", "bin32", "bin64", "data", "content", "resources", "lib", "libs", "locales",
                "plugins", "_internal", "paks", "redist", "win64", "x64", "app"}
# Game để .exe, .dll trong thư mục con này (vd Hades II\\Ship): cả thư mục cha là của game.
_EXEC_SUBDIRS = {"ship", "bin", "bin32", "bin64", "binaries", "win32", "win64", "x64", "x86", "exec", "game"}
# Thư mục chứa lẫn lộn đủ thứ: bản thân nó không phải là phần mềm.
_GENERIC_NAMES = {"downloads", "desktop", "documents", "pictures", "videos", "music", "onedrive", "temp", "tmp",
                  "appdata", "local", "locallow", "roaming", "users", "home"}

_TTL = 60.0
_lock = threading.Lock()
_roots_cache: tuple[float, frozenset[str]] | None = None
_app_cache: dict[str, tuple[float, bool]] = {}
_real_cache: dict[str, tuple[float, str]] = {}


def norm(p: str | Path) -> str:
    s = os.path.normcase(os.path.abspath(str(p)))
    return s.rstrip("\\/") if len(s) > 3 else s


def ancestors(p: str) -> list[str]:
    """p và mọi thư mục cha, không gồm gốc ổ đĩa. p đã qua norm()."""
    out = []
    while True:
        parent = os.path.dirname(p)
        if parent == p:
            return out
        out.append(p)
        p = parent


def real_path(p: str) -> str:
    """Đường dẫn thật của p khi thư mục cha đi qua junction/symlink. Nhớ theo thư mục cho nhanh."""
    parent, name = os.path.split(p)
    now = time.monotonic()
    hit = _real_cache.get(parent)
    if not hit or now - hit[0] > _TTL:
        hit = _real_cache[parent] = (now, os.path.realpath(parent))
    return norm(os.path.join(hit[1], name))


def clear_cache() -> None:
    global _roots_cache
    with _lock:
        _roots_cache = None
        _app_cache.clear()
        _real_cache.clear()


# ---------- 2. Đường dẫn do launcher và Windows ghi lại ----------

def parse_library_vdf(text: str) -> list[str]:
    """Đường dẫn các thư viện trong libraryfolders.vdf (cả định dạng cũ: "1" "D:\\\\Steam")."""
    found = re.findall(r'"(?:path|\d+)"\s+"((?:[^"\\]|\\.)*)"', text, re.IGNORECASE)
    paths = [re.sub(r"\\(.)", r"\1", raw) for raw in found]
    # Trong khối "apps" cũng có cặp "số" "số" (ID game, dung lượng), không phải đường dẫn.
    return [p for p in paths if not p.isdigit() and ("\\" in p or "/" in p)]


def _read(path: Path) -> str:
    try:
        return path.read_text(encoding="utf-8-sig", errors="replace")
    except OSError:
        return ""


def steam_roots(clients: Iterable[str]) -> list[str]:
    out = []
    for client in clients:
        out.append(client)
        for sub in ("steamapps", "config"):
            for lib in parse_library_vdf(_read(Path(client) / sub / "libraryfolders.vdf")):
                out.append(os.path.join(lib, "steamapps"))
    return out


def epic_roots(data_dir: str | Path) -> list[str]:
    """data_dir: %PROGRAMDATA%\\Epic."""
    base = Path(data_dir)
    out = []
    try:
        manifests = list((base / "EpicGamesLauncher" / "Data" / "Manifests").glob("*.item"))
    except OSError:
        manifests = []
    for m in manifests:
        try:
            out.append(json.loads(_read(m))["InstallLocation"])
        except (ValueError, KeyError, TypeError):
            pass
    try:
        data = json.loads(_read(base / "UnrealEngineLauncher" / "LauncherInstalled.dat"))
        out += [x["InstallLocation"] for x in data["InstallationList"]]
    except (ValueError, KeyError, TypeError):
        pass
    return [p for p in out if isinstance(p, str)]


def xbox_roots(drive: str) -> list[str]:
    """Đọc <ổ>\\.GamingRoot: "RGBX", số thư mục (uint32), rồi các đường dẫn UTF-16 kết thúc bằng NUL."""
    try:
        raw = (Path(drive) / ".GamingRoot").read_bytes()
    except OSError:
        return []
    if raw[:4] != b"RGBX":
        return []
    names = raw[8:].decode("utf-16-le", errors="ignore").split("\0")
    return [os.path.join(drive, n.strip("\\/")) for n in names if n.strip("\\/")]


def _drives() -> list[str]:
    if not IS_WINDOWS:
        return []
    return [f"{c}:\\" for c in "ABCDEFGHIJKLMNOPQRSTUVWXYZ" if os.path.exists(f"{c}:\\")]


def _registry_values(hive, key: str, names: tuple[str, ...], subkeys: bool) -> list[str]:
    import winreg
    out = []
    # Đọc cả nhánh 64-bit lẫn 32-bit (WOW6432Node).
    for view in (winreg.KEY_WOW64_64KEY, winreg.KEY_WOW64_32KEY):
        try:
            root = winreg.OpenKey(hive, key, 0, winreg.KEY_READ | view)
        except OSError:
            continue
        with root:
            children = [""]
            if subkeys:
                try:
                    children = [winreg.EnumKey(root, i) for i in range(winreg.QueryInfoKey(root)[0])]
                except OSError:
                    children = []
            for child in children:
                try:
                    with winreg.OpenKey(root, child, 0, winreg.KEY_READ | view) as k:
                        for n in names:
                            try:
                                v = winreg.QueryValueEx(k, n)[0]
                            except OSError:
                                continue
                            if isinstance(v, str) and v.strip():
                                out.append(v)
                except OSError:
                    continue
    return out


def _discover() -> list[str]:
    if not IS_WINDOWS:
        return []
    import winreg
    lm, cu = winreg.HKEY_LOCAL_MACHINE, winreg.HKEY_CURRENT_USER
    clients = _registry_values(cu, r"Software\Valve\Steam", ("SteamPath",), False)
    clients += _registry_values(lm, r"SOFTWARE\Valve\Steam", ("InstallPath",), False)
    clients += [os.path.join(os.environ[v], "Steam") for v in ("PROGRAMFILES(X86)", "PROGRAMFILES") if os.environ.get(v)]
    out = steam_roots(dict.fromkeys(clients))
    out += epic_roots(os.path.join(os.environ.get("PROGRAMDATA", r"C:\ProgramData"), "Epic"))
    for drive in _drives():
        out += xbox_roots(drive)
    for key, names in (
        (r"SOFTWARE\GOG.com\Games", ("path",)),
        (r"SOFTWARE\Ubisoft\Launcher\Installs", ("InstallDir",)),
        (r"SOFTWARE\EA Games", ("Install Dir",)),
        (r"SOFTWARE\Electronic Arts", ("Install Dir",)),
        (r"SOFTWARE\Origin Games", ("Install Dir", "InstallDir")),
    ):
        out += _registry_values(lm, key, names, True)
    for hive in (lm, cu):
        out += _registry_values(hive, r"SOFTWARE\Microsoft\Windows\CurrentVersion\Uninstall",
                                ("InstallLocation", "Inno Setup: App Path"), True)
    return out


def _is_generic(d: str) -> bool:
    """d (đã norm) là gốc ổ, thư mục người dùng, Downloads, Temp...: không coi cả thư mục là phần mềm."""
    if os.path.dirname(d) == d or os.path.basename(d).lower() in _GENERIC_NAMES:
        return True
    return any(x == d or x.startswith(d + os.sep) for x in (norm(Path.home()), norm(tempfile.gettempdir())))


def usable_roots(raw: Iterable[str]) -> frozenset[str]:
    out = set()
    for p in raw:
        p = os.path.expandvars(p.strip().strip('"'))
        if not p or not os.path.isabs(p):
            continue
        n = norm(p)
        # Python có thể được cài thẳng vào D:\ : không vì thế mà khóa cả ổ.
        if not _is_generic(n):
            out.add(n)
    return frozenset(out)


def registered_roots() -> frozenset[str]:
    global _roots_cache
    with _lock:
        now = time.monotonic()
        if _roots_cache is None or now - _roots_cache[0] > _TTL:
            _roots_cache = (now, usable_roots(_discover()))
        return _roots_cache[1]


# ---------- 3. Dấu hiệu bên trong thư mục ----------

def looks_like_app(directory: str, files: Iterable[str], dirs: Iterable[str]) -> bool:
    """Đoán thư mục có phải phần mềm/game đã cài không, dựa vào tên các mục nằm ngay bên trong."""
    if _is_generic(norm(directory)):
        return False
    files = [f.lower() for f in files]
    dirs = {d.lower() for d in dirs}
    if dirs & _MARKER_DIRS or any(f in _MARKER_FILES or _MARKER_RE.match(f) for f in files):
        return True
    exts = [os.path.splitext(f)[1] for f in files]
    libs = sum(e in _LIB_EXT for e in exts)
    if libs >= 2:
        return True
    if ".exe" not in exts:
        return False
    return bool(libs or dirs & _APP_SUBDIRS or any(e in _ENGINE_DATA_EXT for e in exts)
                or any(d.endswith("_data") for d in dirs))


def _list(d: str) -> tuple[list[str], list[str]]:
    files: list[str] = []
    dirs: list[str] = []
    try:
        with os.scandir(d) as it:
            for e in it:
                (dirs if e.is_dir(follow_symlinks=False) else files).append(e.name)
    except OSError:
        pass
    return files, dirs


def is_app_dir(directory: str, files: Iterable[str], dirs: Iterable[str]) -> bool:
    """Như looks_like_app, nhưng nhìn thêm vào thư mục con chứa file chạy."""
    files, dirs = list(files), list(dirs)
    if looks_like_app(directory, files, dirs):
        return True
    if _is_generic(norm(directory)):
        return False
    subs = [os.path.join(directory, d) for d in dirs if d.lower() in _EXEC_SUBDIRS]
    return any(looks_like_app(s, *_list(s)) for s in subs)


def _is_app_dir(d: str) -> bool:
    now = time.monotonic()
    hit = _app_cache.get(d)
    if hit and now - hit[0] <= _TTL:
        return hit[1]
    res = is_app_dir(d, *_list(d))
    _app_cache[d] = (now, res)
    return res


# ---------- Kiểm tra ----------

def library_reason(path: str | Path) -> Optional[str]:
    """Lý do nếu path nằm trong (hoặc chính là) thư viện game, phần mềm đã đăng ký."""
    chain = ancestors(norm(path))
    if any(os.path.basename(d).lower() in LIBRARY_DIR_NAMES for d in chain):
        return "Nằm trong thư viện game hoặc thư mục phần mềm"
    if any(os.path.basename(d).lower() in SAVE_DIR_NAMES for d in chain):
        return "Nằm trong thư mục save game"
    roots = registered_roots()
    if any(d in roots for d in chain):
        return "Thuộc game hoặc phần mềm đã cài"
    return None


def contains_library(path: str | Path) -> bool:
    """path là thư mục cha của một thư viện game hay phần mềm đã đăng ký."""
    p = norm(path)
    return any(r.startswith(p + os.sep) for r in registered_roots())


def protected_reason(path: str | Path) -> Optional[str]:
    """Lý do không được đụng vào path, hoặc None. Gồm cả đoán theo dấu hiệu trong các thư mục cha."""
    why = library_reason(path)
    if why:
        return why
    if any(_is_app_dir(d) for d in ancestors(norm(path)) if os.path.isdir(d)):
        return "Nằm trong thư mục có vẻ là game hoặc phần mềm đã cài"
    return None
