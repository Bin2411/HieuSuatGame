"""PHẦN TEST: dùng cho tab App đã cài (v0.3.0): đề xuất app nên xem lại, không đề xuất nhầm.
Sẽ xóa sau khi người dùng xác nhận tính năng này đã hoàn chỉnh. Không gỡ app nào."""
import codecs
import struct
import time

import pytest

from game_perf.core.cleanup import apps, disk_scan, safety
from game_perf.core.cleanup.apps import App

NOW, DAY = 1_800_000_000.0, 86400


def _group(tracked=True, **k):
    return apps.judge(App(**k), NOW, 180, tracked).group


@pytest.mark.parametrize("name", ["Microsoft Visual C++ 2013 Redistributable (x64)", "NVIDIA Graphics Driver 621.47", "Riot Vanguard", "Steam", "Razer Synapse", "Python 3.14.3",
                                  "Lenovo Vantage Service", "Ollama version 0.40", "GRYPHLINK", "Cloudflare One Client", "Microsoft Edge"])
def test_needed_apps_are_never_suggested(name):
    assert _group(name=name, used=NOW - 900 * DAY, installed=NOW - 900 * DAY) == apps.KEEP


def test_groups_by_last_use():
    assert _group(name="Trò A", steam="1", used=NOW - 200 * DAY) == apps.REVIEW
    assert _group(name="Trò A", steam="1", used=NOW - 20 * DAY) == apps.USED
    assert _group(name="App B", running=True, used=NOW - 900 * DAY) == apps.USED
    assert _group(name="App C", touched=NOW - 300 * DAY) == apps.REVIEW
    assert _group(name="App C", touched=NOW - DAY) == apps.UNKNOWN              # diệt virus cũng đọc file: không kết luận


def test_no_record_means_unknown_when_windows_does_not_track():
    assert _group(False, name="Zalo", installed=NOW - 400 * DAY) == apps.UNKNOWN
    assert _group(True, name="Zalo", installed=NOW - 400 * DAY) == apps.REVIEW


def test_known_bad_kinds_have_a_source():
    a = apps.judge(App("Driver Booster 12"), NOW)
    assert a.group == apps.REVIEW and a.source.startswith("https://")


def test_parts_of_an_app_in_use_are_kept():
    boss, part, game = App("AutoCAD", "Autodesk, Inc.", size=9, group=apps.USED), App("Material Library", "Autodesk", size=1, group=apps.REVIEW), App("Trò", "Autodesk", size=1, steam="5", group=apps.REVIEW)
    apps.companions([boss, part, game])
    assert part.group == apps.KEEP and game.group == apps.REVIEW


def test_windows_open_record():
    when = time.time() - DAY
    data = bytearray(72)
    struct.pack_into("<Q", data, 60, int((when + 11644473600) * 1e7))
    path, got = apps.parse_assist(codecs.encode(r"C:\App\a.exe", "rot13"), bytes(data))
    assert path == r"C:\App\a.exe" and abs(got - when) < 1 and apps.parse_assist("a", b"")[1] is None


def test_steam_dates_from_every_account(tmp_path):
    for user, t in (("1", 100), ("2", 300)):
        f = tmp_path / "userdata" / user / "config" / "localconfig.vdf"
        f.parent.mkdir(parents=True)
        f.write_text(f'"apps"\n{{\n"570"\n{{\n"LastPlayed"\t\t"{t}"\n}}\n"8"\n{{\n"x" "1"\n}}\n}}', encoding="utf-8")
    assert apps.steam_played(tmp_path) == {"570": 300.0}


def test_app_data_and_javis_models_not_scanned(monkeypatch, tmp_path):
    monkeypatch.setattr(safety.Path, "home", staticmethod(lambda: tmp_path))
    assert safety.skip_dir_in_scan(str(tmp_path / ".wallpaper-animator")) and safety.skip_dir_in_scan("E:\\Javis")
    assert not safety.skip_dir_in_scan(str(tmp_path / "Downloads")) and not disk_scan.auto_pick("junk", "E:\\FOUND.000\\FILE0000.CHK")
