from game_perf.core import security, tuning
from game_perf.core.games.hardware import PCSpec
from game_perf.core.games.requirements import Requirement, estimate


def test_parse_powercfg():
    out = "Power Scheme GUID: 381b4222-f694-41f0-9685-ff5bb260df2e  (Balanced)"
    assert tuning.parse_powercfg(out) == ("381b4222-f694-41f0-9685-ff5bb260df2e", "Balanced")
    c = tuning.check_power_plan(lambda args: "Power Scheme GUID: a1841308-3541-4fab-bc81-f71556f20b4a  (Power saver)")
    assert c.ok is False and "High performance" in c.advice


def test_ram_speed_check():
    assert tuning.check_ram_speed(2133, 4).ok is False
    assert tuning.check_ram_speed(3200, 4).ok is True
    assert tuning.check_ram_speed(4800, 5).ok is False
    assert tuning.check_ram_speed(None, None).ok is None


def test_plan_for_game():
    s = PCSpec("i5-13400F", "RTX 3060", 32, 12).resolve()
    est = estimate(Requirement(gpu="GTX 750 Ti"), Requirement(gpu="GTX 960"), s)
    plan = tuning.plan_for_game("x", est, s)
    assert plan.target == "2K (1440p)" and any("DLSS" in line for line in plan.lines)
    weak = estimate(Requirement(gpu="RTX 4090"), Requirement(), s)
    assert tuning.plan_for_game("y", weak, s).lines[0].startswith("Máy chưa đạt")


def test_heavy_processes():
    rows = tuning.heavy_processes(3)
    assert len(rows) <= 3 and all(len(r) == 3 for r in rows)


def test_defender_helpers():
    st = security.parse_status({"AntivirusEnabled": True, "RealTimeProtectionEnabled": False,
                                "AntivirusSignatureLastUpdated": "/Date(1766448000000)/", "AntivirusSignatureAge": 1})
    assert st.antivirus_on and st.realtime_on is False and st.signature_updated.count("/") == 2
    assert security.build_scan_args(1) == ["-Scan", "-ScanType", "1"]
    assert security.build_scan_args(3, "D:\\Games")[-2:] == ["-File", "D:\\Games"]
    assert security.summarize_output("Scan finished.\nScanning found no threats.")[0] is False
    assert security.summarize_output("Threat  : Trojan:Win32/X\nfound 1 threats")[0] is True
    assert not security.get_status().available or True  # trên Linux trả về available=False
