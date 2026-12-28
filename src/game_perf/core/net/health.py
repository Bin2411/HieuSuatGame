"""Gom số đo thành kết luận: cái gì ổn, cái gì lỗi, nên sửa thế nào."""

from __future__ import annotations

from concurrent.futures import ThreadPoolExecutor
from dataclasses import dataclass, field
from typing import Callable, Optional

from game_perf.core.net import probe, vpn
from game_perf.core.tuning import Check

LOSS = 3        # %. Đo 40 gói: rớt đúng 1 gói (2,5%) là chuyện thường, từ 2 gói mới tính là lỗi


@dataclass
class Report:
    adapter: Optional[probe.Adapter] = None
    router: probe.Ping = field(default_factory=probe.Ping)
    internet: probe.Ping = field(default_factory=probe.Ping)
    dns: dict[str, tuple[Optional[float], int]] = field(default_factory=dict)          # tên -> (ms, số lần hỏng)
    regions: dict[str, Optional[float]] = field(default_factory=dict)
    sites: dict[str, str] = field(default_factory=dict)
    tunnel: str = ""            # tên VPN đang bật


def measure(progress: Callable[[int, str], None] = lambda p, t: None) -> Report:
    r = Report(tunnel=vpn.active())
    progress(5, "Đang xem card mạng")
    cards = probe.adapters()
    r.adapter = next((a for a in cards if not a.wifi), cards[0]) if cards else None
    progress(20, "Đang đo ping và mất gói")
    with ThreadPoolExecutor(8) as ex:
        gate = ex.submit(probe.ping, r.adapter.gateway, 40, 0.1) if r.adapter and r.adapter.gateway else None
        net = ex.submit(probe.ping, "1.1.1.1", 40, 0.1)
        r.router, r.internet = gate.result() if gate else probe.Ping(), net.result()
        progress(50, "Đang đo DNS")
        now = {"Đang dùng": r.adapter.dns[0]} if r.adapter and r.adapter.dns else {}
        r.dns = dict(zip([*now, *probe.RESOLVERS], ex.map(probe.dns_speed, [*now.values(), *(v[0] for v in probe.RESOLVERS.values())])))
        progress(70, "Đang đo độ trễ tới các vùng")
        r.regions = dict(zip(probe.REGIONS, ex.map(probe.tcp_ms, probe.REGIONS.values())))
        progress(85, "Đang xem Steam và các trang có bị chặn không")
        r.sites = dict(zip(probe.SITES, ex.map(probe.site, probe.SITES.values())))
    progress(100, "Xong")
    return r


def _ms(v: Optional[float]) -> str:
    return "Không đo được" if v is None else "dưới 1 ms" if v < 1 else f"{v:.0f} ms"


def fastest(r: Report) -> str:
    """Tên DNS công cộng nhanh nhất và không hỏng lần nào, rỗng nếu không có."""
    good = {k: v[0] for k, v in r.dns.items() if k in probe.RESOLVERS and v[0] is not None and v[1] == 0}
    return min(good, key=good.get) if good else ""


