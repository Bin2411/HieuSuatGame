"""PHẦN TEST: dùng cho tính năng đo mạng, sửa mạng và VPN (v0.3.0).
Sẽ xóa sau khi người dùng xác nhận tính năng này đã hoàn chỉnh.
Không đổi mạng thật: mọi lệnh cần quyền quản trị đều được thay bằng bản giả."""
import base64
import re
import subprocess

import pytest

from game_perf.core.net import fix, health, probe, vpn


@pytest.fixture(autouse=True)
def no_real_change(monkeypatch, tmp_path):
    monkeypatch.setattr(fix, "data_dir", lambda: tmp_path)
    calls = []
    monkeypatch.setattr(fix, "elevated", calls.append)
    monkeypatch.setattr(vpn, "elevated", calls.append)
    return calls


CARD = probe.Adapter("Wi-Fi", 7, "192.168.1.1", ["192.168.1.1"], "866 Mbps", True)


@pytest.mark.parametrize("ips,real,shake,kind", [
    (["1.2.3.4"], [], {"1.2.3.4": ""}, probe.OK),
    (["127.0.0.1"], ["5.5.5.5"], {"5.5.5.5": ""}, probe.DNS),              # nhà mạng trả địa chỉ giả
    ([], ["5.5.5.5"], {"5.5.5.5": ""}, probe.DNS),
    (["9.9.9.8"], ["5.5.5.5"], {"9.9.9.8": "tcp", "5.5.5.5": ""}, probe.DNS),
    (["5.5.5.5"], ["5.5.5.5"], {"5.5.5.5": "tls"}, probe.SNI),              # cắt theo tên trang
    (["5.5.5.5"], ["5.5.5.5"], {"5.5.5.5": "tcp"}, probe.DOWN),
    ([], [], {}, probe.DOWN),
])
def test_block_kind(ips, real, shake, kind):
    assert probe.judge(ips, real, shake.get) == kind


def test_ping_numbers():
    p = probe.Ping([10, 14, None, 12])
    assert p.avg == 12 and p.jitter == 3 and p.loss == 25
    assert probe.Ping([None, None]).loss == 100 and probe.Ping().loss is None


def test_parse_windows_output():
    raw = '{"Name":"Wi-Fi","Index":7,"Gateway":"192.168.1.1","Dns":"1.1.1.1","Speed":"2.4 Gbps","Wifi":true}'
    assert probe.parse_adapters(raw)[0].dns == ["1.1.1.1"] and probe.parse_adapters("hỏng") == []
    assert probe.parse_wlan("Signal : 89%\nBand : 5 GHz") == (89, "5 GHz")
    assert probe.parse_wlan("Tín hiệu : 40%\nBăng tần : 2,4 GHz") == (40, "2.4 GHz") and probe.parse_wlan("") == (None, "")


def _report(**k):
    good = dict(adapter=probe.Adapter("Dây", 3, "192.168.1.1", ["8.8.8.8"], "1 Gbps", False), router=probe.Ping([1.0] * 9), internet=probe.Ping([30.0] * 9),
                dns={"Đang dùng": (15.0, 0), "Cloudflare": (12.0, 0)}, sites={"Steam": probe.OK})
    return health.Report(**{**good, **k})


def _bad(r):
    return {c.name: c for c in health.checks(r) if c.ok is False}


def test_good_line_has_nothing_to_fix():
    assert not _bad(_report()) and health.score(health.checks(_report()))[1]


def test_faults_point_to_the_right_place():
    home = _bad(_report(router=probe.Ping([1.0, None] * 5), internet=probe.Ping([30.0, None] * 5)))
    assert "trong nhà" in home["Mất gói"].advice and home["Từ máy tới modem"].action == "net:renew"
    assert "nhà mạng" in _bad(_report(internet=probe.Ping([30.0, None] * 5)))["Mất gói"].advice
    assert _bad(_report(internet=probe.Ping([20.0, 90.0] * 5)))["Độ ổn định (jitter)"]


def test_one_lost_packet_is_noise():
    assert not _bad(_report(internet=probe.Ping([30.0] * 39 + [None]))) and _bad(_report(internet=probe.Ping([30.0] * 38 + [None] * 2)))


def test_silent_router_is_not_a_fault():
    assert not _bad(_report(router=probe.Ping([None] * 9)))


def test_block_picks_the_fix_that_works():
    name = "Steam và các trang hay bị chặn"
    assert _bad(_report(sites={"Steam": probe.DNS}))[name].action == "net:dns:Cloudflare"
    assert _bad(_report(sites={"Steam": probe.SNI, "x": probe.DNS}))[name].action == "net:vpn"
    assert _bad(_report(sites={"Steam": probe.DOWN}))[name].action == ""


