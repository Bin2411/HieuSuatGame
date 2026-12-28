"""Đo đường truyền. Chỉ đọc và gửi gói đo, không đổi gì trên máy."""

from __future__ import annotations

import ctypes
import ipaddress
import json
import os
import re
import socket
import ssl
import statistics
import struct
import sys
import threading
import time
import urllib.request
from concurrent.futures import ThreadPoolExecutor
from dataclasses import dataclass, field
from typing import Callable, Optional

from game_perf.core.util import powershell, run_hidden

AGENT = "HieuSuatGame"
RESOLVERS = {"Cloudflare": ("1.1.1.1", "1.0.0.1"), "Google": ("8.8.8.8", "8.8.4.4"), "Quad9": ("9.9.9.9", "149.112.112.112")}
# Trung tâm dữ liệu AWS ở các vùng hay đặt máy chủ game: đo tới đây để biết độ trễ gần đúng của từng vùng.
REGIONS = {"Singapore": "dynamodb.ap-southeast-1.amazonaws.com", "Hồng Kông": "dynamodb.ap-east-1.amazonaws.com", "Nhật Bản": "dynamodb.ap-northeast-1.amazonaws.com",
           "Hàn Quốc": "dynamodb.ap-northeast-2.amazonaws.com", "Mỹ (bờ Tây)": "dynamodb.us-west-2.amazonaws.com", "Châu Âu (Đức)": "dynamodb.eu-central-1.amazonaws.com"}
SITES = {"Steam: cửa hàng": "store.steampowered.com", "Steam: cộng đồng": "steamcommunity.com", "Steam: đăng nhập": "api.steampowered.com", "Steam: ảnh, tải game": "cdn.akamai.steamstatic.com",
         "Epic Games": "store.epicgames.com", "Discord": "discord.com", "GitHub": "github.com"}


# ---------- card mạng ----------
@dataclass
class Adapter:
    name: str
    index: int
    gateway: str
    dns: list[str]
    speed: str = ""
    wifi: bool = False
    signal: Optional[int] = None        # phần trăm
    band: str = ""


def parse_adapters(raw: str) -> list[Adapter]:
    try:
        rows = json.loads(raw or "[]")
    except ValueError:
        return []
    rows = rows if isinstance(rows, list) else [rows]
    out = []
    for r in rows:
        dns = r.get("Dns") or []
        out.append(Adapter(r["Name"], int(r["Index"]), r.get("Gateway") or "", [dns] if isinstance(dns, str) else list(dns), r.get("Speed") or "", bool(r.get("Wifi"))))
    return out


def parse_wlan(text: str) -> tuple[Optional[int], str]:
    """(tín hiệu %, băng tần) từ netsh. Nhận theo dạng số nên không phụ thuộc ngôn ngữ Windows."""
    sig = re.search(r":\s*(\d{1,3})%", text)
    band = re.search(r":\s*(2[.,]4|5|6) GHz", text)
    return (min(100, int(sig[1])) if sig else None), (f"{band[1].replace(',', '.')} GHz" if band else "")


def adapters() -> list[Adapter]:
    """Card mạng thật đang nối ra ngoài (không kể VPN)."""
    if sys.platform != "win32":
        return []
    raw = powershell("[Console]::OutputEncoding=[Text.Encoding]::UTF8; @(Get-NetIPConfiguration | Where-Object { $_.IPv4DefaultGateway -and $_.NetAdapter.HardwareInterface } | ForEach-Object { [pscustomobject]@{"
                     "Name=$_.InterfaceAlias; Index=$_.InterfaceIndex; Gateway=@($_.IPv4DefaultGateway)[0].NextHop; Speed=$_.NetAdapter.LinkSpeed; Wifi=($_.NetAdapter.NdisPhysicalMedium -eq 9);"
                     "Dns=@((Get-DnsClientServerAddress -InterfaceIndex $_.InterfaceIndex -AddressFamily IPv4).ServerAddresses) } }) | ConvertTo-Json -Compress", 30)
    out = parse_adapters(raw)
    if any(a.wifi for a in out):
        sig, band = parse_wlan(run_hidden(["netsh", "wlan", "show", "interfaces"], 10).stdout)
        for a in out:
            if a.wifi:
                a.signal, a.band = sig, band
    return out


