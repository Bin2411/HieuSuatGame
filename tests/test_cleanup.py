import os
import time

import pytest

from game_perf.core.cleanup import disk_scan, junk, safety
from game_perf.core.cleanup.remover import remove_paths
from game_perf.core.cleanup.safety import UnsafePath, check_deletable
from game_perf.core.cleanup.targets import TARGETS, Target


# File hệ thống có thật trên từng hệ điều hành (chỉ để kiểm tra app từ chối, không xóa).
SYSTEM_FILE = os.path.join(os.environ["WINDIR"], "System32", "notepad.exe") if os.name == "nt" else "/usr/bin/python3"


def test_safety_blocks_system_and_roots(tmp_path):
    with pytest.raises(UnsafePath):
        check_deletable("/")
    with pytest.raises(UnsafePath):
        check_deletable(SYSTEM_FILE)
    with pytest.raises(UnsafePath):
        check_deletable(tmp_path / "pagefile.sys")
    with pytest.raises(UnsafePath):
        check_deletable(os.path.expanduser("~"))
    # không được xóa chính mã nguồn của app
    import game_perf
    with pytest.raises(UnsafePath):
        check_deletable(game_perf.__file__)
    f = tmp_path / "a.tmp"
    f.write_text("x")
    check_deletable(f)


def test_safety_allowed_roots(tmp_path):
    root = tmp_path / "cache"
    root.mkdir()
    f = root / "x.bin"
    f.write_text("x")
    check_deletable(f, [str(root)])
    with pytest.raises(UnsafePath):
        check_deletable(root, [str(root)])          # không xóa chính thư mục gốc
    with pytest.raises(UnsafePath):
        check_deletable(tmp_path / "other.txt", [str(root)])


def test_remove_paths_uses_trash_and_skips_unsafe(tmp_path):
    a = tmp_path / "a.tmp"
    a.write_bytes(b"12345")
    trashed = []
    res = remove_paths([str(a), SYSTEM_FILE], trash=trashed.append)
    assert trashed == [str(a)] and res.removed == 1 and res.freed == 5
    assert res.skipped and res.skipped[0][0] == SYSTEM_FILE
    b = tmp_path / "b.tmp"
    b.write_bytes(b"1")
    res = remove_paths([str(b)], permanently=True)
    assert not b.exists() and res.removed == 1


def test_scan_target_age_and_patterns(tmp_path, monkeypatch):
    root = tmp_path / "tmpdir"
    (root / "sub").mkdir(parents=True)
    old = root / "sub" / "old.tmp"
    new = root / "new.tmp"
    old.write_bytes(b"a" * 100)
    new.write_bytes(b"b" * 10)
    past = time.time() - 3 * 86400
    os.utime(old, (past, past))
    monkeypatch.setenv("HSG_TEST_TEMP", str(root))
    t = Target("t", "Thử", "", ("%HSG_TEST_TEMP%",), min_age_hours=24)
    sc = junk.scan_target(t)
    assert sc.files == [str(old)] and sc.size == 100
    t2 = Target("t2", "Thử", "", ("%HSG_TEST_TEMP%",), patterns=("new.*",))
    assert junk.scan_target(t2).files == [str(new)]
    missing = Target("m", "Không có", "", ("%HSG_NOT_SET_VAR%\\x",))
    assert junk.scan_target(missing).note == "Không có trên máy này"


def test_clean_moves_files(tmp_path, monkeypatch):
    root = tmp_path / "c"
    root.mkdir()
    f = root / "f.bin"
    f.write_bytes(b"x" * 50)
    monkeypatch.setenv("HSG_TEST_C", str(root))
    sc = junk.scan_target(Target("c", "C", "", ("%HSG_TEST_C%",)))
    res = junk.clean([sc], permanently_cache=True)
    assert res.removed == 1 and not f.exists() and root.exists()


def test_targets_have_unique_ids():
    ids = [t.id for t in TARGETS]
    assert len(ids) == len(set(ids))


def test_disk_scan_finds_things(tmp_path):
    d = tmp_path / "data"
    (d / "Downloads").mkdir(parents=True)
    (d / "games").mkdir()
    (d / "AppData").mkdir()
    big = d / "games" / "big.bin"
    big.write_bytes(os.urandom(2 * 1024 * 1024))
    dup1 = d / "games" / "copy1.iso"
    dup2 = d / "Downloads" / "copy2.iso"
    content = os.urandom(1024 * 1024)
    dup1.write_bytes(content)
    dup2.write_bytes(content)
    (d / "notes.tmp").write_text("t")
    (d / "AppData" / "skip.tmp").write_text("t")
    setup = d / "Downloads" / "setup.exe"
    setup.write_bytes(b"exe")
    past = time.time() - 400 * 86400
    os.utime(setup, (past, past))
    os.utime(big, (past, past))
    opts = disk_scan.ScanOptions(big_file_mb=2, stale_days=180, stale_min_mb=1, dup_min_mb=1, folder_depth=1)
    res = disk_scan.scan([str(d)], opts)
    assert [f.path for f in res.big_files] == [str(big)]
    assert [f.path for f in res.junk] == [str(d / "notes.tmp")]       # AppData bị bỏ qua
    assert [f.path for f in res.installers] == [str(setup)]
    assert [f.path for f in res.stale] == [str(big)]
    assert len(res.duplicates) == 1 and {f.path for f in res.duplicates[0]} == {str(dup1), str(dup2)}
    assert res.duplicate_waste == 1024 * 1024
    assert dict(res.folders)[str(d / "games")] >= 3 * 1024 * 1024


def test_disk_scan_cancel(tmp_path):
    import threading
    ev = threading.Event()
    ev.set()
    res = disk_scan.scan([str(tmp_path)], cancel=ev)
    assert res.cancelled


def test_skip_dir_in_scan():
    assert safety.skip_dir_in_scan(os.path.join(os.path.expanduser("~"), "AppData"))
    assert not safety.skip_dir_in_scan(os.path.join(os.path.expanduser("~"), "Games"))
