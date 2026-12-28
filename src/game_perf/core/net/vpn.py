"""VPN: Cloudflare WARP (hết bị chặn, không chọn được vùng) và WireGuard (chọn vùng theo file cấu hình của bạn).

App không tự dựng giao thức VPN: chỉ điều khiển hai chương trình chính hãng đã cài. Khóa riêng nằm trong file .conf của bạn,
app chỉ nhớ đường dẫn, không chép và không ghi khóa ra đâu.
"""

from __future__ import annotations

import os
import re
import urllib.request
from dataclasses import dataclass
from pathlib import Path

from game_perf.core.net.fix import elevated
from game_perf.core.util import run_hidden

WARP_PAGE = "https://one.one.one.one"
WG_PAGE = "https://www.wireguard.com/install/"
PROTON_PAGE = "https://protonvpn.com/support/wireguard-configurations"
NAME = re.compile(r"^[A-Za-z0-9_=+.-]{1,32}$")          # quy định tên của WireGuard


def _find(*parts: str) -> Path | None:
    p = Path(os.environ.get("PROGRAMFILES", r"C:\Program Files"), *parts)
    return p if p.is_file() else None


def warp_exe() -> Path | None:
    return _find("Cloudflare", "Cloudflare WARP", "warp-cli.exe")


def wg_exe() -> Path | None:
    return _find("WireGuard", "wireguard.exe")


def warp_state() -> str:
    """on | off | busy | none (chưa cài)."""
    exe = warp_exe()
    if exe is None:
        return "none"
    try:
        text = run_hidden([str(exe), "status"], 10).stdout
    except Exception:           # dịch vụ WARP đang treo
        return "off"
    return "on" if re.search(r"\bConnected\b", text) else "busy" if "Connecting" in text else "off"


def warp(on: bool) -> str:
    exe = warp_exe()
    if exe is None:
        raise OSError("Máy chưa cài Cloudflare WARP.")
    r = run_hidden([str(exe), "connect" if on else "disconnect"], 20)
    if r.returncode:
        raise OSError("WARP không nhận lệnh. Mở app Cloudflare WARP xem có báo gì không.")
    return "Đã bật WARP." if on else "Đã tắt WARP."


# ---------- WireGuard ----------
@dataclass
class Conf:
    name: str
    path: str
    server: str
    ok: bool = True
    why: str = ""


def read_conf(path: str | Path) -> Conf:
    """Xem file có đúng là cấu hình WireGuard không. Không giữ lại khóa."""
    p = Path(path)
    try:
        if p.stat().st_size > 64 * 1024:
            raise ValueError("File quá lớn, không phải cấu hình WireGuard.")
        text = p.read_text(encoding="utf-8-sig")
    except (OSError, UnicodeDecodeError):
        return Conf(p.stem, str(p), "", False, "Không đọc được file.")
    except ValueError as e:
        return Conf(p.stem, str(p), "", False, str(e))
    keys = {k.lower(): v.strip() for k, v in re.findall(r"^\s*(\w+)\s*=\s*(.+?)\s*$", text, re.M)}
    end = keys.get("endpoint", "")
    why = ("Thiếu phần [Interface] hoặc [Peer]." if not re.search(r"^\s*\[Interface\]", text, re.M | re.I) or not re.search(r"^\s*\[Peer\]", text, re.M | re.I) else
           "Thiếu khóa hoặc địa chỉ máy chủ." if not (keys.get("privatekey") and keys.get("publickey") and end) else
           "File có lệnh tự chạy (PostUp, PreUp...). App không dùng loại này." if any(k in keys for k in ("preup", "postup", "predown", "postdown")) else
           "Đổi tên file ngắn hơn 32 ký tự, chỉ gồm chữ không dấu, số và - _ ." if not NAME.match(p.stem) else "")
    return Conf(p.stem, str(p), end.rpartition(":")[0], not why, why)


def running() -> list[str]:
    """Tên các đường WireGuard đang bật."""
    try:
        text = run_hidden(["sc", "query", "type=", "service", "state=", "active"], 15).stdout
    except Exception:
        return []
    return re.findall(r"WireGuardTunnel\$([A-Za-z0-9_=+.-]+)", text)


def up(conf: Conf) -> str:
    if wg_exe() is None:
        raise OSError("Máy chưa cài WireGuard.")
    now = read_conf(conf.path)          # file có thể đã đổi từ lúc thêm
    if not now.ok:
        raise OSError(now.why)
    path = re.sub("(['\u2018-\u201b])", r"\1\1", str(Path(now.path).resolve()))          # PowerShell coi cả nháy cong là dấu nháy
    old = "; ".join(f"& '{wg_exe()}' /uninstalltunnelservice {n}" for n in running())
    elevated((old + "; Start-Sleep 2; " if old else "") + f"$p = Start-Process '{wg_exe()}' -ArgumentList '/installtunnelservice','\"{path}\"' -Wait -PassThru; if ($p.ExitCode) {{ throw 'x' }}")
    return f"Đã bật {now.name}."


def down(name: str) -> str:
    if not NAME.match(name):
        raise OSError("Tên không hợp lệ.")
    elevated(f"$p = Start-Process '{wg_exe()}' -ArgumentList '/uninstalltunnelservice','{name}' -Wait -PassThru; if ($p.ExitCode) {{ throw 'x' }}")
    return f"Đã tắt {name}."


def active() -> str:
    """Tên VPN đang bật, rỗng nếu không có."""
    wg = running()
    return f"WireGuard {wg[0]}" if wg else "WARP" if warp_state() == "on" else ""


def region() -> str:
    """Mã nước mà các trang web đang thấy, vd. VN. Rỗng nếu không hỏi được."""
    try:
        with urllib.request.urlopen(urllib.request.Request("https://www.cloudflare.com/cdn-cgi/trace", headers={"User-Agent": "HieuSuatGame"}), timeout=8) as r:
            m = re.search(r"^loc=(\w\w)$", r.read(4096).decode(), re.M)
    except (OSError, ValueError):
        return ""
    return m[1] if m else ""