# ---------- ping ----------
@dataclass
class Ping:
    times: list[Optional[float]] = field(default_factory=list)      # ms, None là mất gói

    @property
    def got(self) -> list[float]:
        return [t for t in self.times if t is not None]

    @property
    def avg(self) -> Optional[float]:
        return statistics.fmean(self.got) if self.got else None

    @property
    def jitter(self) -> Optional[float]:
        """Trung bình chênh lệch giữa hai gói liền nhau."""
        g = self.got
        return statistics.fmean(abs(a - b) for a, b in zip(g, g[1:])) if len(g) > 1 else None

    @property
    def loss(self) -> Optional[float]:
        return 100 * (len(self.times) - len(self.got)) / len(self.times) if self.times else None


class _Reply(ctypes.Structure):
    _fields_ = [("address", ctypes.c_uint32), ("status", ctypes.c_uint32), ("rtt", ctypes.c_uint32), ("size", ctypes.c_uint16), ("reserved", ctypes.c_uint16),
                ("data", ctypes.c_void_p), ("options", ctypes.c_byte * 16)]


def ping(ip: str, count: int = 20, gap: float = 0.1, timeout: int = 1000, stop: Callable[[], bool] = lambda: False) -> Ping:
    """ICMP qua iphlpapi, không cần quyền quản trị."""
    out = Ping()
    api = ctypes.WinDLL("iphlpapi")
    api.IcmpCreateFile.restype = ctypes.c_void_p
    api.IcmpSendEcho.argtypes = [ctypes.c_void_p, ctypes.c_uint32, ctypes.c_char_p, ctypes.c_uint16, ctypes.c_void_p, ctypes.c_void_p, ctypes.c_uint32, ctypes.c_uint32]
    api.IcmpCloseHandle.argtypes = [ctypes.c_void_p]
    h = api.IcmpCreateFile()
    try:
        to, data, buf = struct.unpack("<I", socket.inet_aton(ip))[0], b"hieusuatgame-ping-0123456789abcd", ctypes.create_string_buffer(256)
        for _ in range(count):
            if stop():
                break
            t = time.perf_counter()
            n = api.IcmpSendEcho(h, to, data, len(data), None, buf, len(buf), timeout)
            took = (time.perf_counter() - t) * 1000
            r = _Reply.from_buffer(buf)
            out.times.append(took if n and r.status == 0 else None)
            time.sleep(max(0.0, gap - took / 1000))
    finally:
        api.IcmpCloseHandle(h)
    return out


def tcp_ms(host: str, port: int = 443, tries: int = 3) -> Optional[float]:
    best = None
    try:
        addr = socket.getaddrinfo(host, port, socket.AF_INET, socket.SOCK_STREAM)[0][4]
    except OSError:
        return None
    for _ in range(tries):
        t = time.perf_counter()
        try:
            with socket.create_connection(addr, 3):
                ms = (time.perf_counter() - t) * 1000
                best = ms if best is None else min(best, ms)
        except OSError:
            pass
    return best


# ---------- DNS ----------
def dns_query(host: str, number: int) -> bytes:
    return struct.pack(">HHHHHH", number, 0x0100, 1, 0, 0, 0) + b"".join(bytes([len(p)]) + p.encode() for p in host.split(".")) + b"\0" + struct.pack(">HH", 1, 1)


def dns_ms(server: str, host: str, timeout: float = 1.5) -> Optional[float]:
    number = int.from_bytes(os.urandom(2), "big")
    try:
        with socket.socket(socket.AF_INET, socket.SOCK_DGRAM) as s:
            s.settimeout(timeout)
            t = time.perf_counter()
            s.sendto(dns_query(host, number), (server, 53))
            while True:
                raw, who = s.recvfrom(2048)
                if who[0] == server and raw[:2] == struct.pack(">H", number):
                    return (time.perf_counter() - t) * 1000
    except OSError:
        return None


def dns_speed(server: str, hosts: tuple[str, ...] = ("www.google.com", "store.steampowered.com", "www.youtube.com", "discord.com", "www.wikipedia.org")) -> tuple[Optional[float], int]:
    """(thời gian giữa, số lần không trả lời)."""
    got = [dns_ms(server, h) for h in hosts for _ in range(2)]
    ok = [x for x in got if x is not None]
    return (statistics.median(ok) if ok else None), len(got) - len(ok)


def true_ips(host: str) -> list[str]:
    """Hỏi địa chỉ thật qua HTTPS tới 1.1.1.1, nhà mạng không xen vào được."""
    req = urllib.request.Request(f"https://1.1.1.1/dns-query?name={host}&type=A", headers={"accept": "application/dns-json", "User-Agent": AGENT})
    try:
        with urllib.request.urlopen(req, timeout=6) as r:
            return [a["data"] for a in json.loads(r.read(65536)).get("Answer", []) if a.get("type") == 1]
    except (OSError, ValueError):
        return []


