"""PHẦN TEST - dùng cho tính năng: tab Quét ổ đĩa không đề xuất, không xóa file của game và phần mềm đã cài;
không tự chọn file chương trình là bản trùng; nhật ký xóa.
Sẽ xóa sau khi người dùng xác nhận tính năng này đã hoàn chỉnh.

Chỉ dùng thư mục tạm của pytest và hàm "trash" giả, không đụng file thật."""

import json
import os
import subprocess
import time

import pytest

from game_perf.core.cleanup import disk_scan, installed, journal, junk
from game_perf.core.cleanup.remover import remove_paths
from game_perf.core.cleanup.safety import UnsafePath, check_deletable, is_deletable
from game_perf.core.cleanup.targets import Target

MB = 1024 * 1024
OPTS = disk_scan.ScanOptions(big_file_mb=1, stale_days=180, stale_min_mb=1, dup_min_mb=1)


@pytest.fixture(autouse=True)
def isolated(tmp_path, monkeypatch):
    """Không đọc registry của máy thật, nhật ký ghi vào thư mục tạm."""
    monkeypatch.setenv("HIEUSUATGAME_DATA_DIR", str(tmp_path / "appdata_test"))
    monkeypatch.setattr(installed, "_discover", lambda: [])
    installed.clear_cache()
    yield
    installed.clear_cache()


def put(path, content=b"x", days_old=400):
    path.parent.mkdir(parents=True, exist_ok=True)
    path.write_bytes(content)
    past = time.time() - days_old * 86400
    os.utime(path, (past, past))
    return path


def proposed(res):
    groups = [f for g in res.duplicates for f in g]
    return {f.path for f in res.big_files + res.junk + res.installers + res.stale + groups}


def log_rows():
    return [json.loads(line) for f in sorted(journal.journal_dir().glob("*.jsonl"))
            for line in f.read_text(encoding="utf-8").splitlines()]


@pytest.mark.parametrize("library", [
    "SteamLibrary/steamapps/common", "Kho/steamapps/common", "Epic Games", "GOG Games", "GOG Galaxy/Games", "XboxGames",
    "EA Games", "Origin Games", "Ubisoft/Ubisoft Game Launcher/games", "Riot Games", "Program Files",
])
def test_game_libraries_never_proposed_or_deleted(tmp_path, library):
    disk = tmp_path / "disk"
    same = os.urandom(MB)
    # Đúng sự cố thật: hai game có chung một file giống hệt nhau, cộng một bản ở ngoài.
    inside = [put(disk / library / "Game A" / "data" / "shared.xyz", same),
              put(disk / library / "Game B" / "data" / "shared.xyz", same),
              put(disk / library / "Game A" / "crash.dmp"), put(disk / library / "Game A" / "old.log")]
    outside = put(disk / "Kho phim" / "shared.xyz", same)
    res = disk_scan.scan([str(disk)], OPTS)
    assert proposed(res) == {str(outside)} and res.duplicates == []
    assert res.protected_files == 4
    assert dict(res.folders)[str(disk / library.split("/")[0])] >= 2 * MB    # vẫn tính dung lượng
    trashed = []
    out = remove_paths([str(p) for p in inside], trash=trashed.append)
    assert trashed == [] and len(out.skipped) == 4 and all(p.exists() for p in inside)


@pytest.mark.parametrize("files", [
    ["unins000.exe"], ["game.exe", "steam_api64.dll"], ["Game.exe", "Game_Data/level0"], ["app.exe", "core.dll"],
    ["Game.exe", "Engine/x.txt"], ["Game.exe", "data0.pak"], ["goggame-123.info"], ["pyvenv.cfg"], ["a.dll", "b.dll"],
])
def test_installed_looking_folder_is_protected(tmp_path, files):
    app = tmp_path / "disk" / "Thu muc la"
    for f in files:
        put(app / f)
    same = os.urandom(MB)
    a, b = put(app / "sub" / "deep" / "a.xyz", same), put(app / "sub" / "b.xyz", same)
    assert proposed(disk_scan.scan([str(tmp_path / "disk")], OPTS)) == set()
    # Quét thẳng từ bên trong thư mục phần mềm cũng không đề xuất gì.
    assert proposed(disk_scan.scan([str(app / "sub")], OPTS)) == set()
    for p in (a, b, app):
        with pytest.raises(UnsafePath):
            check_deletable(p)


