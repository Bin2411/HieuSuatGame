"""Sửa lỗi mạng. Mỗi việc chỉ chạy khi người dùng bấm và xác nhận. DNS cũ được ghi lại để trả về."""

from __future__ import annotations

import base64
import json

from game_perf.core.net import probe
from game_perf.core.paths import data_dir
from game_perf.core.util import run_hidden

DOH = {"1.1.1.1": "https://cloudflare-dns.com/dns-query", "1.0.0.1": "https://cloudflare-dns.com/dns-query", "8.8.8.8": "https://dns.google/dns-query",
       "8.8.4.4": "https://dns.google/dns-query", "9.9.9.9": "https://dns.quad9.net/dns-query", "149.112.112.112": "https://dns.quad9.net/dns-query"}
CANCELLED = "Bạn chưa cho quyền quản trị nên chưa đổi gì."


def _old_file():
    return data_dir() / "dns_cu.json"


def elevated(script: str) -> None:
    """Chạy đoạn PowerShell bằng quyền quản trị, Windows sẽ hỏi. Lỗi thì ném OSError."""
    inner = base64.b64encode(("$ErrorActionPreference='Stop'; try { " + script + "; exit 0 } catch { exit 7 }").encode("utf-16-le")).decode()
    outer = ("try { $p = Start-Process powershell -Verb RunAs -WindowStyle Hidden -Wait -PassThru -ArgumentList '-NoProfile','-NonInteractive','-EncodedCommand','"
             + inner + "'; exit $p.ExitCode } catch { exit 5 }")
    code = run_hidden(["powershell", "-NoProfile", "-NonInteractive", "-Command", outer], 180).returncode
    if code == 5:
        raise OSError(CANCELLED)
    if code:
        raise OSError("Windows không cho đổi. Thử lại, hoặc khởi động lại máy rồi làm lại.")


def flush() -> str:
    if run_hidden(["ipconfig", "/flushdns"], 20).returncode:
        raise OSError("Không xóa được bộ nhớ DNS.")
    return "Đã xóa bộ nhớ DNS."


def dns_script(index: int, servers: tuple[str, ...]) -> str:
    """Đổi DNS của một card và bật mã hóa, để nhà mạng không xen vào câu trả lời được."""
    doh = "; ".join(f"netsh dnsclient add encryption server={s} dohtemplate={DOH[s]} autoupgrade=yes udpfallback=no | Out-Null" for s in servers)
    return f"{doh}; Set-DnsClientServerAddress -InterfaceIndex {int(index)} -ServerAddresses {','.join(repr(s) for s in servers)}; Clear-DnsClientCache"


def set_dns(card: probe.Adapter, name: str) -> str:
    servers = probe.RESOLVERS[name]
    if not _old_file().exists():            # chỉ nhớ bản gốc đầu tiên
        _old_file().write_text(json.dumps({"index": card.index, "card": card.name, "dns": card.dns}, ensure_ascii=False), encoding="utf-8")
    try:
        elevated(dns_script(card.index, servers))
    except OSError:
        if set(card.dns).isdisjoint(servers):
            _old_file().unlink(missing_ok=True)
        raise
    return f"Đã đổi DNS sang {name}, có mã hóa. Muốn quay lại thì bấm \"Trả DNS về như cũ\"."


def can_restore() -> bool:
    return _old_file().exists()


def restore_dns() -> str:
    """Trả về tự động (modem cấp). DNS người dùng từng tự đặt thì đặt lại đúng số cũ."""
    try:
        old = json.loads(_old_file().read_text(encoding="utf-8"))
        index = int(old["index"])
        servers = [s for s in old["dns"] if probe.socket.inet_aton(s)]
    except (OSError, ValueError, KeyError, TypeError):
        raise OSError("Không có DNS cũ để trả về.") from None
    static = probe.powershell(f"(Get-ItemProperty -Path ('HKLM:\\SYSTEM\\CurrentControlSet\\Services\\Tcpip\\Parameters\\Interfaces\\' + (Get-NetAdapter -InterfaceIndex {index}).InterfaceGuid)).DhcpNameServer", 20).split()
    auto = not servers or set(servers) <= set(static)
    elevated((f"Set-DnsClientServerAddress -InterfaceIndex {index} -ResetServerAddresses" if auto else
              f"Set-DnsClientServerAddress -InterfaceIndex {index} -ServerAddresses {','.join(repr(s) for s in servers)}") + "; Clear-DnsClientCache")
    _old_file().unlink(missing_ok=True)
    return "Đã trả DNS về như cũ."


def renew() -> str:
    elevated("ipconfig /release | Out-Null; ipconfig /renew | Out-Null; ipconfig /flushdns | Out-Null")
    return "Đã xin lại địa chỉ mạng."


def reset_stack() -> str:
    elevated("netsh winsock reset | Out-Null; netsh int ip reset | Out-Null; ipconfig /flushdns | Out-Null")
    return "Đã đặt lại phần mạng của Windows. Khởi động lại máy để có tác dụng."