def checks(r: Report) -> list[Check]:
    """action: net:flush | net:dns:<tên> | net:renew | net:vpn | ms-settings:..."""
    out, a = [], r.adapter
    if a is None:
        return [Check("Card mạng", "Không có card nào nối ra ngoài", False, "Cắm lại dây mạng hoặc bật Wi-Fi.", "ms-settings:network-status", "Mở cài đặt mạng")]
    if a.wifi:
        weak = a.signal is not None and a.signal < 60
        slow = a.band.startswith("2.4")
        out.append(Check("Sóng Wi-Fi", " · ".join(x for x in (f"{a.signal}%" if a.signal is not None else "", a.band, a.speed) if x), not (weak or slow),
                         "Sóng yếu: lại gần modem hơn hoặc cắm dây mạng." if weak else "Đang ở băng tần 2.4 GHz, dễ nhiễu: chọn mạng 5 GHz hoặc 6 GHz của cùng modem." if slow else
                         "Sóng tốt. Chơi game đối kháng thì dây mạng vẫn ổn định hơn.", "ms-settings:network-wifi" if weak or slow else "", "Chọn Wi-Fi" if weak or slow else ""))
    else:
        old = a.speed.startswith(("10 M", "100 M"))
        out.append(Check("Dây mạng", a.speed, not old, "Dây hoặc cổng chỉ chạy 100 Mbps: thay dây Cat5e trở lên." if old else "Đang cắm dây, ổn định nhất cho game."))
    rl, rj = r.router.loss, r.router.jitter
    bad = r.router.times and (rl or 0) >= LOSS or (r.router.avg or 0) > 15 or (rj or 0) > 10
    silent = bool(r.router.times) and not r.router.got
    out.append(Check("Từ máy tới modem", "Modem không trả lời ping" if silent else f"{_ms(r.router.avg)} · mất gói {rl or 0:.0f}%", None if silent or not r.router.times else not bad,
                     "Lỗi nằm trong nhà bạn: khởi động lại modem, lại gần hơn, hoặc cắm dây." if bad and not silent else "Đoạn trong nhà ổn." if not silent else
                     "Nhiều modem tắt trả lời ping, không phải lỗi.", "" if not bad or silent else "net:renew", "" if not bad or silent else "Xin lại địa chỉ mạng"))
    il, ij, ia = r.internet.loss, r.internet.jitter, r.internet.avg
    out.append(Check("Ping ra Internet", _ms(ia), None if ia is None else ia < 80, "Ping cao: tắt tải file, cập nhật game chạy nền. Vẫn cao thì gọi nhà mạng." if (ia or 0) >= 80 else "Ping tốt."
                     if ia is not None else "Không ping được ra ngoài."))
    out.append(Check("Độ ổn định (jitter)", _ms(ij), None if ij is None else ij < 15, "Ping nhảy nhiều nên game giật: dùng dây mạng, tắt bớt máy đang tải trong nhà." if (ij or 0) >= 15 else "Ping đều."))
    out.append(Check("Mất gói", "Không đo được" if il is None else f"{il:.0f}%", None if il is None else il < LOSS,
                     ("Mất gói từ trong nhà, sửa Wi-Fi hoặc modem trước." if bad and not silent else "Mất gói ở phía nhà mạng. Đo lại vài lần, vẫn mất thì gọi tổng đài, đưa họ con số này.") if (il or 0) >= LOSS
                     else "Không mất gói."))
    mine, best = r.dns.get("Đang dùng", (None, 0)), fastest(r)
    gain = best and (mine[0] is None or mine[1] > 1 or mine[0] > 60 and (r.dns[best][0] or 0) < mine[0] * 0.6)
    out.append(Check("DNS (tra tên trang web)", _ms(mine[0]) + (f" · hỏng {mine[1]} lần" if mine[1] else ""), None if not r.dns else not gain,
                     "VPN đang lo phần DNS, không cần đổi." if r.tunnel else f"{best} nhanh và ổn định hơn: {_ms(r.dns[best][0])}." if gain else "DNS đang dùng đã tốt.",
                     f"net:dns:{best}" if gain and not r.tunnel else "net:flush", f"Đổi sang {best}" if gain and not r.tunnel else "Xóa bộ nhớ DNS"))
    kinds = set(r.sites.values())
    shut = [k for k, v in r.sites.items() if v != probe.OK]
    if not shut:
        out.append(Check("Steam và các trang hay bị chặn", "Vào được hết", True, f"Đang vào qua {r.tunnel}. Tắt đi có thể bị chặn lại." if r.tunnel else "Không trang nào bị chặn."))
    elif probe.SNI in kinds:
        out.append(Check("Steam và các trang hay bị chặn", ", ".join(shut), False, "Nhà mạng cắt kết nối theo tên trang. Đổi DNS không đủ, cần bật WARP hoặc VPN.", "net:vpn", "Sang phần VPN"))
    elif probe.DNS in kinds:
        to = best or "Cloudflare"
        out.append(Check("Steam và các trang hay bị chặn", ", ".join(shut), False, "Nhà mạng trả sai địa chỉ. Đổi DNS có mã hóa là vào được.", f"net:dns:{to}", f"Đổi sang {to}"))
    else:
        out.append(Check("Steam và các trang hay bị chặn", ", ".join(shut), False, "Không nối được tới trang. Có thể trang đang sập, đo lại sau vài phút.", "", ""))
    return out


def score(items: list[Check]) -> tuple[str, bool]:
    bad = [c.name for c in items if c.ok is False]
    return ("Đường truyền tốt", True) if not bad else (f"Có {len(bad)} chỗ cần sửa", False)
