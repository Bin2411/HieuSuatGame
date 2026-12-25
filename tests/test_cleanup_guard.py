"""PHẦN TEST: dùng cho tính năng bảo vệ file game, mod, save khi quét ổ đĩa (v0.2.3).
Sẽ xóa sau khi người dùng xác nhận tính năng này đã hoàn chỉnh."""
import os
import time

import pytest

from game_perf.core.cleanup import disk_scan, installed
from game_perf.core.cleanup.remover import remove_paths
from game_perf.core.cleanup.safety import is_deletable
from game_perf.core.cleanup.trash_room import TrashRoom, read_state

GB = 1024 ** 3


def _make(path, data=b"x"):
    path.parent.mkdir(parents=True, exist_ok=True)
    path.write_bytes(data)
    return str(path)


@pytest.mark.parametrize("key,name,ok", [
    ("junk", "a.tmp", True), ("junk", "Thumbs.db", True), ("junk", "HKnight.bak", False), ("junk", "save.old", False),
    ("installers", "setup.exe", True), ("installers", "GOW_VH_v1.8.zip", False), ("installers", "mod.rar", False),
    ("duplicates", "anh.JPG", True), ("duplicates", "r_lang_ko.wad", False), ("duplicates", "UnityPlayer.dll", False),
    ("duplicates", "HelpText.en.sjson", False), ("duplicates", "khong_duoi", False), ("stale", "x.iso", False),
])
def test_auto_pick(key, name, ok):
    assert disk_scan.auto_pick(key, os.path.join("D:\\x", name)) is ok


def test_save_folders_protected(tmp_path):
    save = _make(tmp_path / "Saved Games" / "God of War" / "game.bak")
    junk = _make(tmp_path / "khac" / "a.bak")
    assert not is_deletable(save) and is_deletable(junk)
    assert [f.path for f in disk_scan.scan([str(tmp_path)]).junk] == [junk]


def test_game_with_exe_in_subfolder(tmp_path):
    root = tmp_path / "SaoLuu"
    _make(root / "Hades II" / "Ship" / "Hades2.exe")
    _make(root / "Hades II" / "Ship" / "steam_api64.dll")
    text = _make(root / "Hades II" / "Content" / "Text" / "a.bak")
    other = _make(root / "ghi chu" / "a.bak")
    installed.clear_cache()
    assert not is_deletable(text) and is_deletable(other)
    assert [f.path for f in disk_scan.scan([str(root)]).junk] == [other]


def test_unknown_game_duplicates_never_auto_picked(tmp_path):
    """Hai game ở thư mục lạ có file giống nhau: kể cả khi không nhận ra game, không file nào được tự tick."""
    data = os.urandom(1024 * 1024)
    a, b = _make(tmp_path / "A" / "d" / "voice.xyz", data), _make(tmp_path / "B" / "d" / "voice.xyz", data)
    res = disk_scan.scan([str(tmp_path)], disk_scan.ScanOptions(dup_min_mb=1))
    assert {f.path for g in res.duplicates for f in g} == {a, b}
    assert not any(disk_scan.auto_pick("duplicates", f.path) for g in res.duplicates for f in g)


@pytest.mark.parametrize("state,skipped", [
    ((False, None, 0), 2), ((True, 5, 0), 2), ((True, 15, 0), 1), ((True, 100, 95), 2), ((True, 100, 0), 0),
    ((True, None, 0), 0),
])
def test_trash_room(tmp_path, state, skipped):
    files = [_make(tmp_path / f"{i}.tmp", b"0123456789") for i in range(2)]
    sent = []
    res = remove_paths(files, trash=sent.append, room=TrashRoom(lambda root: state))
    assert len(res.skipped) == skipped and len(sent) == res.removed == 2 - skipped


def test_read_state_real_drive():
    enabled, capacity, used = read_state(os.path.splitdrive(os.getcwd())[0] + "\\")
    assert isinstance(enabled, bool) and (capacity is None or capacity > 0) and used >= 0


def test_buttons_only_tick_safe_files(tmp_path):
    from PySide6.QtCore import Qt
    from PySide6.QtWidgets import QApplication
    from game_perf.ui.pages.disk_page import TABS, DiskPage
    app = QApplication.instance() or QApplication([])

    class Settings:
        def get(self, key):
            return 180
    page = DiskPage(type("Ctx", (), {"settings": Settings()})())
    I = lambda p: disk_scan.FileItem(p, 10, time.time())
    page._on_done(disk_scan.DiskScanResult(["D:\\"], junk=[I("D:\\a.tmp"), I("D:\\g.bak")],
                  installers=[I("D:\\s.exe"), I("D:\\GOW_VH_v1.8.zip")],
                  duplicates=[[I("D:\\1.wad"), I("D:\\2.wad")], [I("D:\\1.jpg"), I("D:\\2.jpg")]]))

    def ticked(key):
        t = page.tables[key]
        return [t.item(r, 0).data(Qt.UserRole) for r in range(t.rowCount()) if t.item(r, 0).checkState() == Qt.Checked]
    for key, want in (("junk", ["D:\\a.tmp"]), ("installers", ["D:\\s.exe"])):
        page.tabs.setCurrentIndex([k for k, _ in TABS].index(key))
        page._check_all(True)
        assert ticked(key) == want
    page._select_dups()
    assert ticked("duplicates") == ["D:\\2.jpg"]
    app.processEvents()
