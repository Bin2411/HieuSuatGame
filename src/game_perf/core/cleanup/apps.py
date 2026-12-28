"""Danh sách app đã cài: dung lượng, lần mở gần nhất, và gợi ý cái nào nên xem lại.

Chỉ đọc. App không tự gỡ gì: nút Gỡ mở đúng trình gỡ của chính phần mềm đó, người dùng bấm tiếp ở đó.
Thứ Windows, driver hoặc app khác cần thì luôn ở nhóm "Giữ", không bao giờ đề xuất gỡ.
"""

from __future__ import annotations

import codecs
import os
import re
import struct
import sys
import time
from dataclasses import dataclass
from datetime import datetime
from pathlib import Path
from typing import Iterable, Optional

UNINSTALL = r"SOFTWARE\Microsoft\Windows\CurrentVersion\Uninstall"
KEEP, USED, REVIEW, UNKNOWN = "keep", "used", "review", "unknown"
LABEL = {KEEP: "Giữ", USED: "Đang dùng", REVIEW: "Nên xem lại", UNKNOWN: "Chưa rõ"}

# Gỡ là hỏng máy hoặc hỏng app khác. Thà giữ thừa còn hơn đề xuất nhầm.
NEEDED = re.compile(
    r"visual c\+\+|\.net|asp\.net|windows (?:sdk|desktop|app|software|driver|assessment)|directx|webview|\bvulkan\b|openal|physx|\bxna\b|redistributable|runtime|"
    r"driver|chipset|\bnvidia\b|\bamd\b|radeon|ryzen|\bintel\b|realtek|mediatek|qualcomm|dolby|\bdts\b|nahimic|synaptics|precision touchpad|\brog\b|\basus\b|armoury|\bmsi\b|lenovo|legion|"
    r"dell|alienware|\bacer\b|nitro ?sense|predator|\bhp\b|omen|gigabyte|\baorus\b|razer synapse|logitech|corsair|steelseries|"
    r"microsoft (?:edge|update|visual|onedrive|gameinput|365|office)|gameinput|\boffice\b|anti-?virus|anti-?cheat|easyanticheat|battleye|vanguard|"
    r"\bpython\b|\bgit\b|node\.js|\bjava\b|\bjdk\b|\bjre\b|claude|ollama|cloudflare|unikey|evkey", re.I)
LAUNCHER = re.compile(r"^(?:steam|epic games launcher|ea app|ubisoft connect|gog galaxy|battle\.net|riot client|xbox|hoyoplay|gryphlink|wuthering waves launcher)$", re.I)
# Loại phần mềm mà nơi có thẩm quyền khuyên không cần. (mẫu tên, lý do, nguồn)
KNOWN = (
    (re.compile(r"driver (?:booster|easy|updater|genius|reviver)|driverpack|\bslimdrivers\b", re.I), "Windows Update và hãng máy đã lo driver. Loại app này dễ cài nhầm driver.",
     "https://support.microsoft.com/windows/update-drivers-through-device-manager-in-windows-ec62f46c-ff14-c91d-eead-d7126dc1f7b6"),
    (re.compile(r"registry (?:cleaner|mechanic|booster)|advanced systemcare|pc (?:cleaner|optimizer|speed|accelerat)|reimage|restoro|fortect|wise registry", re.I), "Microsoft không hỗ trợ phần mềm dọn registry, có thể làm Windows lỗi.",
     "https://support.microsoft.com/topic/microsoft-support-policy-for-the-use-of-registry-cleaning-utilities-0485f4df-9520-3691-2461-7b0fd54e8b3a"),
    (re.compile(r"adobe flash|shockwave|silverlight", re.I), "Đã ngừng hỗ trợ, để lại là lỗ hổng bảo mật.", "https://www.adobe.com/products/flashplayer/end-of-life.html"),
)


