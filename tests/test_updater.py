import io
import json
import urllib.error
import zipfile
from pathlib import Path

import pytest

from game_perf.core import updater
from game_perf.core.updater import (
    GitHubUpdater, ReleaseInfo, UpdateError, apply_update, can_self_update, is_newer,
    parse_version, requirements_changed,
)


def test_versions():
    assert parse_version("v0.2.0") == (0, 2, 0)
    assert parse_version("1.2") == (1, 2, 0)
    assert is_newer("v0.10.0", "0.9.9") and not is_newer("0.2.0", "0.2.0")
    with pytest.raises(ValueError):
        parse_version("abc")


class FakeResp(io.BytesIO):
    def __init__(self, data: bytes, length=True):
        super().__init__(data)
        self.headers = {"Content-Length": str(len(data))} if length else {}

    def __enter__(self):
        return self

    def __exit__(self, *a):
        self.close()


def test_latest_release_and_auth_header():
    seen = {}

    def opener(req, timeout):
        seen["url"] = req.full_url
        seen["auth"] = req.get_header("Authorization")
        return FakeResp(json.dumps({"tag_name": "v0.3.0", "name": "Bản 0.3.0", "body": "- Mới",
                                    "zipball_url": "https://api.github.com/repos/a/b/zipball/v0.3.0"}).encode())

    rel = GitHubUpdater("a/b", token="tok", opener=opener).latest_release()
    assert rel.version == "0.3.0" and rel.notes == "- Mới"
    assert seen["url"].endswith("/repos/a/b/releases/latest") and seen["auth"] == "Bearer tok"


def test_errors_are_explained():
    def opener(req, timeout):
        raise urllib.error.HTTPError(req.full_url, 404, "nf", {}, None)

    with pytest.raises(UpdateError, match="token"):
        GitHubUpdater("a/b", opener=opener).latest_release()

    def opener401(req, timeout):
        raise urllib.error.HTTPError(req.full_url, 401, "x", {}, None)

    with pytest.raises(UpdateError, match="hết hạn"):
        GitHubUpdater("a/b", token="bad", opener=opener401).latest_release()

    def offline(req, timeout):
        raise urllib.error.URLError("down")

    with pytest.raises(UpdateError, match="mạng"):
        GitHubUpdater("a/b", opener=offline).latest_release()
    with pytest.raises(ValueError):
        GitHubUpdater("bad repo name")


def make_release_zip(path: Path, version: str, extra_req: str = "") -> Path:
    with zipfile.ZipFile(path, "w") as zf:
        root = "Bin2411-HieuSuatGame-abc123/"
        zf.writestr(root + "src/game_perf/__init__.py", f'__version__ = "{version}"\n')
        zf.writestr(root + "src/game_perf/new_module.py", "X = 1\n")
        zf.writestr(root + "README.md", f"README {version}")
        zf.writestr(root + "requirements.txt", "PySide6>=6.6\n" + extra_req)
    return path


def make_install(tmp: Path) -> Path:
    inst = tmp / "app"
    (inst / "src" / "game_perf").mkdir(parents=True)
    (inst / "src" / "game_perf" / "__init__.py").write_text('__version__ = "0.1.0"\n')
    (inst / "src" / "game_perf" / "old_module.py").write_text("OLD = 1\n")
    (inst / "README.md").write_text("README old")
    (inst / "requirements.txt").write_text("PySide6>=6.6\n")
    (inst / ".venv").mkdir()
    (inst / ".venv" / "keep.txt").write_text("venv")
    return inst


def test_download_and_apply(tmp_path):
    z = make_release_zip(tmp_path / "rel.zip", "0.3.0", "requests\n")
    progress = []

    def opener(req, timeout):
        return FakeResp(z.read_bytes())

    rel = ReleaseInfo("v0.3.0", "0.3.0", "x", "", "https://api.github.com/repos/a/b/zipball/v0.3.0")
    dl = GitHubUpdater("a/b", opener=opener).download(rel, tmp_path / "dl.zip", lambda p, m: progress.append(p))
    assert progress and progress[-1] == 100

    inst = make_install(tmp_path)
    backup = apply_update(dl, inst, "0.1.0")
    assert '0.3.0' in (inst / "src/game_perf/__init__.py").read_text()
    assert (inst / "src/game_perf/new_module.py").exists()
    assert not (inst / "src/game_perf/old_module.py").exists()
    assert (inst / ".venv/keep.txt").read_text() == "venv"  # môi trường giữ nguyên
    assert (backup / "src/game_perf/old_module.py").exists()
    assert (backup / "README.md").read_text() == "README old"
    assert requirements_changed(backup, inst)
    assert not any(p.name.startswith(".update-") for p in inst.iterdir())


def test_bad_zip_does_not_touch_install(tmp_path):
    bad = tmp_path / "bad.zip"
    with zipfile.ZipFile(bad, "w") as zf:
        zf.writestr("x/README.md", "no src")
    inst = make_install(tmp_path)
    with pytest.raises(UpdateError):
        apply_update(bad, inst, "0.1.0")
    assert (inst / "src/game_perf/old_module.py").exists()
    assert (inst / "README.md").read_text() == "README old"


def test_rollback_on_failure(tmp_path, monkeypatch):
    z = make_release_zip(tmp_path / "rel.zip", "0.3.0")
    inst = make_install(tmp_path)
    real_move = updater.shutil.move
    calls = {"n": 0}

    def flaky_move(src, dst):
        calls["n"] += 1
        if calls["n"] == 2:
            raise OSError("disk full")
        return real_move(src, dst)

    monkeypatch.setattr(updater.shutil, "move", flaky_move)
    with pytest.raises(UpdateError, match="khôi phục"):
        apply_update(z, inst, "0.1.0")
    assert (inst / "src/game_perf/old_module.py").exists()
    assert (inst / "README.md").read_text() == "README old"


def test_git_checkout_refused(tmp_path):
    inst = make_install(tmp_path)
    (inst / ".git").mkdir()
    ok, why = can_self_update(inst)
    assert not ok and "git pull" in why


def test_token_file(tmp_path, monkeypatch):
    monkeypatch.setenv("HIEUSUATGAME_DATA_DIR", str(tmp_path))
    monkeypatch.delenv("GITHUB_TOKEN", raising=False)
    monkeypatch.delenv("HIEUSUATGAME_GITHUB_TOKEN", raising=False)
    assert updater.read_token() is None
    updater.save_token("  abc  ")
    assert updater.read_token() == "abc"
    updater.clear_token()
    assert updater.read_token() is None