# ---------- trang có bị chặn không ----------
OK, DNS, SNI, DOWN = "ok", "dns", "sni", "down"


def tls(ip: str, name: str, timeout: float = 5) -> str:
    """"" nếu bắt tay được đúng chứng chỉ, không thì lý do: tcp | tls | cert."""
    try:
        raw = socket.create_connection((ip, 443), timeout)
    except OSError:
        return "tcp"
    try:
        with raw, ssl.create_default_context().wrap_socket(raw, server_hostname=name):
            return ""
    except ssl.SSLCertVerificationError:
        return "cert"
    except (OSError, ssl.SSLError):
        return "tls"


def judge(ips: list[str], real: list[str], shake: Callable[[str], str]) -> str:
    """Kiểu chặn. ips: địa chỉ máy đang nhận được, real: địa chỉ thật, shake(ip): kết quả tls().

    - dns: máy nhận địa chỉ sai hoặc không có, nhưng vào bằng địa chỉ thật thì được. Đổi DNS là hết.
    - sni: địa chỉ thật cũng bị cắt ngay lúc bắt tay. Đổi DNS không ăn thua, cần WARP hoặc VPN.
    - down: không nối được tới đâu cả (mất mạng, hoặc trang đang sập).
    """
    fake = [i for i in ips if ipaddress.ip_address(i).is_private or ipaddress.ip_address(i).is_loopback or ipaddress.ip_address(i).is_unspecified]
    first = shake(ips[0]) if ips and not fake else "dns"
    if not first:
        return OK
    others = [shake(i) for i in real[:2]]
    if "" in others:
        return DNS
    if "tls" in [first, *others]:
        return SNI
    return DOWN if not real or all(x == "tcp" for x in others) else SNI


def site(host: str) -> str:
    try:
        ips = list(dict.fromkeys(a[4][0] for a in socket.getaddrinfo(host, 443, socket.AF_INET, socket.SOCK_STREAM)))
    except OSError:
        ips = []
    if ips and not tls(ips[0], host):
        return OK
    return judge(ips, true_ips(host), lambda ip: tls(ip, host))


# ---------- tốc độ ----------
SPEED = "https://speed.cloudflare.com"


def speed(progress: Callable[[int, str], None] = lambda p, t: None, seconds: float = 6, streams: int = 4) -> tuple[Optional[float], Optional[float], Optional[float]]:
    """(tải xuống Mbps, tải lên Mbps, ping lúc đang tải ms). Dừng theo giờ nên mạng chậm cũng không đợi lâu."""
    def run(work: Callable[[threading.Event, list[int]], None], label: str, at: int) -> tuple[float, Ping]:
        end, count, p = threading.Event(), [0] * streams, Ping()
        with ThreadPoolExecutor(streams + 1) as ex:
            jobs = [ex.submit(work, end, count, i) for i in range(streams)]
            loaded = ex.submit(ping, "1.1.1.1", int(seconds / 0.25), 0.25, 1000, end.is_set)
            time.sleep(1)                       # bỏ giây đầu lúc đường truyền còn đang tăng tốc
            start, t0 = sum(count), time.perf_counter()
            while time.perf_counter() - t0 < seconds - 1 and not all(j.done() for j in jobs):
                time.sleep(0.2)
                progress(at + int(45 * (time.perf_counter() - t0) / seconds), label)
            got, took = sum(count) - start, time.perf_counter() - t0
            end.set()
            p = loaded.result()
        return got * 8 / 1e6 / max(took, 0.1), p

    def down(end, count, i):
        while not end.is_set():
            try:
                with urllib.request.urlopen(urllib.request.Request(f"{SPEED}/__down?bytes=50000000", headers={"User-Agent": AGENT}), timeout=8) as r:
                    while not end.is_set() and (b := r.read(65536)):
                        count[i] += len(b)
            except OSError:
                return

    def up(end, count, i):
        body = os.urandom(1_000_000)
        while not end.is_set():
            try:
                urllib.request.urlopen(urllib.request.Request(f"{SPEED}/__up", data=body, headers={"User-Agent": AGENT, "Content-Type": "application/octet-stream"}), timeout=8).read()
                count[i] += len(body)
            except OSError:
                return

    d, p = run(down, "Đang đo tốc độ tải xuống", 5)
    u, _ = run(up, "Đang đo tốc độ tải lên", 52)
    return d or None, u or None, p.avg