def test_normal_files_still_proposed(tmp_path):
    disk = tmp_path / "disk"
    same = os.urandom(MB)
    a, b = put(disk / "Phim" / "a.mkv", same, 10), put(disk / "Sao luu" / "a.mkv", same, 5)
    setup = put(disk / "Downloads" / "setup.exe")
    put(disk / "Downloads" / "x.dll")
    put(disk / "Downloads" / "y.dll")       # Downloads chứa lẫn lộn, không phải phần mềm
    res = disk_scan.scan([str(disk)], OPTS)
    assert [[f.path for f in g] for g in res.duplicates] == [[str(a), str(b)]]
    assert [f.path for f in res.installers] == [str(setup)]
    assert is_deletable(setup)


def test_launcher_records(tmp_path, monkeypatch):
    steam, lib = tmp_path / "Client", tmp_path / "Kho 2"
    put(steam / "steamapps" / "libraryfolders.vdf", (
        '"libraryfolders"\n{\n "0"\n {\n  "path"  "%s"\n  "apps"\n  {\n   "367520"  "7612345"\n  }\n }\n}'
        % str(lib).replace("\\", "\\\\")).encode())
    assert installed.steam_roots([str(steam)]) == [str(steam), os.path.join(str(lib), "steamapps")]
    assert installed.parse_library_vdf('"1" "D:\\\\Steam"') == ["D:\\Steam"]

    epic_game, epic = tmp_path / "Tro choi" / "Alan", tmp_path / "Epic"
    put(epic / "EpicGamesLauncher/Data/Manifests/a.item", json.dumps({"InstallLocation": str(epic_game)}).encode())
    put(epic / "EpicGamesLauncher/Data/Manifests/hong.item", b"{")
    assert installed.epic_roots(epic) == [str(epic_game)]

    put(tmp_path / ".GamingRoot", b"RGBX\x01\0\0\0" + "Kho Xbox\0".encode("utf-16-le"))
    assert installed.xbox_roots(str(tmp_path)) == [os.path.join(str(tmp_path), "Kho Xbox")]

    monkeypatch.setattr(installed, "_discover", lambda: [str(epic_game)])
    installed.clear_cache()
    f = put(epic_game / "movies" / "intro.xyz")
    for p in (f, epic_game, epic_game.parent):      # file, chính thư mục game, và thư mục cha của nó
        with pytest.raises(UnsafePath):
            check_deletable(p)
    # Chặn cả khi dọn theo mục
    assert not is_deletable(f, [str(tmp_path)])


def test_root_records_never_lock_whole_drive_or_home(tmp_path):
    home = os.path.expanduser("~")
    drive = os.path.splitdrive(home)[0] + os.sep
    raw = [drive, home, os.path.dirname(home), os.path.join(home, "Downloads"), "", "tuong/doi", str(tmp_path / "App")]
    assert installed.usable_roots(raw) == {installed.norm(tmp_path / "App")}


@pytest.mark.skipif(os.name != "nt", reason="Junction chỉ có trên Windows")
def test_junction_is_not_a_duplicate(tmp_path):
    disk = tmp_path / "disk"
    real = put(disk / "steamapps" / "a.xyz", os.urandom(MB))
    movie = put(disk / "Phim" / "b.xyz", os.urandom(MB))
    for name, target in (("lien ket", real.parent), ("phim 2", movie.parent)):
        subprocess.run(["cmd", "/c", "mklink", "/J", str(disk / name), str(target)], check=True, capture_output=True)
    res = disk_scan.scan([str(disk)], OPTS)
    assert res.duplicates == [] and proposed(res) == {str(movie)}
    with pytest.raises(UnsafePath):
        check_deletable(disk / "lien ket" / "a.xyz")


def test_journal_records_every_delete(tmp_path):
    a, b, c = (put(tmp_path / n, b"12345") for n in ("bản cũ.mkv", "bản mới.mkv", "tam.tmp"))
    remove_paths([str(b)], trash=os.remove, kept={str(b): str(a)}, source="Quét ổ đĩa > File trùng")
    remove_paths([str(c)], permanently=True)
    rows = log_rows()
    assert [(r["path"], r["size"], r["kept"], r["action"]) for r in rows] == [
        (str(b), 5, str(a), journal.TRASH), (str(c), 5, None, journal.PERMANENT)]
    assert rows[0]["source"] == "Quét ổ đĩa > File trùng" and rows[0]["time"][:2] == "20"