@dataclass
class App:
    name: str
    publisher: str = ""
    version: str = ""
    folder: str = ""
    size: Optional[int] = None
    installed: Optional[float] = None       # epoch
    used: Optional[float] = None
    running: bool = False
    uninstall: str = ""
    steam: str = ""                         # mã game trên Steam
    touched: Optional[float] = None         # lần cuối có chương trình nào đọc file chạy của app: lần dùng thật không thể muộn hơn
    group: str = UNKNOWN
    why: str = ""
    source: str = ""


# ---------- đọc Windows ----------
def _installed() -> list[App]:
    import winreg
    out, seen = [], set()
    for hive, view in ((winreg.HKEY_LOCAL_MACHINE, winreg.KEY_WOW64_64KEY), (winreg.HKEY_LOCAL_MACHINE, winreg.KEY_WOW64_32KEY), (winreg.HKEY_CURRENT_USER, 0)):
        try:
            root = winreg.OpenKey(hive, UNINSTALL, 0, winreg.KEY_READ | view)
        except OSError:
            continue
        with root:
            for i in range(winreg.QueryInfoKey(root)[0]):
                try:
                    sub = winreg.EnumKey(root, i)
                    with winreg.OpenKey(root, sub) as k:
                        v = {n: x for n, x, _ in (winreg.EnumValue(k, j) for j in range(winreg.QueryInfoKey(k)[1]))}
                except OSError:
                    continue
                name = str(v.get("DisplayName") or "").strip()
                if not name or v.get("SystemComponent") == 1 or v.get("ParentKeyName") or v.get("ReleaseType") in ("Update", "Hotfix", "Security Update"):
                    continue
                if (key := (name.lower(), str(v.get("DisplayVersion")))) in seen:
                    continue
                seen.add(key)
                icon = str(v.get("DisplayIcon") or "").strip('"').rpartition(",")[0] or str(v.get("DisplayIcon") or "").strip('"')
                folder = str(v.get("InstallLocation") or "").strip('" ') or (os.path.dirname(icon) if icon.lower().endswith(".exe") else "")
                size = v.get("EstimatedSize")
                out.append(App(name, str(v.get("Publisher") or ""), str(v.get("DisplayVersion") or ""), folder, int(size) * 1024 if isinstance(size, int) and size else None,
                               _day(str(v.get("InstallDate") or "")), uninstall=str(v.get("UninstallString") or ""), steam=sub[10:] if re.fullmatch(r"Steam App \d+", sub) else ""))
    return out


def _day(text: str) -> Optional[float]:
    try:
        return datetime.strptime(text, "%Y%m%d").timestamp()
    except (ValueError, OSError):
        return None


def parse_assist(name: str, data: bytes) -> tuple[str, Optional[float]]:
    """Một dòng UserAssist: tên mã hóa ROT13, thời điểm mở gần nhất ở byte 60."""
    path = codecs.decode(name, "rot13")
    if len(data) < 68:
        return path, None
    ticks = struct.unpack_from("<Q", data, 60)[0]
    when = ticks / 1e7 - 11644473600
    return path, when if 946684800 < when < time.time() + 86400 else None