def test_dns_not_touched_while_vpn_is_on():
    r = _report(tunnel="WARP", dns={"Đang dùng": (None, 5), "Cloudflare": (9.0, 0)})
    assert not [c for c in health.checks(r) if c.action.startswith("net:dns")]


def test_dns_change_and_restore(no_real_change, monkeypatch):
    fix.set_dns(CARD, "Cloudflare")
    assert "InterfaceIndex 7" in no_real_change[0] and "'1.1.1.1'" in no_real_change[0] and "add encryption" in no_real_change[0]
    fix.set_dns(probe.Adapter("Wi-Fi", 7, "", ["1.1.1.1"], "", True), "Quad9")           # bản gốc không bị ghi đè
    monkeypatch.setattr(probe, "powershell", lambda *_: "192.168.1.1")
    fix.restore_dns()
    assert "-ResetServerAddresses" in no_real_change[-1] and not fix.can_restore()


def test_restore_puts_back_own_dns(no_real_change, monkeypatch):
    fix.set_dns(probe.Adapter("Dây", 3, "", ["94.140.14.14"], "", False), "Google")
    monkeypatch.setattr(probe, "powershell", lambda *_: "192.168.1.1")
    fix.restore_dns()
    assert "-ServerAddresses '94.140.14.14'" in no_real_change[-1]


def test_refused_permission_changes_nothing(monkeypatch):
    def no(_):
        raise OSError(fix.CANCELLED)
    monkeypatch.setattr(fix, "elevated", no)
    with pytest.raises(OSError):
        fix.set_dns(CARD, "Google")
    assert not fix.can_restore()


CONF = "[Interface]\nPrivateKey = KHOAGIA=\nAddress = 10.2.0.2/32\n[Peer]\nPublicKey = KHOACHUNG=\nEndpoint = 203.0.113.9:51820\n"


def _conf(tmp_path, text=CONF, name="jp-free.conf"):
    f = tmp_path / name
    f.write_text(text, encoding="utf-8")
    return f


def test_conf_read_without_keeping_keys(tmp_path):
    c = vpn.read_conf(_conf(tmp_path))
    assert c.ok and c.server == "203.0.113.9" and "KHOAGIA" not in repr(c)


@pytest.mark.parametrize("text,name", [
    ("xin chào", "a.conf"), (CONF.replace("PrivateKey", "Khac"), "a.conf"), (CONF + "PostUp = calc.exe\n", "a.conf"), (CONF, "tên có dấu.conf"), (CONF, "a" * 40 + ".conf")])
def test_bad_conf_refused(tmp_path, text, name):
    c = vpn.read_conf(_conf(tmp_path, text, name))
    assert not c.ok and c.why


def test_conf_changed_after_adding_is_refused(tmp_path, monkeypatch, no_real_change):
    f = _conf(tmp_path)
    c = vpn.read_conf(f)
    f.write_text(CONF + "PostUp = calc.exe\n", encoding="utf-8")
    monkeypatch.setattr(vpn, "wg_exe", lambda: r"C:\WireGuard\wireguard.exe")
    with pytest.raises(OSError):
        vpn.up(c)
    assert not no_real_change


def test_quotes_in_path_stay_text(tmp_path, monkeypatch, no_real_change):
    d = tmp_path / "a'b\u2019; calc; \u2018"
    d.mkdir()
    monkeypatch.setattr(vpn, "wg_exe", lambda: r"C:\WireGuard\wireguard.exe")
    monkeypatch.setattr(vpn, "running", lambda: [])
    vpn.up(vpn.read_conf(_conf(d)))
    script = no_real_change[0].replace("Start-Process", "Write-Output")
    # PowerShell phải thấy đúng một lệnh ghi, không có lệnh "calc" nào tách ra
    probe_ps = "$t=$null;$e=$null;$a=[Management.Automation.Language.Parser]::ParseInput([Text.Encoding]::Unicode.GetString([Convert]::FromBase64String('" \
               + base64.b64encode(script.encode("utf-16-le")).decode() + "')),[ref]$t,[ref]$e); $e.Count; $a.FindAll({$args[0] -is [Management.Automation.Language.CommandAst]},$true) | % { $_.GetCommandName() }"
    out = subprocess.run(["powershell", "-NoProfile", "-Command", probe_ps], capture_output=True, text=True).stdout.split()
    assert out == ["0", "Write-Output"]


def test_tunnel_name_checked():
    with pytest.raises(OSError):
        vpn.down("a'; calc")


def test_dns_script_only_known_servers():
    for servers in probe.RESOLVERS.values():
        assert re.fullmatch(r"[\w .=;:|/',-]+", fix.dns_script(3, servers))
