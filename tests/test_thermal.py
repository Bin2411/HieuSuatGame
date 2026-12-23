from game_perf.core.monitor.models import Snapshot
from game_perf.core.thermal import Level, Thresholds, analyze, analyze_part


def test_normal_temps_ok():
    r = analyze_part("CPU", [(60, 70)] * 30, 85, 95, 60)
    assert r.level == Level.OK and not r.suggestions


def test_hot_under_load_warns_with_cleaning_first():
    r = analyze_part("GPU", [(84, 98)] * 30, 80, 87, 55)
    assert r.level == Level.WARN
    assert r.suggestions[0].title == "Vệ sinh bụi"
    assert any("keo" in s.title.lower() for s in r.suggestions)


def test_critical():
    r = analyze_part("CPU", [(97, 100)] * 30, 85, 95, 60)
    assert r.level == Level.CRIT
    assert r.suggestions[0].title.startswith("Dừng chơi")


def test_idle_hot_points_to_mounting_and_paste():
    r = analyze_part("CPU", [(68, 5)] * 30, 85, 95, 60)
    assert r.level == Level.WARN
    assert r.suggestions[0].title == "Kiểm tra tản nhiệt đã lắp chặt"
    assert any("rảnh" in x for x in r.reasons)


def test_no_data():
    assert analyze_part("CPU", [(None, 50)], 85, 95, 60).level == Level.UNKNOWN


def test_hotspot_delta():
    hist = [Snapshot(gpu_temp=70, gpu_hotspot=93, gpu_load=95) for _ in range(20)]
    _cpu, gpu = analyze(hist, Thresholds())
    assert gpu.level == Level.WARN and any("Điểm nóng" in r for r in gpu.reasons)