def _opened() -> dict[str, float]:
    """Đường dẫn file chạy (chữ thường) -> lần mở gần nhất, theo ghi nhận của Windows."""
    import winreg
    known = {"{6d809377-6af0-444b-8957-a3773f02200e}": os.environ.get("PROGRAMFILES", ""), "{7c5a40ef-a0fb-4bfc-874a-c0f2e0b9fa8e}": os.environ.get("PROGRAMFILES(X86)", ""),
             "{f38bf404-1d43-42f2-9305-67de0b28fc23}": os.environ.get("WINDIR", ""), "{1ac14e77-02e7-4e5d-b744-2eb1ae5198b7}": os.path.join(os.environ.get("WINDIR", ""), "System32")}
    out: dict[str, float] = {}
    try:
        root = winreg.OpenKey(winreg.HKEY_CURRENT_USER, r"Software\Microsoft\Windows\CurrentVersion\Explorer\UserAssist")
    except OSError:
        return out
    with root:
        for i in range(winreg.QueryInfoKey(root)[0]):
            try:
                with winreg.OpenKey(root, winreg.EnumKey(root, i) + r"\Count") as k:
                    for j in range(winreg.QueryInfoKey(k)[1]):
                        n, data, kind = winreg.EnumValue(k, j)
                        if kind != winreg.REG_BINARY:
                            continue
                        path, when = parse_assist(n, data)
                        if when:
                            path = re.sub(r"^\{[0-9a-fA-F-]{36}\}", lambda m: known.get(m[0].lower(), m[0]), path).lower()
                            out[path] = max(when, out.get(path, 0))
            except OSError:
                continue
    return out


def _running() -> set[str]:
    import psutil
    return {p.info["exe"].lower() for p in psutil.process_iter(["exe"]) if p.info["exe"]}


def steam_played(client: str | Path) -> dict[str, float]:
    """Mã game -> lần chơi gần nhất, gộp mọi tài khoản Steam từng đăng nhập trên máy."""
    out: dict[str, float] = {}
    for f in Path(client).glob("userdata/*/config/localconfig.vdf"):
        try:
            text = f.read_text(encoding="utf-8", errors="replace")
        except OSError:
            continue
        for app, body in re.findall(r'"(\d+)"\s*\{([^{}]*)', text):
            if (m := re.search(r'"LastPlayed"\s+"(\d+)"', body)) and int(m[1]) > 0:
                out[app] = max(out.get(app, 0), float(m[1]))
    return out


def _steam_client() -> str:
    import winreg
    try:
        with winreg.OpenKey(winreg.HKEY_CURRENT_USER, r"Software\Valve\Steam") as k:
            return str(winreg.QueryValueEx(k, "SteamPath")[0])
    except OSError:
        return ""


def touched(folder: str, limit: int = 400) -> Optional[float]:
    """Lần đọc gần nhất của các file .exe trong thư mục (sâu 2 cấp). Windows và phần mềm diệt virus cũng đọc file,
    nên số mới không nói lên gì; số cũ thì chắc chắn từ đó tới nay chưa mở."""
    best, seen, base = None, 0, folder.rstrip("\\/")
    for root, dirs, files in os.walk(base):
        if root[len(base):].count(os.sep) >= 2:
            dirs.clear()
        for f in files:
            if f.lower().endswith(".exe") and not re.search(r"unins|setup|crash|update|redist", f, re.I):
                try:
                    t = os.stat(os.path.join(root, f)).st_atime
                except OSError:
                    continue
                best, seen = max(best or 0, t), seen + 1
        if seen > limit:
            break
    return best


def folder_size(folder: str, stop_after: float = 4.0) -> Optional[int]:
    total, end = 0, time.monotonic() + stop_after
    for root, _d, files in os.walk(folder):
        for f in files:
            try:
                total += os.stat(os.path.join(root, f), follow_symlinks=False).st_size
            except OSError:
                pass
        if time.monotonic() > end:
            return None
    return total or None


# ---------- phân loại ----------
def _words(name: str) -> str:
    return " ".join(re.sub(r"\(.*?\)|\bversion\b|\bv?\d+(?:\.\d+)+\b|[^a-z0-9]+", " ", name.lower()).split())


def last_used(app: App, opened: dict[str, float]) -> Optional[float]:
    """Theo thư mục cài. Không biết thư mục thì so tên file chạy hoặc lối tắt với tên app."""
    base = os.path.normcase(app.folder.rstrip("\\/")) + "\\" if len(app.folder) > 4 else ""
    name = _words(app.name)
    hits = [t for p, t in opened.items() if base and p.startswith(base) or len(name) > 3 and _words(os.path.splitext(p.replace("\\", "/").rpartition("/")[2])[0]) == name]
    return max(hits) if hits else None