def test_failed_or_skipped_delete_is_not_logged(tmp_path):
    a = put(tmp_path / "a.mkv")

    def fail(_p):
        raise OSError("hỏng")
    assert remove_paths([str(a)], trash=fail).removed == 0
    # Bản được giữ lại đã mất thì không xóa bản còn lại.
    res = remove_paths([str(a)], trash=os.remove, kept={str(a): str(tmp_path / "mat.mkv")})
    assert res.removed == 0 and a.exists() and "không còn" in res.skipped[0][1]
    assert log_rows() == []


def test_no_journal_no_delete(tmp_path, monkeypatch):
    a, b = put(tmp_path / "a.mkv"), put(tmp_path / "b.mkv")

    def broken(self, *args, **kw):
        raise OSError("đĩa đầy")
    with monkeypatch.context() as m:
        m.setattr(journal.DeleteJournal, "__init__", broken)
        res = remove_paths([str(a)], permanently=True)
        assert a.exists() and res.removed == 0 and res.skipped
    with monkeypatch.context() as m:       # lỗi giữa chừng: dừng, không xóa tiếp
        m.setattr(journal.DeleteJournal, "record", broken)
        res = remove_paths([str(a), str(b)], permanently=True)
        assert b.exists() and res.removed == 1 and len(res.skipped) == 2


def test_empty_recycle_bin_is_logged(monkeypatch):
    monkeypatch.setattr(junk, "empty_recycle_bin", lambda: True)      # không đụng Thùng rác thật
    t = Target("recycle_bin", "Thùng rác", "", (), special="recycle_bin")
    junk.clean([junk.TargetScan(t, files=["x"] * 3, size=99)])
    row = log_rows()[0]
    assert (row["action"], row["size"], row["count"]) == (journal.EMPTY_BIN, 99, 3)


def test_page_does_not_autoselect_program_files(tmp_path, monkeypatch):
    pytest.importorskip("PySide6")
    from PySide6.QtCore import Qt
    from PySide6.QtWidgets import QApplication

    from game_perf.core.settings import Settings
    from game_perf.ui.context import build_context
    from game_perf.ui.pages import disk_page
    app = QApplication.instance() or QApplication([])
    page = disk_page.DiskPage(build_context(True, Settings(tmp_path / "s.json")))

    def item(name, mtime):
        return disk_scan.FileItem(str(tmp_path / name), 10, mtime)
    names = ["x.dll", "x.exe", "x.sys", "x.pak", "x.assets", "x.mkv"]
    groups = [[item("cu/" + n, 1), item("moi/" + n, 2)] for n in names]
    page._on_done(disk_scan.DiskScanResult(["D:\\"], duplicates=groups, protected_files=7))
    page.tabs.setCurrentIndex([k for k, _ in disk_page.TABS].index("duplicates"))
    t = page.tables["duplicates"]

    def checked():
        return [t.item(r, 0).data(Qt.UserRole) for r in range(t.rowCount()) if t.item(r, 0).checkState() == Qt.Checked]
    old, new = str(tmp_path / "cu/x.mkv"), str(tmp_path / "moi/x.mkv")
    page._check_all(True)
    assert checked() == [old, new]
    page._select_dups()
    assert checked() == [new] and page._kept_copies() == {new: old}
    assert "7 file" in page.state.text()

    calls = []

    class YesDialog:
        def __init__(self, *a, **k):
            pass

        def exec(self):
            return True
    monkeypatch.setattr(disk_page, "ConfirmDeleteDialog", YesDialog)
    monkeypatch.setattr(disk_page, "run_task", lambda fn, *a, **k: fn(None))
    monkeypatch.setattr(disk_page, "remove_paths", lambda paths, **k: calls.append((paths, k["kept"], k["source"])))
    page.trash_selected()
    assert calls == [([new], {new: old}, "Quét ổ đĩa > File trùng")]
    page.deleteLater()
    app.processEvents()
