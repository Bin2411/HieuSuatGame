import json

from game_perf.core.monitor.demo import DemoSource
from game_perf.core.monitor.models import Snapshot, metric_value
from game_perf.core.monitor.presentmon import CsvFrameParser, FrameStats, explain_presentmon_error
from game_perf.core.monitor.service import Monitor
from game_perf.core.monitor.sources import PsutilSource, parse_lhm_tree, parse_lhm_wmi, parse_number


def test_parse_number_locales():
    assert parse_number("4,600.0 MHz") == 4600.0
    assert parse_number("45,5 °C") == 45.5
    assert parse_number("1.234,5 W") == 1234.5
    assert parse_number(47) == 47.0
    assert parse_number("") is None


LHM = {"Text": "Sensor", "Children": [{"Text": "DESKTOP", "Children": [
    {"Text": "12th Gen Intel Core i5-13400F", "ImageURL": "images_icon/cpu.png", "Children": [
        {"Text": "Clocks", "Children": [
            {"Text": "Bus Speed", "Value": "100.0 MHz", "Children": []},
            {"Text": "CPU Core #1", "Value": "4,600.0 MHz", "Children": []},
            {"Text": "CPU Core #2", "Value": "4,400.0 MHz", "Children": []}]},
        {"Text": "Temperatures", "Children": [
            {"Text": "CPU Core #1", "Value": "61.0 °C", "Children": []},
            {"Text": "CPU Package", "Value": "64.0 °C", "Children": []},
            {"Text": "Core Max", "Value": "66.0 °C", "Children": []}]},
        {"Text": "Powers", "Children": [{"Text": "CPU Package", "Value": "58.3 W", "Children": []}]}]},
    {"Text": "NVIDIA GeForce RTX 3060", "ImageURL": "images_icon/nvidia.png", "Children": [
        {"Text": "Temperatures", "Children": [
            {"Text": "GPU Core", "Value": "70.0 °C", "Children": []},
            {"Text": "GPU Hot Spot", "Value": "82.0 °C", "Children": []}]}]}]}]}


def test_parse_lhm_tree():
    out = parse_lhm_tree(json.loads(json.dumps(LHM)))
    assert out["cpu_temp"] == 64.0
    assert out["cpu_clock"] == 4500.0
    assert out["cpu_power"] == 58.3
    assert out["gpu_hotspot"] == 82.0


def test_parse_lhm_wmi():
    rows = [{"Name": "CPU Package", "SensorType": "Temperature", "Value": 63.5, "Parent": "/intelcpu/0"},
            {"Name": "CPU Core #1", "SensorType": "Clock", "Value": 4700, "Parent": "/intelcpu/0"},
            {"Name": "CPU Core #2", "SensorType": "Clock", "Value": 4500, "Parent": "/intelcpu/0"},
            {"Name": "GPU Hot Spot", "SensorType": "Temperature", "Value": 80, "Parent": "/gpu-nvidia/0"}]
    out = parse_lhm_wmi(rows)
    assert out == {"cpu_temp": 63.5, "cpu_clock": 4600.0, "gpu_hotspot": 80.0}


def test_presentmon_parser_v1_and_v2():
    p = CsvFrameParser()
    assert p.feed("Application,ProcessID,SwapChainAddress,Runtime,SyncInterval,PresentFlags,Dropped,"
                  "TimeInSeconds,msInPresentAPI,msBetweenPresents") is None
    assert p.feed("game.exe,123,0x1,DXGI,0,0,0,1.0,0.2,16.6") == ("game.exe", 16.6)
    p2 = CsvFrameParser()
    p2.feed("Application,ProcessID,SwapChainAddress,PresentRuntime,SyncInterval,PresentFlags,AllowsTearing,"
            "PresentMode,CPUStartTime,MsBetweenPresents")
    assert p2.feed('"cs2.exe",9,0x2,DXGI,0,0,1,Hardware: Independent Flip,3.5,6.9') == ("cs2.exe", 6.9)
    assert p2.feed("garbage") is None


def test_frame_stats_fps_and_low():
    fs = FrameStats()
    now = 1000.0
    for i in range(200):  # 200 khung ~ 10 ms, vài khung 25 ms
        fs.add("game.exe", 25.0 if i % 50 == 0 else 10.0, now - (200 - i) * 0.01)
    fs.add("dwm.exe", 16.6, now)
    assert fs.pick_process(now=now) == "game.exe"
    fps, ft, low = fs.stats("game.exe", now=now)
    assert 90 < fps < 101
    assert 9.9 < ft < 11
    assert low == 40.0
    assert fs.pick_process("other.exe", now=now) is None


def test_presentmon_error_text():
    assert "quản trị" in explain_presentmon_error("Access denied", 1)


def test_monitor_samples_demo_and_stats():
    m = Monitor([DemoSource()], 0.5)
    for s in m.sources:
        s.start()
    snap = m.sample()
    m.history.append(snap)
    m.stats.add(snap)
    assert snap.fps and snap.gpu_temp and snap.cpu_temp
    assert m.stats.avg("gpu_temp") == snap.gpu_temp
    assert metric_value(snap, "vram_gb") > 7
    assert m.series("fps")[0][1] == snap.fps


def test_psutil_source_reads_ram():
    src = PsutilSource()
    src.start()
    s = Snapshot()
    src.read(s)
    assert s.ram_total and s.ram_used and s.cpu_load is not None


def test_monitor_log(tmp_path):
    m = Monitor([DemoSource()], 0.5)
    m.sources[0].start()
    path = m.start_log(tmp_path)
    m._write_log(m.sample())
    m.stop_log()
    lines = path.read_text(encoding="utf-8").splitlines()
    assert lines[0].startswith("t,cpu_load") and len(lines) == 2