def judge(app: App, now: float, stale_days: int = 180, tracked: bool = True) -> App:
    """tracked: Windows có ghi nhận app đã mở không. Không ghi nhận thì "không thấy lần mở nào" chẳng có nghĩa gì."""
    known = next((k for k in KNOWN if k[0].search(app.name)), None)
    days = lambda t: int((now - t) / 86400)  # noqa: E731
    if known:
        app.group, app.why, app.source = REVIEW, known[1], known[2]
    elif NEEDED.search(app.name) or re.search(r"^microsoft\b", app.publisher, re.I):
        app.group, app.why = KEEP, "Windows, thiết bị hoặc app khác cần tới."
    elif LAUNCHER.match(app.name):
        app.group, app.why = KEEP, "Trình mở game: gỡ có thể mất cả game đã tải."
    elif app.running:
        app.group, app.why = USED, "Đang chạy."
    elif app.used and days(app.used) <= stale_days:
        app.group, app.why = USED, f"{'Chơi' if app.steam else 'Mở'} {days(app.used)} ngày trước." if days(app.used) else "Mới dùng hôm nay."
    elif app.used:
        app.group, app.why = REVIEW, f"Đã {days(app.used)} ngày không {'chơi' if app.steam else 'mở'}."
    elif app.touched and days(app.touched) > stale_days:
        app.group, app.why = REVIEW, f"Ít nhất {days(app.touched)} ngày không mở."
    elif tracked and app.installed and days(app.installed) > stale_days:
        app.group, app.why = REVIEW, f"Cài {days(app.installed)} ngày, Windows không ghi nhận lần mở nào."
    else:
        app.why = "Không biết lần mở gần nhất. Tự xem bạn còn cần không."
    return app


def scan(progress=lambda p, t: None, stale_days: int = 180) -> list[App]:
    if sys.platform != "win32":
        return []
    progress(5, "Đang đọc danh sách app")
    found, opened, live, now, played = _installed(), _opened(), _running(), time.time(), steam_played(_steam_client() or "?")
    for i, a in enumerate(found):
        progress(10 + int(85 * i / max(1, len(found))), a.name[:50])
        inside = os.path.normcase(a.folder.rstrip("\\/")) + "\\" if len(a.folder) > 4 else ""
        a.running = bool(inside) and any(p.startswith(inside) for p in live)
        a.used = played.get(a.steam) if a.steam else last_used(a, opened)
        if inside and not a.used and not a.running:
            a.touched = touched(a.folder)
        if a.size is None and inside and Path(a.folder).is_dir():
            a.size = folder_size(a.folder)
        judge(a, now, stale_days, bool(opened))
    return sort(companions(found))


def companions(apps: list[App]) -> list[App]:
    """Phần đi kèm một phần mềm lớn đang dùng của cùng hãng (vd các gói Autodesk đi với AutoCAD) thì giữ. Game thì xét riêng từng game."""
    main = {_maker(a): a for a in sorted(apps, key=lambda a: a.size or 0) if a.group == USED and not a.steam and _maker(a)}
    for a in apps:
        boss = main.get(_maker(a))
        if a.group in (REVIEW, UNKNOWN) and not a.steam and not a.source and boss and boss is not a and (a.size or 0) < (boss.size or 0):
            a.group, a.why = KEEP, f"Đi kèm {boss.name}, app bạn đang dùng."
    return apps


def _maker(a: App) -> str:
    return re.sub(r"[^a-z0-9 ]", "", a.publisher.lower()).split(" ")[0] if a.publisher else ""


def sort(apps: Iterable[App]) -> list[App]:
    order = {REVIEW: 0, UNKNOWN: 1, USED: 2, KEEP: 3}
    return sorted(apps, key=lambda a: (order[a.group], -(a.size or 0), a.name.lower()))
